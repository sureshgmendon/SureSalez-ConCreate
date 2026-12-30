"""Comprehensive Sprint 9 pytest suite for SureSalez ConCreate."""

from __future__ import annotations

import zipfile
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from config import StudioConfig
from copywriter_engine import (
    EMOJI_REGEX,
    _resolve_client_city,
    generate_social_caption,
    get_or_draft_smart_offers,
)
from main import create_app
from watcher import compute_sha256


def _sample_meta(
    client_id: str = "SS991",
    city: str = "Mumbai (MMR), Maharashtra",
    offer_value: str = "25% OFF",
) -> dict[str, Any]:
    return {
        "client_id": client_id,
        "business_name": "Bandra Luxe Boutique",
        "slug": "bandra-luxe",
        "physical_address": "14 Hill Road, Bandra, Mumbai",
        "whatsapp_number": "+919876543218",
        "instagram": "@bandraluxe",
        "operator_location": "Pune",  # Intentionally Pune to prove ZERO city leakage!
        "target_market": {
            "city": city,
            "locality": "bandra",
            "state": "Maharashtra",
            "applied_festival_calendar": "Maharashtra_2027",
        },
        "business_category": "Fashion Boutique",
        "product_types": ["Kurtas", "Sarees"],
        "catalog_items": [
            {"name": "Festive Chanderi Kurta", "material": "Chanderi Silk", "category": "Fashion"}
        ],
        "target_audience": {
            "demographics": "Women 22-45",
            "buying_preferences": "Elegant silhouettes and festive colors",
        },
        "offer_type": "percentage_off",
        "offer_headline": "Festive Edit Sale",
        "offer_value": offer_value,
        "seasonal_discounts": [],
        "brand_colors": {
            "primary_hex": "#881337",
            "secondary_hex": "#0F172A",
            "accent_hex": "#F59E0B",
        },
    }


def _make_img(path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", (600, 750), (140, 20, 60)).save(path, format="PNG")
    return path


# ---------------------------------------------------------------------------
# 1. City-Leakage Fix
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("city", "expected_tag"),
    [
        ("Mumbai (MMR), Maharashtra", "#Mumbai"),
        ("Hyderabad & Secunderabad, Telangana", "#Hyderabad"),
        ("Bengaluru Urban, Karnataka", "#Bengaluru"),
    ],
)
def test_zero_city_leakage_from_operator_location(city: str, expected_tag: str) -> None:
    meta = _sample_meta(city=city)
    resolved = _resolve_client_city(slot_target_city=city, meta_target_city=city)
    assert resolved == city

    cap = generate_social_caption(
        slot_id=1,
        client_meta=meta,
        language_tone="english",
        include_emojis=True,
        slot_target_city=city,
        product_name="Festive Chanderi Kurta",
    )
    assert expected_tag in cap.hashtags
    assert "#Pune" not in cap.hashtags
    assert "pune" not in cap.full_text.lower()


# ---------------------------------------------------------------------------
# 2. Multi-Language Tone Switch & Strict Emoji Toggle
# ---------------------------------------------------------------------------


def test_multilanguage_tones_and_emoji_toggle() -> None:
    meta = _sample_meta()

    en_on = generate_social_caption(
        slot_id=1, client_meta=meta, language_tone="english", include_emojis=True
    )
    hg_on = generate_social_caption(
        slot_id=1, client_meta=meta, language_tone="hinglish", include_emojis=True
    )
    mr_on = generate_social_caption(
        slot_id=1, client_meta=meta, language_tone="marathi_english", include_emojis=True
    )

    assert EMOJI_REGEX.search(en_on.full_text) is not None
    assert "Iss season" in hg_on.caption_body
    # Real Devanagari script present in Marathi-English
    assert any("\u0900" <= ch <= "\u097F" for ch in mr_on.caption_body)

    # Emoji OFF strips ALL emojis cleanly
    mr_off = generate_social_caption(
        slot_id=1, client_meta=meta, language_tone="marathi_english", include_emojis=False
    )
    assert EMOJI_REGEX.search(mr_off.full_text) is None
    assert any("\u0900" <= ch <= "\u097F" for ch in mr_off.caption_body)


# ---------------------------------------------------------------------------
# 3. Smart Offer Fallback & Hidden-Headline Preservation
# ---------------------------------------------------------------------------


def test_smart_offer_fallback_and_hidden_headline_preservation() -> None:
    meta_no_offer = _sample_meta(offer_value="")
    offers = get_or_draft_smart_offers(
        client_id="SS991",
        client_meta=meta_no_offer,
        resolved_city="Mumbai (MMR), Maharashtra",
    )
    assert offers.used_fallback is True
    assert len(offers.offers) == 3

    cap_hidden = generate_social_caption(
        slot_id=1,
        client_meta=meta_no_offer,
        language_tone="english",
        include_emojis=False,
        headline_text="Flat 30% Monsoon Clearance",
        show_headline_on_poster=False,
    )
    assert cap_hidden.hidden_headline_preserved is True
    assert cap_hidden.preserved_headline_text == "Flat 30% Monsoon Clearance"
    assert "Flat 30% Monsoon Clearance" in cap_hidden.full_text


# ---------------------------------------------------------------------------
# 4, 5 & 6. Full Pipeline -> UTF-8 ZIP -> Approval Portal -> Auto-Publish -> EXPORTED
# ---------------------------------------------------------------------------


