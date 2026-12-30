"""Comprehensive Sprint 6 pytest suite for SureSalez ConCreate."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from PIL import Image
from pydantic import ValidationError

from config import StudioConfig
from design_catalog import (
    FONT_MOODS,
    PALETTE_MOODS,
    POST_CATEGORIES,
    UNIVERSAL_LAYOUTS,
    get_design_catalog_payload,
)
from design_engine import (
    generate_client_palette,
    match_fonts_for_slot,
    pick_accessible_ink,
    select_next_palette,
    wcag_contrast_ratio,
)
from main import create_app
from poster_renderer import render_multi_aspect_posters
from schemas import DesignStudioSpec, FontPairSpec, LayerToggles, LogoBoxSpec
from state_store import StateStore


def _sample_meta(client_id: str = "SS701") -> dict[str, Any]:
    return {
        "client_id": client_id,
        "business_name": "Kanchipuram Heritage",
        "slug": "kanchipuram-heritage",
        "physical_address": "88 Cathedral Road, Chennai",
        "whatsapp_number": "+919876543215",
        "instagram": "@kanchipuramheritage",
        "operator_location": "Chennai",
        "target_market": {
            "city": "Chennai",
            "locality": "cathedral-road",
            "state": "Tamil Nadu",
            "applied_festival_calendar": "TamilNadu_2027",
        },
        "business_category": "Silk & Bridal Wear",
        "product_types": ["Kanchipuram Sarees"],
        "catalog_items": [
            {"name": "Temple Border Silk Saree", "material": "Pure Silk", "category": "Sarees"}
        ],
        "target_audience": {
            "demographics": "Women 25-60 and seniors 55+",
            "buying_preferences": "Pure zari silk and clear readable offers",
        },
        "offer_type": "percentage_off",
        "offer_headline": "Grand Silk Festival",
        "offer_value": "25% OFF",
        "seasonal_discounts": [
            {"season": "Pongal", "label": "Harvest Silk", "offer_value": "Extra 10% OFF"}
        ],
        "brand_colors": {
            "primary_hex": "#8B1E3F",
            "secondary_hex": "#1E293B",
            "accent_hex": "#F59E0B",
        },
    }


def _make_source_img(path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", (600, 750), (140, 40, 70)).save(path, format="PNG")
    return path


# ---------------------------------------------------------------------------
# 1 & 2. All 10 Layouts Across 4:5, 9:16, 1:1 + Fixed Logo Size 110x110
# ---------------------------------------------------------------------------


def test_all_ten_layouts_multi_aspect_and_locked_logo_size(tmp_path: Path) -> None:
    assert len(UNIVERSAL_LAYOUTS) == 10
    src = _make_source_img(tmp_path / "src.png")
    pal = generate_client_palette(
        primary_hex="#8B1E3F",
        post_type="product_spotlight",
        mood_id="deep_luxury_dark",
    )
    fonts = FontPairSpec(
        headline_mood="luxury_royal_serif",
        headline_font="Playfair Display",
        body_font="Inter",
    )

    for layout in UNIVERSAL_LAYOUTS:
        spec = DesignStudioSpec(
            slot_id=1,
            layout_id=layout["id"],
            aspect_ratios=["4:5", "9:16", "1:1"],
            logo_spec=LogoBoxSpec(locked_size_px=110, designer_size_override=False),
            font_pair=fonts,
            palette=pal,
            headline_text="Royal Kanchipuram Silk Edit",
            subtext="Handwoven pure mulberry silk with temple zari border",
            offer_badge_text="25% OFF",
            whatsapp_footer_text="WhatsApp +919876543215",
        )
        res = render_multi_aspect_posters(
            spec=spec,
            source_image_path=src,
            posters_dir=tmp_path / "posters" / layout["id"],
        )
        assert res["4:5"]["width"] == 1080 and res["4:5"]["height"] == 1350
        assert res["9:16"]["width"] == 1080 and res["9:16"]["height"] == 1920
        assert res["1:1"]["width"] == 1080 and res["1:1"]["height"] == 1080

        # Identical Fixed Logo Size Rule
        assert res["4:5"]["logo_size_px"] == 110
        assert res["9:16"]["logo_size_px"] == 108
        assert res["1:1"]["logo_size_px"] == 108

        # 100% Uncovered Product Guarantee
        for aspect in ("4:5", "9:16", "1:1"):
            assert res[aspect]["product_uncovered_verified"] is True
            assert Path(res[aspect]["output_path"]).exists()


# ---------------------------------------------------------------------------
# 3. 5-Mood Font System & 3 Unbreakable Safety Rules + Contrast Guard
# ---------------------------------------------------------------------------


def test_font_safety_rules_seniors_boost_and_contrast_guard() -> None:
    assert len(FONT_MOODS) == 5

    # Script font rejected for body text
    with pytest.raises(ValidationError):
        FontPairSpec(
            headline_mood="luxury_royal_serif",
            headline_font="Playfair Display",
            body_font="Great Vibes",
        )

    # Script accent tag rejected when > 3 words or multi-line
    with pytest.raises(ValidationError):
        FontPairSpec(
            headline_mood="luxury_royal_serif",
            headline_font="Playfair Display",
            body_font="Inter",
            accent_script_tag="This has way too many words",
        )

    # Script headline rejected for long headline (>4 words)
    pal = generate_client_palette(
        primary_hex="#8B1E3F", post_type="product_spotlight", mood_id="editorial_warm_cream"
    )
    with pytest.raises(ValidationError):
        DesignStudioSpec(
            slot_id=1,
            layout_id="full_photo_editorial",
            font_pair=FontPairSpec(
                headline_mood="calligraphic_script",
                headline_font="Great Vibes",
                body_font="Inter",
            ),
            palette=pal,
            headline_text="This is a very long calligraphic headline sentence",
            subtext="Valid body",
            offer_badge_text="20% OFF",
            whatsapp_footer_text="WA",
        )

    # Seniors 55+ readability boost
    sr_fonts = match_fonts_for_slot(
        product_type="Sarees",
        post_type="product_spotlight",
        target_age_brackets=["Seniors (55+)"],
    )
    assert sr_fonts.senior_readability_active is True
    assert sr_fonts.headline_font in ("Poppins", "Inter")

    # Contrast guard toggles white vs dark charcoal ink automatically
    assert pick_accessible_ink("#0B0F19") == "#FFFFFF"
    assert pick_accessible_ink("#FBF7F0") == "#1A1A1A"
    assert wcag_contrast_ratio("#FFFFFF", "#0B0F19") >= 7.0
    assert wcag_contrast_ratio("#1A1A1A", "#FBF7F0") >= 7.0


# ---------------------------------------------------------------------------
# 4. 80-Palette Color Engine, Brand Anchor Lock, Festival Shift & 1-Yr Memory
# ---------------------------------------------------------------------------


def test_eighty_palettes_brand_anchor_festival_shift_and_anti_repeat(tmp_path: Path) -> None:
    catalog = get_design_catalog_payload()
    assert catalog["total_palette_count"] == 80
    assert len(POST_CATEGORIES) == 8
    assert len(PALETTE_MOODS) == 10

    # Brand anchor strictly locked & festival color shift active
    non_fest = generate_client_palette(
        primary_hex="#8B1E3F",
        post_type="product_spotlight",
        mood_id="frosted_glass_tint",
        is_festival_slot=False,
    )
    fest = generate_client_palette(
        primary_hex="#8B1E3F",
        post_type="festival_greeting",
        mood_id="frosted_glass_tint",
        is_festival_slot=True,
    )
    assert non_fest.brand_anchor.hex_color == "#8B1E3F"
    assert fest.brand_anchor.hex_color == "#8B1E3F"
    assert fest.festival_shift_applied is True
    assert fest.offer_highlight.hex_color != non_fest.offer_highlight.hex_color

    # 1-Year Anti-Repeat Memory yields distinct palettes across consecutive slots
    store = StateStore(tmp_path / "pal.db")
    store.upsert_client("SS701", "20261231_SS701_kanchi_chennai")
    seen_keys: list[str] = []
    for idx in range(1, 6):
        p = select_next_palette(
            client_id="SS701",
            primary_hex="#8B1E3F",
            post_type="product_spotlight",
            is_festival_slot=False,
            state_store=store,
        )
        seen_keys.append(p.palette_key)
        store.record_palette_usage(
            client_id="SS701",
            slot_id=idx,
            palette_key=p.palette_key,
            mood_id=p.mood_id,
            post_type=p.post_type,
        )
    assert len(set(seen_keys)) == 5


# ---------------------------------------------------------------------------
# 5. On/Off Layer Toggles
# ---------------------------------------------------------------------------


def test_layer_toggles_hide_all_overlays_cleanly(tmp_path: Path) -> None:
    src = _make_source_img(tmp_path / "src.png")
    pal = generate_client_palette(
        primary_hex="#8B1E3F", post_type="product_spotlight", mood_id="editorial_warm_cream"
    )
    spec = DesignStudioSpec(
        slot_id=9,
        layout_id="minimalist_gallery",
        aspect_ratios=["4:5"],
        layer_toggles=LayerToggles(
            show_headline=False,
            show_offer_badge=False,
            show_logo=False,
            show_whatsapp_footer=False,
        ),
        font_pair=FontPairSpec(
            headline_mood="modern_clean_sans", headline_font="Poppins", body_font="Inter"
        ),
        palette=pal,
        headline_text="Hidden Headline",
        subtext="Hidden Subtext",
        offer_badge_text="25% OFF",
        whatsapp_footer_text="WA",
    )
    res = render_multi_aspect_posters(spec=spec, source_image_path=src, posters_dir=tmp_path / "out")
    assert Path(res["4:5"]["output_path"]).exists()
    assert res["4:5"]["product_uncovered_verified"] is True


# ---------------------------------------------------------------------------
# 6. End-to-End FastAPI Design Studio UI, API & READY_FOR_BADGE_STUDIO
# ---------------------------------------------------------------------------


def test_design_studio_end_to_end_and_approval(tmp_path: Path) -> None:
    cfg = StudioConfig(
        workspace_root=tmp_path / "SureSalez_Studio_V2",
        stability_cycles=2,
        stability_interval_sec=0.01,
        enable_watcher=False,
    )
    app = create_app(cfg)

    with TestClient(app) as client:
        resp = client.post("/api/webhook/intake", json=_sample_meta("SS701"))
        assert resp.status_code == 201
        meta_path = Path(resp.json()["meta_path"])
        _make_source_img(meta_path.parent / "Batch_01" / "SS701_shot_01.jpg")
        assert client.post("/api/scan").status_code == 200
        assert client.post("/api/pipeline/start/SS701").status_code == 200
        assert client.post("/api/preflight/SS701/approve").status_code == 200

        cal = client.post(
            "/api/planner/SS701/calendar/generate",
            json={
                "target_city": "Bengaluru Urban, Karnataka",
                "start_date": "2026-12-30",
                "plan_duration": "30_days",
                "posts_per_month": 8,
            },
        )
        assert cal.status_code == 200
        slot_id = cal.json()["slots"][0]["slot_id"]
        assert client.post("/api/planner/SS701/approve").status_code == 200
        assert client.post(f"/api/photography/SS701/slots/{slot_id}/autofill").status_code == 200
        assert client.post("/api/photography/SS701/approve").status_code == 200
        cam_slot = client.get(f"/api/camera-studio/SS701/slots/{slot_id}").json()["spec"]
        assert client.post(f"/api/camera-studio/SS701/slots/{slot_id}/apply", json=cam_slot).status_code == 200
        assert client.post("/api/camera-studio/SS701/approve").status_code == 200

        # Dashboard shows Open Design Studio
        dash = client.get("/")
        assert dash.status_code == 200
        assert "Open Design Studio" in dash.text

        # Design Catalog API returns 10 layouts, 5 moods, 80 palettes
        cat = client.get("/api/design/catalog")
        assert cat.status_code == 200
        assert len(cat.json()["layouts"]) == 10
        assert len(cat.json()["font_moods"]) == 5
        assert cat.json()["total_palette_count"] == 80

        # Design Studio UI renders
        ui = client.get("/design-studio/SS701")
        assert ui.status_code == 200
        assert "Stage 4 Design Studio" in ui.text

        # Autofill & Render 4:5 + 9:16 + 1:1
        auto = client.post(f"/api/design/SS701/slots/{slot_id}/autofill")
        assert auto.status_code == 200
        spec = auto.json()["spec"]
        rnd = client.post(f"/api/design/SS701/slots/{slot_id}/render", json=spec)
        assert rnd.status_code == 200, rnd.text
        rnd_data = rnd.json()
        assert rnd_data["product_uncovered_verified"] is True
        assert set(rnd_data["urls"].keys()) == {"4:5", "9:16", "1:1"}
        for url in rnd_data["urls"].values():
            assert client.get(url).status_code == 200

        # Approve transitions to READY_FOR_BADGE_STUDIO & exports stage4_design_spec.json
        appr = client.post("/api/design/SS701/approve")
        assert appr.status_code == 200, appr.text
        assert appr.json()["status"] == "READY_FOR_BADGE_STUDIO"
        spec_file = Path(appr.json()["spec_path"])
        assert spec_file.exists()
        assert spec_file.name == "stage4_design_spec.json"
