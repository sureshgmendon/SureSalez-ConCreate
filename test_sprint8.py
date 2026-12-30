"""Comprehensive Sprint 8 pytest suite for SureSalez ConCreate."""

from __future__ import annotations

from collections import Counter
from pathlib import Path
from typing import Any

import numpy as np
import pytest
from fastapi.testclient import TestClient
from PIL import Image, ImageDraw

from annual_library import (
    ANNUAL_LIBRARY_144,
    assign_144_blueprints_to_calendar,
    compute_combinatorial_capacity,
)
from config import StudioConfig
from design_catalog import POST_CATEGORIES
from main import create_app
from state_store import StateStore
from uniqueness_gate import (
    auto_rebuild_until_unique,
    commit_to_global_vault,
    scan_poster_against_global_vault,
)


def _sample_meta(client_id: str = "SS901") -> dict[str, Any]:
    return {
        "client_id": client_id,
        "business_name": "Kaveri Silks",
        "slug": "kaveri-silks",
        "physical_address": "22 FC Road, Pune",
        "whatsapp_number": "+919876543217",
        "instagram": "@kaverisilks",
        "operator_location": "Pune",
        "target_market": {
            "city": "Pune",
            "locality": "fc-road",
            "state": "Maharashtra",
            "applied_festival_calendar": "Maharashtra_2027",
        },
        "business_category": "Silk & Ethnic Wear",
        "product_types": ["Paithani Sarees"],
        "catalog_items": [
            {"name": "Classic Paithani Saree", "material": "Pure Silk", "category": "Sarees"}
        ],
        "target_audience": {
            "demographics": "Women 25-55",
            "buying_preferences": "Traditional weaving and festive quality",
        },
        "offer_type": "percentage_off",
        "offer_headline": "Festive Silk Sale",
        "offer_value": "20% OFF",
        "seasonal_discounts": [
            {"season": "Diwali", "label": "Bonus", "offer_value": "Extra 5% OFF"}
        ],
        "brand_colors": {
            "primary_hex": "#7C2D12",
            "secondary_hex": "#0F172A",
            "accent_hex": "#F59E0B",
        },
    }


def _make_poster_a(path: Path) -> Path:
    """Distinct dark navy/gold vertical poster."""
    path.parent.mkdir(parents=True, exist_ok=True)
    img = Image.new("RGB", (540, 675), (12, 24, 58))
    draw = ImageDraw.Draw(img)
    draw.rectangle([40, 40, 500, 120], fill=(245, 190, 20))
    draw.ellipse([120, 180, 420, 480], fill=(220, 160, 40))
    draw.rectangle([40, 560, 500, 635], fill=(245, 190, 20))
    img.save(path, format="PNG")
    return path


def _make_poster_b_different(path: Path) -> Path:
    """Completely different bright mint/white horizontal poster with diagonal stripes."""
    path.parent.mkdir(parents=True, exist_ok=True)
    img = Image.new("RGB", (540, 675), (242, 252, 248))
    draw = ImageDraw.Draw(img)
    for y in range(0, 675, 45):
        draw.line([(0, y), (540, y + 60)], fill=(16, 185, 129), width=6)
    draw.polygon([(270, 120), (490, 520), (50, 520)], fill=(236, 72, 153))
    img.save(path, format="PNG")
    return path


# ---------------------------------------------------------------------------
# 1. 144-Post Annual Library & Combinatorial Capacity
# ---------------------------------------------------------------------------


def test_annual_library_144_and_zero_repetition() -> None:
    assert len(ANNUAL_LIBRARY_144) == 144
    ids = [b["blueprint_id"] for b in ANNUAL_LIBRARY_144]
    assert len(set(ids)) == 144

    counts = Counter(b["post_type"] for b in ANNUAL_LIBRARY_144)
    assert set(counts.keys()) == set(POST_CATEGORIES)
    assert all(c == 18 for c in counts.values())

    # Simulate 144 annual slots (12 posts/month x 12 months)
    slots = [
        {"slot_id": f"s_{i:03d}", "post_type": POST_CATEGORIES[i % 8], "is_festival": (i % 12 == 0)}
        for i in range(144)
    ]
    assigned = assign_144_blueprints_to_calendar(slots)
    assert len(assigned) == 144
    assert len({a["blueprint_id"] for a in assigned}) == 144

    cap = compute_combinatorial_capacity()
    assert cap["total_unique_configurations"] >= 3_840_000


# ---------------------------------------------------------------------------
# 2. Expandable Admin Asset Bank Updates Live Combinatorial Capacity
# ---------------------------------------------------------------------------


