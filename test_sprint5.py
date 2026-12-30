"""Comprehensive Sprint 5 pytest suite for SureSalez ConCreate."""

from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Any

import numpy as np
import pytest
from fastapi.testclient import TestClient
from PIL import Image, ImageDraw
from pydantic import ValidationError

from camera_studio_engine import (
    dice_refresh_node,
    generate_background_candidates,
    render_grounded_composite,
)
from config import StudioConfig
from main import create_app
from scene_presets_catalog import (
    COLOR_MOOD_LUTS,
    SCENE_PRESETS,
    get_presets_catalog_payload,
)
from schemas import CameraSliders, CameraStudioSpec, ShadowConfig
from watcher import compute_sha256


def _sample_meta(client_id: str = "SS601") -> dict[str, Any]:
    return {
        "client_id": client_id,
        "business_name": "Nizam Royal Jewels",
        "slug": "nizam-royal-jewels",
        "physical_address": "12 Banjara Hills, Hyderabad",
        "whatsapp_number": "+919876543214",
        "instagram": "@nizamroyaljewels",
        "operator_location": "Hyderabad",
        "target_market": {
            "city": "Hyderabad",
            "locality": "banjara-hills",
            "state": "Telangana",
            "applied_festival_calendar": "Telangana_2027",
        },
        "business_category": "Gold & Diamond Jewellery",
        "product_types": ["Necklaces", "Jhumkas"],
        "catalog_items": [
            {"name": "Kundan Bridal Choker", "material": "22K Gold", "category": "Jewelry"}
        ],
        "target_audience": {
            "demographics": "Bridal shoppers & families",
            "buying_preferences": "Heritage royal design",
        },
        "offer_type": "flat_off",
        "offer_headline": "Royal Bridal Showcase",
        "offer_value": "Rs. 750 OFF per gram",
        "seasonal_discounts": [
            {"season": "Diwali", "label": "Festive Gold", "offer_value": "Zero Making Charge"}
        ],
        "brand_colors": {
            "primary_hex": "#064E3B",
            "secondary_hex": "#0F172A",
            "accent_hex": "#F59E0B",
        },
    }


