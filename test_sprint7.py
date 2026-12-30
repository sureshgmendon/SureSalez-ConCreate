"""Comprehensive Sprint 7 pytest suite for SureSalez ConCreate."""

from __future__ import annotations

from collections import Counter
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from badge_catalog import BADGE_FAMILIES, BADGE_STYLES, get_badge_catalog_payload
from badge_studio_engine import (
    default_canvas_layers,
    render_badge_studio_posters,
    select_smart_badge_for_slot,
    validate_badge_family_lock,
)
from config import StudioConfig
from design_engine import generate_client_palette
from main import create_app
from schemas import (
    BadgeMicroStyle,
    BadgeStudioSpec,
    CanvasLayerObject,
    DesignStudioSpec,
    FontPairSpec,
    TypographyMicroStyle,
)
from state_store import StateStore


def _sample_meta(client_id: str = "SS801") -> dict[str, Any]:
    return {
        "client_id": client_id,
        "business_name": "Royal Gold Atelier",
        "slug": "royal-gold-atelier",
        "physical_address": "10 MG Road, Bengaluru",
        "whatsapp_number": "+919876543216",
        "instagram": "@royalgoldatelier",
        "operator_location": "Bengaluru",
        "target_market": {
            "city": "Bengaluru",
            "locality": "mg-road",
            "state": "Karnataka",
            "applied_festival_calendar": "Karnataka_2027",
        },
        "business_category": "Luxury Jewellery",
        "product_types": ["Gold Necklace"],
        "catalog_items": [
            {"name": "Heritage Kasu Mala", "material": "22K Gold", "category": "Jewelry"}
        ],
        "target_audience": {
            "demographics": "Bridal & festive shoppers",
            "buying_preferences": "Hallmark gold and ornate festive designs",
        },
        "offer_type": "flat_off",
        "offer_headline": "Festive Gold Gala",
        "offer_value": "Rs. 600 OFF",
        "seasonal_discounts": [
            {"season": "Diwali", "label": "Gold Fest", "offer_value": "Zero Making"}
        ],
        "brand_colors": {
            "primary_hex": "#7C2D12",
            "secondary_hex": "#0F172A",
            "accent_hex": "#D4AF37",
        },
    }


def _make_design_spec(layout_id: str = "corner_ribbon_offer") -> DesignStudioSpec:
    return DesignStudioSpec(
        slot_id=1,
        layout_id=layout_id,
        aspect_ratios=["4:5", "9:16", "1:1"],
        font_pair=FontPairSpec(
            headline_mood="luxury_royal_serif",
            headline_font="Playfair Display",
            body_font="Inter",
        ),
        palette=generate_client_palette(
            primary_hex="#7C2D12",
            post_type="festival_greeting",
            mood_id="rich_festive_jewel",
            is_festival_slot=True,
        ),
        headline_text="Festive Gold Gala",
        subtext="Handcrafted 22K temple jewellery collection",
        offer_badge_text="Rs. 600 OFF",
        whatsapp_footer_text="WhatsApp +919876543216",
    )