def test_expandable_admin_asset_bank(tmp_path: Path) -> None:
    cfg = StudioConfig(
        workspace_root=tmp_path / "SureSalez_Studio_V2",
        stability_cycles=2,
        stability_interval_sec=0.01,
        enable_watcher=False,
    )
    app = create_app(cfg)

    with TestClient(app) as client:
        base_cap = client.get("/api/admin/library").json()["capacity"]["total_unique_configurations"]
        assert base_cap >= 3_840_000

        for asset_type, name in (
            ("palette", "Royal Emerald Gold"),
            ("texture_overlay", "Subtle Linen Weave"),
            ("border_geometry", "Temple Arch Outline"),
            ("layout_frame", "Dual Asymmetric Card"),
        ):
            r = client.post(
                "/api/admin/bank",
                json={"asset_type": asset_type, "name": name, "category_tag": "festive", "config_json": {}},
            )
            assert r.status_code == 201, r.text

        new_data = client.get("/api/admin/library").json()
        assert len(new_data["custom_assets"]) == 4
        assert new_data["capacity"]["total_unique_configurations"] > base_cap

        # Admin Library UI renders cleanly
        ui = client.get("/admin/library")
        assert ui.status_code == 200
        assert "144-Post Annual Library" in ui.text


# ---------------------------------------------------------------------------
# 3 & 4. Empty Vault Rule, RED Collision Block & Distinct Poster GREEN Pass
# ---------------------------------------------------------------------------


def test_empty_vault_green_and_collision_detection(tmp_path: Path) -> None:
    store = StateStore(tmp_path / "vault.db")
    p_a = _make_poster_a(tmp_path / "a.png")
    p_a_copy = _make_poster_a(tmp_path / "a_copy.png")
    p_b = _make_poster_b_different(tmp_path / "b.png")

    # Client #1 first poster passes automatically on empty vault
    first = scan_poster_against_global_vault(
        client_id="C1", slot_id=1, poster_path=p_a, state_store=store
    )
    assert first.vault_was_empty is True
    assert first.zone == "GREEN"
    assert first.overall_similarity_pct == 0.0
    assert first.delivery_blocked is False

    # Commit Client #1 poster to Global Visual Vault
    commit_to_global_vault(
        client_id="C1",
        slot_id=1,
        target_city="Pune",
        post_type="festival_greeting",
        blueprint_id="LIB_055",
        poster_path=p_a,
        layout_id="framed_border",
        palette_key="festival_greeting__deep_luxury_dark",
        lighting_style_id=4,
        state_store=store,
    )

    # Identical visual poster from competing Client #2 -> RED Auto-Reject & Commit Blocked
    dup = scan_poster_against_global_vault(
        client_id="C2", slot_id=1, poster_path=p_a_copy, state_store=store
    )
    assert dup.zone == "RED"
    assert dup.overall_similarity_pct >= 80.0
    assert dup.delivery_blocked is True
    assert dup.matched_client_id == "C1"
    assert dup.colliding_layer is not None

    with pytest.raises(PermissionError):
        commit_to_global_vault(
            client_id="C2",
            slot_id=1,
            target_city="Mumbai",
            post_type="festival_greeting",
            blueprint_id="LIB_055",
            poster_path=p_a_copy,
            layout_id="framed_border",
            palette_key="festival_greeting__deep_luxury_dark",
            lighting_style_id=4,
            state_store=store,
        )

    # Completely different visual poster -> scores far lower than RED
    diff = scan_poster_against_global_vault(
        client_id="C2", slot_id=2, poster_path=p_b, state_store=store
    )
    assert diff.overall_similarity_pct < 80.0
    assert diff.delivery_blocked is False


# ---------------------------------------------------------------------------
# 5. Hands-Free Auto-Rebuild & Hard Cap of 5 Attempts
# ---------------------------------------------------------------------------


def test_auto_rebuild_succeeds_and_hard_cap_five(tmp_path: Path) -> None:
    store = StateStore(tmp_path / "rebuild.db")
    p_a = _make_poster_a(tmp_path / "orig.png")
    p_b = _make_poster_b_different(tmp_path / "fixed.png")

    commit_to_global_vault(
        client_id="C1",
        slot_id=1,
        target_city="Pune",
        post_type="product_spotlight",
        blueprint_id="LIB_001",
        poster_path=p_a,
        layout_id="full_photo_editorial",
        palette_key="product_spotlight__deep_luxury_dark",
        lighting_style_id=1,
        state_store=store,
    )

    # Case A: Persistent collision strictly halts at 5 attempts & raises human_designer_alert
    res_cap = auto_rebuild_until_unique(
        client_id="C2",
        slot_id=1,
        state_store=store,
        rebuild_fn=lambda _attempt: p_a,
        max_attempts=5,
    )
    assert res_cap.auto_rebuild_attempts == 5
    assert res_cap.human_designer_alert is True
    assert res_cap.delivery_blocked is True

    # Case B: Rebuilding with a distinct poster passes inside <= 5 attempts
    noise_path = tmp_path / "noisy.png"
    rng = np.random.default_rng(7)
    Image.fromarray(rng.integers(0, 256, (675, 540, 3), dtype=np.uint8)).save(noise_path)
    res_ok = auto_rebuild_until_unique(
        client_id="C3",
        slot_id=1,
        state_store=store,
        rebuild_fn=lambda attempt: p_a if attempt < 2 else noise_path,
        max_attempts=5,
    )
    assert res_ok.auto_rebuild_attempts <= 5
    assert res_ok.zone in ("GREEN", "YELLOW")
    if res_ok.zone == "GREEN":
        assert res_ok.human_designer_alert is False


