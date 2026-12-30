"""Comprehensive Sprint 10 pytest suite for SureSalez ConCreate."""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from config import StudioConfig
from crm_engine import (
    WHATSAPP_TEMPLATES,
    compute_ledger_badge,
    record_upi_payment_and_reset_quota,
    run_daily_heartbeat,
)
from main import create_app
from security import hash_password, sanitize_client_for_designer, verify_password
from state_store import StateStore


def _make_auth_app(tmp_path: Path, rate_limit: int = 120):
    cfg = StudioConfig(
        workspace_root=tmp_path / "SureSalez_Studio_V2",
        stability_cycles=2,
        stability_interval_sec=0.01,
        enable_watcher=False,
    )
    app = create_app(cfg)
    app.state.enforce_auth_in_tests = True
    app.state.rate_limit_max_requests = rate_limit
    return app, cfg


# ---------------------------------------------------------------------------
# 1. PBKDF2 + HS256 JWT Cookie Auth & RBAC Isolation
# ---------------------------------------------------------------------------


def test_pbkdf2_hashing_and_rbac_isolation(tmp_path: Path) -> None:
    pw_hash, salt = hash_password("SecurePass#2027")
    assert verify_password("SecurePass#2027", pw_hash, salt) is True
    assert verify_password("WrongPass", pw_hash, salt) is False

    app, _cfg = _make_auth_app(tmp_path)
    with TestClient(app) as client:
        # Unauthenticated calls return 401
        assert client.get("/api/auth/me").status_code == 401
        assert client.get("/api/crm/ledger").status_code == 401
        assert client.get("/api/admin/audit-logs").status_code == 401

        # Designer login receives HttpOnly suresalez_session cookie
        d_login = client.post(
            "/api/auth/login",
            json={"username": "designer", "password": "designer12345"},
        )
        assert d_login.status_code == 200
        assert "suresalez_session" in client.cookies
        set_cookie_hdr = d_login.headers.get("set-cookie", "").lower()
        assert "httponly" in set_cookie_hdr

        # Designer strictly blocked (403) on Admin endpoints
        assert client.get("/api/crm/ledger").status_code == 403
        assert client.get("/api/admin/audit-logs").status_code == 403
        assert client.get("/api/auth/users").status_code == 403

        # Sanitizer strips WhatsApp/billing/credentials
        raw = {
            "client_id": "C1",
            "business_name": "Test Shop",
            "whatsapp_number": "+919876543210",
            "primary_whatsapp": "+919876543210",
            "plan_type": "monthly_900",
            "payment_link": "https://pay.example.com",
            "password_hash": "secret",
        }
        cleaned = sanitize_client_for_designer(raw)
        assert "business_name" in cleaned
        assert "whatsapp_number" not in cleaned
        assert "primary_whatsapp" not in cleaned
        assert "plan_type" not in cleaned
        assert "payment_link" not in cleaned
        assert "password_hash" not in cleaned

        # Logout and log in as Admin
        client.post("/api/auth/logout")
        a_login = client.post(
            "/api/auth/login",
            json={"username": "admin", "password": "admin12345"},
        )
        assert a_login.status_code == 200
        assert a_login.json()["must_change_password"] is True

        # Admin accesses CRM & audit logs
        assert client.get("/api/crm/ledger").status_code == 200
        logs = client.get("/api/admin/audit-logs").json()["logs"]
        actions = {l["action"] for l in logs}
        assert "LOGIN" in actions
        assert "LOGOUT" in actions


# ---------------------------------------------------------------------------
# 2. Security Headers, Rate Limiter & Cloudflare WAF JSON
# ---------------------------------------------------------------------------


def test_security_headers_rate_limit_and_waf_json(tmp_path: Path) -> None:
    app, _cfg = _make_auth_app(tmp_path, rate_limit=4)
    app.state.enforce_rate_limit_in_tests = True

    with TestClient(app) as client:
        r = client.get("/health")
        assert r.status_code == 200
        assert r.headers["X-Content-Type-Options"] == "nosniff"
        assert r.headers["X-Frame-Options"] == "DENY"
        assert "Referrer-Policy" in r.headers
        assert "Content-Security-Policy" in r.headers

        # Exhaust rate limit -> 429 Too Many Requests
        statuses = [client.get("/health").status_code for _ in range(5)]
        assert 429 in statuses

    waf_path = Path(__file__).resolve().parent / "cloudflare_waf_rules.json"
    waf_data = json.loads(waf_path.read_text(encoding="utf-8"))
    assert len(waf_data["waf_rules"]) >= 3
    assert len(waf_data["rate_limiting_rules"]) >= 2


