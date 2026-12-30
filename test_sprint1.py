"""Comprehensive Sprint 1 pytest verification suite for SureSalez Poster Studio v2."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from PIL import Image, ImageDraw
from pydantic import ValidationError

from brand_vault import build_brand_vault, extract_brand_colors
from config import (
    StudioConfig,
    build_client_folder_name,
    classify_client_asset,
    parse_client_folder_name,
    validate_batch_folder_name,
    validate_client_folder_name,
)
from main import create_app
from schemas import BrandColors, ClientProfileMeta
from state_store import StateStore
from watcher import IngestionService, compute_sha256


def _sample_profile_dict(
    *,
    client_id: str = "SS101",
    offer_type: str = "percentage_off",
    offer_value: str = "25% OFF",
    brand_colors: dict[str, str] | None = None,
) -> dict[str, Any]:
    data: dict[str, Any] = {
        "client_id": client_id,
        "business_name": "Kaveri Silk House",
        "slug": "kaveri-silk",
        "physical_address": "42 Pondy Bazaar, T Nagar, Chennai",
        "whatsapp_number": "+919876543210",
        "instagram": "@kaverisilkhouse",
        "operator_location": "Chennai",
        "target_market": {
            "city": "Chennai",
            "locality": "t-nagar",
            "state": "Tamil Nadu",
            "applied_festival_calendar": "Pongal_Diwali_2026",
        },
        "business_category": "Ethnic Fashion Retail",
        "product_types": ["Sarees", "Lehengas", "Kurtas"],
        "catalog_items": [
            {"name": "Kanchipuram Bridal Saree", "material": "Pure Silk", "category": "Bridal"},
            {"name": "Festive Organza Saree", "material": "Organza", "category": "Festive"},
        ],
        "target_audience": {
            "demographics": "Women aged 22-48 and wedding shoppers",
            "buying_preferences": "Premium weaves, festive discounts, WhatsApp enquiry",
        },
        "offer_type": offer_type,
        "offer_headline": "Grand Festive Sale",
        "offer_value": offer_value,
        "seasonal_discounts": [
            {"season": "Diwali", "label": "Early Bird Bonus", "offer_value": "Extra 10% OFF"}
        ],
    }
    if brand_colors is not None:
        data["brand_colors"] = brand_colors
    return data


def _create_sample_visiting_card(path: Path) -> Path:
    """Create a synthetic visiting card image with distinct brand colors."""
    img = Image.new("RGB", (600, 350), (250, 250, 250))
    draw = ImageDraw.Draw(img)
    # Dominant crimson block
    draw.rectangle([0, 0, 320, 350], fill=(139, 30, 63))
    # Secondary deep navy strip
    draw.rectangle([320, 0, 600, 180], fill=(15, 23, 42))
    # Accent gold badge
    draw.ellipse([390, 210, 530, 330], fill=(245, 158, 11))
    img.save(path, format="JPEG", quality=95)
    return path


def _create_sample_product_photo(path: Path, color: tuple[int, int, int] = (40, 120, 200)) -> Path:
    img = Image.new("RGB", (400, 400), color)
    draw = ImageDraw.Draw(img)
    draw.rectangle([80, 80, 320, 320], fill=(240, 200, 80))
    img.save(path, format="JPEG", quality=92)
    return path


# ---------------------------------------------------------------------------
# 1. 4-Stage Directory Creation & Folder / Batch / Asset Naming Validation
# ---------------------------------------------------------------------------


def test_four_stage_directory_creation_and_naming_validation(tmp_path: Path) -> None:
    cfg = StudioConfig(
        workspace_root=tmp_path / "SureSalez_Studio_V2",
        stability_cycles=3,
        stability_interval_sec=0.01,
        enable_watcher=False,
    )
    stages = cfg.ensure_directories()
    assert set(stages.keys()) == {"01_Incoming", "02_Processing", "03_Staging", "04_Exports"}
    for stage_path in stages.values():
        assert stage_path.is_dir()

    # Valid client folder name with real date (including leap year 2024-02-29)
    parsed = validate_client_folder_name("20240229_SS101_kaveri-silk_t-nagar")
    assert parsed.date_str == "20240229"
    assert parsed.client_id == "SS101"
    assert parsed.slug == "kaveri-silk"
    assert parsed.locality == "t-nagar"

    # Invalid calendar dates must be rejected
    assert parse_client_folder_name("20260230_SS101_kaveri-silk_t-nagar") is None
    assert parse_client_folder_name("20250229_SS101_kaveri-silk_t-nagar") is None
    assert parse_client_folder_name("20261301_SS101_kaveri-silk_t-nagar") is None
    assert parse_client_folder_name("badname_folder") is None

    with pytest.raises(ValueError):
        validate_client_folder_name("20260231_SS101_kaveri-silk_t-nagar")

    # Builder sanitizes slug and locality
    built = build_client_folder_name("20261231", "SS101", "Kaveri Silk", "T Nagar")
    assert built == "20261231_SS101_kaveri-silk_t-nagar"

    # Optional weekly batch subfolders
    assert validate_batch_folder_name("Batch_01") is True
    assert validate_batch_folder_name("Batch_02") is True
    assert validate_batch_folder_name("Batch_12") is True
    assert validate_batch_folder_name("Batch_1") is False
    assert validate_batch_folder_name("Week_01") is False

    # Client-ID bound asset classification
    assert classify_client_asset("SS101_meta.json", "SS101").kind == "meta"
    assert classify_client_asset("SS101_logo.png", "SS101").kind == "logo"
    assert classify_client_asset("SS101_logo.svg", "SS101").kind == "logo"
    assert classify_client_asset("SS101_brand_source.jpg", "SS101").kind == "brand_source"
    assert classify_client_asset("SS101_shot_01.jpeg", "SS101").kind == "shot"
    assert classify_client_asset("OTHER_shot_01.jpg", "SS101").valid is False

    # Processing sandbox subfolders
    proc_dirs = cfg.ensure_client_processing_dirs(built)
    assert proc_dirs["enhanced_shots"].is_dir()
    assert proc_dirs["brand_vault"].is_dir()


# ---------------------------------------------------------------------------
# 2. Strict Pydantic v2 Validation for ClientProfileMeta & All 4 Offer Types
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("offer_type", "offer_value"),
    [
        ("percentage_off", "25% OFF"),
        ("flat_off", "Rs. 500 OFF"),
        ("bogo", "Buy 1 Get 1 Free"),
        ("free_gift_combo", "Free Dupatta on Orders Above 2999"),
    ],
)
def test_strict_pydantic_all_offer_types(offer_type: str, offer_value: str) -> None:
    payload = _sample_profile_dict(offer_type=offer_type, offer_value=offer_value)
    profile = ClientProfileMeta.model_validate(payload)
    assert profile.offer_type == offer_type
    assert profile.offer_value == offer_value


def test_strict_pydantic_rejects_extra_fields_and_invalid_offer_type() -> None:
    payload = _sample_profile_dict()
    payload["unexpected_extra"] = "should_fail"
    with pytest.raises(ValidationError):
        ClientProfileMeta.model_validate(payload)

    bad_offer = _sample_profile_dict(offer_type="mega_discount")
    with pytest.raises(ValidationError):
        ClientProfileMeta.model_validate(bad_offer)

    # Strict type checking: non-string client_id rejected
    bad_type = _sample_profile_dict()
    bad_type["client_id"] = 12345
    with pytest.raises(ValidationError):
        ClientProfileMeta.model_validate(bad_type)

    # Invalid hex rejected
    with pytest.raises(ValidationError):
        BrandColors(primary_hex="8B1E3F", secondary_hex="#000000", accent_hex="#FFFFFF")


# ---------------------------------------------------------------------------
# 3. 3-Cycle Byte-Stability + SHA-256 Non-Destructive Copy Verification
# ---------------------------------------------------------------------------


def test_non_destructive_ingestion_stability_and_sha256(tmp_path: Path) -> None:
    cfg = StudioConfig(
        workspace_root=tmp_path / "SureSalez_Studio_V2",
        stability_cycles=3,
        stability_interval_sec=0.01,
        enable_watcher=False,
    )
    cfg.ensure_directories()
    store = StateStore(cfg.db_path)
    service = IngestionService(cfg, store)

    folder_name = "20261231_SS101_kaveri-silk_t-nagar"
    client_in = cfg.incoming_dir / folder_name
    batch_1 = client_in / "Batch_01"
    batch_2 = client_in / "Batch_02"
    batch_1.mkdir(parents=True)
    batch_2.mkdir(parents=True)

    meta_in = client_in / "SS101_meta.json"
    meta_in.write_text(json.dumps(_sample_profile_dict()), encoding="utf-8")
    shot1_in = _create_sample_product_photo(batch_1 / "SS101_shot_01.jpg", (20, 80, 180))
    shot2_in = _create_sample_product_photo(batch_2 / "SS101_shot_02.jpg", (180, 60, 40))

    before_hashes = {
        p: hashlib.sha256(p.read_bytes()).hexdigest()
        for p in (meta_in, shot1_in, shot2_in)
    }

    records = service.scan_existing()
    assert len(records) == 3

    # Verify 01_Incoming/ files remain completely untouched
    for src, original_hash in before_hashes.items():
        assert src.exists(), "Source file in 01_Incoming must never be moved or deleted"
        assert compute_sha256(src) == original_hash

    # Verify bit-for-bit match in 02_Processing/
    for rec in records:
        dest = Path(rec["dest_path"])
        assert dest.exists()
        assert str(cfg.processing_dir) in str(dest)
        assert compute_sha256(dest) == rec["sha256"]
        assert rec["sha256_verified"] is True

    # Verify SQLite state tracking
    client = store.get_client("SS101")
    assert client is not None
    assert client["schema_valid"] is True
    assert client["verified_photo_count"] == 2
    assert client["batch_count"] == 2
    assert client["total_verified_bytes"] == sum(p.stat().st_size for p in before_hashes)
    assert client["status"] == "VERIFIED"

    batches = store.list_client_batches("SS101")
    assert [b["batch_name"] for b in batches] == ["Batch_01", "Batch_02"]
    assert all(b["status"] == "VERIFIED" for b in batches)


# ---------------------------------------------------------------------------
# 4. Brand Color Extraction & Auto-Monogram PNG Vault Generation
# ---------------------------------------------------------------------------


def test_brand_color_extraction_and_auto_monogram_vault(tmp_path: Path) -> None:
    card_path = _create_sample_visiting_card(tmp_path / "SS101_brand_source.jpg")
    colors = extract_brand_colors(card_path)
    assert colors.primary_hex.startswith("#") and len(colors.primary_hex) == 7
    assert colors.secondary_hex.startswith("#") and len(colors.secondary_hex) == 7
    assert colors.accent_hex.startswith("#") and len(colors.accent_hex) == 7

    # Auto-Monogram fallback when no digital logo exists
    vault_dir = tmp_path / "brand_vault"
    extracted, vault = build_brand_vault(
        client_id="SS101",
        business_name="Kaveri Silk House",
        vault_dir=vault_dir,
        brand_colors=None,
        brand_source_path=card_path,
        raw_logo_path=None,
    )
    assert vault.is_auto_monogram is True
    assert extracted.primary_hex.startswith("#")

    for p_str, expected_size in (
        (vault.dark_path, (800, 240)),
        (vault.light_path, (800, 240)),
        (vault.icon_path, (512, 512)),
    ):
        assert p_str is not None
        p = Path(p_str)
        assert p.exists()
        with Image.open(p) as img:
            assert img.format == "PNG"
            assert img.mode == "RGBA"
            assert img.size == expected_size


# ---------------------------------------------------------------------------
# 5. Mobile Intake Webhook, Dashboard & Confirmation Gate Workflow
# ---------------------------------------------------------------------------


def test_webhook_dashboard_and_confirmation_gate(tmp_path: Path) -> None:
    cfg = StudioConfig(
        workspace_root=tmp_path / "SureSalez_Studio_V2",
        stability_cycles=3,
        stability_interval_sec=0.01,
        enable_watcher=False,
    )
    app = create_app(cfg)

    with TestClient(app) as client:
        # 1. Mobile intake webhook writes [client_id]_meta.json
        payload = _sample_profile_dict(client_id="SS202", offer_type="bogo", offer_value="Buy 1 Get 1")
        resp = client.post("/api/webhook/intake", json=payload)
        assert resp.status_code == 201, resp.text
        data = resp.json()
        assert data["client_id"] == "SS202"
        meta_path = Path(data["meta_path"])
        assert meta_path.exists()
        assert meta_path.name == "SS202_meta.json"
        assert str(cfg.incoming_dir) in str(meta_path)

        # 2. Invalid webhook payload rejected with 422
        bad = dict(payload)
        bad["hack"] = True
        assert client.post("/api/webhook/intake", json=bad).status_code == 422

        # 3. Confirmation gate must FAIL before any verified product photos exist
        gate_fail = client.post("/api/pipeline/start/SS202")
        assert gate_fail.status_code == 400

        # 4. Drop a product photo into 01_Incoming/<folder>/Batch_01/ and rescan
        folder_dir = meta_path.parent / "Batch_01"
        folder_dir.mkdir(parents=True, exist_ok=True)
        _create_sample_product_photo(folder_dir / "SS202_shot_01.jpg", (120, 30, 90))
        scan_resp = client.post("/api/scan")
        assert scan_resp.status_code == 200
        assert scan_resp.json()["ingested_count"] >= 1

        # 5. Confirmation gate succeeds, builds Brand Vault + Auto-Monogram, transitions status
        gate_ok = client.post("/api/pipeline/start/SS202")
        assert gate_ok.status_code == 200, gate_ok.text
        ok_data = gate_ok.json()
        assert ok_data["status"] == "READY_FOR_PREFLIGHT"
        assert ok_data["client"]["logo_ready"] is True
        assert ok_data["client"]["is_auto_monogram"] is True
        assert ok_data["client"]["has_colors"] is True

        # 6. Dashboard renders client status, badges & swatches
        dash = client.get("/")
        assert dash.status_code == 200
        assert "Kaveri Silk House" in dash.text
        assert "READY_FOR_PREFLIGHT" in dash.text
        assert "Monogram" in dash.text

        # 7. Onboarding page renders cleanly
        new_page = client.get("/clients/new")
        assert new_page.status_code == 200
        assert "One-Time Client Profile Setup" in new_page.text