def test_export_zip_utf8_delivery_routing_and_gate_block(tmp_path: Path) -> None:
    cfg = StudioConfig(
        workspace_root=tmp_path / "SureSalez_Studio_V2",
        stability_cycles=2,
        stability_interval_sec=0.01,
        enable_watcher=False,
    )
    app = create_app(cfg)

    with TestClient(app) as client:
        resp = client.post("/api/webhook/intake", json=_sample_meta("SS991"))
        assert resp.status_code == 201
        meta_path = Path(resp.json()["meta_path"])
        shot_in = _make_img(meta_path.parent / "Batch_01" / "SS991_shot_01.jpg")
        original_hash = compute_sha256(shot_in)

        assert client.post("/api/scan").status_code == 200
        assert client.post("/api/pipeline/start/SS991").status_code == 200
        assert client.post("/api/preflight/SS991/approve").status_code == 200

        cal = client.post(
            "/api/planner/SS991/calendar/generate",
            json={
                "target_city": "Mumbai (MMR), Maharashtra",
                "start_date": "2026-12-30",
                "plan_duration": "30_days",
                "posts_per_month": 8,
            },
        )
        slot_id = cal.json()["slots"][0]["slot_id"]
        assert client.post("/api/planner/SS991/approve").status_code == 200
        assert client.post(f"/api/photography/SS991/slots/{slot_id}/autofill").status_code == 200
        assert client.post("/api/photography/SS991/approve").status_code == 200
        cam_spec = client.get(f"/api/camera-studio/SS991/slots/{slot_id}").json()["spec"]
        assert client.post(f"/api/camera-studio/SS991/slots/{slot_id}/apply", json=cam_spec).status_code == 200
        assert client.post("/api/camera-studio/SS991/approve").status_code == 200
        des_spec = client.post(f"/api/design/SS991/slots/{slot_id}/autofill").json()["spec"]
        des_spec["layer_toggles"]["show_headline"] = False  # Trigger hidden headline preservation!
        assert client.post(f"/api/design/SS991/slots/{slot_id}/render", json=des_spec).status_code == 200
        assert client.post("/api/design/SS991/approve").status_code == 200
        b_spec = client.get(f"/api/badge-studio/SS991/slots/{slot_id}").json()["spec"]
        assert client.post(f"/api/badge-studio/SS991/slots/{slot_id}/render", json=b_spec).status_code == 200
        assert client.post("/api/badge-studio/SS991/approve").status_code == 200
        assert client.post(f"/api/uniqueness/SS991/slots/{slot_id}/scan").status_code == 200
        assert client.post("/api/uniqueness/SS991/approve").status_code == 200

        # Dashboard shows Open Export & Delivery
        dash = client.get("/")
        assert dash.status_code == 200
        assert "Open Export &amp; Delivery" in dash.text

        # Export Studio UI renders
        ui = client.get("/export-studio/SS991")
        assert ui.status_code == 200
        assert "Stage 6 Export" in ui.text

        # Generate Marathi-English caption with emojis -> hidden headline preserved
        cap_resp = client.post(
            f"/api/export/SS991/slots/{slot_id}/generate-caption",
            json={
                "slot_id": slot_id,
                "language_tone": "marathi_english",
                "include_emojis": True,
            },
        )
        assert cap_resp.status_code == 200
        assert cap_resp.json()["hidden_headline_preserved"] is True
        assert cap_resp.json()["resolved_city"] == "Mumbai (MMR), Maharashtra"

        # Option A: Compile UTF-8 ZIP + White-Labeled Approval Portal
        exp_a = client.post(
            "/api/export/SS991/compile",
            json={"include_1x1": True, "delivery_mode": "approval_portal", "approved_captions": {}},
        )
        assert exp_a.status_code == 200, exp_a.text
        data_a = exp_a.json()
        assert data_a["utf8_verified"] is True
        assert data_a["aspect_counts"]["4:5"] == 1
        assert data_a["aspect_counts"]["9:16"] == 1
        assert data_a["aspect_counts"]["1:1"] == 1
        assert data_a["approval_token"] is not None

        # Verify ZIP contents & UTF-8 Devanagari round-trip
        zip_file = Path(data_a["zip_path"])
        assert zip_file.exists() and str(cfg.exports_dir) in str(zip_file)
        with zipfile.ZipFile(zip_file, "r") as zf:
            names = zf.namelist()
            assert "caption_and_tags.txt" in names
            assert "pack_manifest.json" in names
            decoded_txt = zf.read("caption_and_tags.txt").decode("utf-8")
            assert any("\u0900" <= ch <= "\u097F" for ch in decoded_txt)

        # Download endpoint works
        dl = client.get(data_a["download_url"])
        assert dl.status_code == 200

        # White-Labeled Client Approval Portal renders & saves responses
        token = data_a["approval_token"]
        portal = client.get(f"/review/{token}")
        assert portal.status_code == 200
        assert "Bandra Luxe Boutique" in portal.text

        chg = client.post(
            f"/api/review/{token}/respond",
            json={"decision": "changes_requested", "client_note": "Make logo slightly warmer"},
        )
        assert chg.status_code == 200
        assert chg.json()["status"] == "CHANGES_REQUESTED"

        ok = client.post(
            f"/api/review/{token}/respond",
            json={"decision": "approved", "client_note": "Looks great!"},
        )
        assert ok.status_code == 200
        assert ok.json()["status"] == "APPROVED"

        # Option B: Direct Auto-Publish Router (dry-run queue)
        exp_b = client.post(
            "/api/export/SS991/compile",
            json={"include_1x1": False, "delivery_mode": "direct_auto_publish", "approved_captions": {}},
        )
        assert exp_b.status_code == 200
        assert exp_b.json()["auto_publish_status"] == "SCHEDULED_SIMULATED"
        assert exp_b.json()["aspect_counts"]["1:1"] == 0

        # Client transitioned to EXPORTED & 01_Incoming untouched
        cl = client.get("/api/clients/SS991").json()["client"]
        assert cl["status"] == "EXPORTED"
        assert compute_sha256(shot_in) == original_hash
