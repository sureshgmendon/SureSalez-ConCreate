"""Sprint 10: Automated Vendor Webpages Helpers & Standardized 45-Second Store Video Workflow."""

from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

STANDARD_45S_SEGMENTS: list[dict[str, Any]] = [
    {
        "segment_index": 1,
        "title": "Storefront Entrance & Signboard",
        "duration_sec": 3,
        "start_tc": "00:00:00,000",
        "end_tc": "00:00:03,000",
    },
    {
        "segment_index": 2,
        "title": "Owner / Manager Introduction",
        "duration_sec": 5,
        "start_tc": "00:00:03,500",
        "end_tc": "00:00:08,500",
    },
    {
        "segment_index": 3,
        "title": "4–5 Quick B-Roll Cuts of Top Services / Bestsellers",
        "duration_sec": 20,
        "start_tc": "00:00:09,500",
        "end_tc": "00:00:29,500",
    },
    {
        "segment_index": 4,
        "title": "Special Discount or USP",
        "duration_sec": 7,
        "start_tc": "00:00:31,000",
        "end_tc": "00:00:38,000",
    },
    {
        "segment_index": 5,
        "title": "Call To Action / Location Direction",
        "duration_sec": 5,
        "start_tc": "00:00:39,500",
        "end_tc": "00:00:44,500",
    },
]


def generate_45s_video_package(
    *,
    staging_client_dir: Path,
    client_id: str,
    business_name: str,
    locality: str,
    offer_text: str,
    usp_text: str,
) -> dict[str, Any]:
    """Generate a ready-to-assemble 45s timeline manifest JSON & UTF-8 English/Marathi .srt file."""
    out_dir = staging_client_dir / "video_45s"
    out_dir.mkdir(parents=True, exist_ok=True)
    project_id = f"vid_{uuid.uuid4().hex[:8]}"

    srt_entries = [
        (
            1,
            "00:00:00,000",
            "00:00:03,000",
            f"Welcome to {business_name} | {business_name} मध्ये आपले स्वागत आहे!",
        ),
        (
            2,
            "00:00:03,500",
            "00:00:08,500",
            f"Your trusted neighbourhood store in {locality} | {locality} मधील तुमचे विश्वासू दुकान",
        ),
        (
            3,
            "00:00:09,500",
            "00:00:29,500",
            f"Explore our bestsellers — {usp_text} | आमची खास आणि लोकप्रिय कलेक्शन्स पहा",
        ),
        (
            4,
            "00:00:31,000",
            "00:00:38,000",
            f"Special Offer: {offer_text} | खास ऑफर: {offer_text}",
        ),
        (
            5,
            "00:00:39,500",
            "00:00:44,500",
            f"Visit us today at {locality} or WhatsApp! | आजच नक्की भेट द्या किंवा WhatsApp करा!",
        ),
    ]

    srt_lines = [
        f"{idx}\n{st} --> {et}\n{txt}\n"
        for idx, st, et, txt in srt_entries
    ]
    srt_content = "\n".join(srt_lines)
    srt_path = out_dir / f"{client_id}_{project_id}_en_mr.srt"
    srt_bytes = srt_content.encode("utf-8")
    # Explicit UTF-8 round-trip verification
    assert srt_bytes.decode("utf-8") == srt_content
    srt_path.write_bytes(srt_bytes)

    manifest = {
        "project_id": project_id,
        "client_id": client_id,
        "business_name": business_name,
        "total_duration_sec": 45,
        "segment_duration_sum_sec": sum(s["duration_sec"] for s in STANDARD_45S_SEGMENTS),
        "segments": STANDARD_45S_SEGMENTS,
        "subtitle_srt_path": str(srt_path),
        "ffmpeg_ready": True,
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
    manifest_path = out_dir / f"{client_id}_{project_id}_manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")

    return {
        **manifest,
        "manifest_path": str(manifest_path),
        "srt_utf8_verified": True,
    }
