"""Comprehensive pytest suite for optional client fields & per-field Show on Poster privacy controls."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient
from PIL import Image

from config import StudioConfig
from copywriter_engine import generate_social_caption
from design_engine import (
    build_contact_footer_text,
    resolve_display_permissions,
    resolve_offer_visibility,
)
from main import create_app
from schemas import ClientProfileMeta, PosterDisplayPermissions
from watcher import compute_sha256


def _base_profile(
    *,
    client_id: str = "IG101",
    slug: str = "studio-kora",
    physical_address: str = "",
    whatsapp_number: str = "",
    instagram: str = "@studiokora",
    permissions: dict[str, bool] | None = None,
) -> dict[str, Any]:
    data: dict[str, Any] = {
        "client_id": client_id,
        "business_name": "Studio Kora",
        "slug": slug,
        "physical_address": physical_address,
        "whatsapp_number": whatsapp_number,
        "instagram": instagram,
        "operator_location": "Mumbai",
        "target_market": {
            "city": "Mumbai (MMR), Maharashtra",
            "locality": "bandra",
            "state": "Maharashtra",
            "applied_festival_calendar": "Maharashtra_2027",
        },
        "business_category": "Fashion Boutique",
        "product_types": ["Kurtas"],
        "catalog_items": [
            {"name": "Linen Kurta", "material": "Linen", "category": "Fashion"}
        ],
        "target_audience": {
            "demographics": "Women 22-40",
            "buying_preferences": "Minimalist online shopping",
        },
        "offer_type": "percentage_off",
        "offer_headline": "New Drop Offer",
        "offer_value": "15% OFF",
        "seasonal_discounts": [],
    }
    if permissions is not None:
        data["poster_display_permissions"] = permissions
    return data


# ---------------------------------------------------------------------------
# 1. Online-Only Instagram Client Onboarding (Blank Address & WhatsApp)
# ---------------------------------------------------------------------------


def test_online_only_instagram_client_onboarding(tmp_path: Path) -> None:
    cfg = StudioConfig(
        workspace_root=tmp_path / "SureSalez_Studio_V2",
        stability_cycles=2,
        stability_interval_sec=0.01,
        enable_watcher=False,
    )
    app = create_app(cfg)

    with TestClient(app) as client:
        # /onboard alias renders cleanly with Show on Poster checkboxes
        page = client.get("/onboard")
        assert page.status_code == 200
        assert "Show on Poster" in page.text
        assert "optional for online-only sellers" in page.text

        resp = client.post(
            "/api/clients",
            data={
                "client_id": "IG101",
                "business_name": "Studio Kora",
                "slug": "studio-kora",
                "physical_address": "",
                "whatsapp_number": "",
                "instagram": "@studiokora",
                "operator_location": "Mumbai",
                "city": "Mumbai (MMR), Maharashtra",
                "locality": "bandra",
                "state": "Maharashtra",
                "applied_festival_calendar": "Maharashtra_2027",
                "business_category": "Fashion Boutique",
                "product_types": "Kurtas, Tops",
                "catalog_items_json": "[]",
                "demographics": "Women 22-40",
                "buying_preferences": "Online DM orders",
                "offer_type": "percentage_off",
                "offer_headline": "Launch Sale",
                "offer_value": "15% OFF",
                "seasonal_discounts_json": "[]",
                "show_business_name_on_poster": "true",
                "show_address_on_poster": "",
                "show_whatsapp_on_poster": "true",
                "show_instagram_on_poster": "true",
                "show_offer_on_poster": "true",
            },
        )
        assert resp.status_code == 201, resp.text
        assert resp.json()["client_id"] == "IG101"


# ---------------------------------------------------------------------------
# 2. Full Admin Data Kept Private When Show-on-Poster Flags Are False
# ---------------------------------------------------------------------------


def test_display_permissions_exclude_hidden_fields_everywhere(tmp_path: Path) -> None:
    secret_addr = "Flat 402, Private Residency, Bandra West"
    secret_wa = "+919876500099"
    meta = _base_profile(
        client_id="PRIV1",
        slug="priv-studio",
        physical_address=secret_addr,
        whatsapp_number=secret_wa,
        instagram="@privstudio",
        permissions={
            "show_business_name_on_poster": True,
            "show_address_on_poster": False,
            "show_whatsapp_on_poster": False,
            "show_instagram_on_poster": True,
            "show_offer_on_poster": False,
        },
    )

    # 2a. Design footer & offer helper strictly exclude hidden fields
    footer, show_footer = build_contact_footer_text(meta)
    assert show_footer is True
    assert secret_wa not in footer
    assert secret_addr not in footer
    assert "DM @privstudio to order" in footer

    offer_text, show_offer = resolve_offer_visibility(meta, "25% OFF")
    assert show_offer is False
    assert offer_text == ""

    # When all contact flags are False, footer collapses cleanly
    all_off = dict(meta)
    all_off["poster_display_permissions"] = {
        "show_business_name_on_poster": True,
        "show_address_on_poster": False,
        "show_whatsapp_on_poster": False,
        "show_instagram_on_poster": False,
        "show_offer_on_poster": False,
    }
    empty_footer, empty_show = build_contact_footer_text(all_off)
    assert empty_show is False
    assert empty_footer == ""

    # 2b. Copywriter engine excludes WhatsApp, address, and offer; switches CTA to Instagram DM
    cap = generate_social_caption(
        slot_id=1,
        client_meta=meta,
        language_tone="english",
        include_emojis=False,
        slot_target_city="Mumbai (MMR), Maharashtra",
        product_name="Linen Kurta",
        offer_text="25% OFF",
    )
    assert secret_wa not in cap.full_text
    assert secret_addr not in cap.full_text
    assert "25% OFF" not in cap.full_text
    assert "DM us on Instagram (@privstudio) to order!" in cap.whatsapp_cta

    # 2c. Public Vendor Webpage hides address, WhatsApp button & offer; shows Instagram DM link
    cfg = StudioConfig(
        workspace_root=tmp_path / "SureSalez_Studio_V2",
        stability_cycles=2,
        stability_interval_sec=0.01,
        enable_watcher=False,
    )
    app = create_app(cfg)
    with TestClient(app) as client:
        assert client.post("/api/webhook/intake", json=meta).status_code == 201
        pub = client.post(
            "/api/webhook/publish-page",
            json={
                "slug": "priv-studio",
                "client_id": "PRIV1",
                "business_name": "Studio Kora",
                "locality": "Bandra",
                "target_city": "Mumbai",
                "whatsapp_number": secret_wa,
                "instagram": "@privstudio",
                "physical_address": secret_addr,
                "business_category": "Fashion Boutique",
                "offer_headline": "Secret 25% OFF",
                "products": ["Linen Kurta"],
            },
        )
        assert pub.status_code == 201

        html = client.get("/shops/priv-studio").text
        assert secret_addr not in html
        assert "wa.me/919876500099" not in html
        assert "Secret 25% OFF" not in html
        assert "instagram.com/privstudio" in html


# ---------------------------------------------------------------------------
# 3. Admin Visibility Toggle API (403 for Designer, 01_Incoming Untouched)
# ---------------------------------------------------------------------------


def test_admin_visibility_update_rbac_and_incoming_untouched(tmp_path: Path) -> None:
    cfg = StudioConfig(
        workspace_root=tmp_path / "SureSalez_Studio_V2",
        stability_cycles=2,
        stability_interval_sec=0.01,
        enable_watcher=False,
    )
    app = create_app(cfg)
    app.state.enforce_auth_in_tests = True

    with TestClient(app) as client:
        intake = client.post(
            "/api/webhook/intake",
            json=_base_profile(
                client_id="VIS1",
                slug="vis-studio",
                physical_address="99 Private Lane",
                whatsapp_number="+919876511122",
            ),
        )
        assert intake.status_code == 201
        incoming_meta = Path(intake.json()["meta_path"])
        incoming_hash = compute_sha256(incoming_meta)

        # Designer is blocked (403) from Admin visibility endpoints and sees sanitized brief
        client.post("/api/auth/login", json={"username": "designer", "password": "designer12345"})
        assert (
            client.post(
                "/api/admin/clients/VIS1/visibility",
                json={
                    "poster_display_permissions": {
                        "show_business_name_on_poster": True,
                        "show_address_on_poster": True,
                        "show_whatsapp_on_poster": True,
                        "show_instagram_on_poster": True,
                        "show_offer_on_poster": True,
                    }
                },
            ).status_code
            == 403
        )
        brief = client.get("/api/designer/clients/VIS1/brief").json()["client"]
        assert "whatsapp_number" not in brief
        assert "physical_address" not in brief

        # Admin updates permissions cleanly -> writes 02_Processing/ only & records audit log
        client.post("/api/auth/logout")
        client.post("/api/auth/login", json={"username": "admin", "password": "admin12345"})
        assert client.get("/admin/clients/VIS1/visibility").status_code == 200

        upd = client.post(
            "/api/admin/clients/VIS1/visibility",
            json={
                "poster_display_permissions": {
                    "show_business_name_on_poster": True,
                    "show_address_on_poster": True,
                    "show_whatsapp_on_poster": False,
                    "show_instagram_on_poster": True,
                    "show_offer_on_poster": True,
                }
            },
        )
        assert upd.status_code == 200
        assert upd.json()["poster_display_permissions"]["show_address_on_poster"] is True
        assert upd.json()["poster_display_permissions"]["show_whatsapp_on_poster"] is False

        # Audit log recorded
        logs = client.get("/api/admin/audit-logs").json()["logs"]
        assert any(l["action"] == "CLIENT_VISIBILITY_UPDATED" and l["client_id"] == "VIS1" for l in logs)

        # 01_Incoming meta.json untouched bit-for-bit!
        assert compute_sha256(incoming_meta) == incoming_hash


# ---------------------------------------------------------------------------
# 4. Legacy meta.json Without poster_display_permissions Validates Cleanly
# ---------------------------------------------------------------------------


def test_legacy_meta_without_display_permissions_validates() -> None:
    legacy = _base_profile(
        client_id="LEG1",
        slug="legacy-shop",
        physical_address="1 Old Road",
        whatsapp_number="+919876543210",
        permissions=None,
    )
    assert "poster_display_permissions" not in legacy
    parsed = ClientProfileMeta.model_validate(legacy)
    assert parsed.poster_display_permissions.show_business_name_on_poster is True
    assert parsed.poster_display_permissions.show_address_on_poster is False
    assert parsed.poster_display_permissions.show_whatsapp_on_poster is True
    assert parsed.poster_display_permissions.show_instagram_on_poster is True
    assert parsed.poster_display_permissions.show_offer_on_poster is True
    assert resolve_display_permissions(legacy) == PosterDisplayPermissions()
