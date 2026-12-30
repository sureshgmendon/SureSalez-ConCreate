"""Comprehensive Sprint 2 pytest suite for SureSalez ConCreate."""

from __future__ import annotations

import hashlib
import io
import json
import sys
import types
from pathlib import Path
from typing import Any

import cv2
import numpy as np
import pytest
from fastapi.testclient import TestClient
from PIL import Image, ImageDraw
from pydantic import ValidationError

from config import StudioConfig
from main import create_app
from preflight_engine import (
    analyze_photo_quality,
    refine_cutout_edges,
    remove_background_safe,
    run_preflight_processing,
)
from schemas import ImagePrepOptions
from watcher import compute_sha256


def _sample_profile(client_id: str = "SS301") -> dict[str, Any]:
    return {
        "client_id": client_id,
        "business_name": "Meenakshi Jewellers",
        "slug": "meenakshi-jewellers",
        "physical_address": "18 West Masi St, Madurai",
        "whatsapp_number": "+919876543211",
        "instagram": "@meenakshijewels",
        "operator_location": "Madurai",
        "target_market": {
            "city": "Madurai",
            "locality": "west-masi",
            "state": "Tamil Nadu",
            "applied_festival_calendar": "Pongal_Diwali_2026",
        },
        "business_category": "Gold & Diamond Jewellery",
        "product_types": ["Necklaces", "Bangles", "Earrings"],
        "catalog_items": [
            {"name": "Temple Gold Necklace", "material": "22K Gold", "category": "Bridal"}
        ],
        "target_audience": {
            "demographics": "Families and bridal shoppers",
            "buying_preferences": "Hallmark purity and festive making-charge offers",
        },
        "offer_type": "flat_off",
        "offer_headline": "Festive Gold Bonanza",
        "offer_value": "Rs. 500 OFF per gram",
        "seasonal_discounts": [
            {"season": "Akshaya Tritiya", "label": "Pre-Book", "offer_value": "Zero Making Charge"}
        ],
    }


def _make_blurry_dark_lowres_photo(path: Path) -> Path:
    """Create a synthetic low-res (400x300), dark, heavily blurred image."""
    arr = np.full((300, 400, 3), 28, dtype=np.uint8)
    cv2.rectangle(arr, (100, 70), (300, 230), (65, 55, 45), thickness=-1)
    blurred = cv2.GaussianBlur(arr, (25, 25), sigmaX=9)
    cv2.imwrite(str(path), blurred)
    return path


def _make_sharp_studio_photo(path: Path) -> Path:
    """Create a synthetic studio photo with white background and crisp colorful subject."""
    img = Image.new("RGB", (600, 600), (248, 248, 248))
    draw = ImageDraw.Draw(img)
    draw.ellipse([150, 150, 450, 450], fill=(180, 40, 60))
    draw.rectangle([240, 240, 360, 360], fill=(245, 190, 20))
    img.save(path, format="JPEG", quality=95)
    return path


# ---------------------------------------------------------------------------
# 1. OpenCV Quality Analysis & Smart Pre-Ticked Defaults
# ---------------------------------------------------------------------------


def test_opencv_quality_analysis_flags_blurry_dark_lowres(tmp_path: Path) -> None:
    bad_img = _make_blurry_dark_lowres_photo(tmp_path / "SS301_shot_01.jpg")
    report = analyze_photo_quality(bad_img)

    assert report.filename == "SS301_shot_01.jpg"
    assert report.width == 400
    assert report.height == 300
    assert report.is_blurry is True
    assert report.is_dark is True
    assert report.is_low_res is True

    # Smart pre-ticked recommendations must flag the corresponding fixes
    assert report.recommended_fixes["enhance_image"] is True
    assert report.recommended_fixes["remove_blur"] is True
    assert report.recommended_fixes["upscale"] is True
    assert report.recommended_fixes["relight"] is True
    assert report.recommended_fixes["remove_background"] is True


# ---------------------------------------------------------------------------
# 2. Strict Pydantic v2 ImagePrepOptions & Disabled Slider Neutralization
# ---------------------------------------------------------------------------