def _make_src(path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", (600, 750), (90, 30, 30)).save(path, format="PNG")
    return path


# ---------------------------------------------------------------------------
# 1. Exactly 30 Badge Styles Across 6 Families (5 Each) + SVG Thumbnails
# ---------------------------------------------------------------------------


def test_badge_catalog_thirty_styles_six_families() -> None:
    assert len(BADGE_FAMILIES) == 6
    assert len(BADGE_STYLES) == 30
    counts = Counter(b["family_id"] for b in BADGE_STYLES)
    assert all(c == 5 for c in counts.values())

    cat = get_badge_catalog_payload()
    assert cat["total_styles"] == 30
    assert cat["family_count"] == 6
    assert all(s["thumbnail_url"].startswith("data:image/svg+xml;base64,") for s in cat["styles"])


# ---------------------------------------------------------------------------
# 2. Smart Family Lock & 12-Month Anti-Repeat Rotation
# ---------------------------------------------------------------------------


def test_smart_family_lock_and_rotation(tmp_path: Path) -> None:
    # Sharp zigzag starburst is strictly sale_offer_combo, not festival_greeting jewelry
    with pytest.raises(ValueError):
        validate_badge_family_lock(
            "sharp_zigzag_starburst", "jewelry_luxury", "festival_greeting", "hands_free"
        )

    # Allowed explicitly in designer_mode
    validate_badge_family_lock(
        "sharp_zigzag_starburst", "jewelry_luxury", "festival_greeting", "designer_mode"
    )

    store = StateStore(tmp_path / "badge.db")
    store.upsert_client("SS801", "20261231_SS801_gold_blr")
    seen: list[str] = []
    for idx in range(1, 5):
        chosen = select_smart_badge_for_slot(
            client_id="SS801",
            product_family="jewelry_luxury",
            post_type="festival_greeting",
            state_store=store,
        )
        seen.append(chosen["badge_id"])
        store.record_badge_usage(
            client_id="SS801",
            slot_id=idx,
            badge_id=chosen["badge_id"],
            family_id=chosen["family_id"],
        )
    assert len(set(seen)) == 4


# ---------------------------------------------------------------------------
# 3. No Double-Badge Rule & Zero-Overlap Geometry on Layouts 5 & 8
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("layout_id", ["corner_ribbon_offer", "badge_spotlight"])
def test_no_double_badge_and_zero_overlap(tmp_path: Path, layout_id: str) -> None:
    src = _make_src(tmp_path / "src.png")
    design = _make_design_spec(layout_id=layout_id)
    badge = BadgeStudioSpec(
        slot_id=1,
        selected_badge_id="scalloped_gold_stamp",
        badge_visible=True,
        replaces_layout_default_badge=True,
        layers=default_canvas_layers(design, "scalloped_gold_stamp", BadgeMicroStyle()),
    )
    res = render_badge_studio_posters(
        design_spec=design,
        badge_spec=badge,
        source_image_path=src,
        out_dir=tmp_path / layout_id,
        file_prefix="chk",
    )
    for aspect in ("4:5", "9:16", "1:1"):
        assert res[aspect]["double_badge_prevented"] is True
        assert res[aspect]["active_badge_count"] == 1
        assert res[aspect]["badge_clear_of_product_and_logo"] is True


# ---------------------------------------------------------------------------
# 4. Canva-Grade Micro-Controls & Z-Order Layer Injection
# ---------------------------------------------------------------------------


def test_micro_controls_and_layer_injection(tmp_path: Path) -> None:
    src = _make_src(tmp_path / "src.png")
    design = _make_design_spec()
    layers = default_canvas_layers(design, "frosted_glass_pill", BadgeMicroStyle())
    layers.append(
        CanvasLayerObject(
            layer_id="lyr_dec_1",
            layer_type="decorative_tag",
            label="Limited Edition",
            visible=True,
            z_index=60,
            x_pct=18.0,
            y_pct=22.0,
            text_content="LIMITED",
        )
    )
    layers.append(
        CanvasLayerObject(
            layer_id="lyr_line_1",
            layer_type="accent_line",
            label="Gold Accent Line",
            visible=True,
            z_index=55,
            x_pct=50.0,
            y_pct=78.0,
        )
    )
    badge = BadgeStudioSpec(
        slot_id=1,
        automation_mode="designer_mode",
        selected_badge_id="frosted_glass_pill",
        badge_micro=BadgeMicroStyle(
            fill_style="frosted_glass",
            stroke_weight_px=3,
            corner_radius_px=24,
            tilt_angle_deg=-8.0,
            scale_factor=1.1,
            outer_glow_intensity=45,
            opacity=90,
        ),
        headline_typography=TypographyMicroStyle(
            letter_spacing_px=2.0,
            curved_arc_deg=18.0,
            outline_stroke_px=1,
            foil_finish="gold_foil",
            bg_box_highlight=True,
        ),
        layers=layers,
        logo_locked=True,
    )
    res = render_badge_studio_posters(
        design_spec=design,
        badge_spec=badge,
        source_image_path=src,
        out_dir=tmp_path / "micro",
        file_prefix="micro",
    )
    assert res["4:5"]["logo_size_px"] == 110
    assert Path(res["4:5"]["output_path"]).exists()
    assert Path(res["9:16"]["output_path"]).exists()
    assert Path(res["1:1"]["output_path"]).exists()


# ---------------------------------------------------------------------------
# 5 & 6. Branching History Timeline, FastAPI UI/API & READY_FOR_UNIQUENESS_GATE
# ---------------------------------------------------------------------------


def test_badge_studio_branching_history_and_approval(tmp_path: Path) -> None:
    cfg = StudioConfig(
        workspace_root=tmp_path / "SureSalez_Studio_V2",
        stability_cycles=2,
        stability_interval_sec=0.01,
        enable_watcher=False,
    )
    app = create_app(cfg)

    with TestClient(app) as client:
        # Advance through Sprints 1 -> 6
        resp = client.post("/api/webhook/intake", json=_sample_meta("SS801"))
        assert resp.status_code == 201
        meta_path = Path(resp.json()["meta_path"])
        _make_src(meta_path.parent / "Batch_01" / "SS801_shot_01.jpg")
        assert client.post("/api/scan").status_code == 200
        assert client.post("/api/pipeline/start/SS801").status_code == 200
        assert client.post("/api/preflight/SS801/approve").status_code == 200

        cal = client.post(
            "/api/planner/SS801/calendar/generate",
            json={
                "target_city": "Bengaluru Urban, Karnataka",
                "start_date": "2026-12-30",
                "plan_duration": "30_days",
                "posts_per_month": 8,
            },
        )
        slot_id = cal.json()["slots"][0]["slot_id"]
        assert client.post("/api/planner/SS801/approve").status_code == 200
        assert client.post(f"/api/photography/SS801/slots/{slot_id}/autofill").status_code == 200
        assert client.post("/api/photography/SS801/approve").status_code == 200
        cam_spec = client.get(f"/api/camera-studio/SS801/slots/{slot_id}").json()["spec"]
        assert client.post(f"/api/camera-studio/SS801/slots/{slot_id}/apply", json=cam_spec).status_code == 200
        assert client.post("/api/camera-studio/SS801/approve").status_code == 200
        des_spec = client.post(f"/api/design/SS801/slots/{slot_id}/autofill").json()["spec"]
        assert client.post(f"/api/design/SS801/slots/{slot_id}/render", json=des_spec).status_code == 200
        assert client.post("/api/design/SS801/approve").status_code == 200

        # Dashboard shows Open Badge & Layer Studio
        dash = client.get("/")
        assert dash.status_code == 200
        assert "Open Badge &amp; Layer Studio" in dash.text

        # Badge Studio UI renders cleanly
        ui = client.get("/badge-studio/SS801")
        assert ui.status_code == 200
        assert "30-Style Badge Library" in ui.text

        # Snapshot A
        slot_data = client.get(f"/api/badge-studio/SS801/slots/{slot_id}").json()
        spec_a = dict(slot_data["spec"])
        spec_a["automation_mode"] = "designer_mode"
        spec_a["selected_badge_id"] = "scalloped_gold_stamp"
        r_a = client.post(f"/api/badge-studio/SS801/slots/{slot_id}/render", json=spec_a)
        assert r_a.status_code == 200, r_a.text
        snap_a = r_a.json()["snapshot"]["snapshot_id"]

        # Snapshot B (child of A)
        spec_b = dict(spec_a)
        spec_b["parent_snapshot_id"] = snap_a
        spec_b["selected_badge_id"] = "wax_heritage_seal"
        r_b = client.post(f"/api/badge-studio/SS801/slots/{slot_id}/render", json=spec_b)
        assert r_b.status_code == 200
        snap_b = r_b.json()["snapshot"]["snapshot_id"]
        assert r_b.json()["snapshot"]["parent_snapshot_id"] == snap_a

        # Restore Snapshot A, then render Snapshot C -> creates branch off A!
        rest = client.post(f"/api/badge-studio/SS801/slots/{slot_id}/history/{snap_a}/restore")
        assert rest.status_code == 200
        spec_c = dict(rest.json()["spec"])
        spec_c["selected_badge_id"] = "dotted_luxury_coin"
        r_c = client.post(f"/api/badge-studio/SS801/slots/{slot_id}/render", json=spec_c)
        assert r_c.status_code == 200
        snap_c = r_c.json()["snapshot"]
        assert snap_c["parent_snapshot_id"] == snap_a
        assert snap_c["branch_name"].startswith("branch_")

        # All 3 snapshots remain intact in history
        hist = client.get(f"/api/badge-studio/SS801/slots/{slot_id}/history").json()["snapshots"]
        assert {s["snapshot_id"] for s in hist} == {snap_a, snap_b, snap_c["snapshot_id"]}

        # Approve transitions to READY_FOR_UNIQUENESS_GATE & exports stage4_badge_studio_spec.json
        appr = client.post("/api/badge-studio/SS801/approve")
        assert appr.status_code == 200, appr.text
        assert appr.json()["status"] == "READY_FOR_UNIQUENESS_GATE"
        assert Path(appr.json()["spec_path"]).exists()