# ---------------------------------------------------------------------------
# 3. Offline-Safe Designer Sync Manifest & Ack
# ---------------------------------------------------------------------------


def test_offline_safe_designer_sync(tmp_path: Path) -> None:
    app, cfg = _make_auth_app(tmp_path)
    folder = "20261231_SS99_test-shop_mumbai"
    proc_dir = cfg.processing_dir / folder
    proc_dir.mkdir(parents=True, exist_ok=True)
    (proc_dir / "SS99_shot_01.jpg").write_bytes(b"fake-jpeg-bytes-123456")

    app.state.state_store.upsert_client("SS99", folder, slug="test-shop", locality="mumbai")

    with TestClient(app) as client:
        client.post("/api/auth/login", json={"username": "designer", "password": "designer12345"})
        man = client.get("/api/sync/SS99/manifest")
        assert man.status_code == 200
        assert man.json()["file_count"] == 1
        assert len(man.json()["files"][0]["sha256"]) == 64

        ack = client.post("/api/sync/SS99/ack-cache")
        assert ack.status_code == 200
        assert ack.json()["status"] == "SYNCED"


# ---------------------------------------------------------------------------
# 4 & 5. All 5 Bilingual WhatsApp Alerts, Daily 10 AM Heartbeat & 48h Grace Period
# ---------------------------------------------------------------------------


def test_bilingual_whatsapp_alerts_and_48h_grace_period(tmp_path: Path) -> None:
    assert set(WHATSAPP_TEMPLATES.keys()) == {
        "batch_delivery",
        "staggered_drop_nudge",
        "expiry_quota_warning",
        "renewal_notice",
        "payment_receipt",
    }
    for key, tpl in WHATSAPP_TEMPLATES.items():
        # Verify Devanagari Hindi present in every template
        assert any("\u0900" <= ch <= "\u097F" for ch in tpl["hi"]), f"Missing Hindi in {key}"

    store = StateStore(tmp_path / "crm.db")
    start = datetime(2026, 12, 1, 10, 0, tzinfo=timezone(timedelta(hours=5, minutes=30)))
    cycle_end = (start + timedelta(days=30)).date()

    store.upsert_ledger_entry(
        {
            "client_id": "CRM1",
            "business_name": "Kaveri Silk",
            "slug": "kaveri-silk",
            "locality": "FC Road",
            "target_city": "Pune",
            "primary_whatsapp": "+919876543210",
            "business_category": "Silk Boutique",
            "plan_type": "monthly_900",
            "cycle_start_date": start.date().isoformat(),
            "cycle_end_date": cycle_end.isoformat(),
            "payment_status": "PAID",
            "quota_total": 8,
            "quota_delivered": 4,
            "quota_pending": 4,
            "current_batch_state": "WAITING_FOR_CLIENT_SHOTS",
            "last_partial_delivery_at": (start + timedelta(days=1)).isoformat(),
            "webpage_status": "PUBLISHED",
        }
    )

    # Day 25 -> expiry_quota_warning + staggered_drop_nudge
    day25 = start + timedelta(days=24)
    r25 = run_daily_heartbeat(state_store=store, reference_datetime=day25)
    tkeys_25 = {a["template_key"] for a in r25["alerts"]}
    assert "expiry_quota_warning" in tkeys_25
    assert "staggered_drop_nudge" in tkeys_25

    # Day 28 -> renewal_notice
    day28 = start + timedelta(days=27)
    r28 = run_daily_heartbeat(state_store=store, reference_datetime=day28)
    assert any(a["template_key"] == "renewal_notice" for a in r28["alerts"])

    # Day 32 (past cycle_end) -> enters GRACE_PERIOD (page stays PUBLISHED)
    day32 = start + timedelta(days=31)
    r32 = run_daily_heartbeat(state_store=store, reference_datetime=day32)
    assert "CRM1" in r32["grace_transitions"]
    row_g = store.get_ledger_entry("CRM1")
    assert row_g["payment_status"] == "GRACE_PERIOD"
    assert row_g["webpage_status"] == "PUBLISHED"
    assert compute_ledger_badge(row_g) == "RED"

    # +49 hours later still unpaid -> EXPIRED & webpage auto-reverted to DRAFT_EXPIRED
    after_48h = day32 + timedelta(hours=49)
    r_exp = run_daily_heartbeat(state_store=store, reference_datetime=after_48h)
    assert "CRM1" in r_exp["expired_transitions"]
    row_e = store.get_ledger_entry("CRM1")
    assert row_e["payment_status"] == "EXPIRED"
    assert row_e["webpage_status"] == "DRAFT_EXPIRED"
    assert compute_ledger_badge(row_e) == "GREY"

    # UPI payment confirmation resets quota, sends payment_receipt & restores PUBLISHED
    res = record_upi_payment_and_reset_quota(
        state_store=store, client_id="CRM1", payment_date=after_48h.date()
    )
    assert res["receipt_alert"]["template_key"] == "payment_receipt"
    assert res["ledger"]["payment_status"] == "PAID"
    assert res["ledger"]["webpage_status"] == "PUBLISHED"
    assert res["ledger"]["quota_delivered"] == 0
    assert res["ledger"]["quota_pending"] == 8