def test_strict_image_prep_options_and_disabled_sliders() -> None:
    opts = ImagePrepOptions(
        enhance_image=True,
        remove_blur=False,
        upscale=False,
        relight=False,
        add_glow=False,
        remove_background=False,
        glow_intensity=88,
        relight_strength=77,
        sharpen_strength=66,
        edge_feather_radius=6.5,
        bg_threshold_sensitivity=90,
    )
    eff = opts.effective_slider_values()
    assert eff == {
        "glow_intensity": 0,
        "relight_strength": 0,
        "sharpen_strength": 0,
        "edge_feather_radius": 0.0,
        "bg_threshold_sensitivity": 0,
    }

    # Enabled sliders retain exact values
    opts_on = ImagePrepOptions(
        enhance_image=True,
        remove_blur=True,
        relight=True,
        add_glow=True,
        remove_background=True,
        glow_intensity=55,
        relight_strength=60,
        sharpen_strength=70,
        edge_feather_radius=2.5,
        bg_threshold_sensitivity=50,
    )
    eff_on = opts_on.effective_slider_values()
    assert eff_on["glow_intensity"] == 55
    assert eff_on["relight_strength"] == 60
    assert eff_on["sharpen_strength"] == 70
    assert eff_on["edge_feather_radius"] == 2.5
    assert eff_on["bg_threshold_sensitivity"] == 50

    # Extra fields and out-of-range sliders rejected strictly
    with pytest.raises(ValidationError):
        ImagePrepOptions(extra_field=True)  # type: ignore[call-arg]
    with pytest.raises(ValidationError):
        ImagePrepOptions(glow_intensity=150)
    with pytest.raises(ValidationError):
        ImagePrepOptions(edge_feather_radius=12.0)


# ---------------------------------------------------------------------------
# 3. Non-Destructive Cleanup Leaves 01_Incoming/ SHA-256 100% Untouched
# ---------------------------------------------------------------------------


def test_non_destructive_cleanup_writes_only_enhanced_shots(tmp_path: Path) -> None:
    cfg = StudioConfig(
        workspace_root=tmp_path / "SureSalez_Studio_V2",
        stability_cycles=2,
        stability_interval_sec=0.01,
        enable_watcher=False,
    )
    cfg.ensure_directories()
    folder_name = "20261231_SS301_meenakshi-jewellers_west-masi"
    incoming_shot = _make_blurry_dark_lowres_photo(cfg.incoming_dir / folder_name / "SS301_shot_01.jpg")
    # Ensure folder exists before saving
    incoming_shot.parent.mkdir(parents=True, exist_ok=True)
    _make_blurry_dark_lowres_photo(incoming_shot)
    original_hash = hashlib.sha256(incoming_shot.read_bytes()).hexdigest()

    proc_dirs = cfg.ensure_client_processing_dirs(folder_name)
    proc_shot = proc_dirs["client_dir"] / "SS301_shot_01.jpg"
    proc_shot.write_bytes(incoming_shot.read_bytes())

    opts = ImagePrepOptions(
        enhance_image=True,
        remove_blur=True,
        upscale=True,
        relight=True,
        add_glow=True,
        remove_background=True,
        glow_intensity=30,
        relight_strength=50,
        sharpen_strength=40,
        edge_feather_radius=1.5,
        bg_threshold_sensitivity=40,
    )
    result = run_preflight_processing(
        source_path=proc_shot,
        enhanced_shots_dir=proc_dirs["enhanced_shots"],
        options=opts,
    )

    # 01_Incoming untouched bit-for-bit
    assert compute_sha256(incoming_shot) == original_hash

    enh_path = Path(result["enhanced_path"])
    cut_path = Path(result["cutout_path"])
    assert enh_path.exists() and str(proc_dirs["enhanced_shots"]) in str(enh_path)
    assert cut_path.exists() and str(proc_dirs["enhanced_shots"]) in str(cut_path)

    # Verify upscale brought shortest side >= 1080px
    with Image.open(enh_path) as enh_img:
        assert min(enh_img.size) >= 1080

    with Image.open(cut_path) as cut_img:
        assert cut_img.mode == "RGBA"


# ---------------------------------------------------------------------------
# 4. rembg SystemExit Safeguard + Edge Feathering / Threshold Refinement
# ---------------------------------------------------------------------------


def test_rembg_system_exit_safeguard_and_edge_refinement(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fake_rembg = types.ModuleType("rembg")

    def _boom(_img: Image.Image) -> Image.Image:
        raise SystemExit("simulated onnx download exit")

    fake_rembg.remove = _boom  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "rembg", fake_rembg)

    studio_path = _make_sharp_studio_photo(tmp_path / "studio.jpg")
    with Image.open(studio_path) as img:
        rgb = np.asarray(img.convert("RGB"), dtype=np.uint8)

    rgba_arr, engine = remove_background_safe(rgb)
    assert engine == "opencv_fallback"
    assert rgba_arr.shape == (600, 600, 4)

    refined = refine_cutout_edges(
        Image.fromarray(rgba_arr, mode="RGBA"),
        bg_threshold_sensitivity=55,
        edge_feather_radius=2.0,
    )
    assert refined.mode == "RGBA"
    assert refined.size == (600, 600)
    alpha_arr = np.asarray(refined)[:, :, 3]
    # Corners (background) should be transparent; center (subject) should be opaque
    assert int(alpha_arr[5, 5]) < 30
    assert int(alpha_arr[300, 300]) > 200


