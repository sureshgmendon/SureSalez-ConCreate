"""Comprehensive Sprint 4 pytest suite for SureSalez ConCreate."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from config import StudioConfig
from main import create_app
from photography_catalog import (
    CAMERA_ANGLES,
    FROZEN_SCENE_KITS,
    LIGHTING_STYLES,
    UNBREAKABLE_CAMERA_RULES,
)
from photography_engine import (
    autofill_photography_spec,
    compile_photography_prompt,
    get_compatible_lighting_styles,
    get_or_generate_scene_kit,
    match_family_and_environment,
    validate_kit_never_mix,
)
from schemas import PropPlacement, SceneLayersSpec
from state_store import StateStore


def _sample_meta(client_id: str = "SS501", product_type: str = "Sports Shoes") -> dict[str, Any]:
    return {
        "client_id": client_id,
        "business_name": "StrideX Footwear",
        "slug": "stridex-footwear",
        "physical_address": "15 Linking Road, Bandra, Mumbai",
        "whatsapp_number": "+919876543213",
        "instagram": "@stridexindia",
        "operator_location": "Mumbai",
        "target_market": {
            "city": "Mumbai",
            "locality": "bandra",
            "state": "Maharashtra",
            "applied_festival_calendar": "Maharashtra_2027",
        },
        "business_category": "Footwear & Sports",
        "product_types": [product_type],
        "catalog_items": [
            {"name": "Velocity Runner Pro", "material": "Mesh & Rubber", "category": product_type}
        ],
        "target_audience": {
            "demographics": "Young adults 18-34, fitness enthusiasts",
            "buying_preferences": "Lightweight cushioning and modern street style",
        },
        "offer_type": "percentage_off",
        "offer_headline": "Season Kickoff Sale",
        "offer_value": "30% OFF",
        "seasonal_discounts": [
            {"season": "New Year", "label": "Run 2027", "offer_value": "Extra 10% OFF"}
        ],
        "brand_colors": {
            "primary_hex": "#0F172A",
            "secondary_hex": "#DC2626",
            "accent_hex": "#F59E0B",
        },
    }


def _make_photo(path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", (600, 600), (30, 60, 120)).save(path, format="JPEG", quality=92)
    return path


# ---------------------------------------------------------------------------
# 1. Frozen Catalog: 16 Lighting Styles, 6 Angles & 10x10x10 Reference Kits
# ---------------------------------------------------------------------------


def test_frozen_catalog_16_lights_6_angles_and_kits() -> None:
    assert len(LIGHTING_STYLES) == 16
    indoor = [s for s in LIGHTING_STYLES if s["environment"] == "indoor"]
    outdoor = [s for s in LIGHTING_STYLES if s["environment"] == "outdoor"]
    assert len(indoor) == 8
    assert len(outdoor) == 8
    assert len(CAMERA_ANGLES) == 6

    for kit_id in ("footwear_sports", "jewelry_luxury", "fashion_apparel", "home_decor", "food_bakery"):
        kit = FROZEN_SCENE_KITS[kit_id]
        assert len(kit["surfaces"]) == 10
        assert len(kit["foregrounds"]) == 10
        assert len(kit["backgrounds"]) == 10

    # Spot-check verbatim Frozen Kit A & B anchors
    assert "Red synthetic running track surface" in FROZEN_SCENE_KITS["footwear_sports"]["surfaces"]
    assert "Fine dust cloud" in FROZEN_SCENE_KITS["footwear_sports"]["foregrounds"]
    assert "Dark studio spotlight wall" in FROZEN_SCENE_KITS["footwear_sports"]["backgrounds"]

    assert "Polished white marble plinth" in FROZEN_SCENE_KITS["jewelry_luxury"]["surfaces"]
    assert "Soft jasmine buds" in FROZEN_SCENE_KITS["jewelry_luxury"]["foregrounds"]
    assert "Carved white marble arch" in FROZEN_SCENE_KITS["jewelry_luxury"]["backgrounds"]


# ---------------------------------------------------------------------------
# 2. Automatic Setting Matcher & Material-Compatible Lighting
# ---------------------------------------------------------------------------


def test_setting_matcher_and_compatible_lighting() -> None:
    fam_shoe, env_shoe = match_family_and_environment("Sports Shoes", "Mesh & Rubber")
    assert fam_shoe == "footwear_sports"
    assert env_shoe == "outdoor"

    fam_jewel, env_jewel = match_family_and_environment("Gold Necklace", "22K Gold")
    assert fam_jewel == "jewelry_luxury"
    assert env_jewel == "indoor"

    # Delicate jewelry must never be paired with Dark Moody Clouds (#14)
    jewel_outdoor = get_compatible_lighting_styles("jewelry_luxury", environment="outdoor")
    assert all(s["id"] != 14 for s in jewel_outdoor)


# ---------------------------------------------------------------------------
# 3. Monthly Anti-Repeat Rotation Across Consecutive Slots
# ---------------------------------------------------------------------------


def test_monthly_anti_repeat_rotation(tmp_path: Path) -> None:
    store = StateStore(tmp_path / "rot.db")
    store.upsert_client("SS501", "20261231_SS501_stridex_bandra")

    seen_lights: list[int] = []
    seen_surfaces: list[str] = []
    for idx in range(1, 5):
        spec = autofill_photography_spec(
            client_id="SS501",
            slot_id=idx,
            product_type="Sports Shoes",
            product_material="Mesh",
            subject_shot="SS501_shot_01.jpg",
            stage2_master_prompt="Stage 2 base prompt.",
            state_store=store,
        )
        seen_lights.append(spec.lighting_style_id)
        seen_surfaces.append(spec.scene_layers.surface)

    # All 4 consecutive slots must rotate to distinct lighting styles and surfaces
    assert len(set(seen_lights)) == 4
    assert len(set(seen_surfaces)) == 4


# ---------------------------------------------------------------------------
# 4. Strict "Never Mix" Enforcement vs Explicit Designer Override
# ---------------------------------------------------------------------------


def test_strict_never_mix_enforcement() -> None:
    shoe_kit = FROZEN_SCENE_KITS["footwear_sports"]

    # Cross-family jewelry prop on sports shoes MUST fail in hands_free mode
    bad_layers = SceneLayersSpec(
        surface="Red synthetic running track surface",
        subject_shot="SS501_shot_01.jpg",
        background="Red running track",
        foreground="Soft jasmine buds",
        prop_placements=[
            PropPlacement(prop_name="Peacock feather", depth="beside", anchor="bottom")
        ],
    )
    with pytest.raises(ValueError):
        validate_kit_never_mix(shoe_kit, bad_layers, "hands_free")

    # Explicit designer_override allows custom prop when flagged
    override_layers = SceneLayersSpec(
        surface="Red synthetic running track surface",
        subject_shot="SS501_shot_01.jpg",
        background="Red running track",
        foreground="Fine dust cloud",
        prop_placements=[
            PropPlacement(
                prop_name="Peacock feather",
                depth="behind",
                anchor="left",
                is_custom_override=True,
            )
        ],
    )
    validate_kit_never_mix(shoe_kit, override_layers, "designer_override")


# ---------------------------------------------------------------------------
# 5. Dynamic Auto-Kit Generator for Unfamiliar Products
# ---------------------------------------------------------------------------


def test_dynamic_auto_kit_generator_for_unfamiliar_product(tmp_path: Path) -> None:
    store = StateStore(tmp_path / "autokit.db")
    kit = get_or_generate_scene_kit("Ayurvedic Herbal Oil", "Glass Bottle", state_store=store)
    assert kit["kit_source"] == "auto_generated_kit"
    assert len(kit["surfaces"]) == 10
    assert len(kit["foregrounds"]) == 10
    assert len(kit["backgrounds"]) == 10

    # Persisted in SQLite and reused on next call
    kit_again = get_or_generate_scene_kit("Ayurvedic Herbal Oil", "Glass Bottle", state_store=store)
    assert kit_again["family_id"] == kit["family_id"]
    assert kit_again["surfaces"] == kit["surfaces"]


# ---------------------------------------------------------------------------
# 6. Unbreakable Rules, End-to-End FastAPI Studio & READY_FOR_CAMERA_STUDIO
# ---------------------------------------------------------------------------


def test_photography_studio_api_ui_and_approval(tmp_path: Path) -> None:
    cfg = StudioConfig(
        workspace_root=tmp_path / "SureSalez_Studio_V2",
        stability_cycles=2,
        stability_interval_sec=0.01,
        enable_watcher=False,
    )
    app = create_app(cfg)

    with TestClient(app) as client:
        # Progress client through Sprint 1 -> 2 -> 3
        resp = client.post("/api/webhook/intake", json=_sample_meta("SS501"))
        assert resp.status_code == 201
        meta_path = Path(resp.json()["meta_path"])
        _make_photo(meta_path.parent / "Batch_01" / "SS501_shot_01.jpg")
        assert client.post("/api/scan").status_code == 200
        assert client.post("/api/pipeline/start/SS501").status_code == 200
        assert client.post("/api/preflight/SS501/approve").status_code == 200

        cal = client.post(
            "/api/planner/SS501/calendar/generate",
            json={
                "target_city": "Mumbai (MMR), Maharashtra",
                "start_date": "2026-12-30",
                "plan_duration": "30_days",
                "posts_per_month": 8,
            },
        )
        assert cal.status_code == 200
        slot_id = cal.json()["slots"][0]["slot_id"]
        assert client.post("/api/planner/SS501/approve").status_code == 200

        # Dashboard shows Open Photography Studio button
        dash = client.get("/")
        assert dash.status_code == 200
        assert "Open Photography Studio" in dash.text

        # Catalog API returns 16 lights & 6 angles
        cat = client.get("/api/photography/catalog")
        assert cat.status_code == 200
        assert len(cat.json()["lighting_styles"]) == 16
        assert len(cat.json()["camera_angles"]) == 6

        # Photography Studio UI renders cleanly
        ui = client.get("/photography/SS501")
        assert ui.status_code == 200
        assert "Stage 3 Photography Production Studio" in ui.text
        assert "Unbreakable Camera Rules" in ui.text

        # Autofill slot produces valid spec with unbreakable rules in prompt
        auto = client.post(f"/api/photography/SS501/slots/{slot_id}/autofill")
        assert auto.status_code == 200, auto.text
        spec_data = auto.json()["spec"]
        assert spec_data["product_family"] == "footwear_sports"
        assert spec_data["environment"] == "outdoor"
        assert UNBREAKABLE_CAMERA_RULES[0] in spec_data["updated_master_prompt"]
        assert UNBREAKABLE_CAMERA_RULES[1] in spec_data["updated_master_prompt"]

        # Reject Never-Mix violation via save endpoint in hands_free mode
        bad_spec = json.loads(json.dumps(spec_data))
        bad_spec["scene_layers"]["foreground"] = "Soft jasmine buds"
        bad_save = client.post(f"/api/photography/SS501/slots/{slot_id}/save", json=bad_spec)
        assert bad_save.status_code == 400

        # Approve transitions to READY_FOR_CAMERA_STUDIO & writes stage3_photography_spec.json
        appr = client.post("/api/photography/SS501/approve")
        assert appr.status_code == 200, appr.text
        appr_data = appr.json()
        assert appr_data["status"] == "READY_FOR_CAMERA_STUDIO"
        spec_file = Path(appr_data["spec_path"])
        assert spec_file.exists()
        assert spec_file.name == "stage3_photography_spec.json"
        assert str(cfg.staging_dir) in str(spec_file)
