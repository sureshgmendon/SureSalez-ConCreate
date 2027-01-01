"""FastAPI application for SureSalez Poster Studio v2 — Sprint 1."""

from __future__ import annotations

import json
import logging
import os
import uuid
from contextlib import asynccontextmanager
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any, Optional

from fastapi import Depends, FastAPI, File, Form, HTTPException, Request, Response, UploadFile, status
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse
from fastapi.templating import Jinja2Templates
from pydantic import ValidationError

from crm_engine import (
    WHATSAPP_TEMPLATES,
    WhatsAppGateway,
    compute_ledger_badge,
    record_upi_payment_and_reset_quota,
    run_daily_heartbeat,
)
from growth_engine import STANDARD_45S_SEGMENTS, generate_45s_video_package
from security import (
    SecurityHeadersMiddleware,
    SlidingWindowRateLimiterMiddleware,
    clear_session_cookie,
    create_jwt_token,
    get_optional_user,
    hash_password,
    is_auth_enforced,
    require_admin,
    require_user,
    sanitize_client_for_designer,
    set_session_cookie,
    verify_password,
)
from sync_manager import build_client_sync_manifest

from annual_library import (
    ANNUAL_LIBRARY_144,
    assign_144_blueprints_to_calendar,
    compute_combinatorial_capacity,
)
from badge_catalog import BADGE_BY_ID, get_badge_catalog_payload
from badge_studio_engine import (
    default_canvas_layers,
    render_badge_studio_posters,
    select_smart_badge_for_slot,
    validate_badge_family_lock,
)
from brand_vault import build_brand_vault
from calendar_engine import (
    generate_content_calendar,
    get_city_market_info,
    load_markets_registry,
)
from config import (
    PROJECT_ROOT,
    StudioConfig,
    build_client_folder_name,
    get_default_config,
)
from preflight_engine import (
    analyze_photo_quality,
    build_default_options,
    refine_existing_cutout,
    run_preflight_processing,
)
from photography_catalog import (
    CAMERA_ANGLES,
    FROZEN_SCENE_KITS,
    LIGHTING_STYLES,
    UNBREAKABLE_CAMERA_RULES,
    get_photography_catalog_payload,
)
from camera_studio_engine import (
    dice_refresh_node,
    generate_background_candidates,
    render_grounded_composite,
)
from copywriter_engine import generate_social_caption, get_or_draft_smart_offers
from exporter_engine import MetaGraphPublisher, compile_campaign_zip
from design_catalog import (
    FONT_MOODS,
    PALETTE_MOODS,
    UNIVERSAL_LAYOUTS,
    get_design_catalog_payload,
)
from design_engine import (
    autofill_design_spec,
    build_contact_footer_text,
    generate_client_palette,
    resolve_display_permissions,
    resolve_offer_visibility,
)
from photography_engine import (
    autofill_photography_spec,
    compile_photography_prompt,
    get_or_generate_scene_kit,
    validate_kit_never_mix,
)
from poster_renderer import render_multi_aspect_posters
from prompt_synthesizer import (
    LOCKED_NEGATIVE_PROMPT,
    autofill_plan_from_client,
    synthesize_master_prompt,
)
from scene_presets_catalog import (
    COLOR_MOOD_LUTS,
    PRESET_BY_ID,
    SCENE_PRESETS,
    get_presets_catalog_payload,
)
from schemas import (
    AdminBankAssetCreate,
    AutofillSlotRequest,
    AutoRebuildRequest,
    BadgeMicroStyle,
    BadgeStudioSpec,
    BrandColors,
    CalendarGenerateRequest,
    CameraSliders,
    CameraStudioSpec,
    CandidateGenerateRequest,
    CaptionGenerateRequest,
    CatalogItem,
    ClientApprovalAction,
    ClientDisplayPermissionsUpdate,
    ClientLedgerCreate,
    ClientProfileMeta,
    CutoutRefineOptions,
    DesignerLayerSwapRequest,
    DesignStudioSpec,
    ExportPackRequest,
    ImagePrepOptions,
    LoginRequest,
    NodeDiceRefreshRequest,
    PasswordChangeRequest,
    PaymentReceiptRequest,
    PhotographyProductionSpec,
    PosterDisplayPermissions,
    PreProductionPlan,
    SeasonalDiscount,
    ShadowConfig,
    StoreVideoProjectCreate,
    SUB_WIZARD_REQUIRED_KEYS,
    TargetAudience,
    TargetMarket,
    VendorWebpageSpec,
)
from uniqueness_gate import (
    auto_rebuild_until_unique,
    commit_to_global_vault,
    scan_poster_against_global_vault,
)
from state_store import StateStore
from watcher import IncomingWatcher, IngestionService

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")
logger = logging.getLogger("suresalez.app")

TEMPLATES_DIR = PROJECT_ROOT / "templates"


def format_bytes(num_bytes: int) -> str:
    """Human-readable byte formatter."""
    size = float(max(0, num_bytes))
    for unit in ("B", "KB", "MB", "GB"):
        if size < 1024.0 or unit == "GB":
            return f"{int(size)} B" if unit == "B" else f"{size:.1f} {unit}"
        size /= 1024.0
    return f"{num_bytes} B"


def _find_first_shot(state_store: StateStore, client_id: str) -> Optional[Path]:
    for record in state_store.list_client_files(client_id):
        if record["asset_kind"] == "shot":
            p = Path(record["dest_path"])
            if p.exists():
                return p
    return None


def _ensure_brand_vault(
    config: StudioConfig,
    state_store: StateStore,
    client_id: str,
    profile: Optional[ClientProfileMeta] = None,
) -> dict[str, Any]:
    client = state_store.get_client(client_id)
    if client is None:
        raise HTTPException(status_code=404, detail=f"Client {client_id!r} not found")

    if profile is None and client.get("meta_path"):
        meta_path = Path(client["meta_path"])
        if meta_path.exists():
            try:
                profile = ClientProfileMeta.model_validate_json(meta_path.read_text(encoding="utf-8"))
            except (OSError, ValidationError, ValueError):
                profile = None

    business_name = (
        profile.business_name
        if profile is not None
        else (client.get("business_name") or client_id)
    )
    brand_colors: Optional[BrandColors] = None
    if profile is not None and profile.brand_colors is not None:
        brand_colors = profile.brand_colors
    elif client.get("primary_hex") and client.get("secondary_hex") and client.get("accent_hex"):
        brand_colors = BrandColors(
            primary_hex=client["primary_hex"],
            secondary_hex=client["secondary_hex"],
            accent_hex=client["accent_hex"],
        )

    brand_source_path = Path(client["brand_source_path"]) if client.get("brand_source_path") else None
    raw_logo_path = Path(client["raw_logo_path"]) if client.get("raw_logo_path") else None
    fallback_photo_path = _find_first_shot(state_store, client_id)

    proc_dirs = config.ensure_client_processing_dirs(client["folder_name"])
    colors, vault = build_brand_vault(
        client_id=client_id,
        business_name=business_name,
        vault_dir=proc_dirs["brand_vault"],
        brand_colors=brand_colors,
        brand_source_path=brand_source_path,
        fallback_photo_path=fallback_photo_path,
        raw_logo_path=raw_logo_path,
    )

    state_store.update_brand_assets(
        client_id,
        primary_hex=colors.primary_hex,
        secondary_hex=colors.secondary_hex,
        accent_hex=colors.accent_hex,
        dark_path=vault.dark_path or "",
        light_path=vault.light_path or "",
        icon_path=vault.icon_path or "",
        is_auto_monogram=vault.is_auto_monogram,
    )

    updated = state_store.get_client(client_id)
    assert updated is not None
    return updated


