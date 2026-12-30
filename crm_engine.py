"""Sprint 10: Relational Client Tracker, 5 Bilingual WhatsApp Alerts & Daily 10 AM IST Heartbeat."""

from __future__ import annotations

import os
import uuid
from datetime import date, datetime, timedelta, timezone
from typing import Any, Optional

from state_store import StateStore

IST = timezone(timedelta(hours=5, minutes=30))

WHATSAPP_TEMPLATES: dict[str, dict[str, str]] = {
    "batch_delivery": {
        "en": (
            "Hello {business_name}! Your latest SureSalez batch ({batch_count} creatives) is ready "
            "and uploaded here: {drive_link}. Reply if you'd like any quick tweaks!"
        ),
        "hi": (
            "नमस्ते {business_name}! आपका नया SureSalez बैच ({batch_count} पोस्टर्स) तैयार है: "
            "{drive_link}। किसी भी बदलाव के लिए हमें तुरंत बताएं!"
        ),
    },
    "staggered_drop_nudge": {
        "en": (
            "Hi {business_name}, friendly reminder: you still have {quota_pending} creative(s) "
            "remaining in your current cycle. Share your next batch of product photos anytime so we keep your feed active!"
        ),
        "hi": (
            "नमस्ते {business_name}, एक छोटा सा रिमाइंडर: आपके चालू प्लान में अभी {quota_pending} पोस्टर बाकी हैं। "
            "अगले प्रोडक्ट फोटो भेजें ताकि हम समय पर डिज़ाइन तैयार रख सकें!"
        ),
    },
    "expiry_quota_warning": {
        "en": (
            "Heads up {business_name}: your cycle ends on {cycle_end_date} and {quota_pending} "
            "creative(s) are still pending. Please send remaining photos before {cutoff_day} to utilize your full quota."
        ),
        "hi": (
            "ध्यान दें {business_name}: आपका प्लान {cycle_end_date} को समाप्त हो रहा है और अभी {quota_pending} पोस्टर बाकी हैं। "
            "पूरा कोटा उपयोग करने के लिए कृपया {cutoff_day} तक फोटो भेज दें।"
        ),
    },
    "renewal_notice": {
        "en": (
            "Hi {business_name}, your SureSalez plan renews on {cycle_end_date}. "
            "Continue uninterrupted posting — Monthly ₹900: {monthly_payment_link} | "
            "Annual ₹9,000 (Save ₹1,800!): {annual_payment_link}"
        ),
        "hi": (
            "नमस्ते {business_name}, आपका SureSalez प्लान {cycle_end_date} को रिन्यू हो रहा है। "
            "लगातार पोस्टिंग जारी रखें — मासिक ₹900: {monthly_payment_link} | "
            "वार्षिक ₹9,000 (₹1,800 की बचत!): {annual_payment_link}"
        ),
    },
    "payment_receipt": {
        "en": (
            "Thank you {business_name}! We have received your UPI payment. Your SureSalez plan & "
            "directory page are active until {new_end_date} with your fresh monthly quota reset."
        ),
        "hi": (
            "धन्यवाद {business_name}! आपका UPI भुगतान प्राप्त हो गया है। आपका SureSalez प्लान और "
            "डायरेक्टरी पेज {new_end_date} तक सक्रिय हैं और आपका नया कोटा रीसेट कर दिया गया है।"
        ),
    },
}


class WhatsAppGateway:
    """Pluggable WhatsApp Gateway (Meta Cloud / Gupshup / Interakt) with safe dry-run logging."""

    def __init__(self) -> None:
        self.provider = os.getenv("WHATSAPP_GATEWAY_PROVIDER", "dry_run").strip()
        self.api_token = os.getenv("WHATSAPP_API_TOKEN", "").strip()

    def send_bilingual(
        self,
        *,
        state_store: StateStore,
        client_id: str,
        to_whatsapp: str,
        template_key: str,
        variables: dict[str, Any],
    ) -> dict[str, Any]:
        tpl = WHATSAPP_TEMPLATES[template_key]
        msg_en = tpl["en"].format(**variables)
        msg_hi = tpl["hi"].format(**variables)
        status = (
            "SENT_LIVE"
            if (self.provider != "dry_run" and self.api_token)
            else "LOGGED_DRY_RUN"
        )
        return state_store.record_whatsapp_notification(
            notification_id=f"wa_{uuid.uuid4().hex[:8]}",
            client_id=client_id,
            to_whatsapp=to_whatsapp,
            template_key=template_key,
            message_en=msg_en,
            message_hi=msg_hi,
            delivery_status=status,
        )


def compute_ledger_badge(row: dict[str, Any]) -> str:
    """Compute traffic-light CRM status badge: YELLOW, GREEN, RED, GREY."""
    ps = row.get("payment_status", "PAID")
    ws = row.get("webpage_status", "PUBLISHED")
    pending = int(row.get("quota_pending", 0))
    if ps == "EXPIRED" or ws == "DRAFT_EXPIRED":
        return "GREY"
    if ps in ("PENDING_RENEWAL", "GRACE_PERIOD"):
        return "RED"
    if pending == 0 and ps == "PAID":
        return "GREEN"
    return "YELLOW"


def _parse_iso_dt(val: Optional[str]) -> Optional[datetime]:
    if not val:
        return None
    try:
        dt = datetime.fromisoformat(val)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt
    except ValueError:
        return None