# ---------------------------------------------------------------------------
# 5 & 6. Manual Upload Fallback, Pre-Flight Studio UI, API & READY_FOR_PLANNING
# ---------------------------------------------------------------------------


def test_preflight_api_ui_manual_override_and_approval(tmp_path: Path) -> None:
    cfg = StudioConfig(
        workspace_root=tmp_path / "SureSalez_Studio_V2",
        stability_cycles=2,
        stability_interval_sec=0.01,
        enable_watcher=False,
    )
    app = create_app(cfg)

    with TestClient(app) as client:
        # Onboard client via webhook
        resp = client.post("/api/webhook/intake", json=_sample_profile("SS301"))
        assert resp.status_code == 201
        meta_path = Path(resp.json()["meta_path"])
        folder_dir = meta_path.parent
        batch_dir = folder_dir / "Batch_01"
        batch_dir.mkdir(parents=True, exist_ok=True)
        shot_in = _make_sharp_studio_photo(batch_dir / "SS301_shot_01.jpg")
        original_in_hash = compute_sha256(shot_in)

        assert client.post("/api/scan").status_code == 200
        gate = client.post("/api/pipeline/start/SS301")
        assert gate.status_code == 200
        assert gate.json()["status"] == "READY_FOR_PREFLIGHT"

        # Dashboard shows Open Pre-Flight Studio button
        dash = client.get("/")
        assert dash.status_code == 200
        assert "Open Pre-Flight Studio" in dash.text
        assert "/preflight/SS301" in dash.text

        # Pre-Flight Studio UI renders cleanly with all 6 checkboxes
        studio = client.get("/preflight/SS301")
        assert studio.status_code == 200
        for label in (
            "Enhance Image",
            "Remove Blur",
            "Upscale",
            "Relight",
            "Add Glow",
            "Remove Background",
        ):
            assert label in studio.text

        # Analyze endpoint returns quality report + recommendations
        an = client.get("/api/preflight/SS301/analyze")
        assert an.status_code == 200
        shots = an.json()["shots"]
        assert len(shots) == 1
        assert shots[0]["shot_name"] == "SS301_shot_01.jpg"
        assert shots[0]["batch_name"] == "Batch_01"

        # Process endpoint runs selected cleanup + cutout
        proc = client.post(
            "/api/preflight/SS301/process/SS301_shot_01.jpg",
            json={
                "enhance_image": True,
                "remove_blur": False,
                "upscale": True,
                "relight": False,
                "add_glow": False,
                "remove_background": True,
                "glow_intensity": 99,
                "relight_strength": 99,
                "sharpen_strength": 99,
                "edge_feather_radius": 2.0,
                "bg_threshold_sensitivity": 45,
            },
        )
        assert proc.status_code == 200, proc.text
        proc_data = proc.json()
        assert proc_data["effective_sliders"]["glow_intensity"] == 0
        assert proc_data["cutout_url"] is not None

        # Fast refine-cutout endpoint
        ref = client.post(
            "/api/preflight/SS301/refine-cutout/SS301_shot_01.jpg",
            json={"bg_threshold_sensitivity": 60, "edge_feather_radius": 3.0},
        )
        assert ref.status_code == 200, ref.text

        # Media endpoint serves cutout & blocks path traversal
        media_ok = client.get(ref.json()["cutout_url"])
        assert media_ok.status_code == 200
        media_bad = client.get("/api/preflight/SS301/media/enhanced/..%2F..%2Fsecret.txt")
        assert media_bad.status_code in (400, 403, 404)

        # Manual Photoshop/Lightroom fallback upload
        buf = io.BytesIO()
        Image.new("RGBA", (200, 200), (10, 200, 90, 220)).save(buf, format="PNG")
        buf.seek(0)
        up = client.post(
            "/api/preflight/SS301/manual-upload/SS301_shot_01.jpg",
            files={"file": ("retouched.png", buf.read(), "image/png")},
        )
        assert up.status_code == 200, up.text
        assert up.json()["is_manual_override"] is True

        # Approve pre-flight transitions client to READY_FOR_PLANNING
        appr = client.post("/api/preflight/SS301/approve")
        assert appr.status_code == 200, appr.text
        assert appr.json()["status"] == "READY_FOR_PLANNING"

        # 01_Incoming/ still completely untouched
        assert compute_sha256(shot_in) == original_in_hash