def _make_product_cutout(path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    img = Image.new("RGBA", (400, 400), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    draw.ellipse([80, 80, 320, 320], fill=(210, 160, 40, 255))
    img.save(path, format="PNG")
    return path


# ---------------------------------------------------------------------------
# 1. Visual Scene Gallery (28 Presets >= 27) & 6 Color Mood LUTs
# ---------------------------------------------------------------------------


def test_presets_gallery_and_luts() -> None:
    assert len(SCENE_PRESETS) >= 27
    preset_ids = [p["preset_id"] for p in SCENE_PRESETS]
    assert len(set(preset_ids)) == len(SCENE_PRESETS)

    expected_luts = {
        "warm_indian_golden_hour",
        "warm_commercial_pop",
        "crisp_daylight_studio",
        "cool_modern_indigo",
        "vintage_warmth",
        "muted_minimalist_earthy",
    }
    assert set(COLOR_MOOD_LUTS.keys()) == expected_luts

    payload = get_presets_catalog_payload()
    assert payload["preset_count"] == len(SCENE_PRESETS)
    assert all(p["thumbnail_url"].startswith("data:image/svg+xml;base64,") for p in payload["presets"])


# ---------------------------------------------------------------------------
# 2. Strict Pydantic v2 Validation for CameraSliders, ShadowConfig & Spec
# ---------------------------------------------------------------------------


def test_strict_camera_sliders_and_shadow_config() -> None:
    cam = CameraSliders(
        zoom=50,
        pan_x=-25,
        pan_y=15,
        rotation_tilt=-10,
        aperture_dof=40,
        lighting_direction=75,
        lens_type="85mm_portrait",
        camera_angle="slight_high_angle",
    )
    assert cam.zoom == 50

    # Out-of-bounds sliders (-101 or +101) rejected
    with pytest.raises(ValidationError):
        CameraSliders(zoom=101)
    with pytest.raises(ValidationError):
        CameraSliders(pan_x=-101)
    with pytest.raises(ValidationError):
        CameraSliders(lighting_direction=120)
    with pytest.raises(ValidationError):
        CameraSliders(extra_slider=10)  # type: ignore[call-arg]

    shd = ShadowConfig(mode="ai_shadow_upgrade", grounding_intensity=85)
    assert shd.mode == "ai_shadow_upgrade"

    spec = CameraStudioSpec(
        slot_id=1,
        selected_preset_id="lux_white_marble_arch",
        color_mood="warm_indian_golden_hour",
        background_prompt="White marble arch",
        foreground_prompt="Crystal sparkle",
        headline_draft="Festive Sale",
        caption_draft="Visit us today",
        camera=cam,
        shadow=shd,
    )
    assert spec.commit_count == 0


# ---------------------------------------------------------------------------
# 3. Side-by-Side Candidate Picker Generates 3 Distinct 4:5 PNGs
# ---------------------------------------------------------------------------


def test_candidate_variation_picker_generates_three_distinct_pngs(tmp_path: Path) -> None:
    candidates = generate_background_candidates(
        staging_client_dir=tmp_path / "staging",
        slot_id="slot_001",
        preset_id="lux_emerald_velvet_niche",
        color_mood="warm_commercial_pop",
        count=3,
        size=(540, 675),
    )
    assert len(candidates) == 3
    hashes = []
    for c in candidates:
        p = Path(c["path"])
        assert p.exists()
        with Image.open(p) as img:
            assert img.size == (540, 675)
        hashes.append(hashlib.sha256(p.read_bytes()).hexdigest())
    assert len(set(hashes)) == 3, "All 3 candidate variations must be visually distinct"


# ---------------------------------------------------------------------------
# 4. Node-Level Dice Refresh Refreshes Only Targeted Node
# ---------------------------------------------------------------------------


def test_node_dice_refresh_updates_only_requested_node() -> None:
    new_h = dice_refresh_node(
        node_type="headline",
        current_value="Old Headline",
        seed_offset=1,
        business_name="Nizam Royal Jewels",
        product_name="Kundan Bridal Choker",
        offer_value="Rs. 750 OFF",
        target_city="Hyderabad & Secunderabad, Telangana",
    )
    assert new_h != "Old Headline"
    assert len(new_h) > 5

    new_bg = dice_refresh_node(
        node_type="background",
        current_value="Old BG",
        seed_offset=2,
        business_name="Nizam Royal Jewels",
        product_name="Kundan Bridal Choker",
        offer_value="Rs. 750 OFF",
        target_city="Hyderabad & Secunderabad, Telangana",
    )
    assert new_bg != "Old BG"


# ---------------------------------------------------------------------------
# 5. Hybrid Grounding Engine: programmatic_ao & ai_shadow_upgrade
# ---------------------------------------------------------------------------


def test_hybrid_grounding_both_modes(tmp_path: Path) -> None:
    cands = generate_background_candidates(
        staging_client_dir=tmp_path / "staging",
        slot_id="slot_g",
        preset_id="lux_white_marble_arch",
        color_mood="warm_indian_golden_hour",
        count=2,
    )
    bg_path = Path(cands[0]["path"])
    cutout_path = _make_product_cutout(tmp_path / "prod.png")

    ao_out = render_grounded_composite(
        backdrop_path=bg_path,
        product_cutout_path=cutout_path,
        output_path=tmp_path / "ao.png",
        color_mood="warm_indian_golden_hour",
        camera=CameraSliders(zoom=10, lighting_direction=40, aperture_dof=30),
        shadow=ShadowConfig(mode="programmatic_ao", grounding_intensity=80),
    )
    ai_out = render_grounded_composite(
        backdrop_path=bg_path,
        product_cutout_path=cutout_path,
        output_path=tmp_path / "ai.png",
        color_mood="warm_indian_golden_hour",
        camera=CameraSliders(zoom=10, lighting_direction=40, aperture_dof=30),
        shadow=ShadowConfig(mode="ai_shadow_upgrade", grounding_intensity=80, surface_reflection=45),
    )

    with Image.open(ao_out) as ao_img, Image.open(ai_out) as ai_img:
        assert ao_img.size == (1080, 1350)
        assert ai_img.size == (1080, 1350)
        # AI shadow upgrade adds subtle floor reflection -> pixels differ cleanly
        assert not np.array_equal(np.asarray(ao_img), np.asarray(ai_img))


# ---------------------------------------------------------------------------
# 6. Cost-Safe Apply Gate, End-to-End API/UI & READY_FOR_DESIGN_STUDIO
# ---------------------------------------------------------------------------


def test_camera_studio_cost_safe_gate_and_approval(tmp_path: Path) -> None:
    cfg = StudioConfig(
        workspace_root=tmp_path / "SureSalez_Studio_V2",
        stability_cycles=2,
        stability_interval_sec=0.01,
        enable_watcher=False,
    )
    app = create_app(cfg)

    with TestClient(app) as client:
        # Progress client through Sprints 1 -> 2 -> 3 -> 4
        resp = client.post("/api/webhook/intake", json=_sample_meta("SS601"))
        assert resp.status_code == 201
        meta_path = Path(resp.json()["meta_path"])
        shot_in = meta_path.parent / "Batch_01" / "SS601_shot_01.jpg"
        shot_in.parent.mkdir(parents=True, exist_ok=True)
        Image.new("RGB", (600, 600), (200, 160, 50)).save(shot_in, format="JPEG")
        in_hash = compute_sha256(shot_in)

        assert client.post("/api/scan").status_code == 200
        assert client.post("/api/pipeline/start/SS601").status_code == 200
        assert client.post("/api/preflight/SS601/approve").status_code == 200

        cal = client.post(
            "/api/planner/SS601/calendar/generate",
            json={
                "target_city": "Hyderabad & Secunderabad, Telangana",
                "start_date": "2026-12-30",
                "plan_duration": "30_days",
                "posts_per_month": 8,
            },
        )
        assert cal.status_code == 200
        slot_id = cal.json()["slots"][0]["slot_id"]
        assert client.post("/api/planner/SS601/approve").status_code == 200
        assert client.post(f"/api/photography/SS601/slots/{slot_id}/autofill").status_code == 200
        assert client.post("/api/photography/SS601/approve").status_code == 200

        # Dashboard shows Open Live Camera Studio
        dash = client.get("/")
        assert dash.status_code == 200
        assert "Open Live Camera Studio" in dash.text

        # Reading presets and opening studio must NOT increment commit_count (cost-safe!)
        assert client.get("/api/camera-studio/presets").status_code == 200
        ui = client.get("/camera-studio/SS601")
        assert ui.status_code == 200
        assert "Local Preview Only" in ui.text

        slot_get = client.get(f"/api/camera-studio/SS601/slots/{slot_id}")
        assert slot_get.status_code == 200
        assert slot_get.json()["commit_count"] == 0
        assert slot_get.json()["committed_url"] is None

        # Dice refresh modifies ONLY caption_draft
        spec_before = slot_get.json()["spec"]
        dr = client.post(
            f"/api/camera-studio/SS601/slots/{slot_id}/dice-refresh",
            json={
                "slot_id": slot_id,
                "node_type": "caption",
                "current_value": spec_before["caption_draft"],
                "seed_offset": 3,
            },
        )
        assert dr.status_code == 200
        spec_after = dr.json()["spec"]
        assert spec_after["caption_draft"] != spec_before["caption_draft"]
        assert spec_after["headline_draft"] == spec_before["headline_draft"]
        assert spec_after["background_prompt"] == spec_before["background_prompt"]

        # Generate 3 candidates
        c_resp = client.post(
            f"/api/camera-studio/SS601/slots/{slot_id}/candidates",
            json={
                "slot_id": slot_id,
                "preset_id": spec_after["selected_preset_id"],
                "color_mood": spec_after["color_mood"],
                "background_prompt": spec_after["background_prompt"],
                "count": 3,
            },
        )
        assert c_resp.status_code == 200
        assert len(c_resp.json()["candidates"]) == 3
        winner = c_resp.json()["candidates"][1]["candidate_id"]

        # Cost-Safe Apply Gate commits composite render and increments commit_count -> 1
        spec_after["selected_candidate_id"] = winner
        apply_resp = client.post(
            f"/api/camera-studio/SS601/slots/{slot_id}/apply",
            json=spec_after,
        )
        assert apply_resp.status_code == 200, apply_resp.text
        assert apply_resp.json()["commit_count"] == 1
        assert client.get(apply_resp.json()["committed_url"]).status_code == 200

        # Approve transitions to READY_FOR_DESIGN_STUDIO & exports stage3_camera_spec.json
        appr = client.post("/api/camera-studio/SS601/approve")
        assert appr.status_code == 200, appr.text
        assert appr.json()["status"] == "READY_FOR_DESIGN_STUDIO"
        spec_file = Path(appr.json()["spec_path"])
        assert spec_file.exists()
        assert spec_file.name == "stage3_camera_spec.json"

        # 01_Incoming untouched
        assert compute_sha256(shot_in) == in_hash