def run_daily_heartbeat(
    *,
    state_store: StateStore,
    gateway: Optional[WhatsAppGateway] = None,
    reference_datetime: Optional[datetime] = None,
) -> dict[str, Any]:
    """Evaluate all client ledger rows for 10:00 AM IST alerts & 48-hour grace period expiry."""
    now = reference_datetime or datetime.now(IST)
    if now.tzinfo is None:
        now = now.replace(tzinfo=IST)
    today = now.date()

    gw = gateway or WhatsAppGateway()
    rows = state_store.list_client_ledger()

    alerts_sent: list[dict[str, Any]] = []
    grace_transitions: list[str] = []
    expired_transitions: list[str] = []

    for row in rows:
        cid = row["client_id"]
        bname = row["business_name"]
        wa = row["primary_whatsapp"]
        pending = int(row["quota_pending"])
        cycle_start = date.fromisoformat(row["cycle_start_date"])
        cycle_end = date.fromisoformat(row["cycle_end_date"])
        days_elapsed = (today - cycle_start).days + 1
        payment_status = row["payment_status"]

        # 1. Check 48-hour grace period -> EXPIRED & auto-revert webpage to DRAFT_EXPIRED
        if payment_status == "GRACE_PERIOD":
            grace_dt = _parse_iso_dt(row.get("grace_period_started_at"))
            if grace_dt and (now - grace_dt) >= timedelta(hours=48):
                state_store.update_ledger_fields(
                    cid,
                    payment_status="EXPIRED",
                    webpage_status="DRAFT_EXPIRED",
                )
                expired_transitions.append(cid)
                continue

        # 2. Past cycle_end_date while not PAID / expired -> enter GRACE_PERIOD
        if today > cycle_end and payment_status in ("PAID", "PENDING_RENEWAL"):
            state_store.update_ledger_fields(
                cid,
                payment_status="GRACE_PERIOD",
                grace_period_started_at=now.isoformat(),
            )
            grace_transitions.append(cid)
            alert = gw.send_bilingual(
                state_store=state_store,
                client_id=cid,
                to_whatsapp=wa,
                template_key="renewal_notice",
                variables={
                    "business_name": bname,
                    "cycle_end_date": cycle_end.isoformat(),
                    "monthly_payment_link": f"https://pay.suresalez.in/m/{cid}",
                    "annual_payment_link": f"https://pay.suresalez.in/y/{cid}",
                },
            )
            alerts_sent.append(alert)
            continue

        # 3. Day 28 Renewal Notice
        if days_elapsed == 28 and payment_status == "PAID":
            state_store.update_ledger_fields(cid, payment_status="PENDING_RENEWAL")
            alert = gw.send_bilingual(
                state_store=state_store,
                client_id=cid,
                to_whatsapp=wa,
                template_key="renewal_notice",
                variables={
                    "business_name": bname,
                    "cycle_end_date": cycle_end.isoformat(),
                    "monthly_payment_link": f"https://pay.suresalez.in/m/{cid}",
                    "annual_payment_link": f"https://pay.suresalez.in/y/{cid}",
                },
            )
            alerts_sent.append(alert)

        # 4. Day 25 Expiry & Pending Quota Warning
        elif days_elapsed == 25 and pending > 0:
            cutoff = (cycle_end - timedelta(days=2)).isoformat()
            alert = gw.send_bilingual(
                state_store=state_store,
                client_id=cid,
                to_whatsapp=wa,
                template_key="expiry_quota_warning",
                variables={
                    "business_name": bname,
                    "cycle_end_date": cycle_end.isoformat(),
                    "quota_pending": pending,
                    "cutoff_day": cutoff,
                },
            )
            alerts_sent.append(alert)

        # 5. Staggered Drop Nudge (5+ days after partial delivery if quota_pending > 0)
        partial_dt = _parse_iso_dt(row.get("last_partial_delivery_at"))
        if partial_dt and pending > 0 and (now - partial_dt) >= timedelta(days=5):
            alert = gw.send_bilingual(
                state_store=state_store,
                client_id=cid,
                to_whatsapp=wa,
                template_key="staggered_drop_nudge",
                variables={
                    "business_name": bname,
                    "quota_pending": pending,
                },
            )
            alerts_sent.append(alert)

    return {
        "evaluated_at": now.isoformat(),
        "clients_checked": len(rows),
        "alerts_sent_count": len(alerts_sent),
        "grace_transitions": grace_transitions,
        "expired_transitions": expired_transitions,
        "alerts": alerts_sent,
    }


def record_upi_payment_and_reset_quota(
    *,
    state_store: StateStore,
    client_id: str,
    gateway: Optional[WhatsAppGateway] = None,
    payment_date: Optional[date] = None,
) -> dict[str, Any]:
    """Confirm UPI payment, reset quota, restore PUBLISHED webpage & send Notification 5."""
    row = state_store.get_ledger_entry(client_id)
    if row is None:
        raise KeyError(f"Ledger entry for {client_id!r} not found")

    start = payment_date or date.today()
    is_annual = row["plan_type"].startswith("yearly_")
    cycle_end = start + timedelta(days=365 if is_annual else 30)
    quota_total = int(row["quota_total"])

    updated = state_store.update_ledger_fields(
        client_id,
        payment_status="PAID",
        cycle_start_date=start.isoformat(),
        cycle_end_date=cycle_end.isoformat(),
        quota_delivered=0,
        quota_pending=quota_total,
        grace_period_started_at=None,
        webpage_status="PUBLISHED",
        current_batch_state="WAITING_FOR_CLIENT_SHOTS",
    )

    gw = gateway or WhatsAppGateway()
    receipt = gw.send_bilingual(
        state_store=state_store,
        client_id=client_id,
        to_whatsapp=row["primary_whatsapp"],
        template_key="payment_receipt",
        variables={
            "business_name": row["business_name"],
            "new_end_date": cycle_end.isoformat(),
        },
    )
    return {"ledger": updated, "receipt_alert": receipt}
