"""Comprehensive Sprint 3 pytest suite for SureSalez ConCreate."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from PIL import Image
from pydantic import ValidationError

from calendar_engine import (
    generate_content_calendar,
    get_city_market_info,
    load_markets_registry,
)
from config import StudioConfig
from main import create_app
from prompt_synthesizer import (
    INDIAN_CULTURAL_GUARDRAIL,
    LOCKED_NEGATIVE_PROMPT,
    autofill_plan_from_client,
    default_sub_wizard_params,
    synthesize_master_prompt,
)
from schemas import PreProductionPlan, SUB_WIZARD_REQUIRED_KEYS


def _sample_meta(client_id: str = "SS401", demographics: str = "Women 24-48") -> dict[str, Any]:
    return {
        "client_id": client_id,
        "business_name": "Deccan Silk Studio",
        "slug": "deccan-silk",
        "physical_address": "101 Jubilee Hills, Hyderabad",
        "whatsapp_number": "+919876543212",
        "instagram": "@deccansilk",
        "operator_location": "Mumbai",
        "target_market": {
            "city": "Hyderabad",
            "locality": "jubilee-hills",
            "state": "Telangana",
            "applied_festival_calendar": "Telangana_2027",
        },
        "business_category": "Handloom & Bridal Silk",
        "product_types": ["Pochampally Sarees", "Gadwal Sarees"],
        "catalog_items": [
            {"name": "Pochampally Ikat Silk Saree", "material": "Pure Silk", "category": "Sarees"}
        ],
        "target_audience": {
            "demographics": demographics,
            "buying_preferences": "Heritage craft and festive offers",
        },
        "offer_type": "percentage_off",
        "offer_headline": "Festive Silk Showcase",
        "offer_value": "20% OFF",
        "seasonal_discounts": [
            {"season": "Sankranti", "label": "Harvest Special", "offer_value": "Extra 5% OFF"}
        ],
        "brand_colors": {
            "primary_hex": "#7C2D12",
            "secondary_hex": "#1E293B",
            "accent_hex": "#F59E0B",
        },
    }


def _make_photo(path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", (600, 600), (140, 40, 60)).save(path, format="JPEG", quality=92)
    return path


# ---------------------------------------------------------------------------
# 1. Multi-City Market Registry & City-Switching Festival Differences
# ---------------------------------------------------------------------------


def test_markets_registry_and_city_switching() -> None:
    reg = load_markets_registry()
    cities = set(reg["cities"].keys())
    assert "Mumbai (MMR), Maharashtra" in cities
    assert "Pune & PCMC, Maharashtra" in cities
    assert "Hyderabad & Secunderabad, Telangana" in cities
    assert "Bengaluru Urban, Karnataka" in cities

    pune = get_city_market_info("Pune & PCMC, Maharashtra")
    hyd = get_city_market_info("Hyderabad & Secunderabad, Telangana")
    blr = get_city_market_info("Bengaluru Urban, Karnataka")
    mum = get_city_market_info("Mumbai (MMR), Maharashtra")

    assert pune["vibe"] == "cultural_heritage_boutique"
    assert hyd["vibe"] == "nawabi_regal_tech_modern"
    assert blr["vibe"] == "minimalist_silk_cosmopolitan"
    assert mum["vibe"] == "fast_paced_commercial_glam"

    pune_fests = {f["name"] for f in pune["regional_festivals"]}
    hyd_fests = {f["name"] for f in hyd["regional_festivals"]}
    blr_fests = {f["name"] for f in blr["regional_festivals"]}

    assert "Ganesh Utsav" in pune_fests
    assert "Bonalu" in hyd_fests and "Bathukamma / Dasara" in hyd_fests
    assert "Ugadi" in blr_fests and "Mysuru Dasara" in blr_fests


# ---------------------------------------------------------------------------
# 2. Auto-Rigged 30-Day & 12-Month Calendars
# ---------------------------------------------------------------------------


def test_auto_rigged_30_day_and_12_month_calendars() -> None:
    meta = _sample_meta()
    # Dec 30, 2026 -> Jan 29, 2027 must reserve New Year (Jan 1), Sankranti (Jan 13-16), Republic Day (Jan 26)
    cal_30 = generate_content_calendar(
        meta,
        target_city="Hyderabad & Secunderabad, Telangana",
        start_date="2026-12-30",
        plan_duration="30_days",
        posts_per_month=8,
    )
    assert len(cal_30) >= 8
    fest_dates = {s["scheduled_date"] for s in cal_30 if s["is_festival"]}
    assert "2027-01-01" in fest_dates
    assert "2027-01-13" in fest_dates
    assert "2027-01-26" in fest_dates
    assert any(not s["is_festival"] for s in cal_30)

    # 12-Month calendar should generate ~96+ posts with multiple festivals
    cal_12 = generate_content_calendar(
        meta,
        target_city="Pune & PCMC, Maharashtra",
        start_date="2026-12-30",
        plan_duration="12_months",
        posts_per_month=8,
    )
    assert len(cal_12) >= 96
    fest_names_12 = {s["festival_name"] for s in cal_12 if s["is_festival"]}
    assert "Gudi Padwa" in fest_names_12
    assert "Ganesh Utsav" in fest_names_12
    assert "Diwali" in fest_names_12


# ---------------------------------------------------------------------------
# 3. Strict 1-to-3 Product-Per-Poster Rule
# ---------------------------------------------------------------------------


def test_strict_one_to_three_shot_rule() -> None:
    base = {
        "product_name": "Kanchipuram Saree",
        "product_type": "Saree",
        "product_material": "Pure Silk",
        "target_genders": ["Female"],
        "target_age_brackets": ["Adults (24-34)"],
        "post_type": "product_spotlight",
        "sub_wizard_params": {
            "surface_stand_style": "Marble pedestal",
            "lighting_mood": "Warm directional",
            "framing_view": "close_up",
        },
        "target_city": "Mumbai (MMR), Maharashtra",
        "scheduled_date": "2027-01-05",
    }

    # 1, 2, 3 shots valid
    for count in (1, 2, 3):
        p = PreProductionPlan(**base, selected_shots=[f"shot_{i:02d}.jpg" for i in range(1, count + 1)])
        assert len(p.selected_shots) == count

    # 0 shots rejected
    with pytest.raises(ValidationError):
        PreProductionPlan(**base, selected_shots=[])

    # 4 shots rejected
    with pytest.raises(ValidationError):
        PreProductionPlan(**base, selected_shots=["s1.jpg", "s2.jpg", "s3.jpg", "s4.jpg"])


# ---------------------------------------------------------------------------
# 4. Seniors 55+ Auto-Readability Mode
# ---------------------------------------------------------------------------


def test_seniors_55_readability_mode_and_prompt_injection() -> None:
    meta = _sample_meta(demographics="Seniors 55+ and families")
    market = get_city_market_info("Bengaluru Urban, Karnataka")
    slot = {
        "scheduled_date": "2027-01-10",
        "target_city": market["city_name"],
        "post_type": "product_spotlight",
        "is_festival": False,
        "festival_name": "",
    }
    plan = autofill_plan_from_client(meta, slot, ["SS401_shot_01.jpg"], market)
    assert "Seniors (55+)" in plan.target_age_brackets
    assert plan.senior_readability_mode is True
    assert "SENIOR READABILITY MODE (55+)" in plan.master_prompt
    assert INDIAN_CULTURAL_GUARDRAIL in plan.master_prompt
    assert "western models" in plan.negative_prompt


# ---------------------------------------------------------------------------
# 5. All 8 Mini Sub-Wizards + Hands-Free Auto-Fill + Cultural Guardrail
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("post_type", list(SUB_WIZARD_REQUIRED_KEYS.keys()))
def test_all_eight_mini_sub_wizards_and_guardrail(post_type: str) -> None:
    meta = _sample_meta()
    market = get_city_market_info("Mumbai (MMR), Maharashtra")
    slot = {
        "scheduled_date": "2027-01-14",
        "target_city": market["city_name"],
        "post_type": post_type,
        "is_festival": post_type == "festival_greeting",
        "festival_name": "Makar Sankranti / Pongal" if post_type == "festival_greeting" else "",
    }
    plan = autofill_plan_from_client(meta, slot, ["SS401_shot_01.jpg"], market)
    assert plan.post_type == post_type
    for key in SUB_WIZARD_REQUIRED_KEYS[post_type]:
        assert plan.sub_wizard_params.get(key)

    master, neg = synthesize_master_prompt(meta, plan, market)
    assert INDIAN_CULTURAL_GUARDRAIL in master
    assert neg == LOCKED_NEGATIVE_PROMPT


# ---------------------------------------------------------------------------
# 6. End-to-End Planner API, UI, READY_FOR_PHOTOGRAPHY & Staging Export
# ---------------------------------------------------------------------------


def test_planner_end_to_end_api_ui_and_approval(tmp_path: Path) -> None:
    cfg = StudioConfig(
        workspace_root=tmp_path / "SureSalez_Studio_V2",
        stability_cycles=2,
        stability_interval_sec=0.01,
        enable_watcher=False,
    )
    app = create_app(cfg)

    with TestClient(app) as client:
        # Onboard client via webhook + add shot + advance through Sprint 1 & 2
        resp = client.post("/api/webhook/intake", json=_sample_meta("SS401"))
        assert resp.status_code == 201
        meta_path = Path(resp.json()["meta_path"])
        _make_photo(meta_path.parent / "Batch_01" / "SS401_shot_01.jpg")
        assert client.post("/api/scan").status_code == 200
        assert client.post("/api/pipeline/start/SS401").status_code == 200
        assert client.post("/api/preflight/SS401/approve").status_code == 200

        # Dashboard shows Open Calendar & Wizard button
        dash = client.get("/")
        assert dash.status_code == 200
        assert "Open Calendar &amp; Wizard" in dash.text or "Open Calendar & Wizard" in dash.text

        # Markets API
        mkts = client.get("/api/markets")
        assert mkts.status_code == 200
        assert "Pune & PCMC, Maharashtra" in mkts.json()["cities"]

        # Generate 30-day calendar
        gen = client.post(
            "/api/planner/SS401/calendar/generate",
            json={
                "target_city": "Hyderabad & Secunderabad, Telangana",
                "start_date": "2026-12-30",
                "plan_duration": "30_days",
                "posts_per_month": 8,
            },
        )
        assert gen.status_code == 200, gen.text
        gen_data = gen.json()
        assert gen_data["slot_count"] >= 8
        assert gen_data["festival_count"] >= 3
        first_slot = gen_data["slots"][0]
        slot_id = first_slot["slot_id"]

        # Planner UI renders cleanly
        ui = client.get("/planner/SS401")
        assert ui.status_code == 200
        assert "5-Step Pre-Production Wizard" in ui.text
        assert "Editable Master Prompt Synthesis" in ui.text

        # Save edited slot plan
        spec = gen_data["plans"][slot_id]
        plan_payload = dict(spec["plan"])
        plan_payload["master_prompt"] = spec["master_prompt"] + " Extra custom polish."
        save_resp = client.post(
            f"/api/planner/SS401/slots/{slot_id}/save",
            json=plan_payload,
        )
        assert save_resp.status_code == 200, save_resp.text
        assert "Extra custom polish." in save_resp.json()["spec"]["master_prompt"]

        # Approve planning -> READY_FOR_PHOTOGRAPHY + stage2_planning_spec.json
        appr = client.post("/api/planner/SS401/approve")
        assert appr.status_code == 200, appr.text
        appr_data = appr.json()
        assert appr_data["status"] == "READY_FOR_PHOTOGRAPHY"
        spec_file = Path(appr_data["spec_path"])
        assert spec_file.exists()
        assert spec_file.name == "stage2_planning_spec.json"
        assert str(cfg.staging_dir) in str(spec_file)
        saved_json = json.loads(spec_file.read_text(encoding="utf-8"))
        assert saved_json["calendar_slot_count"] == gen_data["slot_count"]