def create_app(config: Optional[StudioConfig] = None) -> FastAPI:
    studio_config = config or get_default_config()
    studio_config.ensure_directories()
    state_store = StateStore(studio_config.db_path)
    ingestion_service = IngestionService(studio_config, state_store)
    watcher = IncomingWatcher(studio_config, ingestion_service)
    templates = Jinja2Templates(directory=str(TEMPLATES_DIR))
    templates.env.filters["format_bytes"] = format_bytes

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        studio_config.ensure_directories()
        ingestion_service.scan_existing()
        if studio_config.enable_watcher:
            watcher.start()
        try:
            yield
        finally:
            if studio_config.enable_watcher:
                watcher.stop()

    def _seed_default_users() -> None:
        admin_user = os.getenv("SURESALEZ_ADMIN_USER", "admin")
        admin_pass_env = os.getenv("SURESALEZ_ADMIN_PASS")
        admin_pass = admin_pass_env or "admin12345"
        ah, asalt = hash_password(admin_pass)
        state_store.upsert_user(
            username=admin_user,
            role="admin",
            password_hash=ah,
            salt=asalt,
            must_change_password=(admin_pass_env is None),
        )

        des_user = os.getenv("SURESALEZ_DESIGNER_USER", "designer")
        des_pass_env = os.getenv("SURESALEZ_DESIGNER_PASS")
        des_pass = des_pass_env or "designer12345"
        dh, dsalt = hash_password(des_pass)
        state_store.upsert_user(
            username=des_user,
            role="designer",
            password_hash=dh,
            salt=dsalt,
            must_change_password=(des_pass_env is None),
        )

    _seed_default_users()

    app = FastAPI(
        title="SureSalez ConCreate — AI Poster Studio v2",
        version="2.0.0",
        description="Complete 10-Sprint AI Poster Production, Uniqueness Gate, WhatsApp CRM & Growth Studio",
        lifespan=lifespan,
    )

    app.add_middleware(SecurityHeadersMiddleware)
    app.add_middleware(SlidingWindowRateLimiterMiddleware, max_requests=120, window_seconds=60)

    app.state.config = studio_config
    app.state.state_store = state_store
    app.state.ingestion_service = ingestion_service
    app.state.watcher = watcher
    app.state.enforce_auth_in_tests = False
    app.state.enforce_rate_limit_in_tests = False
    app.state.rate_limit_max_requests = 120

    @app.get("/health")
    async def health() -> dict[str, Any]:
        return {
            "status": "ok",
            "workspace_root": str(studio_config.workspace_root),
            "watcher_running": watcher.is_running,
        }

    @app.get("/", response_class=HTMLResponse)
    async def dashboard(request: Request) -> HTMLResponse:
        clients = state_store.list_clients()
        return templates.TemplateResponse(
            request=request,
            name="dashboard.html",
            context={
                "clients": clients,
                "workspace_root": str(studio_config.workspace_root),
                "watcher_running": watcher.is_running,
                "total_clients": len(clients),
                "ready_count": sum(1 for c in clients if c["status"] == "READY_FOR_PREFLIGHT"),
                "verified_photos_total": sum(int(c["verified_photo_count"]) for c in clients),
            },
        )

    @app.get("/onboard", response_class=HTMLResponse)
    @app.get("/clients/new", response_class=HTMLResponse)
    async def client_new_page(request: Request) -> HTMLResponse:
        return templates.TemplateResponse(
            request=request,
            name="client_new.html",
            context={
                "today_date": datetime.now().strftime("%Y%m%d"),
            },
        )

    @app.get("/api/clients")
    async def list_clients_api() -> dict[str, Any]:
        return {"clients": state_store.list_clients()}

    @app.get("/api/clients/{client_id}")
    async def get_client_api(client_id: str) -> dict[str, Any]:
        client = state_store.get_client(client_id)
        if client is None:
            raise HTTPException(status_code=404, detail=f"Client {client_id!r} not found")
        return {
            "client": client,
            "batches": state_store.list_client_batches(client_id),
            "files": state_store.list_client_files(client_id),
        }

    @app.post("/api/scan")
    async def rescan_incoming() -> dict[str, Any]:
        ingested = ingestion_service.scan_existing()
        return {"ingested_count": len(ingested), "ingested": ingested}

    @app.post("/api/webhook/intake", status_code=status.HTTP_201_CREATED)
    async def intake_webhook(request: Request) -> JSONResponse:
        """Mobile Form / AppSheet webhook: strictly validate JSON and write [client_id]_meta.json."""
        try:
            payload = await request.json()
        except Exception as exc:
            raise HTTPException(status_code=400, detail=f"Invalid JSON body: {exc}") from exc

        try:
            profile = ClientProfileMeta.model_validate(payload)
        except ValidationError as exc:
            return JSONResponse(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                content={"detail": "Schema validation failed", "errors": exc.errors()},
            )

        folder_date = datetime.now().strftime("%Y%m%d")
        folder_name = build_client_folder_name(
            folder_date,
            profile.client_id,
            profile.slug,
            profile.target_market.locality,
        )
        client_incoming_dir = studio_config.incoming_dir / folder_name
        client_incoming_dir.mkdir(parents=True, exist_ok=True)

        meta_filename = f"{profile.client_id}_meta.json"
        meta_path = client_incoming_dir / meta_filename
        meta_path.write_text(profile.model_dump_json(indent=2), encoding="utf-8")

        ingested = ingestion_service.ingest_file(meta_path)
        client = state_store.get_client(profile.client_id)

        return JSONResponse(
            status_code=status.HTTP_201_CREATED,
            content={
                "status": "accepted",
                "client_id": profile.client_id,
                "folder_name": folder_name,
                "meta_path": str(meta_path),
                "ingested": ingested,
                "client": client,
            },
        )

    @app.post("/api/clients", status_code=status.HTTP_201_CREATED)
    async def create_client(
        client_id: str = Form(...),
        business_name: str = Form(...),
        slug: str = Form(...),
        physical_address: str = Form(""),
        whatsapp_number: str = Form(""),
        instagram: str = Form(""),
        operator_location: str = Form(...),
        city: str = Form(...),
        locality: str = Form(...),
        state: str = Form(...),
        applied_festival_calendar: str = Form(...),
        business_category: str = Form(...),
        product_types: str = Form(...),
        catalog_items_json: str = Form("[]"),
        demographics: str = Form(...),
        buying_preferences: str = Form(...),
        offer_type: str = Form(...),
        offer_headline: str = Form(...),
        offer_value: str = Form(...),
        seasonal_discounts_json: str = Form("[]"),
        primary_hex: str = Form(""),
        secondary_hex: str = Form(""),
        accent_hex: str = Form(""),
        folder_date: str = Form(""),
        show_business_name_on_poster: str = Form(""),
        show_address_on_poster: str = Form(""),
        show_whatsapp_on_poster: str = Form(""),
        show_instagram_on_poster: str = Form(""),
        show_offer_on_poster: str = Form(""),
        logo_file: Optional[UploadFile] = File(None),
        brand_source_file: Optional[UploadFile] = File(None),
    ) -> JSONResponse:
        """One-time client onboarding endpoint supporting multipart uploads."""
        parsed_product_types = [p.strip() for p in product_types.split(",") if p.strip()]

        try:
            raw_catalog = json.loads(catalog_items_json) if catalog_items_json.strip() else []
            catalog_items = [CatalogItem.model_validate(item) for item in raw_catalog]
        except Exception as exc:
            raise HTTPException(status_code=422, detail=f"Invalid catalog_items_json: {exc}") from exc

        try:
            raw_seasonal = json.loads(seasonal_discounts_json) if seasonal_discounts_json.strip() else []
            seasonal_discounts = [SeasonalDiscount.model_validate(item) for item in raw_seasonal]
        except Exception as exc:
            raise HTTPException(status_code=422, detail=f"Invalid seasonal_discounts_json: {exc}") from exc

        brand_colors: Optional[BrandColors] = None
        if primary_hex.strip() and secondary_hex.strip() and accent_hex.strip():
            try:
                brand_colors = BrandColors(
                    primary_hex=primary_hex.strip(),
                    secondary_hex=secondary_hex.strip(),
                    accent_hex=accent_hex.strip(),
                )
            except ValidationError as exc:
                raise HTTPException(status_code=422, detail=exc.errors()) from exc

        def _is_checked(val: str) -> bool:
            return val.strip().lower() in ("true", "1", "on", "yes")

        perms = PosterDisplayPermissions(
            show_business_name_on_poster=_is_checked(show_business_name_on_poster),
            show_address_on_poster=_is_checked(show_address_on_poster),
            show_whatsapp_on_poster=_is_checked(show_whatsapp_on_poster),
            show_instagram_on_poster=_is_checked(show_instagram_on_poster),
            show_offer_on_poster=_is_checked(show_offer_on_poster),
        )

        try:
            profile = ClientProfileMeta(
                client_id=client_id.strip(),
                business_name=business_name.strip(),
                slug=slug.strip(),
                physical_address=physical_address.strip(),
                whatsapp_number=whatsapp_number.strip(),
                instagram=instagram.strip(),
                operator_location=operator_location.strip(),
                target_market=TargetMarket(
                    city=city.strip(),
                    locality=locality.strip(),
                    state=state.strip(),
                    applied_festival_calendar=applied_festival_calendar.strip(),
                ),
                business_category=business_category.strip(),
                product_types=parsed_product_types,
                catalog_items=catalog_items,
                target_audience=TargetAudience(
                    demographics=demographics.strip(),
                    buying_preferences=buying_preferences.strip(),
                ),
                offer_type=offer_type.strip(),  # type: ignore[arg-type]
                offer_headline=offer_headline.strip(),
                offer_value=offer_value.strip(),
                seasonal_discounts=seasonal_discounts,
                brand_colors=brand_colors,
                poster_display_permissions=perms,
            )
        except ValidationError as exc:
            return JSONResponse(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                content={"detail": "Client profile validation failed", "errors": exc.errors()},
            )

        date_str = folder_date.strip() or datetime.now().strftime("%Y%m%d")
        try:
            folder_name = build_client_folder_name(
                date_str,
                profile.client_id,
                profile.slug,
                profile.target_market.locality,
            )
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

        client_incoming_dir = studio_config.incoming_dir / folder_name
        client_incoming_dir.mkdir(parents=True, exist_ok=True)

        meta_path = client_incoming_dir / f"{profile.client_id}_meta.json"
        meta_path.write_text(profile.model_dump_json(indent=2), encoding="utf-8")
        ingestion_service.ingest_file(meta_path)

        # Save optional visiting card / brand source
        if brand_source_file is not None and brand_source_file.filename:
            ext = Path(brand_source_file.filename).suffix.lower()
            if ext not in {".jpg", ".png"}:
                raise HTTPException(
                    status_code=422,
                    detail="brand_source_file must be .jpg or .png",
                )
            src_bytes = await brand_source_file.read()
            if src_bytes:
                brand_path = client_incoming_dir / f"{profile.client_id}_brand_source{ext}"
                brand_path.write_bytes(src_bytes)
                ingestion_service.ingest_file(brand_path)

        # Save optional digital logo
        if logo_file is not None and logo_file.filename:
            ext = Path(logo_file.filename).suffix.lower()
            if ext not in {".png", ".jpg", ".svg"}:
                raise HTTPException(
                    status_code=422,
                    detail="logo_file must be .png, .jpg, or .svg",
                )
            logo_bytes = await logo_file.read()
            if logo_bytes:
                logo_path = client_incoming_dir / f"{profile.client_id}_logo{ext}"
                logo_path.write_bytes(logo_bytes)
                ingestion_service.ingest_file(logo_path)

        # Run Brand Vault extraction / Auto-Monogram generation immediately
        updated_client = _ensure_brand_vault(studio_config, state_store, profile.client_id, profile=profile)

        return JSONResponse(
            status_code=status.HTTP_201_CREATED,
            content={
                "status": "created",
                "client_id": profile.client_id,
                "folder_name": folder_name,
                "client": updated_client,
            },
        )

    @app.post("/api/pipeline/start/{client_id}")
    async def start_pipeline(client_id: str) -> dict[str, Any]:
        """Confirmation Gate: verify all checks, build Brand Vault if needed, transition to READY_FOR_PREFLIGHT."""
        client = state_store.get_client(client_id)
        if client is None:
            raise HTTPException(status_code=404, detail=f"Client {client_id!r} not found")

        errors: list[str] = []
        if not client["schema_valid"]:
            errors.append("Valid [client_id]_meta.json schema is required")
        if int(client["verified_photo_count"]) < 1:
            errors.append("At least 1 SHA-256 verified product photo ([client_id]_shot_XX) is required")

        if errors:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={"message": "Confirmation gate checks failed", "errors": errors},
            )

        # Run Brand Vault extraction / Auto-Monogram generation if not yet ready
        if not client["logo_ready"] or not client["has_colors"]:
            client = _ensure_brand_vault(studio_config, state_store, client_id)

        state_store.transition_client_status(client_id, "READY_FOR_PREFLIGHT")
        final_client = state_store.get_client(client_id)
        return {
            "status": "READY_FOR_PREFLIGHT",
            "client_id": client_id,
            "client": final_client,
        }

    # ------------------------------------------------------------------
    # Sprint 2: Pre-Flight Quality Check, 6-Item Prep & Cutout Studio
    # ------------------------------------------------------------------

    def _get_client_shots(client_id: str) -> list[dict[str, Any]]:
        return [
            rec
            for rec in state_store.list_client_files(client_id)
            if rec["asset_kind"] == "shot" and Path(rec["dest_path"]).exists()
        ]

    def _resolve_shot_record(client_id: str, shot_name: str) -> dict[str, Any]:
        for rec in _get_client_shots(client_id):
            if rec["filename"] == shot_name:
                return rec
        raise HTTPException(
            status_code=404,
            detail=f"Shot {shot_name!r} not found for client {client_id!r}",
        )

    def _analyze_client_shots(client_id: str) -> list[dict[str, Any]]:
        client = state_store.get_client(client_id)
        if client is None:
            raise HTTPException(status_code=404, detail=f"Client {client_id!r} not found")

        proc_dirs = studio_config.ensure_client_processing_dirs(client["folder_name"])
        enhanced_dir = proc_dirs["enhanced_shots"]
        shots = _get_client_shots(client_id)
        results: list[dict[str, Any]] = []

        for shot in shots:
            shot_name = shot["filename"]
            shot_path = Path(shot["dest_path"])
            stem = shot_path.stem
            existing = state_store.get_photo_preflight(client_id, shot_name)

            if existing is None:
                report = analyze_photo_quality(shot_path)
                default_opts = build_default_options(report)
                enhanced_candidate = enhanced_dir / f"{stem}_enhanced.png"
                cutout_candidate = enhanced_dir / f"{stem}_cutout.png"
                manual_candidate = enhanced_dir / shot_name
                is_manual = False
                enhanced_path_str: Optional[str] = None
                if manual_candidate.exists():
                    is_manual = True
                    enhanced_path_str = str(manual_candidate)
                elif enhanced_candidate.exists():
                    enhanced_path_str = str(enhanced_candidate)

                existing = state_store.upsert_photo_preflight(
                    client_id=client_id,
                    shot_name=shot_name,
                    relative_path=shot["relative_path"],
                    quality=report.model_dump(),
                    options=default_opts.model_dump(),
                    enhanced_path=enhanced_path_str,
                    cutout_path=str(cutout_candidate) if cutout_candidate.exists() else None,
                    is_manual_override=is_manual,
                )

            enh_name = Path(existing["enhanced_path"]).name if existing.get("enhanced_path") else None
            cut_name = Path(existing["cutout_path"]).name if existing.get("cutout_path") else None

            results.append(
                {
                    "shot_name": shot_name,
                    "batch_name": shot.get("batch_name", ""),
                    "relative_path": shot["relative_path"],
                    "quality": existing["quality"],
                    "options": existing["options"],
                    "is_manual_override": existing["is_manual_override"],
                    "has_enhanced": bool(existing.get("enhanced_path") and Path(existing["enhanced_path"]).exists()),
                    "has_cutout": bool(existing.get("cutout_path") and Path(existing["cutout_path"]).exists()),
                    "original_url": f"/api/preflight/{client_id}/media/original/{shot_name}",
                    "enhanced_url": (
                        f"/api/preflight/{client_id}/media/enhanced/{enh_name}" if enh_name else None
                    ),
                    "cutout_url": (
                        f"/api/preflight/{client_id}/media/cutout/{cut_name}" if cut_name else None
                    ),
                }
            )
        return results

    @app.get("/preflight/{client_id}", response_class=HTMLResponse)
    async def preflight_studio_page(request: Request, client_id: str) -> HTMLResponse:
        client = state_store.get_client(client_id)
        if client is None:
            raise HTTPException(status_code=404, detail=f"Client {client_id!r} not found")
        shots = _analyze_client_shots(client_id)
        return templates.TemplateResponse(
            request=request,
            name="preflight.html",
            context={
                "client": client,
                "shots": shots,
                "shots_json": json.dumps(shots),
            },
        )

    @app.get("/api/preflight/{client_id}/analyze")
    async def preflight_analyze_api(client_id: str) -> dict[str, Any]:
        client = state_store.get_client(client_id)
        if client is None:
            raise HTTPException(status_code=404, detail=f"Client {client_id!r} not found")
        shots = _analyze_client_shots(client_id)
        return {"client_id": client_id, "client": client, "shots": shots}

    @app.post("/api/preflight/{client_id}/process/{shot_name}")
    async def preflight_process_shot(
        client_id: str, shot_name: str, request: Request
    ) -> dict[str, Any]:
        client = state_store.get_client(client_id)
        if client is None:
            raise HTTPException(status_code=404, detail=f"Client {client_id!r} not found")

        shot = _resolve_shot_record(client_id, shot_name)
        try:
            body = await request.json()
            options = ImagePrepOptions.model_validate(body)
        except ValidationError as exc:
            raise HTTPException(status_code=422, detail=exc.errors()) from exc
        except Exception as exc:
            raise HTTPException(status_code=400, detail=f"Invalid JSON body: {exc}") from exc

        proc_dirs = studio_config.ensure_client_processing_dirs(client["folder_name"])
        shot_path = Path(shot["dest_path"])
        report = analyze_photo_quality(shot_path)

        result = run_preflight_processing(
            source_path=shot_path,
            enhanced_shots_dir=proc_dirs["enhanced_shots"],
            options=options,
        )

        record = state_store.upsert_photo_preflight(
            client_id=client_id,
            shot_name=shot_name,
            relative_path=shot["relative_path"],
            quality=report.model_dump(),
            options=options.model_dump(),
            enhanced_path=result["enhanced_path"],
            cutout_path=result["cutout_path"],
            is_manual_override=False,
        )

        enh_name = Path(result["enhanced_path"]).name
        cut_name = Path(result["cutout_path"]).name if result["cutout_path"] else None
        return {
            "client_id": client_id,
            "shot_name": shot_name,
            "applied_steps": result["applied_steps"],
            "effective_sliders": result["effective_sliders"],
            "cutout_engine": result["cutout_engine"],
            "quality": record["quality"],
            "options": record["options"],
            "is_manual_override": False,
            "enhanced_url": f"/api/preflight/{client_id}/media/enhanced/{enh_name}",
            "cutout_url": f"/api/preflight/{client_id}/media/cutout/{cut_name}" if cut_name else None,
        }

    @app.post("/api/preflight/{client_id}/refine-cutout/{shot_name}")
    async def preflight_refine_cutout(
        client_id: str, shot_name: str, request: Request
    ) -> dict[str, Any]:
        client = state_store.get_client(client_id)
        if client is None:
            raise HTTPException(status_code=404, detail=f"Client {client_id!r} not found")

        shot = _resolve_shot_record(client_id, shot_name)
        try:
            body = await request.json()
            refine_opts = CutoutRefineOptions.model_validate(body)
        except ValidationError as exc:
            raise HTTPException(status_code=422, detail=exc.errors()) from exc
        except Exception as exc:
            raise HTTPException(status_code=400, detail=f"Invalid JSON body: {exc}") from exc

        proc_dirs = studio_config.ensure_client_processing_dirs(client["folder_name"])
        cutout_path = refine_existing_cutout(
            source_path=Path(shot["dest_path"]),
            enhanced_shots_dir=proc_dirs["enhanced_shots"],
            refine_options=refine_opts,
        )

        existing = state_store.get_photo_preflight(client_id, shot_name)
        quality_data = (
            existing["quality"]
            if existing is not None
            else analyze_photo_quality(Path(shot["dest_path"])).model_dump()
        )
        opts_data = (
            dict(existing["options"])
            if existing is not None
            else build_default_options(analyze_photo_quality(Path(shot["dest_path"]))).model_dump()
        )
        opts_data["bg_threshold_sensitivity"] = refine_opts.bg_threshold_sensitivity
        opts_data["edge_feather_radius"] = refine_opts.edge_feather_radius
        opts_data["remove_background"] = True

        state_store.upsert_photo_preflight(
            client_id=client_id,
            shot_name=shot_name,
            relative_path=shot["relative_path"],
            quality=quality_data,
            options=opts_data,
            enhanced_path=existing["enhanced_path"] if existing else None,
            cutout_path=str(cutout_path),
            is_manual_override=existing["is_manual_override"] if existing else False,
        )

        return {
            "client_id": client_id,
            "shot_name": shot_name,
            "cutout_path": str(cutout_path),
            "cutout_url": f"/api/preflight/{client_id}/media/cutout/{cutout_path.name}",
            "refine_options": refine_opts.model_dump(),
        }

    @app.post("/api/preflight/{client_id}/manual-upload/{shot_name}")
    async def preflight_manual_upload(
        client_id: str,
        shot_name: str,
        file: UploadFile = File(...),
    ) -> dict[str, Any]:
        client = state_store.get_client(client_id)
        if client is None:
            raise HTTPException(status_code=404, detail=f"Client {client_id!r} not found")

        shot = _resolve_shot_record(client_id, shot_name)
        if not file.filename:
            raise HTTPException(status_code=422, detail="Uploaded file must have a filename")
        ext = Path(file.filename).suffix.lower()
        if ext not in {".png", ".jpg", ".jpeg"}:
            raise HTTPException(
                status_code=422,
                detail="Manual retouch must be a .png, .jpg, or .jpeg image",
            )

        content = await file.read()
        if not content:
            raise HTTPException(status_code=422, detail="Uploaded file is empty")

        proc_dirs = studio_config.ensure_client_processing_dirs(client["folder_name"])
        stem = Path(shot_name).stem
        manual_filename = f"{stem}_manual{ext}"
        manual_path = proc_dirs["enhanced_shots"] / manual_filename
        manual_path.write_bytes(content)

        # If PNG with alpha, treat as cutout preview too
        cutout_path_str: Optional[str] = None
        if ext == ".png":
            cutout_path_str = str(manual_path)

        existing = state_store.get_photo_preflight(client_id, shot_name)
        report = analyze_photo_quality(manual_path)
        opts_data = (
            existing["options"]
            if existing is not None
            else build_default_options(report).model_dump()
        )

        state_store.upsert_photo_preflight(
            client_id=client_id,
            shot_name=shot_name,
            relative_path=shot["relative_path"],
            quality=report.model_dump(),
            options=opts_data,
            enhanced_path=str(manual_path),
            cutout_path=cutout_path_str,
            is_manual_override=True,
        )

        return {
            "client_id": client_id,
            "shot_name": shot_name,
            "is_manual_override": True,
            "enhanced_path": str(manual_path),
            "enhanced_url": f"/api/preflight/{client_id}/media/enhanced/{manual_filename}",
            "cutout_url": (
                f"/api/preflight/{client_id}/media/cutout/{manual_filename}"
                if cutout_path_str
                else None
            ),
        }

    @app.get("/api/preflight/{client_id}/media/{kind}/{filename}")
    async def preflight_media(client_id: str, kind: str, filename: str) -> FileResponse:
        if kind not in {"original", "enhanced", "cutout"}:
            raise HTTPException(status_code=400, detail=f"Unsupported media kind {kind!r}")

        # Strict path traversal protection
        if (
            Path(filename).name != filename
            or ".." in filename
            or "/" in filename
            or "\\" in filename
        ):
            raise HTTPException(status_code=400, detail="Invalid filename")

        client = state_store.get_client(client_id)
        if client is None:
            raise HTTPException(status_code=404, detail=f"Client {client_id!r} not found")

        proc_dirs = studio_config.ensure_client_processing_dirs(client["folder_name"])
        if kind == "original":
            shot = _resolve_shot_record(client_id, filename)
            target = Path(shot["dest_path"]).resolve()
            allowed_root = proc_dirs["client_dir"].resolve()
        else:
            allowed_root = proc_dirs["enhanced_shots"].resolve()
            target = (allowed_root / filename).resolve()

        try:
            target.relative_to(allowed_root)
        except ValueError as exc:
            raise HTTPException(status_code=403, detail="Access denied") from exc

        if not target.exists() or not target.is_file():
            raise HTTPException(status_code=404, detail=f"Media file {filename!r} not found")

        return FileResponse(path=str(target))

    @app.post("/api/preflight/{client_id}/approve")
    async def preflight_approve(client_id: str) -> dict[str, Any]:
        client = state_store.get_client(client_id)
        if client is None:
            raise HTTPException(status_code=404, detail=f"Client {client_id!r} not found")
        if client["status"] not in ("READY_FOR_PREFLIGHT", "READY_FOR_PLANNING"):
            raise HTTPException(
                status_code=400,
                detail="Client must be in READY_FOR_PREFLIGHT before approving pre-flight",
            )
        state_store.transition_client_status(client_id, "READY_FOR_PLANNING")
        updated = state_store.get_client(client_id)
        return {
            "status": "READY_FOR_PLANNING",
            "client_id": client_id,
            "client": updated,
        }

    # ------------------------------------------------------------------
    # Sprint 3: Multi-City Calendar, 5-Step Wizard & Editable Master Prompt
    # ------------------------------------------------------------------

    def _load_client_meta_dict(client_id: str) -> dict[str, Any]:
        client = state_store.get_client(client_id)
        if client is None:
            raise HTTPException(status_code=404, detail=f"Client {client_id!r} not found")
        meta_dict: dict[str, Any] = {}
        if client.get("meta_path"):
            mp = Path(client["meta_path"])
            if mp.exists():
                try:
                    meta_dict = json.loads(mp.read_text(encoding="utf-8"))
                except (OSError, ValueError):
                    meta_dict = {}
        meta_dict.setdefault("client_id", client_id)
        meta_dict.setdefault("business_name", client.get("business_name") or client_id)
        if client.get("primary_hex") and client.get("secondary_hex") and client.get("accent_hex"):
            meta_dict["brand_colors"] = {
                "primary_hex": client["primary_hex"],
                "secondary_hex": client["secondary_hex"],
                "accent_hex": client["accent_hex"],
            }
        return meta_dict

    @app.get("/api/markets")
    async def get_markets_api() -> dict[str, Any]:
        return load_markets_registry()

    @app.get("/planner/{client_id}", response_class=HTMLResponse)
    async def planner_page(request: Request, client_id: str) -> HTMLResponse:
        client = state_store.get_client(client_id)
        if client is None:
            raise HTTPException(status_code=404, detail=f"Client {client_id!r} not found")
        markets = load_markets_registry()
        city_names = list(markets["cities"].keys())
        shots = [r["filename"] for r in _get_client_shots(client_id)]
        calendar_slots = state_store.list_content_calendar(client_id)
        plans_map = {p["slot_id"]: p for p in state_store.list_planning_specs(client_id)}
        return templates.TemplateResponse(
            request=request,
            name="planner.html",
            context={
                "client": client,
                "cities": city_names,
                "today_iso": datetime.now().strftime("%Y-%m-%d"),
                "shots_json": json.dumps(shots),
                "slots_json": json.dumps(calendar_slots),
                "plans_json": json.dumps(plans_map),
                "sub_wizard_keys_json": json.dumps(
                    {k: list(v) for k, v in SUB_WIZARD_REQUIRED_KEYS.items()}
                ),
                "negative_prompt": LOCKED_NEGATIVE_PROMPT,
            },
        )

    @app.post("/api/planner/{client_id}/calendar/generate")
    async def planner_generate_calendar(client_id: str, request: Request) -> dict[str, Any]:
        client = state_store.get_client(client_id)
        if client is None:
            raise HTTPException(status_code=404, detail=f"Client {client_id!r} not found")
        try:
            body = await request.json()
            req = CalendarGenerateRequest.model_validate(body)
        except ValidationError as exc:
            raise HTTPException(status_code=422, detail=exc.errors()) from exc
        except Exception as exc:
            raise HTTPException(status_code=400, detail=f"Invalid JSON body: {exc}") from exc

        meta_dict = _load_client_meta_dict(client_id)
        try:
            slots = generate_content_calendar(
                client_meta=meta_dict,
                target_city=req.target_city,
                start_date=req.start_date,
                plan_duration=req.plan_duration,
                posts_per_month=req.posts_per_month,
            )
            market_info = get_city_market_info(req.target_city)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

        saved_slots = state_store.replace_content_calendar(client_id, slots)

        # Auto-fill hands-free plans for every generated slot
        available_shots = [r["filename"] for r in _get_client_shots(client_id)]
        plans_map: dict[str, Any] = {}
        for slot in saved_slots:
            plan = autofill_plan_from_client(meta_dict, slot, available_shots, market_info)
            spec = state_store.upsert_planning_spec(
                slot_id=slot["slot_id"],
                client_id=client_id,
                plan=plan.model_dump(),
                master_prompt=plan.master_prompt,
                negative_prompt=plan.negative_prompt,
            )
            plans_map[slot["slot_id"]] = spec

        return {
            "client_id": client_id,
            "target_city": market_info["city_name"],
            "plan_duration": req.plan_duration,
            "slot_count": len(saved_slots),
            "festival_count": sum(1 for s in saved_slots if s["is_festival"]),
            "slots": state_store.list_content_calendar(client_id),
            "plans": plans_map,
        }

    @app.get("/api/planner/{client_id}/calendar")
    async def planner_get_calendar(client_id: str) -> dict[str, Any]:
        client = state_store.get_client(client_id)
        if client is None:
            raise HTTPException(status_code=404, detail=f"Client {client_id!r} not found")
        slots = state_store.list_content_calendar(client_id)
        plans_map = {p["slot_id"]: p for p in state_store.list_planning_specs(client_id)}
        return {"client_id": client_id, "slots": slots, "plans": plans_map}

    @app.post("/api/planner/{client_id}/autofill")
    async def planner_autofill_slot(client_id: str, request: Request) -> dict[str, Any]:
        try:
            body = await request.json()
            req = AutofillSlotRequest.model_validate(body)
        except ValidationError as exc:
            raise HTTPException(status_code=422, detail=exc.errors()) from exc
        except Exception as exc:
            raise HTTPException(status_code=400, detail=f"Invalid JSON body: {exc}") from exc

        slot = state_store.get_calendar_slot(client_id, req.slot_id)
        if slot is None:
            raise HTTPException(status_code=404, detail=f"Calendar slot {req.slot_id!r} not found")

        meta_dict = _load_client_meta_dict(client_id)
        market_info = get_city_market_info(slot["target_city"])
        available_shots = [r["filename"] for r in _get_client_shots(client_id)]
        plan = autofill_plan_from_client(meta_dict, slot, available_shots, market_info)
        spec = state_store.upsert_planning_spec(
            slot_id=slot["slot_id"],
            client_id=client_id,
            plan=plan.model_dump(),
            master_prompt=plan.master_prompt,
            negative_prompt=plan.negative_prompt,
        )
        return {"slot": slot, "spec": spec}

    @app.post("/api/planner/{client_id}/synthesize-prompt")
    async def planner_synthesize_prompt(client_id: str, request: Request) -> dict[str, Any]:
        try:
            body = await request.json()
            plan = PreProductionPlan.model_validate(body)
        except ValidationError as exc:
            raise HTTPException(status_code=422, detail=exc.errors()) from exc
        except Exception as exc:
            raise HTTPException(status_code=400, detail=f"Invalid JSON body: {exc}") from exc

        meta_dict = _load_client_meta_dict(client_id)
        try:
            market_info = get_city_market_info(plan.target_city)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

        master_prompt, negative_prompt = synthesize_master_prompt(meta_dict, plan, market_info)
        return {
            "master_prompt": master_prompt,
            "negative_prompt": negative_prompt,
            "senior_readability_mode": plan.senior_readability_mode,
        }

    @app.post("/api/planner/{client_id}/slots/{slot_id}/save")
    async def planner_save_slot(
        client_id: str, slot_id: str, request: Request
    ) -> dict[str, Any]:
        slot = state_store.get_calendar_slot(client_id, slot_id)
        if slot is None:
            raise HTTPException(status_code=404, detail=f"Calendar slot {slot_id!r} not found")
        try:
            body = await request.json()
            plan = PreProductionPlan.model_validate(body)
        except ValidationError as exc:
            raise HTTPException(status_code=422, detail=exc.errors()) from exc
        except Exception as exc:
            raise HTTPException(status_code=400, detail=f"Invalid JSON body: {exc}") from exc

        meta_dict = _load_client_meta_dict(client_id)
        market_info = get_city_market_info(plan.target_city)
        default_master, locked_neg = synthesize_master_prompt(meta_dict, plan, market_info)
        final_master = plan.master_prompt.strip() or default_master
        final_neg = locked_neg
        plan.master_prompt = final_master
        plan.negative_prompt = final_neg

        spec = state_store.upsert_planning_spec(
            slot_id=slot_id,
            client_id=client_id,
            plan=plan.model_dump(),
            master_prompt=final_master,
            negative_prompt=final_neg,
        )
        return {"status": "saved", "slot_id": slot_id, "spec": spec}

    @app.post("/api/planner/{client_id}/approve")
    async def planner_approve(client_id: str) -> dict[str, Any]:
        client = state_store.get_client(client_id)
        if client is None:
            raise HTTPException(status_code=404, detail=f"Client {client_id!r} not found")

        slots = state_store.list_content_calendar(client_id)
        specs = state_store.list_planning_specs(client_id)
        if not slots or not specs:
            raise HTTPException(
                status_code=400,
                detail="Generate a content calendar and save at least one slot plan before approving",
            )

        staging_dir = studio_config.staging_dir / client["folder_name"]
        staging_dir.mkdir(parents=True, exist_ok=True)
        spec_path = staging_dir / "stage2_planning_spec.json"
        snapshot = {
            "client_id": client_id,
            "folder_name": client["folder_name"],
            "exported_at": datetime.now().isoformat(),
            "calendar_slot_count": len(slots),
            "planning_spec_count": len(specs),
            "slots": slots,
            "specs": specs,
        }
        spec_path.write_text(json.dumps(snapshot, indent=2), encoding="utf-8")

        state_store.transition_client_status(client_id, "READY_FOR_PHOTOGRAPHY")
        updated = state_store.get_client(client_id)
        return {
            "status": "READY_FOR_PHOTOGRAPHY",
            "client_id": client_id,
            "spec_path": str(spec_path),
            "client": updated,
        }

    # ------------------------------------------------------------------
    # Sprint 4: Stage 3 Photography Production Studio & Scene Kits
    # ------------------------------------------------------------------

    @app.get("/api/photography/catalog")
    async def photography_catalog_api() -> dict[str, Any]:
        payload = get_photography_catalog_payload()
        custom_kits = state_store.list_custom_scene_kits()
        merged_kits = {**payload["scene_kits"], **custom_kits}
        return {**payload, "scene_kits": merged_kits}

    @app.get("/photography/{client_id}", response_class=HTMLResponse)
    async def photography_studio_page(request: Request, client_id: str) -> HTMLResponse:
        client = state_store.get_client(client_id)
        if client is None:
            raise HTTPException(status_code=404, detail=f"Client {client_id!r} not found")
        slots = state_store.list_content_calendar(client_id)
        planning_map = {p["slot_id"]: p for p in state_store.list_planning_specs(client_id)}
        photo_map = {p["slot_id"]: p["spec"] for p in state_store.list_photography_specs(client_id)}
        all_kits = {**FROZEN_SCENE_KITS, **state_store.list_custom_scene_kits()}
        return templates.TemplateResponse(
            request=request,
            name="photography.html",
            context={
                "client": client,
                "slots_json": json.dumps(slots),
                "planning_json": json.dumps(planning_map),
                "photo_specs_json": json.dumps(photo_map),
                "lighting_styles_json": json.dumps(LIGHTING_STYLES),
                "camera_angles_json": json.dumps(CAMERA_ANGLES),
                "kits_json": json.dumps(all_kits),
                "unbreakable_rules": list(UNBREAKABLE_CAMERA_RULES),
            },
        )

    @app.post("/api/photography/{client_id}/slots/{slot_id}/autofill")
    async def photography_autofill_slot(client_id: str, slot_id: str) -> dict[str, Any]:
        client = state_store.get_client(client_id)
        if client is None:
            raise HTTPException(status_code=404, detail=f"Client {client_id!r} not found")

        planning = state_store.get_planning_spec(client_id, slot_id)
        if planning is not None:
            plan_data = planning["plan"]
            product_type = plan_data.get("product_type", "Product")
            product_material = plan_data.get("product_material", "Material")
            shots = plan_data.get("selected_shots") or ["hero_shot_01.jpg"]
            subject_shot = shots[0]
            stage2_prompt = planning.get("master_prompt", "")
        else:
            meta = _load_client_meta_dict(client_id)
            catalog = meta.get("catalog_items") or []
            product_type = catalog[0]["category"] if catalog else (meta.get("product_types") or ["Product"])[0]
            product_material = catalog[0]["material"] if catalog else "Material"
            shots = [r["filename"] for r in _get_client_shots(client_id)]
            subject_shot = shots[0] if shots else "hero_shot_01.jpg"
            stage2_prompt = ""

        spec = autofill_photography_spec(
            client_id=client_id,
            slot_id=slot_id,
            product_type=product_type,
            product_material=product_material,
            subject_shot=subject_shot,
            stage2_master_prompt=stage2_prompt,
            state_store=state_store,
        )
        kit = get_or_generate_scene_kit(product_type, product_material, state_store=state_store)
        return {"slot_id": slot_id, "spec": spec.model_dump(), "kit": kit}

    @app.post("/api/photography/{client_id}/slots/{slot_id}/save")
    async def photography_save_slot(
        client_id: str, slot_id: str, request: Request
    ) -> dict[str, Any]:
        client = state_store.get_client(client_id)
        if client is None:
            raise HTTPException(status_code=404, detail=f"Client {client_id!r} not found")

        try:
            body = await request.json()
            spec = PhotographyProductionSpec.model_validate(body)
        except ValidationError as exc:
            raise HTTPException(status_code=422, detail=exc.errors()) from exc
        except Exception as exc:
            raise HTTPException(status_code=400, detail=f"Invalid JSON body: {exc}") from exc

        # Resolve matched kit for Strict Never-Mix check
        all_kits = {**FROZEN_SCENE_KITS, **state_store.list_custom_scene_kits()}
        kit = all_kits.get(spec.product_family)
        if kit is None:
            planning = state_store.get_planning_spec(client_id, slot_id)
            if planning is not None:
                p_type = planning["plan"].get("product_type", spec.product_family)
                p_mat = planning["plan"].get("product_material", "Material")
            else:
                p_type, p_mat = spec.product_family, "Material"
            kit = get_or_generate_scene_kit(p_type, p_mat, state_store=state_store)

        try:
            validate_kit_never_mix(kit, spec.scene_layers, spec.automation_mode)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

        planning = state_store.get_planning_spec(client_id, slot_id)
        stage2_prompt = planning["master_prompt"] if planning else ""
        photo_block, updated_master = compile_photography_prompt(stage2_prompt, spec)
        spec.compiled_photography_prompt = photo_block
        if not spec.updated_master_prompt.strip():
            spec.updated_master_prompt = updated_master

        saved = state_store.upsert_photography_spec(
            client_id=client_id,
            slot_id=slot_id,
            spec=spec.model_dump(),
        )
        state_store.record_rotation_usage(
            client_id=client_id,
            family_id=spec.product_family,
            lighting_style_id=spec.lighting_style_id,
            surface=spec.scene_layers.surface,
            foreground=spec.scene_layers.foreground,
            background=spec.scene_layers.background,
        )
        return {"status": "saved", "slot_id": slot_id, "spec": saved["spec"]}

    @app.post("/api/photography/{client_id}/approve")
    async def photography_approve(client_id: str) -> dict[str, Any]:
        client = state_store.get_client(client_id)
        if client is None:
            raise HTTPException(status_code=404, detail=f"Client {client_id!r} not found")

        specs = state_store.list_photography_specs(client_id)
        if not specs:
            raise HTTPException(
                status_code=400,
                detail="Generate or save at least one photography spec before approving",
            )

        staging_dir = studio_config.staging_dir / client["folder_name"]
        staging_dir.mkdir(parents=True, exist_ok=True)
        spec_path = staging_dir / "stage3_photography_spec.json"
        snapshot = {
            "client_id": client_id,
            "folder_name": client["folder_name"],
            "exported_at": datetime.now().isoformat(),
            "photography_spec_count": len(specs),
            "specs": specs,
        }
        spec_path.write_text(json.dumps(snapshot, indent=2), encoding="utf-8")

        state_store.transition_client_status(client_id, "READY_FOR_CAMERA_STUDIO")
        updated = state_store.get_client(client_id)
        return {
            "status": "READY_FOR_CAMERA_STUDIO",
            "client_id": client_id,
            "spec_path": str(spec_path),
            "client": updated,
        }

    # ------------------------------------------------------------------
    # Sprint 5: Visual Scene Gallery, Live Camera Studio & Hybrid Shadows
    # ------------------------------------------------------------------

    def _safe_slot_key(slot_id: int | str) -> str:
        return "".join(c if c.isalnum() or c in ("-", "_") else "_" for c in str(slot_id))

    def _find_product_cutout_or_shot(client_id: str, slot_id: str) -> Optional[Path]:
        planning = state_store.get_planning_spec(client_id, slot_id)
        preferred_shot = None
        if planning is not None:
            shots = planning["plan"].get("selected_shots") or []
            if shots:
                preferred_shot = shots[0]

        if preferred_shot:
            pf = state_store.get_photo_preflight(client_id, preferred_shot)
            if pf:
                for key in ("cutout_path", "enhanced_path"):
                    if pf.get(key) and Path(pf[key]).exists():
                        return Path(pf[key])

        for pf in state_store.list_photo_preflight(client_id):
            for key in ("cutout_path", "enhanced_path"):
                if pf.get(key) and Path(pf[key]).exists():
                    return Path(pf[key])

        return _find_first_shot(state_store, client_id)

    def _init_camera_spec(client_id: str, slot_id: str) -> dict[str, Any]:
        existing = state_store.get_camera_studio_spec(client_id, slot_id)
        if existing is not None:
            return existing

        planning = state_store.get_planning_spec(client_id, slot_id)
        photo = state_store.get_photography_spec(client_id, slot_id)
        meta = _load_client_meta_dict(client_id)

        default_preset = SCENE_PRESETS[0]
        if photo is not None:
            fam = photo["spec"].get("product_family", "")
            for p in SCENE_PRESETS:
                if fam == "footwear_sports" and "Footwear" in p["category"]:
                    default_preset = p
                    break
                if fam == "jewelry_luxury" and "Jewelry" in p["category"]:
                    default_preset = p
                    break

        product_name = (
            planning["plan"].get("product_name", "Featured Collection")
            if planning
            else meta.get("business_name", "Featured Collection")
        )
        offer_val = meta.get("offer_value", "Special Offer")
        business_name = meta.get("business_name", client_id)

        spec = CameraStudioSpec(
            slot_id=slot_id,
            selected_preset_id=default_preset["preset_id"],
            color_mood=default_preset["color_mood"],
            background_prompt=default_preset["background_prompt"],
            foreground_prompt=default_preset["foreground_prompt"],
            headline_draft=f"{offer_val} on {product_name}",
            caption_draft=f"Discover {product_name} at {business_name}. WhatsApp us to order!",
            selected_candidate_id=None,
            camera=CameraSliders(
                lens_type=default_preset["default_lens"],
                camera_angle=default_preset["default_camera_angle"],
            ),
            shadow=ShadowConfig(),
            commit_count=0,
        )
        return state_store.upsert_camera_studio_spec(
            client_id=client_id,
            slot_id=slot_id,
            spec=spec.model_dump(),
            commit_count=0,
        )

    @app.get("/api/camera-studio/presets")
    async def camera_studio_presets_api() -> dict[str, Any]:
        return get_presets_catalog_payload()

    @app.get("/camera-studio/{client_id}", response_class=HTMLResponse)
    async def camera_studio_page(request: Request, client_id: str) -> HTMLResponse:
        client = state_store.get_client(client_id)
        if client is None:
            raise HTTPException(status_code=404, detail=f"Client {client_id!r} not found")
        slots = state_store.list_content_calendar(client_id)
        catalog = get_presets_catalog_payload()
        specs_map = {s["slot_id"]: _init_camera_spec(client_id, s["slot_id"]) for s in slots}
        product_preview_url = None
        if slots:
            shot_file = _find_product_cutout_or_shot(client_id, slots[0]["slot_id"])
            if shot_file:
                shots = _get_client_shots(client_id)
                if shots:
                    product_preview_url = f"/api/preflight/{client_id}/media/original/{shots[0]['filename']}"

        return templates.TemplateResponse(
            request=request,
            name="camera_studio.html",
            context={
                "client": client,
                "slots_json": json.dumps(slots),
                "presets_json": json.dumps(catalog["presets"]),
                "luts_json": json.dumps(catalog["color_mood_luts"]),
                "angles_json": json.dumps(CAMERA_ANGLES),
                "specs_json": json.dumps(specs_map),
                "product_preview_url": product_preview_url or "",
            },
        )

    @app.get("/api/camera-studio/{client_id}/slots/{slot_id}")
    async def camera_studio_get_slot(client_id: str, slot_id: str) -> dict[str, Any]:
        client = state_store.get_client(client_id)
        if client is None:
            raise HTTPException(status_code=404, detail=f"Client {client_id!r} not found")
        record = _init_camera_spec(client_id, slot_id)
        committed_url = None
        if record.get("committed_path") and Path(record["committed_path"]).exists():
            safe_slot = _safe_slot_key(slot_id)
            committed_url = f"/api/camera-studio/{client_id}/media/renders/slot_{safe_slot}_committed.png"
        return {
            "client_id": client_id,
            "slot_id": slot_id,
            "spec": record["spec"],
            "commit_count": record["commit_count"],
            "committed_url": committed_url,
        }

    @app.post("/api/camera-studio/{client_id}/slots/{slot_id}/candidates")
    async def camera_studio_generate_candidates(
        client_id: str, slot_id: str, request: Request
    ) -> dict[str, Any]:
        client = state_store.get_client(client_id)
        if client is None:
            raise HTTPException(status_code=404, detail=f"Client {client_id!r} not found")
        try:
            body = await request.json()
            req = CandidateGenerateRequest.model_validate(body)
        except ValidationError as exc:
            raise HTTPException(status_code=422, detail=exc.errors()) from exc
        except Exception as exc:
            raise HTTPException(status_code=400, detail=f"Invalid JSON body: {exc}") from exc

        staging_client_dir = studio_config.staging_dir / client["folder_name"]
        client_palette = None
        if client.get("primary_hex") and client.get("secondary_hex") and client.get("accent_hex"):
            client_palette = [client["primary_hex"], client["secondary_hex"], client["accent_hex"]]

        candidates = generate_background_candidates(
            staging_client_dir=staging_client_dir,
            slot_id=slot_id,
            preset_id=req.preset_id,
            color_mood=req.color_mood,
            count=req.count,
            client_palette_hex=client_palette,
        )
        for c in candidates:
            c["url"] = f"/api/camera-studio/{client_id}/media/{c['relative_subpath']}"

        return {"client_id": client_id, "slot_id": slot_id, "candidates": candidates}

    @app.post("/api/camera-studio/{client_id}/slots/{slot_id}/dice-refresh")
    async def camera_studio_dice_refresh(
        client_id: str, slot_id: str, request: Request
    ) -> dict[str, Any]:
        client = state_store.get_client(client_id)
        if client is None:
            raise HTTPException(status_code=404, detail=f"Client {client_id!r} not found")
        try:
            body = await request.json()
            req = NodeDiceRefreshRequest.model_validate(body)
        except ValidationError as exc:
            raise HTTPException(status_code=422, detail=exc.errors()) from exc
        except Exception as exc:
            raise HTTPException(status_code=400, detail=f"Invalid JSON body: {exc}") from exc

        record = _init_camera_spec(client_id, slot_id)
        spec_dict = dict(record["spec"])
        meta = _load_client_meta_dict(client_id)
        planning = state_store.get_planning_spec(client_id, slot_id)
        product_name = (
            planning["plan"].get("product_name", "Featured Collection")
            if planning
            else meta.get("business_name", "Featured Collection")
        )
        target_city = (
            planning["plan"].get("target_city", "Mumbai (MMR), Maharashtra")
            if planning
            else (meta.get("target_market") or {}).get("city", "Mumbai")
        )

        new_val = dice_refresh_node(
            node_type=req.node_type,
            current_value=req.current_value,
            seed_offset=req.seed_offset,
            business_name=meta.get("business_name", client_id),
            product_name=product_name,
            offer_value=meta.get("offer_value", "Special Offer"),
            target_city=target_city,
        )

        field_map = {
            "headline": "headline_draft",
            "caption": "caption_draft",
            "background": "background_prompt",
        }
        spec_dict[field_map[req.node_type]] = new_val
        updated = state_store.upsert_camera_studio_spec(
            client_id=client_id,
            slot_id=slot_id,
            spec=spec_dict,
        )
        return {
            "node_type": req.node_type,
            "new_value": new_val,
            "spec": updated["spec"],
        }

    @app.post("/api/camera-studio/{client_id}/slots/{slot_id}/apply")
    async def camera_studio_apply_rerender(
        client_id: str, slot_id: str, request: Request
    ) -> dict[str, Any]:
        """Cost-Safe Execution Gate: commits high-res composite render & increments commit_count."""
        client = state_store.get_client(client_id)
        if client is None:
            raise HTTPException(status_code=404, detail=f"Client {client_id!r} not found")
        try:
            body = await request.json()
            spec = CameraStudioSpec.model_validate(body)
        except ValidationError as exc:
            raise HTTPException(status_code=422, detail=exc.errors()) from exc
        except Exception as exc:
            raise HTTPException(status_code=400, detail=f"Invalid JSON body: {exc}") from exc

        staging_client_dir = studio_config.staging_dir / client["folder_name"]
        safe_slot = _safe_slot_key(slot_id)

        # Locate selected candidate backdrop or generate a single backdrop from preset
        backdrop_path: Optional[Path] = None
        if spec.selected_candidate_id:
            cand_file = staging_client_dir / "candidates" / f"slot_{safe_slot}" / f"{spec.selected_candidate_id}.png"
            if cand_file.exists():
                backdrop_path = cand_file
        if backdrop_path is None:
            generated = generate_background_candidates(
                staging_client_dir=staging_client_dir,
                slot_id=slot_id,
                preset_id=spec.selected_preset_id,
                color_mood=spec.color_mood,
                count=2,
            )
            backdrop_path = Path(generated[0]["path"])
            spec.selected_candidate_id = generated[0]["candidate_id"]

        product_path = _find_product_cutout_or_shot(client_id, slot_id)
        if product_path is None or not product_path.exists():
            raise HTTPException(
                status_code=400,
                detail="No verified product cutout or photo found for compositing",
            )

        render_path = staging_client_dir / "renders" / f"slot_{safe_slot}_committed.png"
        render_grounded_composite(
            backdrop_path=backdrop_path,
            product_cutout_path=product_path,
            output_path=render_path,
            color_mood=spec.color_mood,
            camera=spec.camera,
            shadow=spec.shadow,
        )

        existing = state_store.get_camera_studio_spec(client_id, slot_id)
        new_count = (existing["commit_count"] if existing else 0) + 1
        spec.commit_count = new_count

        saved = state_store.upsert_camera_studio_spec(
            client_id=client_id,
            slot_id=slot_id,
            spec=spec.model_dump(),
            candidate_path=str(backdrop_path),
            committed_path=str(render_path),
            commit_count=new_count,
        )
        return {
            "status": "committed",
            "slot_id": slot_id,
            "commit_count": new_count,
            "shadow_mode": spec.shadow.mode,
            "committed_url": f"/api/camera-studio/{client_id}/media/renders/slot_{safe_slot}_committed.png",
            "spec": saved["spec"],
        }

    @app.get("/api/camera-studio/{client_id}/media/{subpath:path}")
    async def camera_studio_media(client_id: str, subpath: str) -> FileResponse:
        if ".." in subpath or subpath.startswith(("/", "\\")):
            raise HTTPException(status_code=400, detail="Invalid media path")
        client = state_store.get_client(client_id)
        if client is None:
            raise HTTPException(status_code=404, detail=f"Client {client_id!r} not found")

        allowed_root = (studio_config.staging_dir / client["folder_name"]).resolve()
        target = (allowed_root / subpath).resolve()
        try:
            target.relative_to(allowed_root)
        except ValueError as exc:
            raise HTTPException(status_code=403, detail="Access denied") from exc
        if not target.exists() or not target.is_file():
            raise HTTPException(status_code=404, detail="Media file not found")
        return FileResponse(path=str(target))

    @app.post("/api/camera-studio/{client_id}/approve")
    async def camera_studio_approve(client_id: str) -> dict[str, Any]:
        client = state_store.get_client(client_id)
        if client is None:
            raise HTTPException(status_code=404, detail=f"Client {client_id!r} not found")

        specs = state_store.list_camera_studio_specs(client_id)
        if not specs:
            raise HTTPException(
                status_code=400,
                detail="Commit at least one camera studio slot before approving",
            )

        staging_dir = studio_config.staging_dir / client["folder_name"]
        staging_dir.mkdir(parents=True, exist_ok=True)
        spec_path = staging_dir / "stage3_camera_spec.json"
        snapshot = {
            "client_id": client_id,
            "folder_name": client["folder_name"],
            "exported_at": datetime.now().isoformat(),
            "camera_spec_count": len(specs),
            "specs": specs,
        }
        spec_path.write_text(json.dumps(snapshot, indent=2), encoding="utf-8")

        state_store.transition_client_status(client_id, "READY_FOR_DESIGN_STUDIO")
        updated = state_store.get_client(client_id)
        return {
            "status": "READY_FOR_DESIGN_STUDIO",
            "client_id": client_id,
            "spec_path": str(spec_path),
            "client": updated,
        }

    # ------------------------------------------------------------------
    # Sprint 6: Stage 4 Design Studio (10 Layouts, 5 Font Moods, 80 Palettes)
    # ------------------------------------------------------------------

    def _init_or_get_design_spec(client_id: str, slot_id: str) -> dict[str, Any]:
        existing = state_store.get_design_spec(client_id, slot_id)
        if existing is not None:
            return existing
        meta = _load_client_meta_dict(client_id)
        client = state_store.get_client(client_id)
        planning = state_store.get_planning_spec(client_id, slot_id)
        cam = state_store.get_camera_studio_spec(client_id, slot_id)
        slot = state_store.get_calendar_slot(client_id, slot_id)

        primary_hex = (client or {}).get("primary_hex") or "#1E3A8A"
        post_type = (
            planning["plan"].get("post_type")
            if planning
            else ((slot or {}).get("post_type") or "product_spotlight")
        )
        product_type = (
            planning["plan"].get("product_type", "Product")
            if planning
            else (meta.get("product_types") or ["Product"])[0]
        )
        ages = planning["plan"].get("target_age_brackets", []) if planning else []
        is_festival = bool((slot or {}).get("is_festival") or post_type == "festival_greeting")
        headline = (
            cam["spec"].get("headline_draft")
            if cam
            else f"{meta.get('offer_value', 'Special Offer')} · {meta.get('business_name', client_id)}"
        )
        subtext = (
            cam["spec"].get("caption_draft", "")[:90]
            if cam
            else meta.get("offer_headline", "Limited Period Offer")
        )
        perms = resolve_display_permissions(meta)
        offer_badge, show_offer = resolve_offer_visibility(
            meta, meta.get("offer_value", "SPECIAL OFFER"), permissions=perms
        )
        wa_footer, show_footer = build_contact_footer_text(meta, permissions=perms)

        spec = autofill_design_spec(
            client_id=client_id,
            slot_id=slot_id,
            primary_hex=primary_hex,
            post_type=post_type,  # type: ignore[arg-type]
            product_type=product_type,
            target_age_brackets=ages,
            is_festival_slot=is_festival,
            headline_text=headline,
            subtext=subtext,
            offer_badge_text=offer_badge,
            whatsapp_footer_text=wa_footer,
            state_store=state_store,
            show_offer_badge=show_offer,
            show_whatsapp_footer=show_footer,
        )
        return state_store.get_design_spec(client_id, slot_id) or {"spec": spec.model_dump(), "renders": {}}

    @app.get("/api/design/catalog")
    async def design_catalog_api() -> dict[str, Any]:
        return get_design_catalog_payload()

    @app.get("/design-studio/{client_id}", response_class=HTMLResponse)
    async def design_studio_page(request: Request, client_id: str) -> HTMLResponse:
        client = state_store.get_client(client_id)
        if client is None:
            raise HTTPException(status_code=404, detail=f"Client {client_id!r} not found")
        slots = state_store.list_content_calendar(client_id)
        catalog = get_design_catalog_payload()
        specs_map = {s["slot_id"]: _init_or_get_design_spec(client_id, s["slot_id"]) for s in slots}
        return templates.TemplateResponse(
            request=request,
            name="design_studio.html",
            context={
                "client": client,
                "slots_json": json.dumps(slots),
                "layouts_json": json.dumps(catalog["layouts"]),
                "font_moods_json": json.dumps(catalog["font_moods"]),
                "palette_moods_json": json.dumps(catalog["palette_moods"]),
                "specs_json": json.dumps(specs_map),
            },
        )

    @app.get("/api/design/{client_id}/slots/{slot_id}")
    async def design_get_slot(client_id: str, slot_id: str) -> dict[str, Any]:
        client = state_store.get_client(client_id)
        if client is None:
            raise HTTPException(status_code=404, detail=f"Client {client_id!r} not found")
        rec = _init_or_get_design_spec(client_id, slot_id)
        return {"client_id": client_id, "slot_id": slot_id, "spec": rec["spec"], "renders": rec["renders"]}

    @app.post("/api/design/{client_id}/slots/{slot_id}/autofill")
    async def design_autofill_slot(client_id: str, slot_id: str) -> dict[str, Any]:
        client = state_store.get_client(client_id)
        if client is None:
            raise HTTPException(status_code=404, detail=f"Client {client_id!r} not found")
        meta = _load_client_meta_dict(client_id)
        planning = state_store.get_planning_spec(client_id, slot_id)
        cam = state_store.get_camera_studio_spec(client_id, slot_id)
        slot = state_store.get_calendar_slot(client_id, slot_id)

        primary_hex = client.get("primary_hex") or "#1E3A8A"
        post_type = (
            planning["plan"].get("post_type")
            if planning
            else ((slot or {}).get("post_type") or "product_spotlight")
        )
        product_type = (
            planning["plan"].get("product_type", "Product")
            if planning
            else (meta.get("product_types") or ["Product"])[0]
        )
        ages = planning["plan"].get("target_age_brackets", []) if planning else []
        is_festival = bool((slot or {}).get("is_festival") or post_type == "festival_greeting")
        headline = (
            cam["spec"].get("headline_draft")
            if cam
            else f"{meta.get('offer_value', 'Special Offer')} · {meta.get('business_name', client_id)}"
        )
        subtext = (
            cam["spec"].get("caption_draft", "")[:90]
            if cam
            else meta.get("offer_headline", "Limited Period Offer")
        )
        perms = resolve_display_permissions(meta)
        offer_badge, show_offer = resolve_offer_visibility(
            meta, meta.get("offer_value", "SPECIAL OFFER"), permissions=perms
        )
        wa_footer, show_footer = build_contact_footer_text(meta, permissions=perms)

        spec = autofill_design_spec(
            client_id=client_id,
            slot_id=slot_id,
            primary_hex=primary_hex,
            post_type=post_type,  # type: ignore[arg-type]
            product_type=product_type,
            target_age_brackets=ages,
            is_festival_slot=is_festival,
            headline_text=headline,
            subtext=subtext,
            offer_badge_text=offer_badge,
            whatsapp_footer_text=wa_footer,
            state_store=state_store,
            show_offer_badge=show_offer,
            show_whatsapp_footer=show_footer,
        )
        return {"client_id": client_id, "slot_id": slot_id, "spec": spec.model_dump()}

    @app.post("/api/design/{client_id}/slots/{slot_id}/render")
    async def design_render_slot(
        client_id: str, slot_id: str, request: Request
    ) -> dict[str, Any]:
        client = state_store.get_client(client_id)
        if client is None:
            raise HTTPException(status_code=404, detail=f"Client {client_id!r} not found")
        try:
            body = await request.json()
            spec = DesignStudioSpec.model_validate(body)
        except ValidationError as exc:
            raise HTTPException(status_code=422, detail=exc.errors()) from exc
        except Exception as exc:
            raise HTTPException(status_code=400, detail=f"Invalid JSON body: {exc}") from exc

        # Choose committed camera studio composite if available, else product photo/cutout
        cam_rec = state_store.get_camera_studio_spec(client_id, slot_id)
        source_img: Optional[Path] = None
        if cam_rec and cam_rec.get("committed_path") and Path(cam_rec["committed_path"]).exists():
            source_img = Path(cam_rec["committed_path"])
        if source_img is None:
            source_img = _find_product_cutout_or_shot(client_id, slot_id)
        if source_img is None or not source_img.exists():
            raise HTTPException(status_code=400, detail="No source image available to render poster")

        posters_dir = studio_config.staging_dir / client["folder_name"] / "posters"
        render_results = render_multi_aspect_posters(
            spec=spec,
            source_image_path=source_img,
            posters_dir=posters_dir,
            logo_dark_path=Path(client["logo_dark_path"]) if client.get("logo_dark_path") else None,
            logo_light_path=Path(client["logo_light_path"]) if client.get("logo_light_path") else None,
            logo_icon_path=Path(client["logo_icon_path"]) if client.get("logo_icon_path") else None,
        )

        urls: dict[str, str] = {}
        stored_paths: dict[str, str] = {}
        for aspect, info in render_results.items():
            out_file = Path(info["output_path"])
            urls[aspect] = f"/api/camera-studio/{client_id}/media/posters/{out_file.name}"
            stored_paths[aspect] = str(out_file)

        state_store.upsert_design_spec(
            client_id=client_id,
            slot_id=slot_id,
            spec=spec.model_dump(),
            renders=stored_paths,
        )
        state_store.record_palette_usage(
            client_id=client_id,
            slot_id=slot_id,
            palette_key=spec.palette.palette_key,
            mood_id=spec.palette.mood_id,
            post_type=spec.palette.post_type,
        )

        return {
            "client_id": client_id,
            "slot_id": slot_id,
            "layout_id": spec.layout_id,
            "urls": urls,
            "geometry": render_results,
            "product_uncovered_verified": all(
                r["product_uncovered_verified"] for r in render_results.values()
            ),
        }

    @app.post("/api/design/{client_id}/approve")
    async def design_approve(client_id: str) -> dict[str, Any]:
        client = state_store.get_client(client_id)
        if client is None:
            raise HTTPException(status_code=404, detail=f"Client {client_id!r} not found")
        specs = state_store.list_design_specs(client_id)
        if not specs:
            raise HTTPException(
                status_code=400,
                detail="Render or save at least one design spec before approving",
            )
        staging_dir = studio_config.staging_dir / client["folder_name"]
        staging_dir.mkdir(parents=True, exist_ok=True)
        spec_path = staging_dir / "stage4_design_spec.json"
        spec_path.write_text(
            json.dumps(
                {
                    "client_id": client_id,
                    "folder_name": client["folder_name"],
                    "exported_at": datetime.now().isoformat(),
                    "design_spec_count": len(specs),
                    "specs": specs,
                },
                indent=2,
            ),
            encoding="utf-8",
        )
        state_store.transition_client_status(client_id, "READY_FOR_BADGE_STUDIO")
        return {
            "status": "READY_FOR_BADGE_STUDIO",
            "client_id": client_id,
            "spec_path": str(spec_path),
            "client": state_store.get_client(client_id),
        }

    # ------------------------------------------------------------------
    # Sprint 7: 30-Style Badge Studio, Micro-Controls & Branching History
    # ------------------------------------------------------------------

    def _init_or_get_badge_spec(client_id: str, slot_id: str) -> dict[str, Any]:
        existing = state_store.get_badge_studio_spec(client_id, slot_id)
        if existing is not None:
            return existing
        design_rec = _init_or_get_design_spec(client_id, slot_id)
        design_spec = DesignStudioSpec.model_validate(design_rec["spec"])
        photo_rec = state_store.get_photography_spec(client_id, slot_id)
        product_family = photo_rec["spec"]["product_family"] if photo_rec else "jewelry_luxury"
        post_type = design_spec.palette.post_type
        chosen = select_smart_badge_for_slot(
            client_id=client_id,
            product_family=product_family,
            post_type=post_type,
            state_store=state_store,
        )
        micro = BadgeMicroStyle(
            primary_fill_hex=design_spec.palette.offer_highlight.hex_color,
            secondary_fill_hex=design_spec.palette.border_glow_tint.hex_color,
        )
        layers = default_canvas_layers(design_spec, chosen["badge_id"], micro)
        bspec = BadgeStudioSpec(
            slot_id=slot_id,
            automation_mode="hands_free",
            selected_badge_id=chosen["badge_id"],
            badge_visible=True,
            replaces_layout_default_badge=True,
            badge_micro=micro,
            layers=layers,
            logo_locked=True,
        )
        return state_store.upsert_badge_studio_spec(
            client_id=client_id, slot_id=slot_id, spec=bspec.model_dump()
        )

    @app.get("/api/badge-studio/catalog")
    async def badge_studio_catalog_api() -> dict[str, Any]:
        return get_badge_catalog_payload()

    @app.get("/badge-studio/{client_id}", response_class=HTMLResponse)
    async def badge_studio_page(request: Request, client_id: str) -> HTMLResponse:
        client = state_store.get_client(client_id)
        if client is None:
            raise HTTPException(status_code=404, detail=f"Client {client_id!r} not found")
        slots = state_store.list_content_calendar(client_id)
        catalog = get_badge_catalog_payload()
        specs_map = {s["slot_id"]: _init_or_get_badge_spec(client_id, s["slot_id"]) for s in slots}
        return templates.TemplateResponse(
            request=request,
            name="badge_studio.html",
            context={
                "client": client,
                "slots_json": json.dumps(slots),
                "badge_styles_json": json.dumps(catalog["styles"]),
                "badge_families_json": json.dumps(catalog["families"]),
                "specs_json": json.dumps(specs_map),
            },
        )

    @app.get("/api/badge-studio/{client_id}/slots/{slot_id}")
    async def badge_studio_get_slot(client_id: str, slot_id: str) -> dict[str, Any]:
        client = state_store.get_client(client_id)
        if client is None:
            raise HTTPException(status_code=404, detail=f"Client {client_id!r} not found")
        rec = _init_or_get_badge_spec(client_id, slot_id)
        history = state_store.list_history_snapshots(client_id, slot_id)
        return {
            "client_id": client_id,
            "slot_id": slot_id,
            "spec": rec["spec"],
            "renders": rec["renders"],
            "history": history,
        }

    @app.post("/api/badge-studio/{client_id}/slots/{slot_id}/autofill")
    async def badge_studio_autofill(client_id: str, slot_id: str) -> dict[str, Any]:
        client = state_store.get_client(client_id)
        if client is None:
            raise HTTPException(status_code=404, detail=f"Client {client_id!r} not found")
        design_rec = _init_or_get_design_spec(client_id, slot_id)
        design_spec = DesignStudioSpec.model_validate(design_rec["spec"])
        photo_rec = state_store.get_photography_spec(client_id, slot_id)
        product_family = photo_rec["spec"]["product_family"] if photo_rec else "jewelry_luxury"
        chosen = select_smart_badge_for_slot(
            client_id=client_id,
            product_family=product_family,
            post_type=design_spec.palette.post_type,
            state_store=state_store,
        )
        micro = BadgeMicroStyle(
            primary_fill_hex=design_spec.palette.offer_highlight.hex_color,
            secondary_fill_hex=design_spec.palette.border_glow_tint.hex_color,
        )
        layers = default_canvas_layers(design_spec, chosen["badge_id"], micro)
        bspec = BadgeStudioSpec(
            slot_id=slot_id,
            automation_mode="hands_free",
            selected_badge_id=chosen["badge_id"],
            badge_visible=True,
            replaces_layout_default_badge=True,
            badge_micro=micro,
            layers=layers,
            logo_locked=True,
        )
        saved = state_store.upsert_badge_studio_spec(
            client_id=client_id, slot_id=slot_id, spec=bspec.model_dump()
        )
        return {"client_id": client_id, "slot_id": slot_id, "badge": chosen, "spec": saved["spec"]}

    @app.post("/api/badge-studio/{client_id}/slots/{slot_id}/render")
    async def badge_studio_render(
        client_id: str, slot_id: str, request: Request
    ) -> dict[str, Any]:
        client = state_store.get_client(client_id)
        if client is None:
            raise HTTPException(status_code=404, detail=f"Client {client_id!r} not found")
        try:
            body = await request.json()
            badge_spec = BadgeStudioSpec.model_validate(body)
        except ValidationError as exc:
            raise HTTPException(status_code=422, detail=exc.errors()) from exc
        except Exception as exc:
            raise HTTPException(status_code=400, detail=f"Invalid JSON body: {exc}") from exc

        design_rec = _init_or_get_design_spec(client_id, slot_id)
        design_spec = DesignStudioSpec.model_validate(design_rec["spec"])
        photo_rec = state_store.get_photography_spec(client_id, slot_id)
        product_family = photo_rec["spec"]["product_family"] if photo_rec else "jewelry_luxury"

        try:
            validate_badge_family_lock(
                badge_spec.selected_badge_id,
                product_family,
                design_spec.palette.post_type,
                badge_spec.automation_mode,
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

        cam_rec = state_store.get_camera_studio_spec(client_id, slot_id)
        source_img: Optional[Path] = None
        if cam_rec and cam_rec.get("committed_path") and Path(cam_rec["committed_path"]).exists():
            source_img = Path(cam_rec["committed_path"])
        if source_img is None:
            source_img = _find_product_cutout_or_shot(client_id, slot_id)
        if source_img is None or not source_img.exists():
            raise HTTPException(status_code=400, detail="No source image available to render")

        safe_slot = _safe_slot_key(slot_id)
        snapshot_id = f"snap_{uuid.uuid4().hex[:8]}"
        history_dir = studio_config.staging_dir / client["folder_name"] / "history" / f"slot_{safe_slot}"

        results = render_badge_studio_posters(
            design_spec=design_spec,
            badge_spec=badge_spec,
            source_image_path=source_img,
            out_dir=history_dir,
            file_prefix=snapshot_id,
            logo_dark_path=Path(client["logo_dark_path"]) if client.get("logo_dark_path") else None,
            logo_light_path=Path(client["logo_light_path"]) if client.get("logo_light_path") else None,
            logo_icon_path=Path(client["logo_icon_path"]) if client.get("logo_icon_path") else None,
        )

        # Determine branch name if branching from a non-latest parent snapshot
        existing_hist = state_store.list_history_snapshots(client_id, slot_id)
        branch_name = badge_spec.branch_name
        if badge_spec.parent_snapshot_id and existing_hist:
            if existing_hist[-1]["snapshot_id"] != badge_spec.parent_snapshot_id:
                branch_name = f"branch_{snapshot_id[-4:]}"
                badge_spec.branch_name = branch_name

        urls = {
            aspect: f"/api/camera-studio/{client_id}/media/history/slot_{safe_slot}/{Path(info['output_path']).name}"
            for aspect, info in results.items()
        }
        stored_paths = {aspect: info["output_path"] for aspect, info in results.items()}

        label = f"{badge_spec.selected_badge_id or 'no_badge'} ({branch_name})"
        snapshot = state_store.create_history_snapshot(
            snapshot_id=snapshot_id,
            parent_snapshot_id=badge_spec.parent_snapshot_id,
            client_id=client_id,
            slot_id=slot_id,
            branch_name=branch_name,
            label=label,
            spec=badge_spec.model_dump(),
            render_path_4x5=stored_paths.get("4:5", ""),
            render_path_9x16=stored_paths.get("9:16"),
            render_path_1x1=stored_paths.get("1:1"),
        )

        # Update active spec's parent_snapshot_id to this newly created snapshot
        badge_spec.parent_snapshot_id = snapshot_id
        state_store.upsert_badge_studio_spec(
            client_id=client_id,
            slot_id=slot_id,
            spec=badge_spec.model_dump(),
            renders=stored_paths,
        )
        if badge_spec.selected_badge_id and badge_spec.selected_badge_id in BADGE_BY_ID:
            state_store.record_badge_usage(
                client_id=client_id,
                slot_id=slot_id,
                badge_id=badge_spec.selected_badge_id,
                family_id=BADGE_BY_ID[badge_spec.selected_badge_id]["family_id"],
            )

        return {
            "client_id": client_id,
            "slot_id": slot_id,
            "snapshot": snapshot,
            "urls": urls,
            "verification": {
                "double_badge_prevented": all(r["double_badge_prevented"] for r in results.values()),
                "active_badge_count": max(r["active_badge_count"] for r in results.values()),
                "badge_clear_of_product_and_logo": all(
                    r["badge_clear_of_product_and_logo"] for r in results.values()
                ),
            },
            "geometry": results,
        }

    @app.get("/api/badge-studio/{client_id}/slots/{slot_id}/history")
    async def badge_studio_history(client_id: str, slot_id: str) -> dict[str, Any]:
        safe_slot = _safe_slot_key(slot_id)
        snaps = state_store.list_history_snapshots(client_id, slot_id)
        for s in snaps:
            s["thumbnail_url"] = (
                f"/api/camera-studio/{client_id}/media/history/slot_{safe_slot}/{Path(s['render_path_4x5']).name}"
                if s.get("render_path_4x5")
                else None
            )
        return {"client_id": client_id, "slot_id": slot_id, "snapshots": snaps}

    @app.post("/api/badge-studio/{client_id}/slots/{slot_id}/history/{snapshot_id}/restore")
    async def badge_studio_restore_snapshot(
        client_id: str, slot_id: str, snapshot_id: str
    ) -> dict[str, Any]:
        snap = state_store.get_history_snapshot(client_id, slot_id, snapshot_id)
        if snap is None:
            raise HTTPException(status_code=404, detail=f"Snapshot {snapshot_id!r} not found")
        restored_spec = dict(snap["spec_json"])
        restored_spec["parent_snapshot_id"] = snapshot_id
        state_store.upsert_badge_studio_spec(
            client_id=client_id,
            slot_id=slot_id,
            spec=restored_spec,
        )
        safe_slot = _safe_slot_key(slot_id)
        preview_url = (
            f"/api/camera-studio/{client_id}/media/history/slot_{safe_slot}/{Path(snap['render_path_4x5']).name}"
            if snap.get("render_path_4x5")
            else None
        )
        return {
            "status": "restored",
            "snapshot_id": snapshot_id,
            "parent_snapshot_id": snapshot_id,
            "branch_name": snap["branch_name"],
            "spec": restored_spec,
            "preview_url": preview_url,
        }

    @app.post("/api/badge-studio/{client_id}/approve")
    async def badge_studio_approve(client_id: str) -> dict[str, Any]:
        client = state_store.get_client(client_id)
        if client is None:
            raise HTTPException(status_code=404, detail=f"Client {client_id!r} not found")
        specs = state_store.list_badge_studio_specs(client_id)
        if not specs:
            raise HTTPException(
                status_code=400,
                detail="Render or save at least one badge studio spec before approving",
            )
        staging_dir = studio_config.staging_dir / client["folder_name"]
        staging_dir.mkdir(parents=True, exist_ok=True)
        spec_path = staging_dir / "stage4_badge_studio_spec.json"
        spec_path.write_text(
            json.dumps(
                {
                    "client_id": client_id,
                    "folder_name": client["folder_name"],
                    "exported_at": datetime.now().isoformat(),
                    "badge_spec_count": len(specs),
                    "specs": specs,
                },
                indent=2,
            ),
            encoding="utf-8",
        )
        state_store.transition_client_status(client_id, "READY_FOR_UNIQUENESS_GATE")
        return {
            "status": "READY_FOR_UNIQUENESS_GATE",
            "client_id": client_id,
            "spec_path": str(spec_path),
            "client": state_store.get_client(client_id),
        }

    # ------------------------------------------------------------------
    # Sprint 8: 144-Post Annual Library, Admin Bank & Global Uniqueness Gate
    # ------------------------------------------------------------------

    def _get_latest_slot_poster(client_id: str, slot_id: str) -> Optional[Path]:
        bspec = state_store.get_badge_studio_spec(client_id, slot_id)
        if bspec and bspec.get("renders", {}).get("4:5"):
            p = Path(bspec["renders"]["4:5"])
            if p.exists():
                return p
        dspec = state_store.get_design_spec(client_id, slot_id)
        if dspec and dspec.get("renders", {}).get("4:5"):
            p = Path(dspec["renders"]["4:5"])
            if p.exists():
                return p
        cspec = state_store.get_camera_studio_spec(client_id, slot_id)
        if cspec and cspec.get("committed_path"):
            p = Path(cspec["committed_path"])
            if p.exists():
                return p
        return _find_product_cutout_or_shot(client_id, slot_id)

    def _rerender_with_design_variation(
        client_id: str, slot_id: str, attempt: int, target_layer: Optional[str] = None
    ) -> Path:
        client = state_store.get_client(client_id)
        assert client is not None
        drec = _init_or_get_design_spec(client_id, slot_id)
        dspec = DesignStudioSpec.model_validate(drec["spec"])

        if target_layer in (None, "typographic_grid_layout"):
            dspec.layout_id = UNIVERSAL_LAYOUTS[attempt % len(UNIVERSAL_LAYOUTS)]["id"]
        if target_layer in (None, "color_palette_balance", "background_canvas"):
            mood = PALETTE_MOODS[attempt % len(PALETTE_MOODS)]["mood_id"]
            dspec.palette = generate_client_palette(
                primary_hex=dspec.palette.brand_anchor.hex_color,
                post_type=dspec.palette.post_type,
                mood_id=mood,
                is_festival_slot=dspec.palette.festival_shift_applied,
            )

        brec = _init_or_get_badge_spec(client_id, slot_id)
        bspec = BadgeStudioSpec.model_validate(brec["spec"])
        source_img = _find_product_cutout_or_shot(client_id, slot_id)
        assert source_img is not None

        safe_slot = _safe_slot_key(slot_id)
        out_dir = studio_config.staging_dir / client["folder_name"] / "uniqueness_rebuilds" / f"slot_{safe_slot}"
        prefix = f"attempt_{attempt}_{uuid.uuid4().hex[:5]}"
        results = render_badge_studio_posters(
            design_spec=dspec,
            badge_spec=bspec,
            source_image_path=source_img,
            out_dir=out_dir,
            file_prefix=prefix,
            logo_dark_path=Path(client["logo_dark_path"]) if client.get("logo_dark_path") else None,
            logo_light_path=Path(client["logo_light_path"]) if client.get("logo_light_path") else None,
            logo_icon_path=Path(client["logo_icon_path"]) if client.get("logo_icon_path") else None,
        )
        stored_paths = {a: info["output_path"] for a, info in results.items()}
        state_store.upsert_design_spec(client_id=client_id, slot_id=slot_id, spec=dspec.model_dump(), renders=stored_paths)
        state_store.upsert_badge_studio_spec(client_id=client_id, slot_id=slot_id, spec=bspec.model_dump(), renders=stored_paths)
        return Path(stored_paths["4:5"])

    @app.get("/api/admin/library")
    async def admin_library_api() -> dict[str, Any]:
        custom_assets = state_store.list_admin_bank_assets()
        capacity = compute_combinatorial_capacity(custom_assets)
        return {
            "blueprint_count": len(ANNUAL_LIBRARY_144),
            "blueprints": ANNUAL_LIBRARY_144,
            "capacity": capacity,
            "custom_assets": custom_assets,
            "global_vault_count": len(state_store.list_vault_entries()),
        }

    @app.post("/api/admin/bank", status_code=status.HTTP_201_CREATED)
    async def admin_bank_add(request: Request) -> JSONResponse:
        try:
            body = await request.json()
            req = AdminBankAssetCreate.model_validate(body)
        except ValidationError as exc:
            return JSONResponse(status_code=422, content={"detail": exc.errors()})
        except Exception as exc:
            raise HTTPException(status_code=400, detail=f"Invalid JSON body: {exc}") from exc

        asset = state_store.add_admin_bank_asset(
            asset_id=f"bank_{uuid.uuid4().hex[:8]}",
            asset_type=req.asset_type,
            name=req.name,
            category_tag=req.category_tag,
            config_json=req.config_json,
        )
        capacity = compute_combinatorial_capacity(state_store.list_admin_bank_assets())
        return JSONResponse(
            status_code=status.HTTP_201_CREATED,
            content={"asset": asset, "capacity": capacity},
        )

    @app.get("/admin/library", response_class=HTMLResponse)
    async def admin_library_page(request: Request) -> HTMLResponse:
        custom_assets = state_store.list_admin_bank_assets()
        capacity = compute_combinatorial_capacity(custom_assets)
        return templates.TemplateResponse(
            request=request,
            name="admin_library.html",
            context={
                "blueprints": ANNUAL_LIBRARY_144,
                "capacity": capacity,
                "custom_assets": custom_assets,
                "global_vault_count": len(state_store.list_vault_entries()),
            },
        )

    @app.post("/api/planner/{client_id}/assign-144-library")
    async def planner_assign_144(client_id: str) -> dict[str, Any]:
        slots = state_store.list_content_calendar(client_id)
        if not slots:
            raise HTTPException(status_code=400, detail="Generate a content calendar first")
        assignments = assign_144_blueprints_to_calendar(slots)
        saved = state_store.save_blueprint_assignments(client_id, assignments)
        return {
            "client_id": client_id,
            "assigned_count": len(saved),
            "unique_blueprint_count": len({a["blueprint_id"] for a in saved}),
            "assignments": saved,
        }

    @app.get("/uniqueness-gate/{client_id}", response_class=HTMLResponse)
    async def uniqueness_gate_page(request: Request, client_id: str) -> HTMLResponse:
        client = state_store.get_client(client_id)
        if client is None:
            raise HTTPException(status_code=404, detail=f"Client {client_id!r} not found")
        slots = state_store.list_content_calendar(client_id)
        scans = {s["slot_id"]: state_store.get_latest_uniqueness_scan(client_id, s["slot_id"]) for s in slots}
        return templates.TemplateResponse(
            request=request,
            name="uniqueness_gate.html",
            context={
                "client": client,
                "slots_json": json.dumps(slots),
                "scans_json": json.dumps(scans),
                "vault_count": len(state_store.list_vault_entries()),
            },
        )

    @app.post("/api/uniqueness/{client_id}/slots/{slot_id}/scan")
    async def uniqueness_scan_slot(client_id: str, slot_id: str) -> dict[str, Any]:
        client = state_store.get_client(client_id)
        if client is None:
            raise HTTPException(status_code=404, detail=f"Client {client_id!r} not found")
        poster = _get_latest_slot_poster(client_id, slot_id)
        if poster is None or not poster.exists():
            raise HTTPException(status_code=400, detail="No rendered poster found for this slot")
        res = scan_poster_against_global_vault(
            client_id=client_id,
            slot_id=slot_id,
            poster_path=poster,
            state_store=state_store,
        )
        return res.model_dump()

    @app.post("/api/uniqueness/{client_id}/slots/{slot_id}/auto-rebuild")
    async def uniqueness_auto_rebuild(
        client_id: str, slot_id: str, request: Request
    ) -> dict[str, Any]:
        client = state_store.get_client(client_id)
        if client is None:
            raise HTTPException(status_code=404, detail=f"Client {client_id!r} not found")
        try:
            body = await request.json()
            req = AutoRebuildRequest.model_validate(body)
        except ValidationError as exc:
            raise HTTPException(status_code=422, detail=exc.errors()) from exc
        except Exception as exc:
            raise HTTPException(status_code=400, detail=f"Invalid JSON body: {exc}") from exc

        res = auto_rebuild_until_unique(
            client_id=client_id,
            slot_id=slot_id,
            state_store=state_store,
            rebuild_fn=lambda attempt: _rerender_with_design_variation(client_id, slot_id, attempt),
            max_attempts=req.max_attempts,
        )
        return res.model_dump()

    @app.post("/api/uniqueness/{client_id}/slots/{slot_id}/swap-layer")
    async def uniqueness_swap_layer(
        client_id: str, slot_id: str, request: Request
    ) -> dict[str, Any]:
        client = state_store.get_client(client_id)
        if client is None:
            raise HTTPException(status_code=404, detail=f"Client {client_id!r} not found")
        try:
            body = await request.json()
            req = DesignerLayerSwapRequest.model_validate(body)
        except ValidationError as exc:
            raise HTTPException(status_code=422, detail=exc.errors()) from exc
        except Exception as exc:
            raise HTTPException(status_code=400, detail=f"Invalid JSON body: {exc}") from exc

        new_poster = _rerender_with_design_variation(
            client_id, slot_id, attempt=int(uuid.uuid4().int % 9) + 1, target_layer=req.target_layer
        )
        res = scan_poster_against_global_vault(
            client_id=client_id,
            slot_id=slot_id,
            poster_path=new_poster,
            state_store=state_store,
        )
        return {"swapped_layer": req.target_layer, "scan": res.model_dump()}

    @app.post("/api/uniqueness/{client_id}/slots/{slot_id}/commit-vault")
    async def uniqueness_commit_vault(client_id: str, slot_id: str) -> dict[str, Any]:
        client = state_store.get_client(client_id)
        if client is None:
            raise HTTPException(status_code=404, detail=f"Client {client_id!r} not found")
        poster = _get_latest_slot_poster(client_id, slot_id)
        if poster is None or not poster.exists():
            raise HTTPException(status_code=400, detail="No rendered poster found for this slot")

        slot = state_store.get_calendar_slot(client_id, slot_id)
        drec = state_store.get_design_spec(client_id, slot_id)
        prec = state_store.get_photography_spec(client_id, slot_id)
        try:
            entry = commit_to_global_vault(
                client_id=client_id,
                slot_id=slot_id,
                target_city=(slot or {}).get("target_city", ""),
                post_type=(slot or {}).get("post_type", "product_spotlight"),
                blueprint_id="LIB_001",
                poster_path=poster,
                layout_id=drec["spec"]["layout_id"] if drec else "",
                palette_key=drec["spec"]["palette"]["palette_key"] if drec else "",
                lighting_style_id=int(prec["spec"]["lighting_style_id"]) if prec else 1,
                state_store=state_store,
            )
        except PermissionError as exc:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
        return {"status": "committed_to_vault", "vault_entry": entry}

    @app.post("/api/uniqueness/{client_id}/approve")
    async def uniqueness_approve(client_id: str) -> dict[str, Any]:
        client = state_store.get_client(client_id)
        if client is None:
            raise HTTPException(status_code=404, detail=f"Client {client_id!r} not found")
        scans = state_store.list_client_uniqueness_scans(client_id)
        slots = state_store.list_content_calendar(client_id)
        for s in slots:
            latest = state_store.get_latest_uniqueness_scan(client_id, s["slot_id"])
            if latest and (latest["zone"] == "RED" or latest["delivery_blocked"]):
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail=f"Slot {s['slot_id']} is blocked by RED collision ({latest['overall_similarity_pct']}%)",
                )
        staging_dir = studio_config.staging_dir / client["folder_name"]
        staging_dir.mkdir(parents=True, exist_ok=True)
        report_path = staging_dir / "stage5_uniqueness_report.json"
        report_path.write_text(
            json.dumps(
                {
                    "client_id": client_id,
                    "folder_name": client["folder_name"],
                    "exported_at": datetime.now().isoformat(),
                    "scan_count": len(scans),
                    "scans": scans,
                },
                indent=2,
            ),
            encoding="utf-8",
        )
        state_store.transition_client_status(client_id, "READY_FOR_EXPORT")
        return {
            "status": "READY_FOR_EXPORT",
            "client_id": client_id,
            "report_path": str(report_path),
            "client": state_store.get_client(client_id),
        }

    # ------------------------------------------------------------------
    # Sprint 9: Smart Captions, UTF-8 ZIP Export & Delivery Routing
    # ------------------------------------------------------------------

    @app.get("/export-studio/{client_id}", response_class=HTMLResponse)
    async def export_studio_page(request: Request, client_id: str) -> HTMLResponse:
        client = state_store.get_client(client_id)
        if client is None:
            raise HTTPException(status_code=404, detail=f"Client {client_id!r} not found")
        slots = state_store.list_content_calendar(client_id)
        meta = _load_client_meta_dict(client_id)
        first_city = slots[0]["target_city"] if slots else (meta.get("target_market") or {}).get("city", "India")
        smart_offers = get_or_draft_smart_offers(
            client_id=client_id, client_meta=meta, resolved_city=first_city
        )
        captions_map = state_store.list_slot_captions(client_id)
        exports = state_store.list_client_export_packs(client_id)
        return templates.TemplateResponse(
            request=request,
            name="export_studio.html",
            context={
                "client": client,
                "slots_json": json.dumps(slots),
                "captions_json": json.dumps(captions_map),
                "smart_offers": smart_offers.model_dump(),
                "exports": exports,
            },
        )

    @app.get("/api/export/{client_id}/smart-offers")
    async def export_smart_offers_api(client_id: str) -> dict[str, Any]:
        client = state_store.get_client(client_id)
        if client is None:
            raise HTTPException(status_code=404, detail=f"Client {client_id!r} not found")
        meta = _load_client_meta_dict(client_id)
        slots = state_store.list_content_calendar(client_id)
        resolved_city = slots[0]["target_city"] if slots else (meta.get("target_market") or {}).get("city", "India")
        return get_or_draft_smart_offers(
            client_id=client_id, client_meta=meta, resolved_city=resolved_city
        ).model_dump()

    @app.post("/api/export/{client_id}/slots/{slot_id}/generate-caption")
    async def export_generate_caption(
        client_id: str, slot_id: str, request: Request
    ) -> dict[str, Any]:
        client = state_store.get_client(client_id)
        if client is None:
            raise HTTPException(status_code=404, detail=f"Client {client_id!r} not found")
        try:
            body = await request.json()
            req = CaptionGenerateRequest.model_validate(body)
        except ValidationError as exc:
            raise HTTPException(status_code=422, detail=exc.errors()) from exc
        except Exception as exc:
            raise HTTPException(status_code=400, detail=f"Invalid JSON body: {exc}") from exc

        meta = _load_client_meta_dict(client_id)
        slot = state_store.get_calendar_slot(client_id, slot_id)
        drec = state_store.get_design_spec(client_id, slot_id)
        planning = state_store.get_planning_spec(client_id, slot_id)

        show_headline = True
        headline_text = ""
        offer_text = ""
        if drec is not None:
            ds = drec["spec"]
            show_headline = bool((ds.get("layer_toggles") or {}).get("show_headline", True))
            headline_text = ds.get("headline_text", "")
            offer_text = ds.get("offer_badge_text", "")
        elif planning is not None:
            headline_text = planning["plan"].get("product_name", "")

        product_name = (
            planning["plan"].get("product_name", "Signature Collection")
            if planning
            else (meta.get("product_types") or ["Signature Collection"])[0]
        )

        resp = generate_social_caption(
            slot_id=slot_id,
            client_meta=meta,
            language_tone=req.language_tone,
            include_emojis=req.include_emojis,
            target_city_override=req.target_city_override,
            slot_target_city=(slot or {}).get("target_city"),
            product_name=product_name,
            headline_text=headline_text,
            offer_text=offer_text,
            show_headline_on_poster=show_headline,
        )

        state_store.upsert_slot_caption(
            client_id=client_id,
            slot_id=slot_id,
            language_tone=resp.language_tone,
            include_emojis=resp.include_emojis,
            resolved_city=resp.resolved_city,
            hidden_headline_preserved=resp.hidden_headline_preserved,
            full_text=resp.full_text,
        )
        return resp.model_dump()

    @app.post("/api/export/{client_id}/slots/{slot_id}/save-caption")
    async def export_save_caption(
        client_id: str, slot_id: str, request: Request
    ) -> dict[str, Any]:
        body = await request.json()
        full_text = str(body.get("full_text") or "").strip()
        if not full_text:
            raise HTTPException(status_code=422, detail="Caption text cannot be empty")
        existing = state_store.get_slot_caption(client_id, slot_id)
        saved = state_store.upsert_slot_caption(
            client_id=client_id,
            slot_id=slot_id,
            language_tone=(existing or {}).get("language_tone", "english"),
            include_emojis=(existing or {}).get("include_emojis", True),
            resolved_city=(existing or {}).get("resolved_city", "India"),
            hidden_headline_preserved=(existing or {}).get("hidden_headline_preserved", False),
            full_text=full_text,
        )
        return {"status": "saved", "caption": saved}

    @app.post("/api/export/{client_id}/compile")
    async def export_compile_pack(client_id: str, request: Request) -> dict[str, Any]:
        client = state_store.get_client(client_id)
        if client is None:
            raise HTTPException(status_code=404, detail=f"Client {client_id!r} not found")
        try:
            body = await request.json()
            req = ExportPackRequest.model_validate(body)
        except ValidationError as exc:
            raise HTTPException(status_code=422, detail=exc.errors()) from exc
        except Exception as exc:
            raise HTTPException(status_code=400, detail=f"Invalid JSON body: {exc}") from exc

        all_slots = state_store.list_content_calendar(client_id)
        target_ids = [str(s) for s in req.slot_ids] if req.slot_ids else [s["slot_id"] for s in all_slots]

        # Enforce Uniqueness Gate check: block export if any targeted slot has unresolved RED
        for sid in target_ids:
            latest = state_store.get_latest_uniqueness_scan(client_id, sid)
            if latest and (latest["zone"] == "RED" or latest["delivery_blocked"]):
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail=f"Cannot export blocked RED slot {sid} ({latest['overall_similarity_pct']}% similarity)",
                )

        meta = _load_client_meta_dict(client_id)
        captions_map = state_store.list_slot_captions(client_id)
        bundles: list[dict[str, Any]] = []
        resolved_city = (meta.get("target_market") or {}).get("city", "India")

        for sid in target_ids:
            slot = state_store.get_calendar_slot(client_id, sid)
            if slot and slot.get("target_city"):
                resolved_city = slot["target_city"]

            # Gather renders from badge studio -> design studio
            renders: dict[str, str] = {}
            brec = state_store.get_badge_studio_spec(client_id, sid)
            drec = state_store.get_design_spec(client_id, sid)
            if brec and brec.get("renders"):
                renders = dict(brec["renders"])
            elif drec and drec.get("renders"):
                renders = dict(drec["renders"])

            # Ensure caption exists (HITL override > saved caption > auto-generated)
            caption_text = req.approved_captions.get(sid)
            if not caption_text and sid in captions_map:
                caption_text = captions_map[sid]["full_text"]
            if not caption_text:
                show_h = bool(((drec or {}).get("spec") or {}).get("layer_toggles", {}).get("show_headline", True))
                head_t = (((drec or {}).get("spec") or {}).get("headline_text") or "")
                gen_c = generate_social_caption(
                    slot_id=sid,
                    client_meta=meta,
                    slot_target_city=(slot or {}).get("target_city"),
                    headline_text=head_t,
                    show_headline_on_poster=show_h,
                )
                caption_text = gen_c.full_text

            bundles.append({"slot_id": sid, "renders": renders, "caption_text": caption_text})

        result = compile_campaign_zip(
            client_id=client_id,
            folder_name=client["folder_name"],
            exports_root=studio_config.exports_dir,
            slot_bundles=bundles,
            include_1x1=req.include_1x1,
            delivery_mode=req.delivery_mode,
            target_city=resolved_city,
        )

        pub_log: dict[str, Any] = {}
        if req.delivery_mode == "direct_auto_publish":
            publisher = MetaGraphPublisher()
            _st, pub_log = publisher.schedule_or_publish_pack(
                client_id=client_id,
                export_id=result.export_id,
                slot_payloads=[{"slot_id": b["slot_id"]} for b in bundles],
            )

        state_store.create_export_pack(
            export_id=result.export_id,
            client_id=client_id,
            zip_path=result.zip_path,
            included_files=result.included_files,
            utf8_verified=result.utf8_verified,
            delivery_mode=result.delivery_mode,
            approval_token=result.approval_token,
            approval_status="PENDING_CLIENT_REVIEW" if result.approval_token else None,
            auto_publish_status=result.auto_publish_status,
            auto_publish_log=pub_log,
        )
        state_store.transition_client_status(client_id, "EXPORTED")

        out = result.model_dump()
        out["download_url"] = f"/api/export/{client_id}/download/{result.export_id}"
        return out

    @app.get("/api/export/{client_id}/download/{export_id}")
    async def export_download_zip(client_id: str, export_id: str) -> FileResponse:
        pack = state_store.get_export_pack(export_id)
        if pack is None or pack["client_id"] != client_id:
            raise HTTPException(status_code=404, detail="Export pack not found")
        zp = Path(pack["zip_path"])
        if not zp.exists():
            raise HTTPException(status_code=404, detail="ZIP archive file missing on disk")
        return FileResponse(path=str(zp), filename=zp.name, media_type="application/zip")

    @app.get("/api/review/{approval_token}")
    async def review_portal_data(approval_token: str) -> dict[str, Any]:
        pack = state_store.get_export_pack_by_token(approval_token)
        if pack is None:
            raise HTTPException(status_code=404, detail="Invalid or expired approval token")
        client = state_store.get_client(pack["client_id"])
        captions = state_store.list_slot_captions(pack["client_id"])
        return {
            "export_id": pack["export_id"],
            "client_name": (client or {}).get("business_name") or pack["client_id"],
            "primary_hex": (client or {}).get("primary_hex") or "#1E3A8A",
            "approval_status": pack["approval_status"],
            "client_note": pack["client_note"],
            "captions": captions,
        }

    @app.post("/api/review/{approval_token}/respond")
    async def review_portal_respond(approval_token: str, request: Request) -> dict[str, Any]:
        pack = state_store.get_export_pack_by_token(approval_token)
        if pack is None:
            raise HTTPException(status_code=404, detail="Invalid or expired approval token")
        try:
            body = await request.json()
            action = ClientApprovalAction.model_validate(body)
        except ValidationError as exc:
            raise HTTPException(status_code=422, detail=exc.errors()) from exc
        except Exception as exc:
            raise HTTPException(status_code=400, detail=f"Invalid JSON body: {exc}") from exc

        updated = state_store.update_export_approval(
            approval_token=approval_token,
            decision=action.decision,
            client_note=action.client_note,
        )
        return {
            "status": updated["approval_status"] if updated else "UNKNOWN",
            "client_note": updated["client_note"] if updated else None,
        }

    @app.get("/review/{approval_token}", response_class=HTMLResponse)
    async def review_portal_page(request: Request, approval_token: str) -> HTMLResponse:
        pack = state_store.get_export_pack_by_token(approval_token)
        if pack is None:
            raise HTTPException(status_code=404, detail="Invalid or expired approval token")
        client = state_store.get_client(pack["client_id"])
        captions = state_store.list_slot_captions(pack["client_id"])
        return templates.TemplateResponse(
            request=request,
            name="client_approval.html",
            context={
                "approval_token": approval_token,
                "pack": pack,
                "client": client,
                "captions": captions,
            },
        )

    # ------------------------------------------------------------------
    # Sprint 10: Auth/RBAC, Offline Sync, Bilingual CRM, Webpages & Video
    # ------------------------------------------------------------------

    @app.get("/login", response_class=HTMLResponse)
    async def login_page(request: Request) -> HTMLResponse:
        return templates.TemplateResponse(request=request, name="login.html", context={})

    @app.post("/api/auth/login")
    async def auth_login(request: Request, response: Response) -> dict[str, Any]:
        try:
            body = await request.json()
            req = LoginRequest.model_validate(body)
        except ValidationError as exc:
            raise HTTPException(status_code=422, detail=exc.errors()) from exc
        except Exception as exc:
            raise HTTPException(status_code=400, detail=f"Invalid JSON: {exc}") from exc

        user = state_store.get_user(req.username)
        if user is None or not verify_password(req.password, user["password_hash"], user["salt"]):
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid credentials")

        token = create_jwt_token(
            username=user["username"],
            role=user["role"],
            must_change_password=user["must_change_password"],
        )
        set_session_cookie(response, token)
        state_store.record_audit_log(
            username=user["username"],
            role=user["role"],
            action="LOGIN",
            ip_address=request.client.host if request.client else "unknown",
        )
        return {
            "username": user["username"],
            "role": user["role"],
            "must_change_password": user["must_change_password"],
        }

    @app.post("/api/auth/logout")
    async def auth_logout(request: Request, response: Response) -> dict[str, str]:
        user = get_optional_user(request)
        clear_session_cookie(response)
        if user:
            state_store.record_audit_log(
                username=user["sub"],
                role=user["role"],
                action="LOGOUT",
                ip_address=request.client.host if request.client else "unknown",
            )
        return {"status": "logged_out"}

    @app.get("/api/auth/me")
    async def auth_me(user: dict[str, Any] = Depends(require_user)) -> dict[str, Any]:
        return {
            "username": user["sub"],
            "role": user["role"],
            "must_change_password": user.get("must_change_password", False),
        }

    @app.post("/api/auth/change-password")
    async def auth_change_password(
        request: Request, response: Response, user: dict[str, Any] = Depends(require_user)
    ) -> dict[str, Any]:
        try:
            body = await request.json()
            req = PasswordChangeRequest.model_validate(body)
        except ValidationError as exc:
            raise HTTPException(status_code=422, detail=exc.errors()) from exc

        db_user = state_store.get_user(user["sub"])
        if db_user is None or not verify_password(req.current_password, db_user["password_hash"], db_user["salt"]):
            raise HTTPException(status_code=400, detail="Current password is incorrect")

        nh, ns = hash_password(req.new_password)
        state_store.update_user_password(user["sub"], nh, ns)
        new_token = create_jwt_token(username=user["sub"], role=user["role"], must_change_password=False)
        set_session_cookie(response, new_token)
        state_store.record_audit_log(
            username=user["sub"],
            role=user["role"],
            action="PASSWORD_CHANGE",
            ip_address=request.client.host if request.client else "unknown",
        )
        return {"status": "password_updated", "must_change_password": False}

    @app.get("/api/auth/users")
    async def auth_list_users(_admin: dict[str, Any] = Depends(require_admin)) -> dict[str, Any]:
        return {"users": state_store.list_users_safe()}

    @app.get("/api/admin/audit-logs")
    async def admin_audit_logs(_admin: dict[str, Any] = Depends(require_admin)) -> dict[str, Any]:
        return {"logs": state_store.list_audit_logs(limit=100)}

    # Designer-safe sanitized client brief endpoint (strictly strips WhatsApp/billing)
    @app.get("/api/designer/clients/{client_id}/brief")
    async def designer_safe_client_brief(
        client_id: str, user: dict[str, Any] = Depends(require_user)
    ) -> dict[str, Any]:
        meta = _load_client_meta_dict(client_id)
        if user.get("role") == "designer":
            return {"client": sanitize_client_for_designer(meta), "sanitized": True}
        return {"client": meta, "sanitized": False}

    # Offline-Safe Remote Designer Sync
    @app.get("/api/sync/{client_id}/manifest")
    async def sync_client_manifest(
        client_id: str, _user: dict[str, Any] = Depends(require_user)
    ) -> dict[str, Any]:
        client = state_store.get_client(client_id)
        if client is None:
            raise HTTPException(status_code=404, detail=f"Client {client_id!r} not found")
        return build_client_sync_manifest(
            client_id=client_id,
            folder_name=client["folder_name"],
            processing_dir=studio_config.processing_dir,
            staging_dir=studio_config.staging_dir,
        )

    @app.post("/api/sync/{client_id}/ack-cache")
    async def sync_ack_cache(
        client_id: str, request: Request, user: dict[str, Any] = Depends(require_user)
    ) -> dict[str, Any]:
        client = state_store.get_client(client_id)
        if client is None:
            raise HTTPException(status_code=404, detail=f"Client {client_id!r} not found")
        manifest = build_client_sync_manifest(
            client_id=client_id,
            folder_name=client["folder_name"],
            processing_dir=studio_config.processing_dir,
            staging_dir=studio_config.staging_dir,
        )
        ack = state_store.record_sync_ack(
            client_id=client_id,
            designer_username=user["sub"],
            file_count=manifest["file_count"],
            total_bytes=manifest["total_bytes"],
            status="SYNCED",
        )
        return {"status": "SYNCED", "ack": ack}

    # Admin Client Tracker & Bilingual WhatsApp CRM
    @app.get("/admin/crm", response_class=HTMLResponse)
    async def admin_crm_page(
        request: Request, admin: dict[str, Any] = Depends(require_admin)
    ) -> HTMLResponse:
        rows = [
            {**r, "status_badge": compute_ledger_badge(r)}
            for r in state_store.list_client_ledger()
        ]
        alerts = state_store.list_whatsapp_notifications(limit=50)
        logs = state_store.list_audit_logs(limit=40)
        return templates.TemplateResponse(
            request=request,
            name="crm_tracker.html",
            context={
                "rows": rows,
                "alerts": alerts,
                "audit_logs": logs,
                "must_change_password": admin.get("must_change_password", False),
            },
        )

    @app.get("/api/crm/ledger")
    async def crm_list_ledger(_admin: dict[str, Any] = Depends(require_admin)) -> dict[str, Any]:
        rows = [
            {**r, "status_badge": compute_ledger_badge(r)}
            for r in state_store.list_client_ledger()
        ]
        return {"ledger": rows}

    @app.post("/api/crm/ledger", status_code=status.HTTP_201_CREATED)
    async def crm_create_ledger(
        request: Request, _admin: dict[str, Any] = Depends(require_admin)
    ) -> dict[str, Any]:
        try:
            body = await request.json()
            req = ClientLedgerCreate.model_validate(body)
        except ValidationError as exc:
            raise HTTPException(status_code=422, detail=exc.errors()) from exc

        start = date.fromisoformat(req.cycle_start_date) if req.cycle_start_date else date.today()
        is_annual = req.plan_type.startswith("yearly_")
        end = start + timedelta(days=365 if is_annual else 30)
        default_quota = 12 if req.plan_type == "yearly_9000_144posts" else 8
        quota_total = req.quota_total if req.quota_total is not None else default_quota

        entry = state_store.upsert_ledger_entry(
            {
                "client_id": req.client_id,
                "business_name": req.business_name,
                "slug": req.slug,
                "locality": req.locality,
                "target_city": req.target_city,
                "primary_whatsapp": req.primary_whatsapp,
                "business_category": req.business_category,
                "plan_type": req.plan_type,
                "cycle_start_date": start.isoformat(),
                "cycle_end_date": end.isoformat(),
                "payment_status": "PAID",
                "quota_total": quota_total,
                "quota_delivered": 0,
                "quota_pending": quota_total,
                "current_batch_state": "WAITING_FOR_CLIENT_SHOTS",
                "webpage_status": "PUBLISHED",
            }
        )
        return {**entry, "status_badge": compute_ledger_badge(entry)}

    @app.post("/api/crm/heartbeat/run")
    async def crm_run_heartbeat(
        request: Request, admin: dict[str, Any] = Depends(require_admin)
    ) -> dict[str, Any]:
        ref_dt: Optional[datetime] = None
        try:
            body = await request.json()
            if body.get("reference_datetime"):
                ref_dt = datetime.fromisoformat(body["reference_datetime"])
        except Exception:
            ref_dt = None

        result = run_daily_heartbeat(state_store=state_store, reference_datetime=ref_dt)
        state_store.record_audit_log(
            username=admin["sub"],
            role=admin["role"],
            action="CRM_ALERT_SENT",
            ip_address=request.client.host if request.client else "unknown",
            detail={"alerts_sent": result["alerts_sent_count"]},
        )
        return result

    @app.post("/api/crm/payment-receipt")
    async def crm_payment_receipt(
        request: Request, admin: dict[str, Any] = Depends(require_admin)
    ) -> dict[str, Any]:
        try:
            body = await request.json()
            req = PaymentReceiptRequest.model_validate(body)
        except ValidationError as exc:
            raise HTTPException(status_code=422, detail=exc.errors()) from exc

        pay_date = date.fromisoformat(req.payment_date) if req.payment_date else None
        try:
            res = record_upi_payment_and_reset_quota(
                state_store=state_store,
                client_id=req.client_id,
                payment_date=pay_date,
            )
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

        state_store.record_audit_log(
            username=admin["sub"],
            role=admin["role"],
            action="WEBPAGE_STATUS_CHANGE",
            client_id=req.client_id,
            detail={"webpage_status": "PUBLISHED", "payment_status": "PAID"},
        )
        return res

    @app.post("/api/crm/send-delivery/{client_id}")
    async def crm_send_delivery(
        client_id: str, admin: dict[str, Any] = Depends(require_admin)
    ) -> dict[str, Any]:
        row = state_store.get_ledger_entry(client_id)
        if row is None:
            raise HTTPException(status_code=404, detail="Ledger entry not found")
        gw = WhatsAppGateway()
        alert = gw.send_bilingual(
            state_store=state_store,
            client_id=client_id,
            to_whatsapp=row["primary_whatsapp"],
            template_key="batch_delivery",
            variables={
                "business_name": row["business_name"],
                "batch_count": max(1, int(row["quota_delivered"])),
                "drive_link": f"https://drive.suresalez.in/{row['slug']}",
            },
        )
        state_store.record_audit_log(
            username=admin["sub"],
            role=admin["role"],
            action="CRM_ALERT_SENT",
            client_id=client_id,
            detail={"template_key": "batch_delivery"},
        )
        return alert

    # Automated Vendor Web Pages (public directory)
    @app.post("/api/webhook/publish-page", status_code=status.HTTP_201_CREATED)
    async def publish_vendor_page(request: Request) -> dict[str, Any]:
        try:
            body = await request.json()
            spec = VendorWebpageSpec.model_validate(body)
        except ValidationError as exc:
            raise HTTPException(status_code=422, detail=exc.errors()) from exc
        saved = state_store.upsert_vendor_webpage(spec.model_dump())
        return {"status": "published", "url": f"/shops/{spec.slug}", "page": saved}

    @app.get("/admin/clients/{client_id}/visibility", response_class=HTMLResponse)
    async def admin_client_visibility_page(
        request: Request, client_id: str, _admin: dict[str, Any] = Depends(require_admin)
    ) -> HTMLResponse:
        client = state_store.get_client(client_id)
        if client is None:
            raise HTTPException(status_code=404, detail=f"Client {client_id!r} not found")
        meta = _load_client_meta_dict(client_id)
        perms = resolve_display_permissions(meta)
        return templates.TemplateResponse(
            request=request,
            name="client_profile_edit.html",
            context={
                "client": client,
                "meta": meta,
                "perms": perms.model_dump(),
            },
        )

    @app.post("/api/admin/clients/{client_id}/visibility")
    async def admin_client_visibility_update(
        client_id: str,
        request: Request,
        admin: dict[str, Any] = Depends(require_admin),
    ) -> dict[str, Any]:
        client = state_store.get_client(client_id)
        if client is None:
            raise HTTPException(status_code=404, detail=f"Client {client_id!r} not found")
        try:
            body = await request.json()
            req = ClientDisplayPermissionsUpdate.model_validate(body)
        except ValidationError as exc:
            raise HTTPException(status_code=422, detail=exc.errors()) from exc

        meta = _load_client_meta_dict(client_id)
        for field in ("business_name", "physical_address", "whatsapp_number", "instagram", "offer_headline", "offer_value"):
            val = getattr(req, field)
            if val is not None:
                meta[field] = val
        meta["poster_display_permissions"] = req.poster_display_permissions.model_dump()

        # Write strictly to 02_Processing/ working meta.json (NEVER modify 01_Incoming!)
        proc_dirs = studio_config.ensure_client_processing_dirs(client["folder_name"])
        proc_meta_path = proc_dirs["client_dir"] / f"{client_id}_meta.json"
        proc_meta_path.write_text(json.dumps(meta, indent=2), encoding="utf-8")

        state_store.record_audit_log(
            username=admin["sub"],
            role=admin["role"],
            action="CLIENT_VISIBILITY_UPDATED",
            ip_address=request.client.host if request.client else "unknown",
            client_id=client_id,
            detail=req.poster_display_permissions.model_dump(),
        )
        return {
            "status": "updated",
            "client_id": client_id,
            "poster_display_permissions": meta["poster_display_permissions"],
            "meta": meta,
        }

    @app.get("/shops/{slug}", response_class=HTMLResponse)
    async def vendor_page_view(request: Request, slug: str) -> HTMLResponse:
        page = state_store.get_vendor_webpage(slug)
        if page is None:
            raise HTTPException(status_code=404, detail=f"Shop {slug!r} not found")
        ledger = state_store.get_ledger_by_slug(slug)
        webpage_status = ledger["webpage_status"] if ledger else "PUBLISHED"

        # Load display permissions from client meta if available
        client = state_store.get_client(page["client_id"])
        meta: dict[str, Any] = {}
        if client and client.get("meta_path") and Path(client["meta_path"]).exists():
            try:
                meta = json.loads(Path(client["meta_path"]).read_text(encoding="utf-8"))
            except Exception:
                meta = {}
        perms = resolve_display_permissions(meta)

        whatsapp_raw = str(page.get("whatsapp_number") or meta.get("whatsapp_number") or "").strip()
        instagram_raw = str(page.get("instagram") or meta.get("instagram") or "").strip()
        ig_handle = (instagram_raw if instagram_raw.startswith("@") else f"@{instagram_raw}") if instagram_raw else ""
        ig_slug = instagram_raw.lstrip("@")
        clean_wa = "".join(c for c in whatsapp_raw if c.isdigit())

        show_wa = bool(perms.show_whatsapp_on_poster and clean_wa)
        show_ig = bool(perms.show_instagram_on_poster and ig_slug)
        show_addr = bool(perms.show_address_on_poster and (page.get("physical_address") or meta.get("physical_address")))
        show_offer = bool(perms.show_offer_on_poster)

        page_view = dict(page)
        if not page_view.get("physical_address") and meta.get("physical_address"):
            page_view["physical_address"] = meta["physical_address"]

        wa_link = f"https://wa.me/{clean_wa}?text=Hi%20{page['business_name'].replace(' ', '%20')}!" if show_wa else ""
        ig_link = f"https://instagram.com/{ig_slug}" if show_ig else ""

        return templates.TemplateResponse(
            request=request,
            name="vendor_page.html",
            context={
                "page": page_view,
                "webpage_status": webpage_status,
                "wa_link": wa_link,
                "ig_link": ig_link,
                "ig_handle": ig_handle,
                "show_whatsapp": show_wa,
                "show_instagram": show_ig,
                "show_address": show_addr,
                "show_offer": show_offer,
            },
        )

    # 45-Second Store Video Workflow
    @app.get("/video-studio", response_class=HTMLResponse)
    async def video_studio_page(request: Request) -> HTMLResponse:
        return templates.TemplateResponse(
            request=request,
            name="video_studio.html",
            context={
                "segments": STANDARD_45S_SEGMENTS,
                "projects": state_store.list_video_projects(),
            },
        )

    @app.post("/api/video/projects", status_code=status.HTTP_201_CREATED)
    async def create_video_project(request: Request) -> dict[str, Any]:
        try:
            body = await request.json()
            req = StoreVideoProjectCreate.model_validate(body)
        except ValidationError as exc:
            raise HTTPException(status_code=422, detail=exc.errors()) from exc
        client = state_store.get_client(req.client_id)
        folder = client["folder_name"] if client else f"video_{req.client_id}"
        staging_dir = studio_config.staging_dir / folder
        pkg = generate_45s_video_package(
            staging_client_dir=staging_dir,
            client_id=req.client_id,
            business_name=req.business_name,
            locality=req.locality,
            offer_text=req.offer_text,
            usp_text=req.usp_text,
        )
        state_store.save_video_project(pkg)
        return pkg

    # 1-Page Printable Field Pitch Card
    @app.get("/pitch-card", response_class=HTMLResponse)
    async def pitch_card_page(request: Request) -> HTMLResponse:
        return templates.TemplateResponse(request=request, name="pitch_card.html", context={})

    return app


app = create_app()