# ---------------------------------------------------------------------------
# 6. Auto Vendor Webpage Expiry View, 45s Store Video & 1-Page Pitch Card
# ---------------------------------------------------------------------------


def test_vendor_webpage_video_45s_and_pitch_card(tmp_path: Path) -> None:
    app, _cfg = _make_auth_app(tmp_path)
    with TestClient(app) as client:
        # Publish vendor page
        pub = client.post(
            "/api/webhook/publish-page",
            json={
                "slug": "royal-silk-pune",
                "client_id": "V1",
                "business_name": "Royal Silk Pune",
                "locality": "Deccan",
                "target_city": "Pune",
                "whatsapp_number": "+919876543219",
                "business_category": "Silk Sarees",
                "offer_headline": "Flat 20% OFF Bridal Sarees",
                "products": ["Paithani", "Kanjivaram"],
            },
        )
        assert pub.status_code == 201

        live = client.get("/shops/royal-silk-pune")
        assert live.status_code == 200
        assert "Chat &amp; Book on WhatsApp" in live.text or "wa.me/919876543219" in live.text

        # Set ledger to EXPIRED / DRAFT_EXPIRED -> WhatsApp CTA deactivated
        app.state.state_store.upsert_ledger_entry(
            {
                "client_id": "V1",
                "business_name": "Royal Silk Pune",
                "slug": "royal-silk-pune",
                "locality": "Deccan",
                "target_city": "Pune",
                "primary_whatsapp": "+919876543219",
                "business_category": "Silk Sarees",
                "plan_type": "monthly_900",
                "cycle_start_date": "2026-11-01",
                "cycle_end_date": "2026-12-01",
                "payment_status": "EXPIRED",
                "quota_total": 8,
                "quota_delivered": 8,
                "quota_pending": 0,
                "webpage_status": "DRAFT_EXPIRED",
            }
        )
        expired_view = client.get("/shops/royal-silk-pune")
        assert expired_view.status_code == 200
        assert "Listing Expired" in expired_view.text
        assert "wa.me/919876543219" not in expired_view.text

        # 45s Store Video manifest + UTF-8 EN/MR SRT
        vid = client.post(
            "/api/video/projects",
            json={
                "client_id": "V1",
                "business_name": "Royal Silk Pune",
                "locality": "Deccan",
                "offer_text": "20% OFF",
                "usp_text": "Pure Handloom Silk",
            },
        )
        assert vid.status_code == 201
        vdata = vid.json()
        assert vdata["total_duration_sec"] == 45
        assert len(vdata["segments"]) == 5
        assert vdata["srt_utf8_verified"] is True
        srt_text = Path(vdata["subtitle_srt_path"]).read_text(encoding="utf-8")
        assert any("\u0900" <= ch <= "\u097F" for ch in srt_text)

        # 1-Page Field Pitch Card renders all 3 core packages
        pitch = client.get("/pitch-card")
        assert pitch.status_code == 200
        assert "FREE" in pitch.text
        assert "900" in pitch.text
        assert "9,000" in pitch.text
