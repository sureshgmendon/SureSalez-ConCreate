"""Auto-rigged 30-day & 12-month regional festival content calendar engine."""

from __future__ import annotations

import json
import uuid
from datetime import date, timedelta
from pathlib import Path
from typing import Any, Literal

from config import PROJECT_ROOT

MARKETS_PATH: Path = PROJECT_ROOT / "markets.json"

INTERVAL_POST_CATEGORIES: list[str] = [
    "product_spotlight",
    "new_arrival",
    "sale_offer_combo",
    "customer_love",
    "quick_tip",
    "store_visit_booking",
    "event_milestone",
]


def load_markets_registry(markets_path: Path | None = None) -> dict[str, Any]:
    path = markets_path or MARKETS_PATH
    return json.loads(path.read_text(encoding="utf-8"))


def get_city_market_info(target_city: str, markets_path: Path | None = None) -> dict[str, Any]:
    registry = load_markets_registry(markets_path)
    cities = registry["cities"]
    if target_city in cities:
        return {"city_name": target_city, **cities[target_city]}
    # Case-insensitive or city_key lookup
    norm = target_city.strip().lower()
    for name, info in cities.items():
        if name.lower() == norm or info.get("city_key", "").lower() == norm or norm in name.lower():
            return {"city_name": name, **info}
    raise ValueError(
        f"Unknown target_city {target_city!r}. Available cities: {list(cities.keys())}"
    )


def _collect_festivals_in_window(
    *,
    registry: dict[str, Any],
    city_info: dict[str, Any],
    start: date,
    end: date,
) -> list[dict[str, Any]]:
    """Collect pan-India + city-specific festival dates inside [start, end]."""
    raw_events = list(registry.get("pan_india_events", [])) + list(
        city_info.get("regional_festivals", [])
    )

    reserved_by_date: dict[date, dict[str, Any]] = {}
    years = range(start.year, end.year + 1)
    for year in years:
        for ev in raw_events:
            month = int(ev["month"])
            start_day = int(ev["day"])
            end_day = int(ev.get("end_day", start_day))
            # Pick representative anchor date inside [start_day, end_day] that falls in window
            for d in range(start_day, end_day + 1):
                try:
                    ev_date = date(year, month, d)
                except ValueError:
                    continue
                if start <= ev_date <= end:
                    # Prefer regional city festival name if same date already exists
                    is_regional = ev in city_info.get("regional_festivals", [])
                    if ev_date not in reserved_by_date or is_regional:
                        reserved_by_date[ev_date] = {
                            "scheduled_date": ev_date.isoformat(),
                            "is_festival": True,
                            "festival_name": ev["name"],
                            "cultural_mood": ev.get("cultural_mood", ""),
                            "festive_props": ev.get("festive_props", ""),
                            "post_type": "festival_greeting",
                        }
                    # For multi-day ranges like Sankranti (Jan 13-16), reserve the primary opening day in window
                    break

    return [reserved_by_date[k] for k in sorted(reserved_by_date.keys())]


def generate_content_calendar(
    client_meta: dict[str, Any] | None,
    target_city: str,
    start_date: str | date,
    plan_duration: Literal["30_days", "12_months"] = "30_days",
    posts_per_month: int = 8,
    markets_path: Path | None = None,
) -> list[dict[str, Any]]:
    """Generate an auto-rigged content calendar reserving festival dates and filling intervals."""
    if isinstance(start_date, str):
        start = date.fromisoformat(start_date)
    else:
        start = start_date

    if plan_duration == "30_days":
        total_days = 30
        target_total_posts = max(8, posts_per_month)
    elif plan_duration == "12_months":
        total_days = 365
        target_total_posts = max(12, posts_per_month * 12)
    else:
        raise ValueError(f"Unsupported plan_duration {plan_duration!r}; use '30_days' or '12_months'")

    end = start + timedelta(days=total_days)
    registry = load_markets_registry(markets_path)
    city_info = get_city_market_info(target_city, markets_path)
    canonical_city = city_info["city_name"]

    festival_slots = _collect_festivals_in_window(
        registry=registry,
        city_info=city_info,
        start=start,
        end=end,
    )
    reserved_dates = {s["scheduled_date"] for s in festival_slots}

    # Build evenly spaced interval posts between start and end to reach target_total_posts
    needed_intervals = max(0, target_total_posts - len(festival_slots))
    interval_slots: list[dict[str, Any]] = []
    if needed_intervals > 0:
        step = max(1.0, total_days / float(needed_intervals + 1))
        cat_idx = 0
        offset_cursor = 1
        attempts = 0
        while len(interval_slots) < needed_intervals and attempts < total_days + 30:
            attempts += 1
            day_offset = int(round(step * offset_cursor))
            if day_offset > total_days:
                day_offset = (day_offset % total_days) or 1
            candidate = start + timedelta(days=day_offset)
            # Nudge forward if date is already occupied
            nudge = 0
            while candidate.isoformat() in reserved_dates and nudge < total_days:
                candidate = candidate + timedelta(days=1)
                if candidate > end:
                    candidate = start
                nudge += 1
            iso = candidate.isoformat()
            if iso not in reserved_dates:
                reserved_dates.add(iso)
                post_type = INTERVAL_POST_CATEGORIES[cat_idx % len(INTERVAL_POST_CATEGORIES)]
                cat_idx += 1
                interval_slots.append(
                    {
                        "scheduled_date": iso,
                        "is_festival": False,
                        "festival_name": "",
                        "cultural_mood": city_info.get("tone_description", ""),
                        "festive_props": "",
                        "post_type": post_type,
                    }
                )
            offset_cursor += 1

    all_slots = sorted(
        festival_slots + interval_slots,
        key=lambda s: s["scheduled_date"],
    )

    client_id = (client_meta or {}).get("client_id", "CLIENT")
    enriched: list[dict[str, Any]] = []
    for idx, slot in enumerate(all_slots, start=1):
        slot_id = f"{client_id}_{plan_duration}_{idx:03d}_{uuid.uuid4().hex[:6]}"
        enriched.append(
            {
                "slot_id": slot_id,
                "client_id": client_id,
                "target_city": canonical_city,
                "plan_duration": plan_duration,
                "scheduled_date": slot["scheduled_date"],
                "is_festival": slot["is_festival"],
                "festival_name": slot["festival_name"],
                "cultural_mood": slot["cultural_mood"],
                "festive_props": slot["festive_props"],
                "post_type": slot["post_type"],
                "status": "PLANNED",
            }
        )
    return enriched
