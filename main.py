"""FastAPI application for SureSalez Poster Studio v2 — Sprint 1."""

from __future__ import annotations

import json
import logging
from contextlib import asynccontextmanager
from datetime import datetime
from pathlib import Path
from typing import Any, Optional

from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile, status
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.templating import Jinja2Templates
from pydantic import ValidationError

from brand_vault import build_brand_vault
from config import (
    PROJECT_ROOT,
    StudioConfig,
    build_client_folder_name,
    get_default_config,
)
from schemas import (
    BrandColors,
    CatalogItem,
    ClientProfileMeta,
    SeasonalDiscount,
    TargetAudience,
    TargetMarket,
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

    app = FastAPI(
        title="SureSalez Poster Studio v2",
        version="2.0.0-sprint1",
        description="Safe Folder Sync, Non-Destructive Ingestion, One-Time Client Profile Setup & Brand Vault",
        lifespan=lifespan,
    )

    app.state.config = studio_config
    app.state.state_store = state_store
    app.state.ingestion_service = ingestion_service
    app.state.watcher = watcher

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
        physical_address: str = Form(...),
        whatsapp_number: str = Form(...),
        instagram: str = Form(...),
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

    return app


app = create_app()