# ---------------------------------------------------------------------------
# 6. End-to-End FastAPI Uniqueness Gate UI, API & READY_FOR_EXPORT
# ---------------------------------------------------------------------------


def test_uniqueness_gate_end_to_end_and_approval(tmp_path: Path) -> None:
    cfg = StudioConfig(
        workspace_root=tmp_path / "SureSalez_Studio_V2",
        stability_cycles=2,
        stability_interval_sec=0.01,
        enable_watcher=False,
    )
    app = create_app(cfg)

    with TestClient(app) as client:
        resp = client.post("/api/webhook/intake", json=_sample_meta("SS901"))
        assert resp.status_code == 201
        meta_path = Path(resp.json()["meta_path"])
        _make_poster_a(meta_path.parent / "Batch_01" / "SS901_shot_01.jpg")
        assert client.post("/api/scan").status_code == 200
        assert client.post("/api/pipeline/start/SS901").status_code == 200
        assert client.post("/api/preflight/SS901/approve").status_code == 200

        cal = client.post(
            "/api/planner/SS901/calendar/generate",
            json={
                "target_city": "Pune & PCMC, Maharashtra",
                "start_date": "2026-12-30",
                "plan_duration": "30_days",
                "posts_per_month": 8,
            },
        )
        slot_id = cal.json()["slots"][0]["slot_id"]
        # Assign 144-library blueprints
        asgn = client.post("/api/planner/SS901/assign-144-library")
        assert asgn.status_code == 200
        assert asgn.json()["unique_blueprint_count"] == asgn.json()["assigned_count"]

        assert client.post("/api/planner/SS901/approve").status_code == 200
        assert client.post(f"/api/photography/SS901/slots/{slot_id}/autofill").status_code == 200
        assert client.post("/api/photography/SS901/approve").status_code == 200
        cam_spec = client.get(f"/api/camera-studio/SS901/slots/{slot_id}").json()["spec"]
        assert client.post(f"/api/camera-studio/SS901/slots/{slot_id}/apply", json=cam_spec).status_code == 200
        assert client.post("/api/camera-studio/SS901/approve").status_code == 200
        des_spec = client.post(f"/api/design/SS901/slots/{slot_id}/autofill").json()["spec"]
        assert client.post(f"/api/design/SS901/slots/{slot_id}/render", json=des_spec).status_code == 200
        assert client.post("/api/design/SS901/approve").status_code == 200
        b_spec = client.get(f"/api/badge-studio/SS901/slots/{slot_id}").json()["spec"]
        assert client.post(f"/api/badge-studio/SS901/slots/{slot_id}/render", json=b_spec).status_code == 200
        assert client.post("/api/badge-studio/SS901/approve").status_code == 200

        # Dashboard shows Open Uniqueness Gate
        dash = client.get("/")
        assert dash.status_code == 200
        assert "Open Uniqueness Gate" in dash.text

        # Gate UI renders cleanly
        ui = client.get("/uniqueness-gate/SS901")
        assert ui.status_code == 200
        assert "Master Global Uniqueness Gate" in ui.text

        # First scan on empty vault passes GREEN
        scan = client.post(f"/api/uniqueness/SS901/slots/{slot_id}/scan")
        assert scan.status_code == 200
        assert scan.json()["zone"] == "GREEN"
        assert scan.json()["vault_was_empty"] is True

        # Commit to Global Visual Vault succeeds
        c_resp = client.post(f"/api/uniqueness/SS901/slots/{slot_id}/commit-vault")
        assert c_resp.status_code == 200

        # Approve transitions to READY_FOR_EXPORT & exports stage5_uniqueness_report.json
        appr = client.post("/api/uniqueness/SS901/approve")
        assert appr.status_code == 200, appr.text
        assert appr.json()["status"] == "READY_FOR_EXPORT"
        assert Path(appr.json()["report_path"]).exists()
