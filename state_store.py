"""Thread-safe SQLite state store for SureSalez Poster Studio v2."""

from __future__ import annotations

import json
import sqlite3
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


class StateStore:
    """Persists client status, batch tracking, brand vault metadata, and SHA-256 logs."""

    def __init__(self, db_path: Path) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._init_schema()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path), timeout=30.0, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("PRAGMA foreign_keys=ON;")
        return conn

    def _init_schema(self) -> None:
        with self._lock:
            conn = self._connect()
            try:
                conn.executescript(
                    """
                    CREATE TABLE IF NOT EXISTS clients (
                        client_id TEXT PRIMARY KEY,
                        folder_name TEXT NOT NULL UNIQUE,
                        business_name TEXT,
                        slug TEXT,
                        locality TEXT,
                        status TEXT NOT NULL DEFAULT 'ACTIVE_PARTIAL',
                        schema_valid INTEGER NOT NULL DEFAULT 0,
                        schema_error TEXT,
                        logo_ready INTEGER NOT NULL DEFAULT 0,
                        is_auto_monogram INTEGER NOT NULL DEFAULT 0,
                        logo_dark_path TEXT,
                        logo_light_path TEXT,
                        logo_icon_path TEXT,
                        primary_hex TEXT,
                        secondary_hex TEXT,
                        accent_hex TEXT,
                        batch_count INTEGER NOT NULL DEFAULT 0,
                        verified_photo_count INTEGER NOT NULL DEFAULT 0,
                        total_verified_bytes INTEGER NOT NULL DEFAULT 0,
                        meta_path TEXT,
                        brand_source_path TEXT,
                        raw_logo_path TEXT,
                        created_at TEXT NOT NULL,
                        updated_at TEXT NOT NULL
                    );

                    CREATE TABLE IF NOT EXISTS batches (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        client_id TEXT NOT NULL,
                        batch_name TEXT NOT NULL,
                        status TEXT NOT NULL DEFAULT 'ACTIVE_PARTIAL',
                        verified_file_count INTEGER NOT NULL DEFAULT 0,
                        verified_bytes INTEGER NOT NULL DEFAULT 0,
                        updated_at TEXT NOT NULL,
                        UNIQUE(client_id, batch_name),
                        FOREIGN KEY (client_id) REFERENCES clients(client_id) ON DELETE CASCADE
                    );

                    CREATE TABLE IF NOT EXISTS ingested_files (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        client_id TEXT NOT NULL,
                        batch_name TEXT NOT NULL DEFAULT '',
                        relative_path TEXT NOT NULL,
                        filename TEXT NOT NULL,
                        asset_kind TEXT NOT NULL,
                        source_path TEXT NOT NULL,
                        dest_path TEXT NOT NULL,
                        sha256 TEXT NOT NULL,
                        size_bytes INTEGER NOT NULL,
                        stability_verified INTEGER NOT NULL DEFAULT 1,
                        sha256_verified INTEGER NOT NULL DEFAULT 1,
                        ingested_at TEXT NOT NULL,
                        UNIQUE(client_id, relative_path),
                        FOREIGN KEY (client_id) REFERENCES clients(client_id) ON DELETE CASCADE
                    );

                    CREATE TABLE IF NOT EXISTS photo_preflight (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        client_id TEXT NOT NULL,
                        shot_name TEXT NOT NULL,
                        relative_path TEXT NOT NULL,
                        quality_json TEXT NOT NULL,
                        options_json TEXT NOT NULL,
                        enhanced_path TEXT,
                        cutout_path TEXT,
                        is_manual_override INTEGER NOT NULL DEFAULT 0,
                        updated_at TEXT NOT NULL,
                        UNIQUE(client_id, shot_name),
                        FOREIGN KEY (client_id) REFERENCES clients(client_id) ON DELETE CASCADE
                    );

                    CREATE TABLE IF NOT EXISTS content_calendars (
                        slot_id TEXT PRIMARY KEY,
                        client_id TEXT NOT NULL,
                        target_city TEXT NOT NULL,
                        plan_duration TEXT NOT NULL,
                        scheduled_date TEXT NOT NULL,
                        is_festival INTEGER NOT NULL DEFAULT 0,
                        festival_name TEXT NOT NULL DEFAULT '',
                        cultural_mood TEXT NOT NULL DEFAULT '',
                        festive_props TEXT NOT NULL DEFAULT '',
                        post_type TEXT NOT NULL,
                        status TEXT NOT NULL DEFAULT 'PLANNED',
                        updated_at TEXT NOT NULL,
                        FOREIGN KEY (client_id) REFERENCES clients(client_id) ON DELETE CASCADE
                    );

                    CREATE TABLE IF NOT EXISTS planning_specs (
                        slot_id TEXT PRIMARY KEY,
                        client_id TEXT NOT NULL,
                        plan_json TEXT NOT NULL,
                        master_prompt TEXT NOT NULL,
                        negative_prompt TEXT NOT NULL,
                        updated_at TEXT NOT NULL,
                        FOREIGN KEY (client_id) REFERENCES clients(client_id) ON DELETE CASCADE,
                        FOREIGN KEY (slot_id) REFERENCES content_calendars(slot_id) ON DELETE CASCADE
                    );

                    CREATE TABLE IF NOT EXISTS photography_specs (
                        slot_id TEXT PRIMARY KEY,
                        client_id TEXT NOT NULL,
                        family_id TEXT NOT NULL,
                        lighting_style_id INTEGER NOT NULL,
                        surface TEXT NOT NULL,
                        foreground TEXT NOT NULL,
                        background TEXT NOT NULL,
                        spec_json TEXT NOT NULL,
                        updated_at TEXT NOT NULL,
                        FOREIGN KEY (client_id) REFERENCES clients(client_id) ON DELETE CASCADE
                    );

                    CREATE TABLE IF NOT EXISTS custom_scene_kits (
                        family_id TEXT PRIMARY KEY,
                        family_name TEXT NOT NULL,
                        default_environment TEXT NOT NULL,
                        kit_json TEXT NOT NULL,
                        created_at TEXT NOT NULL
                    );

                    CREATE TABLE IF NOT EXISTS client_rotation_history (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        client_id TEXT NOT NULL,
                        family_id TEXT NOT NULL,
                        lighting_style_id INTEGER NOT NULL,
                        surface TEXT NOT NULL,
                        foreground TEXT NOT NULL,
                        background TEXT NOT NULL,
                        used_at TEXT NOT NULL,
                        FOREIGN KEY (client_id) REFERENCES clients(client_id) ON DELETE CASCADE
                    );

                    CREATE TABLE IF NOT EXISTS camera_studio_specs (
                        slot_id TEXT PRIMARY KEY,
                        client_id TEXT NOT NULL,
                        spec_json TEXT NOT NULL,
                        candidate_path TEXT,
                        committed_path TEXT,
                        commit_count INTEGER NOT NULL DEFAULT 0,
                        updated_at TEXT NOT NULL,
                        FOREIGN KEY (client_id) REFERENCES clients(client_id) ON DELETE CASCADE
                    );

                    CREATE TABLE IF NOT EXISTS design_specs (
                        slot_id TEXT PRIMARY KEY,
                        client_id TEXT NOT NULL,
                        spec_json TEXT NOT NULL,
                        renders_json TEXT NOT NULL DEFAULT '{}',
                        updated_at TEXT NOT NULL,
                        FOREIGN KEY (client_id) REFERENCES clients(client_id) ON DELETE CASCADE
                    );

                    CREATE TABLE IF NOT EXISTS client_palette_history (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        client_id TEXT NOT NULL,
                        slot_id TEXT NOT NULL,
                        palette_key TEXT NOT NULL,
                        mood_id TEXT NOT NULL,
                        post_type TEXT NOT NULL,
                        used_at TEXT NOT NULL,
                        FOREIGN KEY (client_id) REFERENCES clients(client_id) ON DELETE CASCADE
                    );

                    CREATE TABLE IF NOT EXISTS badge_studio_specs (
                        slot_id TEXT PRIMARY KEY,
                        client_id TEXT NOT NULL,
                        spec_json TEXT NOT NULL,
                        renders_json TEXT NOT NULL DEFAULT '{}',
                        updated_at TEXT NOT NULL,
                        FOREIGN KEY (client_id) REFERENCES clients(client_id) ON DELETE CASCADE
                    );

                    CREATE TABLE IF NOT EXISTS client_badge_history (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        client_id TEXT NOT NULL,
                        slot_id TEXT NOT NULL,
                        badge_id TEXT NOT NULL,
                        family_id TEXT NOT NULL,
                        used_at TEXT NOT NULL,
                        FOREIGN KEY (client_id) REFERENCES clients(client_id) ON DELETE CASCADE
                    );

                    CREATE TABLE IF NOT EXISTS poster_history_snapshots (
                        snapshot_id TEXT PRIMARY KEY,
                        parent_snapshot_id TEXT,
                        client_id TEXT NOT NULL,
                        slot_id TEXT NOT NULL,
                        branch_name TEXT NOT NULL DEFAULT 'main',
                        label TEXT NOT NULL,
                        spec_json TEXT NOT NULL,
                        render_path_4x5 TEXT NOT NULL,
                        render_path_9x16 TEXT,
                        render_path_1x1 TEXT,
                        created_at TEXT NOT NULL,
                        FOREIGN KEY (client_id) REFERENCES clients(client_id) ON DELETE CASCADE
                    );

                    CREATE TABLE IF NOT EXISTS global_visual_vault (
                        vault_id TEXT PRIMARY KEY,
                        client_id TEXT NOT NULL,
                        slot_id TEXT NOT NULL,
                        target_city TEXT NOT NULL DEFAULT '',
                        post_type TEXT NOT NULL DEFAULT '',
                        blueprint_id TEXT NOT NULL DEFAULT '',
                        poster_path TEXT NOT NULL,
                        vectors_json TEXT NOT NULL,
                        layout_id TEXT NOT NULL DEFAULT '',
                        palette_key TEXT NOT NULL DEFAULT '',
                        lighting_style_id INTEGER NOT NULL DEFAULT 1,
                        created_at TEXT NOT NULL
                    );

                    CREATE TABLE IF NOT EXISTS uniqueness_scans (
                        scan_id TEXT PRIMARY KEY,
                        client_id TEXT NOT NULL,
                        slot_id TEXT NOT NULL,
                        overall_similarity_pct REAL NOT NULL,
                        zone TEXT NOT NULL,
                        colliding_layer TEXT,
                        matched_client_id TEXT,
                        layer_scores_json TEXT NOT NULL,
                        auto_rebuild_attempts INTEGER NOT NULL DEFAULT 0,
                        human_designer_alert INTEGER NOT NULL DEFAULT 0,
                        delivery_blocked INTEGER NOT NULL DEFAULT 0,
                        created_at TEXT NOT NULL
                    );

                    CREATE TABLE IF NOT EXISTS admin_asset_bank (
                        asset_id TEXT PRIMARY KEY,
                        asset_type TEXT NOT NULL,
                        name TEXT NOT NULL,
                        category_tag TEXT NOT NULL,
                        config_json TEXT NOT NULL,
                        created_at TEXT NOT NULL
                    );

                    CREATE TABLE IF NOT EXISTS client_blueprint_assignments (
                        client_id TEXT NOT NULL,
                        slot_id TEXT NOT NULL,
                        blueprint_id TEXT NOT NULL,
                        post_type TEXT NOT NULL,
                        angle_title TEXT NOT NULL,
                        assigned_at TEXT NOT NULL,
                        PRIMARY KEY (client_id, slot_id)
                    );

                    CREATE TABLE IF NOT EXISTS slot_captions (
                        client_id TEXT NOT NULL,
                        slot_id TEXT NOT NULL,
                        language_tone TEXT NOT NULL,
                        include_emojis INTEGER NOT NULL DEFAULT 1,
                        resolved_city TEXT NOT NULL,
                        hidden_headline_preserved INTEGER NOT NULL DEFAULT 0,
                        full_text TEXT NOT NULL,
                        updated_at TEXT NOT NULL,
                        PRIMARY KEY (client_id, slot_id)
                    );

                    CREATE TABLE IF NOT EXISTS export_packs (
                        export_id TEXT PRIMARY KEY,
                        client_id TEXT NOT NULL,
                        zip_path TEXT NOT NULL,
                        included_files_json TEXT NOT NULL,
                        utf8_verified INTEGER NOT NULL DEFAULT 1,
                        delivery_mode TEXT NOT NULL,
                        approval_token TEXT UNIQUE,
                        approval_status TEXT,
                        client_note TEXT,
                        auto_publish_status TEXT,
                        auto_publish_log_json TEXT,
                        created_at TEXT NOT NULL,
                        updated_at TEXT NOT NULL
                    );

                    CREATE TABLE IF NOT EXISTS users (
                        username TEXT PRIMARY KEY,
                        role TEXT NOT NULL,
                        password_hash TEXT NOT NULL,
                        salt TEXT NOT NULL,
                        must_change_password INTEGER NOT NULL DEFAULT 0,
                        created_at TEXT NOT NULL
                    );

                    CREATE TABLE IF NOT EXISTS audit_logs (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        timestamp TEXT NOT NULL,
                        username TEXT NOT NULL,
                        role TEXT NOT NULL,
                        ip_address TEXT,
                        client_id TEXT,
                        action TEXT NOT NULL,
                        detail_json TEXT NOT NULL DEFAULT '{}'
                    );

                    CREATE TABLE IF NOT EXISTS designer_sync_cache (
                        client_id TEXT NOT NULL,
                        designer_username TEXT NOT NULL,
                        file_count INTEGER NOT NULL,
                        total_bytes INTEGER NOT NULL,
                        status TEXT NOT NULL DEFAULT 'SYNCED',
                        updated_at TEXT NOT NULL,
                        PRIMARY KEY (client_id, designer_username)
                    );

                    CREATE TABLE IF NOT EXISTS client_ledger (
                        client_id TEXT PRIMARY KEY,
                        business_name TEXT NOT NULL,
                        slug TEXT NOT NULL UNIQUE,
                        locality TEXT NOT NULL,
                        target_city TEXT NOT NULL,
                        primary_whatsapp TEXT NOT NULL,
                        business_category TEXT NOT NULL,
                        plan_type TEXT NOT NULL,
                        cycle_start_date TEXT NOT NULL,
                        cycle_end_date TEXT NOT NULL,
                        payment_status TEXT NOT NULL DEFAULT 'PAID',
                        quota_total INTEGER NOT NULL DEFAULT 8,
                        quota_delivered INTEGER NOT NULL DEFAULT 0,
                        quota_pending INTEGER NOT NULL DEFAULT 8,
                        current_batch_state TEXT NOT NULL DEFAULT 'WAITING_FOR_CLIENT_SHOTS',
                        last_partial_delivery_at TEXT,
                        grace_period_started_at TEXT,
                        webpage_status TEXT NOT NULL DEFAULT 'PUBLISHED',
                        updated_at TEXT NOT NULL
                    );

                    CREATE TABLE IF NOT EXISTS whatsapp_notifications (
                        notification_id TEXT PRIMARY KEY,
                        client_id TEXT NOT NULL,
                        to_whatsapp TEXT NOT NULL,
                        template_key TEXT NOT NULL,
                        message_en TEXT NOT NULL,
                        message_hi TEXT NOT NULL,
                        delivery_status TEXT NOT NULL,
                        created_at TEXT NOT NULL
                    );

                    CREATE TABLE IF NOT EXISTS vendor_webpages (
                        slug TEXT PRIMARY KEY,
                        client_id TEXT NOT NULL,
                        business_name TEXT NOT NULL,
                        locality TEXT NOT NULL,
                        target_city TEXT NOT NULL,
                        whatsapp_number TEXT NOT NULL,
                        business_category TEXT NOT NULL,
                        offer_headline TEXT NOT NULL,
                        products_json TEXT NOT NULL DEFAULT '[]',
                        youtube_embed_url TEXT,
                        primary_hex TEXT NOT NULL DEFAULT '#1E3A8A',
                        updated_at TEXT NOT NULL
                    );

                    CREATE TABLE IF NOT EXISTS video_projects (
                        project_id TEXT PRIMARY KEY,
                        client_id TEXT NOT NULL,
                        manifest_path TEXT NOT NULL,
                        subtitle_srt_path TEXT NOT NULL,
                        manifest_json TEXT NOT NULL,
                        created_at TEXT NOT NULL
                    );
                    """
                )
                conn.commit()
            finally:
                conn.close()

    def upsert_client(
        self,
        client_id: str,
        folder_name: str,
        slug: Optional[str] = None,
        locality: Optional[str] = None,
        business_name: Optional[str] = None,
    ) -> None:
        now = _utc_now()
        with self._lock:
            conn = self._connect()
            try:
                conn.execute(
                    """
                    INSERT INTO clients (client_id, folder_name, business_name, slug, locality, created_at, updated_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(client_id) DO UPDATE SET
                        folder_name = excluded.folder_name,
                        business_name = COALESCE(excluded.business_name, clients.business_name),
                        slug = COALESCE(excluded.slug, clients.slug),
                        locality = COALESCE(excluded.locality, clients.locality),
                        updated_at = excluded.updated_at
                    """,
                    (client_id, folder_name, business_name, slug, locality, now, now),
                )
                conn.commit()
            finally:
                conn.close()

    def record_ingested_file(
        self,
        *,
        client_id: str,
        folder_name: str,
        slug: str,
        locality: str,
        batch_name: str,
        relative_path: str,
        filename: str,
        asset_kind: str,
        source_path: str,
        dest_path: str,
        sha256: str,
        size_bytes: int,
        stability_verified: bool = True,
        sha256_verified: bool = True,
    ) -> None:
        now = _utc_now()
        with self._lock:
            conn = self._connect()
            try:
                conn.execute(
                    """
                    INSERT INTO clients (client_id, folder_name, slug, locality, created_at, updated_at)
                    VALUES (?, ?, ?, ?, ?, ?)
                    ON CONFLICT(client_id) DO UPDATE SET
                        folder_name = excluded.folder_name,
                        slug = COALESCE(clients.slug, excluded.slug),
                        locality = COALESCE(clients.locality, excluded.locality),
                        updated_at = excluded.updated_at
                    """,
                    (client_id, folder_name, slug, locality, now, now),
                )

                conn.execute(
                    """
                    INSERT INTO ingested_files (
                        client_id, batch_name, relative_path, filename, asset_kind,
                        source_path, dest_path, sha256, size_bytes,
                        stability_verified, sha256_verified, ingested_at
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(client_id, relative_path) DO UPDATE SET
                        batch_name = excluded.batch_name,
                        filename = excluded.filename,
                        asset_kind = excluded.asset_kind,
                        source_path = excluded.source_path,
                        dest_path = excluded.dest_path,
                        sha256 = excluded.sha256,
                        size_bytes = excluded.size_bytes,
                        stability_verified = excluded.stability_verified,
                        sha256_verified = excluded.sha256_verified,
                        ingested_at = excluded.ingested_at
                    """,
                    (
                        client_id,
                        batch_name,
                        relative_path,
                        filename,
                        asset_kind,
                        source_path,
                        dest_path,
                        sha256,
                        size_bytes,
                        1 if stability_verified else 0,
                        1 if sha256_verified else 0,
                        now,
                    ),
                )

                # Update asset shortcut paths
                if asset_kind == "meta":
                    conn.execute(
                        "UPDATE clients SET meta_path = ?, updated_at = ? WHERE client_id = ?",
                        (dest_path, now, client_id),
                    )
                elif asset_kind == "brand_source":
                    conn.execute(
                        "UPDATE clients SET brand_source_path = ?, updated_at = ? WHERE client_id = ?",
                        (dest_path, now, client_id),
                    )
                elif asset_kind == "logo":
                    conn.execute(
                        "UPDATE clients SET raw_logo_path = ?, updated_at = ? WHERE client_id = ?",
                        (dest_path, now, client_id),
                    )

                # Track batch summary when inside Batch_XX
                if batch_name:
                    row = conn.execute(
                        """
                        SELECT COUNT(*) AS cnt, COALESCE(SUM(size_bytes), 0) AS total
                        FROM ingested_files
                        WHERE client_id = ? AND batch_name = ? AND sha256_verified = 1
                        """,
                        (client_id, batch_name),
                    ).fetchone()
                    conn.execute(
                        """
                        INSERT INTO batches (client_id, batch_name, status, verified_file_count, verified_bytes, updated_at)
                        VALUES (?, ?, 'VERIFIED', ?, ?, ?)
                        ON CONFLICT(client_id, batch_name) DO UPDATE SET
                            status = 'VERIFIED',
                            verified_file_count = excluded.verified_file_count,
                            verified_bytes = excluded.verified_bytes,
                            updated_at = excluded.updated_at
                        """,
                        (client_id, batch_name, int(row["cnt"]), int(row["total"]), now),
                    )

                self._recompute_client_metrics(conn, client_id, now)
                conn.commit()
            finally:
                conn.close()

    def _recompute_client_metrics(
        self, conn: sqlite3.Connection, client_id: str, now: str
    ) -> None:
        photo_row = conn.execute(
            """
            SELECT COUNT(*) AS cnt
            FROM ingested_files
            WHERE client_id = ? AND asset_kind = 'shot' AND sha256_verified = 1
            """,
            (client_id,),
        ).fetchone()
        bytes_row = conn.execute(
            """
            SELECT COALESCE(SUM(size_bytes), 0) AS total
            FROM ingested_files
            WHERE client_id = ? AND sha256_verified = 1
            """,
            (client_id,),
        ).fetchone()
        batch_row = conn.execute(
            """
            SELECT COUNT(DISTINCT batch_name) AS cnt
            FROM ingested_files
            WHERE client_id = ? AND batch_name != '' AND sha256_verified = 1
            """,
            (client_id,),
        ).fetchone()

        client_row = conn.execute(
            "SELECT status, schema_valid FROM clients WHERE client_id = ?",
            (client_id,),
        ).fetchone()

        photo_count = int(photo_row["cnt"])
        total_bytes = int(bytes_row["total"])
        batch_count = int(batch_row["cnt"])

        current_status = client_row["status"] if client_row else "ACTIVE_PARTIAL"
        schema_valid = bool(client_row["schema_valid"]) if client_row else False

        if current_status not in (
            "READY_FOR_PREFLIGHT",
            "READY_FOR_PLANNING",
            "READY_FOR_PHOTOGRAPHY",
            "READY_FOR_CAMERA_STUDIO",
            "READY_FOR_DESIGN_STUDIO",
            "READY_FOR_BADGE_STUDIO",
            "READY_FOR_UNIQUENESS_GATE",
            "READY_FOR_EXPORT",
            "EXPORTED",
        ):
            new_status = "VERIFIED" if (schema_valid and photo_count > 0) else "ACTIVE_PARTIAL"
        else:
            new_status = current_status

        conn.execute(
            """
            UPDATE clients
            SET batch_count = ?,
                verified_photo_count = ?,
                total_verified_bytes = ?,
                status = ?,
                updated_at = ?
            WHERE client_id = ?
            """,
            (batch_count, photo_count, total_bytes, new_status, now, client_id),
        )

    def update_schema_status(
        self,
        client_id: str,
        *,
        valid: bool,
        error: Optional[str] = None,
        business_name: Optional[str] = None,
        slug: Optional[str] = None,
        locality: Optional[str] = None,
        meta_path: Optional[str] = None,
    ) -> None:
        now = _utc_now()
        with self._lock:
            conn = self._connect()
            try:
                conn.execute(
                    """
                    UPDATE clients
                    SET schema_valid = ?,
                        schema_error = ?,
                        business_name = COALESCE(?, business_name),
                        slug = COALESCE(?, slug),
                        locality = COALESCE(?, locality),
                        meta_path = COALESCE(?, meta_path),
                        updated_at = ?
                    WHERE client_id = ?
                    """,
                    (
                        1 if valid else 0,
                        error,
                        business_name,
                        slug,
                        locality,
                        meta_path,
                        now,
                        client_id,
                    ),
                )
                self._recompute_client_metrics(conn, client_id, now)
                conn.commit()
            finally:
                conn.close()

    def update_brand_colors(
        self,
        client_id: str,
        *,
        primary_hex: str,
        secondary_hex: str,
        accent_hex: str,
    ) -> None:
        now = _utc_now()
        with self._lock:
            conn = self._connect()
            try:
                conn.execute(
                    """
                    UPDATE clients
                    SET primary_hex = ?,
                        secondary_hex = ?,
                        accent_hex = ?,
                        updated_at = ?
                    WHERE client_id = ?
                    """,
                    (primary_hex, secondary_hex, accent_hex, now, client_id),
                )
                conn.commit()
            finally:
                conn.close()

    def update_brand_assets(
        self,
        client_id: str,
        *,
        primary_hex: str,
        secondary_hex: str,
        accent_hex: str,
        dark_path: str,
        light_path: str,
        icon_path: str,
        is_auto_monogram: bool,
    ) -> None:
        now = _utc_now()
        with self._lock:
            conn = self._connect()
            try:
                conn.execute(
                    """
                    UPDATE clients
                    SET primary_hex = ?,
                        secondary_hex = ?,
                        accent_hex = ?,
                        logo_dark_path = ?,
                        logo_light_path = ?,
                        logo_icon_path = ?,
                        logo_ready = 1,
                        is_auto_monogram = ?,
                        updated_at = ?
                    WHERE client_id = ?
                    """,
                    (
                        primary_hex,
                        secondary_hex,
                        accent_hex,
                        dark_path,
                        light_path,
                        icon_path,
                        1 if is_auto_monogram else 0,
                        now,
                        client_id,
                    ),
                )
                conn.commit()
            finally:
                conn.close()

    def transition_client_status(self, client_id: str, status: str) -> None:
        allowed = {
            "ACTIVE_PARTIAL",
            "VERIFIED",
            "READY_FOR_PREFLIGHT",
            "READY_FOR_PLANNING",
            "READY_FOR_PHOTOGRAPHY",
            "READY_FOR_CAMERA_STUDIO",
            "READY_FOR_DESIGN_STUDIO",
            "READY_FOR_BADGE_STUDIO",
            "READY_FOR_UNIQUENESS_GATE",
            "READY_FOR_EXPORT",
            "EXPORTED",
        }
        if status not in allowed:
            raise ValueError(f"Unsupported status {status!r}; expected one of {allowed}")
        now = _utc_now()
        with self._lock:
            conn = self._connect()
            try:
                conn.execute(
                    "UPDATE clients SET status = ?, updated_at = ? WHERE client_id = ?",
                    (status, now, client_id),
                )
                conn.commit()
            finally:
                conn.close()

    def upsert_photo_preflight(
        self,
        *,
        client_id: str,
        shot_name: str,
        relative_path: str,
        quality: dict[str, Any],
        options: dict[str, Any],
        enhanced_path: Optional[str] = None,
        cutout_path: Optional[str] = None,
        is_manual_override: bool = False,
    ) -> dict[str, Any]:
        now = _utc_now()
        quality_json = json.dumps(quality)
        options_json = json.dumps(options)
        with self._lock:
            conn = self._connect()
            try:
                conn.execute(
                    """
                    INSERT INTO photo_preflight (
                        client_id, shot_name, relative_path, quality_json, options_json,
                        enhanced_path, cutout_path, is_manual_override, updated_at
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(client_id, shot_name) DO UPDATE SET
                        relative_path = excluded.relative_path,
                        quality_json = excluded.quality_json,
                        options_json = excluded.options_json,
                        enhanced_path = COALESCE(excluded.enhanced_path, photo_preflight.enhanced_path),
                        cutout_path = COALESCE(excluded.cutout_path, photo_preflight.cutout_path),
                        is_manual_override = excluded.is_manual_override,
                        updated_at = excluded.updated_at
                    """,
                    (
                        client_id,
                        shot_name,
                        relative_path,
                        quality_json,
                        options_json,
                        enhanced_path,
                        cutout_path,
                        1 if is_manual_override else 0,
                        now,
                    ),
                )
                conn.commit()
                row = conn.execute(
                    "SELECT * FROM photo_preflight WHERE client_id = ? AND shot_name = ?",
                    (client_id, shot_name),
                ).fetchone()
                return self._decode_preflight_row(row)
            finally:
                conn.close()

    def _decode_preflight_row(self, row: sqlite3.Row) -> dict[str, Any]:
        data = dict(row)
        data["quality"] = json.loads(data.pop("quality_json"))
        data["options"] = json.loads(data.pop("options_json"))
        data["is_manual_override"] = bool(data["is_manual_override"])
        return data

    def get_photo_preflight(self, client_id: str, shot_name: str) -> Optional[dict[str, Any]]:
        with self._lock:
            conn = self._connect()
            try:
                row = conn.execute(
                    "SELECT * FROM photo_preflight WHERE client_id = ? AND shot_name = ?",
                    (client_id, shot_name),
                ).fetchone()
                return self._decode_preflight_row(row) if row else None
            finally:
                conn.close()

    def list_photo_preflight(self, client_id: str) -> list[dict[str, Any]]:
        with self._lock:
            conn = self._connect()
            try:
                rows = conn.execute(
                    "SELECT * FROM photo_preflight WHERE client_id = ? ORDER BY shot_name ASC",
                    (client_id,),
                ).fetchall()
                return [self._decode_preflight_row(r) for r in rows]
            finally:
                conn.close()

    # ------------------------------------------------------------------
    # Sprint 3: Content Calendars & Pre-Production Planning Specs
    # ------------------------------------------------------------------

    def replace_content_calendar(
        self, client_id: str, slots: list[dict[str, Any]]
    ) -> list[dict[str, Any]]:
        now = _utc_now()
        with self._lock:
            conn = self._connect()
            try:
                conn.execute("DELETE FROM planning_specs WHERE client_id = ?", (client_id,))
                conn.execute("DELETE FROM content_calendars WHERE client_id = ?", (client_id,))
                for slot in slots:
                    conn.execute(
                        """
                        INSERT INTO content_calendars (
                            slot_id, client_id, target_city, plan_duration, scheduled_date,
                            is_festival, festival_name, cultural_mood, festive_props,
                            post_type, status, updated_at
                        )
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            slot["slot_id"],
                            client_id,
                            slot["target_city"],
                            slot["plan_duration"],
                            slot["scheduled_date"],
                            1 if slot.get("is_festival") else 0,
                            slot.get("festival_name", ""),
                            slot.get("cultural_mood", ""),
                            slot.get("festive_props", ""),
                            slot["post_type"],
                            slot.get("status", "PLANNED"),
                            now,
                        ),
                    )
                conn.commit()
            finally:
                conn.close()
        return self.list_content_calendar(client_id)

    def _decode_calendar_row(self, row: sqlite3.Row) -> dict[str, Any]:
        data = dict(row)
        data["is_festival"] = bool(data["is_festival"])
        return data

    def list_content_calendar(self, client_id: str) -> list[dict[str, Any]]:
        with self._lock:
            conn = self._connect()
            try:
                rows = conn.execute(
                    "SELECT * FROM content_calendars WHERE client_id = ? ORDER BY scheduled_date ASC, slot_id ASC",
                    (client_id,),
                ).fetchall()
                return [self._decode_calendar_row(r) for r in rows]
            finally:
                conn.close()

    def get_calendar_slot(self, client_id: str, slot_id: str) -> Optional[dict[str, Any]]:
        with self._lock:
            conn = self._connect()
            try:
                row = conn.execute(
                    "SELECT * FROM content_calendars WHERE client_id = ? AND slot_id = ?",
                    (client_id, slot_id),
                ).fetchone()
                return self._decode_calendar_row(row) if row else None
            finally:
                conn.close()

    def upsert_planning_spec(
        self,
        *,
        slot_id: str,
        client_id: str,
        plan: dict[str, Any],
        master_prompt: str,
        negative_prompt: str,
    ) -> dict[str, Any]:
        now = _utc_now()
        with self._lock:
            conn = self._connect()
            try:
                conn.execute(
                    """
                    INSERT INTO planning_specs (
                        slot_id, client_id, plan_json, master_prompt, negative_prompt, updated_at
                    )
                    VALUES (?, ?, ?, ?, ?, ?)
                    ON CONFLICT(slot_id) DO UPDATE SET
                        plan_json = excluded.plan_json,
                        master_prompt = excluded.master_prompt,
                        negative_prompt = excluded.negative_prompt,
                        updated_at = excluded.updated_at
                    """,
                    (
                        slot_id,
                        client_id,
                        json.dumps(plan),
                        master_prompt,
                        negative_prompt,
                        now,
                    ),
                )
                conn.execute(
                    "UPDATE content_calendars SET status = 'CONFIGURED', updated_at = ? WHERE slot_id = ?",
                    (now, slot_id),
                )
                conn.commit()
                row = conn.execute(
                    "SELECT * FROM planning_specs WHERE slot_id = ?", (slot_id,)
                ).fetchone()
                return self._decode_planning_row(row)
            finally:
                conn.close()

    def _decode_planning_row(self, row: sqlite3.Row) -> dict[str, Any]:
        data = dict(row)
        data["plan"] = json.loads(data.pop("plan_json"))
        return data

    def get_planning_spec(self, client_id: str, slot_id: str) -> Optional[dict[str, Any]]:
        with self._lock:
            conn = self._connect()
            try:
                row = conn.execute(
                    "SELECT * FROM planning_specs WHERE client_id = ? AND slot_id = ?",
                    (client_id, slot_id),
                ).fetchone()
                return self._decode_planning_row(row) if row else None
            finally:
                conn.close()

    def list_planning_specs(self, client_id: str) -> list[dict[str, Any]]:
        with self._lock:
            conn = self._connect()
            try:
                rows = conn.execute(
                    "SELECT * FROM planning_specs WHERE client_id = ? ORDER BY updated_at ASC",
                    (client_id,),
                ).fetchall()
                return [self._decode_planning_row(r) for r in rows]
            finally:
                conn.close()

    # ------------------------------------------------------------------
    # Sprint 4: Photography Specs, Custom Scene Kits & Rotation History
    # ------------------------------------------------------------------

    def get_custom_scene_kit(self, family_id: str) -> Optional[dict[str, Any]]:
        with self._lock:
            conn = self._connect()
            try:
                row = conn.execute(
                    "SELECT * FROM custom_scene_kits WHERE family_id = ?",
                    (family_id,),
                ).fetchone()
                if not row:
                    return None
                return json.loads(row["kit_json"])
            finally:
                conn.close()

    def save_custom_scene_kit(self, kit: dict[str, Any]) -> dict[str, Any]:
        now = _utc_now()
        with self._lock:
            conn = self._connect()
            try:
                conn.execute(
                    """
                    INSERT INTO custom_scene_kits (family_id, family_name, default_environment, kit_json, created_at)
                    VALUES (?, ?, ?, ?, ?)
                    ON CONFLICT(family_id) DO UPDATE SET
                        family_name = excluded.family_name,
                        default_environment = excluded.default_environment,
                        kit_json = excluded.kit_json
                    """,
                    (
                        kit["family_id"],
                        kit["family_name"],
                        kit["default_environment"],
                        json.dumps(kit),
                        now,
                    ),
                )
                conn.commit()
            finally:
                conn.close()
        return kit

    def list_custom_scene_kits(self) -> dict[str, dict[str, Any]]:
        with self._lock:
            conn = self._connect()
            try:
                rows = conn.execute("SELECT * FROM custom_scene_kits").fetchall()
                return {r["family_id"]: json.loads(r["kit_json"]) for r in rows}
            finally:
                conn.close()

    def get_rotation_history(
        self, client_id: str, family_id: Optional[str] = None
    ) -> list[dict[str, Any]]:
        with self._lock:
            conn = self._connect()
            try:
                if family_id:
                    rows = conn.execute(
                        """
                        SELECT * FROM client_rotation_history
                        WHERE client_id = ? AND family_id = ?
                        ORDER BY id ASC
                        """,
                        (client_id, family_id),
                    ).fetchall()
                else:
                    rows = conn.execute(
                        "SELECT * FROM client_rotation_history WHERE client_id = ? ORDER BY id ASC",
                        (client_id,),
                    ).fetchall()
                return [dict(r) for r in rows]
            finally:
                conn.close()

    def record_rotation_usage(
        self,
        *,
        client_id: str,
        family_id: str,
        lighting_style_id: int,
        surface: str,
        foreground: str,
        background: str,
    ) -> None:
        now = _utc_now()
        with self._lock:
            conn = self._connect()
            try:
                conn.execute(
                    """
                    INSERT INTO client_rotation_history (
                        client_id, family_id, lighting_style_id, surface, foreground, background, used_at
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (client_id, family_id, lighting_style_id, surface, foreground, background, now),
                )
                conn.commit()
            finally:
                conn.close()

    def upsert_photography_spec(
        self,
        *,
        client_id: str,
        slot_id: str | int,
        spec: dict[str, Any],
    ) -> dict[str, Any]:
        now = _utc_now()
        slot_key = str(slot_id)
        layers = spec["scene_layers"]
        with self._lock:
            conn = self._connect()
            try:
                conn.execute(
                    """
                    INSERT INTO photography_specs (
                        slot_id, client_id, family_id, lighting_style_id,
                        surface, foreground, background, spec_json, updated_at
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(slot_id) DO UPDATE SET
                        family_id = excluded.family_id,
                        lighting_style_id = excluded.lighting_style_id,
                        surface = excluded.surface,
                        foreground = excluded.foreground,
                        background = excluded.background,
                        spec_json = excluded.spec_json,
                        updated_at = excluded.updated_at
                    """,
                    (
                        slot_key,
                        client_id,
                        spec["product_family"],
                        int(spec["lighting_style_id"]),
                        layers["surface"],
                        layers["foreground"],
                        layers["background"],
                        json.dumps(spec),
                        now,
                    ),
                )
                conn.commit()
                row = conn.execute(
                    "SELECT * FROM photography_specs WHERE slot_id = ?", (slot_key,)
                ).fetchone()
                return self._decode_photography_row(row)
            finally:
                conn.close()

    def _decode_photography_row(self, row: sqlite3.Row) -> dict[str, Any]:
        data = dict(row)
        data["spec"] = json.loads(data.pop("spec_json"))
        return data

    def get_photography_spec(
        self, client_id: str, slot_id: str | int
    ) -> Optional[dict[str, Any]]:
        with self._lock:
            conn = self._connect()
            try:
                row = conn.execute(
                    "SELECT * FROM photography_specs WHERE client_id = ? AND slot_id = ?",
                    (client_id, str(slot_id)),
                ).fetchone()
                return self._decode_photography_row(row) if row else None
            finally:
                conn.close()

    def list_photography_specs(self, client_id: str) -> list[dict[str, Any]]:
        with self._lock:
            conn = self._connect()
            try:
                rows = conn.execute(
                    "SELECT * FROM photography_specs WHERE client_id = ? ORDER BY updated_at ASC",
                    (client_id,),
                ).fetchall()
                return [self._decode_photography_row(r) for r in rows]
            finally:
                conn.close()

    # ------------------------------------------------------------------
    # Sprint 5: Live Camera Studio Specs & Cost-Safe Commit Counter
    # ------------------------------------------------------------------

    def upsert_camera_studio_spec(
        self,
        *,
        client_id: str,
        slot_id: str | int,
        spec: dict[str, Any],
        candidate_path: Optional[str] = None,
        committed_path: Optional[str] = None,
        commit_count: Optional[int] = None,
    ) -> dict[str, Any]:
        now = _utc_now()
        slot_key = str(slot_id)
        with self._lock:
            conn = self._connect()
            try:
                existing = conn.execute(
                    "SELECT candidate_path, committed_path, commit_count FROM camera_studio_specs WHERE slot_id = ?",
                    (slot_key,),
                ).fetchone()
                final_candidate = candidate_path if candidate_path is not None else (existing["candidate_path"] if existing else None)
                final_committed = committed_path if committed_path is not None else (existing["committed_path"] if existing else None)
                final_count = commit_count if commit_count is not None else (int(existing["commit_count"]) if existing else int(spec.get("commit_count", 0)))

                spec_copy = dict(spec)
                spec_copy["commit_count"] = final_count

                conn.execute(
                    """
                    INSERT INTO camera_studio_specs (
                        slot_id, client_id, spec_json, candidate_path, committed_path, commit_count, updated_at
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(slot_id) DO UPDATE SET
                        spec_json = excluded.spec_json,
                        candidate_path = excluded.candidate_path,
                        committed_path = excluded.committed_path,
                        commit_count = excluded.commit_count,
                        updated_at = excluded.updated_at
                    """,
                    (
                        slot_key,
                        client_id,
                        json.dumps(spec_copy),
                        final_candidate,
                        final_committed,
                        final_count,
                        now,
                    ),
                )
                conn.commit()
                row = conn.execute(
                    "SELECT * FROM camera_studio_specs WHERE slot_id = ?", (slot_key,)
                ).fetchone()
                return self._decode_camera_row(row)
            finally:
                conn.close()

    def _decode_camera_row(self, row: sqlite3.Row) -> dict[str, Any]:
        data = dict(row)
        data["spec"] = json.loads(data.pop("spec_json"))
        data["commit_count"] = int(data["commit_count"])
        return data

    def get_camera_studio_spec(
        self, client_id: str, slot_id: str | int
    ) -> Optional[dict[str, Any]]:
        with self._lock:
            conn = self._connect()
            try:
                row = conn.execute(
                    "SELECT * FROM camera_studio_specs WHERE client_id = ? AND slot_id = ?",
                    (client_id, str(slot_id)),
                ).fetchone()
                return self._decode_camera_row(row) if row else None
            finally:
                conn.close()

    def list_camera_studio_specs(self, client_id: str) -> list[dict[str, Any]]:
        with self._lock:
            conn = self._connect()
            try:
                rows = conn.execute(
                    "SELECT * FROM camera_studio_specs WHERE client_id = ? ORDER BY updated_at ASC",
                    (client_id,),
                ).fetchall()
                return [self._decode_camera_row(r) for r in rows]
            finally:
                conn.close()

    # ------------------------------------------------------------------
    # Sprint 6: Design Specs & 1-Year / 144-Post Palette Anti-Repeat Memory
    # ------------------------------------------------------------------

    def get_recent_palette_keys(
        self, client_id: str, limit: int = 144
    ) -> list[str]:
        with self._lock:
            conn = self._connect()
            try:
                rows = conn.execute(
                    """
                    SELECT palette_key FROM client_palette_history
                    WHERE client_id = ?
                    ORDER BY id DESC
                    LIMIT ?
                    """,
                    (client_id, int(limit)),
                ).fetchall()
                return [r["palette_key"] for r in rows]
            finally:
                conn.close()

    def record_palette_usage(
        self,
        *,
        client_id: str,
        slot_id: str | int,
        palette_key: str,
        mood_id: str,
        post_type: str,
    ) -> None:
        now = _utc_now()
        with self._lock:
            conn = self._connect()
            try:
                conn.execute(
                    """
                    INSERT INTO client_palette_history (
                        client_id, slot_id, palette_key, mood_id, post_type, used_at
                    )
                    VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (client_id, str(slot_id), palette_key, mood_id, post_type, now),
                )
                conn.commit()
            finally:
                conn.close()

    def upsert_design_spec(
        self,
        *,
        client_id: str,
        slot_id: str | int,
        spec: dict[str, Any],
        renders: Optional[dict[str, str]] = None,
    ) -> dict[str, Any]:
        now = _utc_now()
        slot_key = str(slot_id)
        with self._lock:
            conn = self._connect()
            try:
                existing = conn.execute(
                    "SELECT renders_json FROM design_specs WHERE slot_id = ?",
                    (slot_key,),
                ).fetchone()
                final_renders = (
                    renders
                    if renders is not None
                    else (json.loads(existing["renders_json"]) if existing else {})
                )
                conn.execute(
                    """
                    INSERT INTO design_specs (slot_id, client_id, spec_json, renders_json, updated_at)
                    VALUES (?, ?, ?, ?, ?)
                    ON CONFLICT(slot_id) DO UPDATE SET
                        spec_json = excluded.spec_json,
                        renders_json = excluded.renders_json,
                        updated_at = excluded.updated_at
                    """,
                    (slot_key, client_id, json.dumps(spec), json.dumps(final_renders), now),
                )
                conn.commit()
                row = conn.execute(
                    "SELECT * FROM design_specs WHERE slot_id = ?", (slot_key,)
                ).fetchone()
                return self._decode_design_row(row)
            finally:
                conn.close()

    def _decode_design_row(self, row: sqlite3.Row) -> dict[str, Any]:
        data = dict(row)
        data["spec"] = json.loads(data.pop("spec_json"))
        data["renders"] = json.loads(data.pop("renders_json"))
        return data

    def get_design_spec(
        self, client_id: str, slot_id: str | int
    ) -> Optional[dict[str, Any]]:
        with self._lock:
            conn = self._connect()
            try:
                row = conn.execute(
                    "SELECT * FROM design_specs WHERE client_id = ? AND slot_id = ?",
                    (client_id, str(slot_id)),
                ).fetchone()
                return self._decode_design_row(row) if row else None
            finally:
                conn.close()

    def list_design_specs(self, client_id: str) -> list[dict[str, Any]]:
        with self._lock:
            conn = self._connect()
            try:
                rows = conn.execute(
                    "SELECT * FROM design_specs WHERE client_id = ? ORDER BY updated_at ASC",
                    (client_id,),
                ).fetchall()
                return [self._decode_design_row(r) for r in rows]
            finally:
                conn.close()

    # ------------------------------------------------------------------
    # Sprint 7: Badge Studio Specs, 12-Mo Rotation & Branching History
    # ------------------------------------------------------------------

    def get_recent_badge_ids(self, client_id: str, limit: int = 144) -> list[str]:
        with self._lock:
            conn = self._connect()
            try:
                rows = conn.execute(
                    "SELECT badge_id FROM client_badge_history WHERE client_id = ? ORDER BY id DESC LIMIT ?",
                    (client_id, int(limit)),
                ).fetchall()
                return [r["badge_id"] for r in rows]
            finally:
                conn.close()

    def record_badge_usage(
        self,
        *,
        client_id: str,
        slot_id: str | int,
        badge_id: str,
        family_id: str,
    ) -> None:
        now = _utc_now()
        with self._lock:
            conn = self._connect()
            try:
                conn.execute(
                    """
                    INSERT INTO client_badge_history (client_id, slot_id, badge_id, family_id, used_at)
                    VALUES (?, ?, ?, ?, ?)
                    """,
                    (client_id, str(slot_id), badge_id, family_id, now),
                )
                conn.commit()
            finally:
                conn.close()

    def upsert_badge_studio_spec(
        self,
        *,
        client_id: str,
        slot_id: str | int,
        spec: dict[str, Any],
        renders: Optional[dict[str, str]] = None,
    ) -> dict[str, Any]:
        now = _utc_now()
        slot_key = str(slot_id)
        with self._lock:
            conn = self._connect()
            try:
                existing = conn.execute(
                    "SELECT renders_json FROM badge_studio_specs WHERE slot_id = ?",
                    (slot_key,),
                ).fetchone()
                final_renders = (
                    renders
                    if renders is not None
                    else (json.loads(existing["renders_json"]) if existing else {})
                )
                conn.execute(
                    """
                    INSERT INTO badge_studio_specs (slot_id, client_id, spec_json, renders_json, updated_at)
                    VALUES (?, ?, ?, ?, ?)
                    ON CONFLICT(slot_id) DO UPDATE SET
                        spec_json = excluded.spec_json,
                        renders_json = excluded.renders_json,
                        updated_at = excluded.updated_at
                    """,
                    (slot_key, client_id, json.dumps(spec), json.dumps(final_renders), now),
                )
                conn.commit()
                row = conn.execute(
                    "SELECT * FROM badge_studio_specs WHERE slot_id = ?", (slot_key,)
                ).fetchone()
                return self._decode_design_row(row)
            finally:
                conn.close()

    def get_badge_studio_spec(
        self, client_id: str, slot_id: str | int
    ) -> Optional[dict[str, Any]]:
        with self._lock:
            conn = self._connect()
            try:
                row = conn.execute(
                    "SELECT * FROM badge_studio_specs WHERE client_id = ? AND slot_id = ?",
                    (client_id, str(slot_id)),
                ).fetchone()
                return self._decode_design_row(row) if row else None
            finally:
                conn.close()

    def list_badge_studio_specs(self, client_id: str) -> list[dict[str, Any]]:
        with self._lock:
            conn = self._connect()
            try:
                rows = conn.execute(
                    "SELECT * FROM badge_studio_specs WHERE client_id = ? ORDER BY updated_at ASC",
                    (client_id,),
                ).fetchall()
                return [self._decode_design_row(r) for r in rows]
            finally:
                conn.close()

    def create_history_snapshot(
        self,
        *,
        snapshot_id: str,
        parent_snapshot_id: Optional[str],
        client_id: str,
        slot_id: str | int,
        branch_name: str,
        label: str,
        spec: dict[str, Any],
        render_path_4x5: str,
        render_path_9x16: Optional[str] = None,
        render_path_1x1: Optional[str] = None,
    ) -> dict[str, Any]:
        now = _utc_now()
        with self._lock:
            conn = self._connect()
            try:
                conn.execute(
                    """
                    INSERT INTO poster_history_snapshots (
                        snapshot_id, parent_snapshot_id, client_id, slot_id, branch_name,
                        label, spec_json, render_path_4x5, render_path_9x16, render_path_1x1, created_at
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        snapshot_id,
                        parent_snapshot_id,
                        client_id,
                        str(slot_id),
                        branch_name,
                        label,
                        json.dumps(spec),
                        render_path_4x5,
                        render_path_9x16,
                        render_path_1x1,
                        now,
                    ),
                )
                conn.commit()
                row = conn.execute(
                    "SELECT * FROM poster_history_snapshots WHERE snapshot_id = ?",
                    (snapshot_id,),
                ).fetchone()
                return self._decode_snapshot_row(row)
            finally:
                conn.close()

    def _decode_snapshot_row(self, row: sqlite3.Row) -> dict[str, Any]:
        data = dict(row)
        data["spec_json"] = json.loads(data["spec_json"])
        return data

    def list_history_snapshots(
        self, client_id: str, slot_id: str | int
    ) -> list[dict[str, Any]]:
        with self._lock:
            conn = self._connect()
            try:
                rows = conn.execute(
                    """
                    SELECT * FROM poster_history_snapshots
                    WHERE client_id = ? AND slot_id = ?
                    ORDER BY created_at ASC, rowid ASC
                    """,
                    (client_id, str(slot_id)),
                ).fetchall()
                return [self._decode_snapshot_row(r) for r in rows]
            finally:
                conn.close()

    def get_history_snapshot(
        self, client_id: str, slot_id: str | int, snapshot_id: str
    ) -> Optional[dict[str, Any]]:
        with self._lock:
            conn = self._connect()
            try:
                row = conn.execute(
                    """
                    SELECT * FROM poster_history_snapshots
                    WHERE client_id = ? AND slot_id = ? AND snapshot_id = ?
                    """,
                    (client_id, str(slot_id), snapshot_id),
                ).fetchone()
                return self._decode_snapshot_row(row) if row else None
            finally:
                conn.close()

    # ------------------------------------------------------------------
    # Sprint 8: Global Visual Vault, Scans, Admin Bank & 144 Assignments
    # ------------------------------------------------------------------

    def add_vault_entry(
        self,
        *,
        vault_id: str,
        client_id: str,
        slot_id: str | int,
        target_city: str,
        post_type: str,
        blueprint_id: str,
        poster_path: str,
        vectors: dict[str, list[float]],
        layout_id: str,
        palette_key: str,
        lighting_style_id: int,
    ) -> dict[str, Any]:
        now = _utc_now()
        with self._lock:
            conn = self._connect()
            try:
                conn.execute(
                    """
                    INSERT INTO global_visual_vault (
                        vault_id, client_id, slot_id, target_city, post_type, blueprint_id,
                        poster_path, vectors_json, layout_id, palette_key, lighting_style_id, created_at
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        vault_id,
                        client_id,
                        str(slot_id),
                        target_city,
                        post_type,
                        blueprint_id,
                        poster_path,
                        json.dumps(vectors),
                        layout_id,
                        palette_key,
                        int(lighting_style_id),
                        now,
                    ),
                )
                conn.commit()
                row = conn.execute(
                    "SELECT * FROM global_visual_vault WHERE vault_id = ?", (vault_id,)
                ).fetchone()
                d = dict(row)
                d["vectors"] = json.loads(d.pop("vectors_json"))
                return d
            finally:
                conn.close()

    def list_vault_entries(self) -> list[dict[str, Any]]:
        with self._lock:
            conn = self._connect()
            try:
                rows = conn.execute(
                    "SELECT * FROM global_visual_vault ORDER BY created_at ASC"
                ).fetchall()
                out = []
                for r in rows:
                    d = dict(r)
                    d["vectors"] = json.loads(d.pop("vectors_json"))
                    out.append(d)
                return out
            finally:
                conn.close()

    def record_uniqueness_scan(
        self,
        *,
        scan_id: str,
        client_id: str,
        slot_id: str | int,
        overall_similarity_pct: float,
        zone: str,
        colliding_layer: Optional[str],
        matched_client_id: Optional[str],
        layer_scores: dict[str, float],
        auto_rebuild_attempts: int,
        human_designer_alert: bool,
        delivery_blocked: bool,
    ) -> dict[str, Any]:
        now = _utc_now()
        with self._lock:
            conn = self._connect()
            try:
                conn.execute(
                    """
                    INSERT INTO uniqueness_scans (
                        scan_id, client_id, slot_id, overall_similarity_pct, zone,
                        colliding_layer, matched_client_id, layer_scores_json,
                        auto_rebuild_attempts, human_designer_alert, delivery_blocked, created_at
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        scan_id,
                        client_id,
                        str(slot_id),
                        float(overall_similarity_pct),
                        zone,
                        colliding_layer,
                        matched_client_id,
                        json.dumps(layer_scores),
                        int(auto_rebuild_attempts),
                        1 if human_designer_alert else 0,
                        1 if delivery_blocked else 0,
                        now,
                    ),
                )
                conn.commit()
                row = conn.execute(
                    "SELECT * FROM uniqueness_scans WHERE scan_id = ?", (scan_id,)
                ).fetchone()
                return self._decode_scan_row(row)
            finally:
                conn.close()

    def _decode_scan_row(self, row: sqlite3.Row) -> dict[str, Any]:
        d = dict(row)
        d["layer_scores"] = json.loads(d.pop("layer_scores_json"))
        d["human_designer_alert"] = bool(d["human_designer_alert"])
        d["delivery_blocked"] = bool(d["delivery_blocked"])
        return d

    def get_latest_uniqueness_scan(
        self, client_id: str, slot_id: str | int
    ) -> Optional[dict[str, Any]]:
        with self._lock:
            conn = self._connect()
            try:
                row = conn.execute(
                    """
                    SELECT * FROM uniqueness_scans
                    WHERE client_id = ? AND slot_id = ?
                    ORDER BY created_at DESC, rowid DESC
                    LIMIT 1
                    """,
                    (client_id, str(slot_id)),
                ).fetchone()
                return self._decode_scan_row(row) if row else None
            finally:
                conn.close()

    def list_client_uniqueness_scans(self, client_id: str) -> list[dict[str, Any]]:
        with self._lock:
            conn = self._connect()
            try:
                rows = conn.execute(
                    "SELECT * FROM uniqueness_scans WHERE client_id = ? ORDER BY created_at DESC",
                    (client_id,),
                ).fetchall()
                return [self._decode_scan_row(r) for r in rows]
            finally:
                conn.close()

    def add_admin_bank_asset(
        self,
        *,
        asset_id: str,
        asset_type: str,
        name: str,
        category_tag: str,
        config_json: dict[str, Any],
    ) -> dict[str, Any]:
        now = _utc_now()
        with self._lock:
            conn = self._connect()
            try:
                conn.execute(
                    """
                    INSERT INTO admin_asset_bank (asset_id, asset_type, name, category_tag, config_json, created_at)
                    VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (asset_id, asset_type, name, category_tag, json.dumps(config_json), now),
                )
                conn.commit()
                row = conn.execute(
                    "SELECT * FROM admin_asset_bank WHERE asset_id = ?", (asset_id,)
                ).fetchone()
                d = dict(row)
                d["config_json"] = json.loads(d["config_json"])
                return d
            finally:
                conn.close()

    def list_admin_bank_assets(self) -> list[dict[str, Any]]:
        with self._lock:
            conn = self._connect()
            try:
                rows = conn.execute(
                    "SELECT * FROM admin_asset_bank ORDER BY created_at DESC"
                ).fetchall()
                out = []
                for r in rows:
                    d = dict(r)
                    d["config_json"] = json.loads(d["config_json"])
                    out.append(d)
                return out
            finally:
                conn.close()

    def save_blueprint_assignments(
        self, client_id: str, assignments: list[dict[str, Any]]
    ) -> list[dict[str, Any]]:
        now = _utc_now()
        with self._lock:
            conn = self._connect()
            try:
                conn.execute(
                    "DELETE FROM client_blueprint_assignments WHERE client_id = ?",
                    (client_id,),
                )
                for a in assignments:
                    conn.execute(
                        """
                        INSERT INTO client_blueprint_assignments (
                            client_id, slot_id, blueprint_id, post_type, angle_title, assigned_at
                        )
                        VALUES (?, ?, ?, ?, ?, ?)
                        """,
                        (
                            client_id,
                            str(a["slot_id"]),
                            a["blueprint_id"],
                            a["post_type"],
                            a["angle_title"],
                            now,
                        ),
                    )
                conn.commit()
                rows = conn.execute(
                    "SELECT * FROM client_blueprint_assignments WHERE client_id = ? ORDER BY slot_id ASC",
                    (client_id,),
                ).fetchall()
                return [dict(r) for r in rows]
            finally:
                conn.close()

    # ------------------------------------------------------------------
    # Sprint 9: Slot Captions, Export Packs & Client Approval Portal
    # ------------------------------------------------------------------

    def upsert_slot_caption(
        self,
        *,
        client_id: str,
        slot_id: str | int,
        language_tone: str,
        include_emojis: bool,
        resolved_city: str,
        hidden_headline_preserved: bool,
        full_text: str,
    ) -> dict[str, Any]:
        now = _utc_now()
        slot_key = str(slot_id)
        with self._lock:
            conn = self._connect()
            try:
                conn.execute(
                    """
                    INSERT INTO slot_captions (
                        client_id, slot_id, language_tone, include_emojis,
                        resolved_city, hidden_headline_preserved, full_text, updated_at
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(client_id, slot_id) DO UPDATE SET
                        language_tone = excluded.language_tone,
                        include_emojis = excluded.include_emojis,
                        resolved_city = excluded.resolved_city,
                        hidden_headline_preserved = excluded.hidden_headline_preserved,
                        full_text = excluded.full_text,
                        updated_at = excluded.updated_at
                    """,
                    (
                        client_id,
                        slot_key,
                        language_tone,
                        1 if include_emojis else 0,
                        resolved_city,
                        1 if hidden_headline_preserved else 0,
                        full_text,
                        now,
                    ),
                )
                conn.commit()
                row = conn.execute(
                    "SELECT * FROM slot_captions WHERE client_id = ? AND slot_id = ?",
                    (client_id, slot_key),
                ).fetchone()
                d = dict(row)
                d["include_emojis"] = bool(d["include_emojis"])
                d["hidden_headline_preserved"] = bool(d["hidden_headline_preserved"])
                return d
            finally:
                conn.close()

    def get_slot_caption(self, client_id: str, slot_id: str | int) -> Optional[dict[str, Any]]:
        with self._lock:
            conn = self._connect()
            try:
                row = conn.execute(
                    "SELECT * FROM slot_captions WHERE client_id = ? AND slot_id = ?",
                    (client_id, str(slot_id)),
                ).fetchone()
                if not row:
                    return None
                d = dict(row)
                d["include_emojis"] = bool(d["include_emojis"])
                d["hidden_headline_preserved"] = bool(d["hidden_headline_preserved"])
                return d
            finally:
                conn.close()

    def list_slot_captions(self, client_id: str) -> dict[str, dict[str, Any]]:
        with self._lock:
            conn = self._connect()
            try:
                rows = conn.execute(
                    "SELECT * FROM slot_captions WHERE client_id = ?", (client_id,)
                ).fetchall()
                out: dict[str, dict[str, Any]] = {}
                for r in rows:
                    d = dict(r)
                    d["include_emojis"] = bool(d["include_emojis"])
                    d["hidden_headline_preserved"] = bool(d["hidden_headline_preserved"])
                    out[d["slot_id"]] = d
                return out
            finally:
                conn.close()

    def create_export_pack(
        self,
        *,
        export_id: str,
        client_id: str,
        zip_path: str,
        included_files: list[str],
        utf8_verified: bool,
        delivery_mode: str,
        approval_token: Optional[str] = None,
        approval_status: Optional[str] = None,
        auto_publish_status: Optional[str] = None,
        auto_publish_log: Optional[dict[str, Any]] = None,
    ) -> dict[str, Any]:
        now = _utc_now()
        with self._lock:
            conn = self._connect()
            try:
                conn.execute(
                    """
                    INSERT INTO export_packs (
                        export_id, client_id, zip_path, included_files_json, utf8_verified,
                        delivery_mode, approval_token, approval_status, client_note,
                        auto_publish_status, auto_publish_log_json, created_at, updated_at
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, NULL, ?, ?, ?, ?)
                    """,
                    (
                        export_id,
                        client_id,
                        zip_path,
                        json.dumps(included_files),
                        1 if utf8_verified else 0,
                        delivery_mode,
                        approval_token,
                        approval_status,
                        auto_publish_status,
                        json.dumps(auto_publish_log or {}),
                        now,
                        now,
                    ),
                )
                conn.commit()
                row = conn.execute(
                    "SELECT * FROM export_packs WHERE export_id = ?", (export_id,)
                ).fetchone()
                return self._decode_export_row(row)
            finally:
                conn.close()

    def _decode_export_row(self, row: sqlite3.Row) -> dict[str, Any]:
        d = dict(row)
        d["included_files"] = json.loads(d.pop("included_files_json"))
        d["utf8_verified"] = bool(d["utf8_verified"])
        d["auto_publish_log"] = json.loads(d.pop("auto_publish_log_json") or "{}")
        return d

    def get_export_pack(self, export_id: str) -> Optional[dict[str, Any]]:
        with self._lock:
            conn = self._connect()
            try:
                row = conn.execute(
                    "SELECT * FROM export_packs WHERE export_id = ?", (export_id,)
                ).fetchone()
                return self._decode_export_row(row) if row else None
            finally:
                conn.close()

    def get_export_pack_by_token(self, approval_token: str) -> Optional[dict[str, Any]]:
        with self._lock:
            conn = self._connect()
            try:
                row = conn.execute(
                    "SELECT * FROM export_packs WHERE approval_token = ?", (approval_token,)
                ).fetchone()
                return self._decode_export_row(row) if row else None
            finally:
                conn.close()

    def list_client_export_packs(self, client_id: str) -> list[dict[str, Any]]:
        with self._lock:
            conn = self._connect()
            try:
                rows = conn.execute(
                    "SELECT * FROM export_packs WHERE client_id = ? ORDER BY created_at DESC",
                    (client_id,),
                ).fetchall()
                return [self._decode_export_row(r) for r in rows]
            finally:
                conn.close()

    def update_export_approval(
        self,
        *,
        approval_token: str,
        decision: str,
        client_note: Optional[str] = None,
    ) -> Optional[dict[str, Any]]:
        now = _utc_now()
        status_label = "APPROVED" if decision == "approved" else "CHANGES_REQUESTED"
        with self._lock:
            conn = self._connect()
            try:
                conn.execute(
                    """
                    UPDATE export_packs
                    SET approval_status = ?, client_note = ?, updated_at = ?
                    WHERE approval_token = ?
                    """,
                    (status_label, client_note, now, approval_token),
                )
                conn.commit()
                row = conn.execute(
                    "SELECT * FROM export_packs WHERE approval_token = ?", (approval_token,)
                ).fetchone()
                return self._decode_export_row(row) if row else None
            finally:
                conn.close()

    # ------------------------------------------------------------------
    # Sprint 10: Users, Audit Logs, Sync Cache, CRM Ledger & Growth
    # ------------------------------------------------------------------

    def upsert_user(
        self,
        *,
        username: str,
        role: str,
        password_hash: str,
        salt: str,
        must_change_password: bool = False,
    ) -> None:
        now = _utc_now()
        with self._lock:
            conn = self._connect()
            try:
                conn.execute(
                    """
                    INSERT INTO users (username, role, password_hash, salt, must_change_password, created_at)
                    VALUES (?, ?, ?, ?, ?, ?)
                    ON CONFLICT(username) DO NOTHING
                    """,
                    (username, role, password_hash, salt, 1 if must_change_password else 0, now),
                )
                conn.commit()
            finally:
                conn.close()

    def update_user_password(
        self, username: str, password_hash: str, salt: str
    ) -> None:
        with self._lock:
            conn = self._connect()
            try:
                conn.execute(
                    """
                    UPDATE users SET password_hash = ?, salt = ?, must_change_password = 0
                    WHERE username = ?
                    """,
                    (password_hash, salt, username),
                )
                conn.commit()
            finally:
                conn.close()

    def get_user(self, username: str) -> Optional[dict[str, Any]]:
        with self._lock:
            conn = self._connect()
            try:
                row = conn.execute(
                    "SELECT * FROM users WHERE username = ?", (username,)
                ).fetchone()
                if not row:
                    return None
                d = dict(row)
                d["must_change_password"] = bool(d["must_change_password"])
                return d
            finally:
                conn.close()

    def list_users_safe(self) -> list[dict[str, Any]]:
        with self._lock:
            conn = self._connect()
            try:
                rows = conn.execute(
                    "SELECT username, role, must_change_password, created_at FROM users ORDER BY username ASC"
                ).fetchall()
                return [
                    {**dict(r), "must_change_password": bool(r["must_change_password"])}
                    for r in rows
                ]
            finally:
                conn.close()

    def record_audit_log(
        self,
        *,
        username: str,
        role: str,
        action: str,
        ip_address: Optional[str] = None,
        client_id: Optional[str] = None,
        detail: Optional[dict[str, Any]] = None,
    ) -> None:
        now = _utc_now()
        with self._lock:
            conn = self._connect()
            try:
                conn.execute(
                    """
                    INSERT INTO audit_logs (timestamp, username, role, ip_address, client_id, action, detail_json)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (now, username, role, ip_address, client_id, action, json.dumps(detail or {})),
                )
                conn.commit()
            finally:
                conn.close()

    def list_audit_logs(self, limit: int = 100) -> list[dict[str, Any]]:
        with self._lock:
            conn = self._connect()
            try:
                rows = conn.execute(
                    "SELECT * FROM audit_logs ORDER BY id DESC LIMIT ?", (int(limit),)
                ).fetchall()
                out = []
                for r in rows:
                    d = dict(r)
                    d["detail"] = json.loads(d.pop("detail_json") or "{}")
                    out.append(d)
                return out
            finally:
                conn.close()

    def record_sync_ack(
        self,
        *,
        client_id: str,
        designer_username: str,
        file_count: int,
        total_bytes: int,
        status: str = "SYNCED",
    ) -> dict[str, Any]:
        now = _utc_now()
        with self._lock:
            conn = self._connect()
            try:
                conn.execute(
                    """
                    INSERT INTO designer_sync_cache (client_id, designer_username, file_count, total_bytes, status, updated_at)
                    VALUES (?, ?, ?, ?, ?, ?)
                    ON CONFLICT(client_id, designer_username) DO UPDATE SET
                        file_count = excluded.file_count,
                        total_bytes = excluded.total_bytes,
                        status = excluded.status,
                        updated_at = excluded.updated_at
                    """,
                    (client_id, designer_username, int(file_count), int(total_bytes), status, now),
                )
                conn.commit()
                row = conn.execute(
                    "SELECT * FROM designer_sync_cache WHERE client_id = ? AND designer_username = ?",
                    (client_id, designer_username),
                ).fetchone()
                return dict(row)
            finally:
                conn.close()

    def upsert_ledger_entry(self, entry: dict[str, Any]) -> dict[str, Any]:
        now = _utc_now()
        with self._lock:
            conn = self._connect()
            try:
                conn.execute(
                    """
                    INSERT INTO client_ledger (
                        client_id, business_name, slug, locality, target_city,
                        primary_whatsapp, business_category, plan_type,
                        cycle_start_date, cycle_end_date, payment_status,
                        quota_total, quota_delivered, quota_pending,
                        current_batch_state, last_partial_delivery_at,
                        grace_period_started_at, webpage_status, updated_at
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(client_id) DO UPDATE SET
                        business_name = excluded.business_name,
                        slug = excluded.slug,
                        locality = excluded.locality,
                        target_city = excluded.target_city,
                        primary_whatsapp = excluded.primary_whatsapp,
                        business_category = excluded.business_category,
                        plan_type = excluded.plan_type,
                        cycle_start_date = excluded.cycle_start_date,
                        cycle_end_date = excluded.cycle_end_date,
                        payment_status = excluded.payment_status,
                        quota_total = excluded.quota_total,
                        quota_delivered = excluded.quota_delivered,
                        quota_pending = excluded.quota_pending,
                        current_batch_state = excluded.current_batch_state,
                        last_partial_delivery_at = excluded.last_partial_delivery_at,
                        grace_period_started_at = excluded.grace_period_started_at,
                        webpage_status = excluded.webpage_status,
                        updated_at = excluded.updated_at
                    """,
                    (
                        entry["client_id"],
                        entry["business_name"],
                        entry["slug"],
                        entry["locality"],
                        entry["target_city"],
                        entry["primary_whatsapp"],
                        entry["business_category"],
                        entry["plan_type"],
                        entry["cycle_start_date"],
                        entry["cycle_end_date"],
                        entry.get("payment_status", "PAID"),
                        int(entry["quota_total"]),
                        int(entry.get("quota_delivered", 0)),
                        int(entry.get("quota_pending", entry["quota_total"])),
                        entry.get("current_batch_state", "WAITING_FOR_CLIENT_SHOTS"),
                        entry.get("last_partial_delivery_at"),
                        entry.get("grace_period_started_at"),
                        entry.get("webpage_status", "PUBLISHED"),
                        now,
                    ),
                )
                conn.commit()
                row = conn.execute(
                    "SELECT * FROM client_ledger WHERE client_id = ?", (entry["client_id"],)
                ).fetchone()
                return dict(row)
            finally:
                conn.close()

    def update_ledger_fields(self, client_id: str, **fields: Any) -> Optional[dict[str, Any]]:
        if not fields:
            return self.get_ledger_entry(client_id)
        fields["updated_at"] = _utc_now()
        allowed_cols = {
            "payment_status",
            "cycle_start_date",
            "cycle_end_date",
            "quota_delivered",
            "quota_pending",
            "current_batch_state",
            "last_partial_delivery_at",
            "grace_period_started_at",
            "webpage_status",
            "updated_at",
        }
        cols = [c for c in fields if c in allowed_cols]
        assignments = ", ".join(f"{c} = ?" for c in cols)
        values = [fields[c] for c in cols] + [client_id]
        with self._lock:
            conn = self._connect()
            try:
                conn.execute(f"UPDATE client_ledger SET {assignments} WHERE client_id = ?", values)
                conn.commit()
                row = conn.execute(
                    "SELECT * FROM client_ledger WHERE client_id = ?", (client_id,)
                ).fetchone()
                return dict(row) if row else None
            finally:
                conn.close()

    def get_ledger_entry(self, client_id: str) -> Optional[dict[str, Any]]:
        with self._lock:
            conn = self._connect()
            try:
                row = conn.execute(
                    "SELECT * FROM client_ledger WHERE client_id = ?", (client_id,)
                ).fetchone()
                return dict(row) if row else None
            finally:
                conn.close()

    def get_ledger_by_slug(self, slug: str) -> Optional[dict[str, Any]]:
        with self._lock:
            conn = self._connect()
            try:
                row = conn.execute(
                    "SELECT * FROM client_ledger WHERE slug = ?", (slug,)
                ).fetchone()
                return dict(row) if row else None
            finally:
                conn.close()

    def list_client_ledger(self) -> list[dict[str, Any]]:
        with self._lock:
            conn = self._connect()
            try:
                rows = conn.execute(
                    "SELECT * FROM client_ledger ORDER BY updated_at DESC"
                ).fetchall()
                return [dict(r) for r in rows]
            finally:
                conn.close()

    def record_whatsapp_notification(
        self,
        *,
        notification_id: str,
        client_id: str,
        to_whatsapp: str,
        template_key: str,
        message_en: str,
        message_hi: str,
        delivery_status: str,
    ) -> dict[str, Any]:
        now = _utc_now()
        with self._lock:
            conn = self._connect()
            try:
                conn.execute(
                    """
                    INSERT INTO whatsapp_notifications (
                        notification_id, client_id, to_whatsapp, template_key,
                        message_en, message_hi, delivery_status, created_at
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        notification_id,
                        client_id,
                        to_whatsapp,
                        template_key,
                        message_en,
                        message_hi,
                        delivery_status,
                        now,
                    ),
                )
                conn.commit()
                row = conn.execute(
                    "SELECT * FROM whatsapp_notifications WHERE notification_id = ?",
                    (notification_id,),
                ).fetchone()
                return dict(row)
            finally:
                conn.close()

    def list_whatsapp_notifications(self, limit: int = 100) -> list[dict[str, Any]]:
        with self._lock:
            conn = self._connect()
            try:
                rows = conn.execute(
                    "SELECT * FROM whatsapp_notifications ORDER BY created_at DESC LIMIT ?",
                    (int(limit),),
                ).fetchall()
                return [dict(r) for r in rows]
            finally:
                conn.close()

    def upsert_vendor_webpage(self, spec: dict[str, Any]) -> dict[str, Any]:
        now = _utc_now()
        with self._lock:
            conn = self._connect()
            try:
                conn.execute(
                    """
                    INSERT INTO vendor_webpages (
                        slug, client_id, business_name, locality, target_city,
                        whatsapp_number, business_category, offer_headline,
                        products_json, youtube_embed_url, primary_hex, updated_at
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(slug) DO UPDATE SET
                        business_name = excluded.business_name,
                        locality = excluded.locality,
                        target_city = excluded.target_city,
                        whatsapp_number = excluded.whatsapp_number,
                        business_category = excluded.business_category,
                        offer_headline = excluded.offer_headline,
                        products_json = excluded.products_json,
                        youtube_embed_url = excluded.youtube_embed_url,
                        primary_hex = excluded.primary_hex,
                        updated_at = excluded.updated_at
                    """,
                    (
                        spec["slug"],
                        spec["client_id"],
                        spec["business_name"],
                        spec["locality"],
                        spec["target_city"],
                        spec["whatsapp_number"],
                        spec["business_category"],
                        spec["offer_headline"],
                        json.dumps(spec.get("products", [])),
                        spec.get("youtube_embed_url"),
                        spec.get("primary_hex", "#1E3A8A"),
                        now,
                    ),
                )
                conn.commit()
                row = conn.execute(
                    "SELECT * FROM vendor_webpages WHERE slug = ?", (spec["slug"],)
                ).fetchone()
                d = dict(row)
                d["products"] = json.loads(d.pop("products_json") or "[]")
                return d
            finally:
                conn.close()

    def get_vendor_webpage(self, slug: str) -> Optional[dict[str, Any]]:
        with self._lock:
            conn = self._connect()
            try:
                row = conn.execute(
                    "SELECT * FROM vendor_webpages WHERE slug = ?", (slug,)
                ).fetchone()
                if not row:
                    return None
                d = dict(row)
                d["products"] = json.loads(d.pop("products_json") or "[]")
                return d
            finally:
                conn.close()

    def save_video_project(self, manifest: dict[str, Any]) -> dict[str, Any]:
        now = _utc_now()
        with self._lock:
            conn = self._connect()
            try:
                conn.execute(
                    """
                    INSERT INTO video_projects (
                        project_id, client_id, manifest_path, subtitle_srt_path, manifest_json, created_at
                    )
                    VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (
                        manifest["project_id"],
                        manifest["client_id"],
                        manifest["manifest_path"],
                        manifest["subtitle_srt_path"],
                        json.dumps(manifest),
                        now,
                    ),
                )
                conn.commit()
                return manifest
            finally:
                conn.close()

    def list_video_projects(self) -> list[dict[str, Any]]:
        with self._lock:
            conn = self._connect()
            try:
                rows = conn.execute(
                    "SELECT * FROM video_projects ORDER BY created_at DESC"
                ).fetchall()
                return [json.loads(r["manifest_json"]) for r in rows]
            finally:
                conn.close()

    def _enrich_client_row(self, row: sqlite3.Row) -> dict[str, Any]:
        data = dict(row)
        data["schema_valid"] = bool(data["schema_valid"])
        data["logo_ready"] = bool(data["logo_ready"])
        data["is_auto_monogram"] = bool(data["is_auto_monogram"])
        data["has_colors"] = bool(
            data["primary_hex"] and data["secondary_hex"] and data["accent_hex"]
        )
        data["has_photos"] = int(data["verified_photo_count"]) > 0
        data["can_start_pipeline"] = bool(
            data["schema_valid"] and data["has_photos"] and data["logo_ready"]
        )
        return data

    def get_client(self, client_id: str) -> Optional[dict[str, Any]]:
        with self._lock:
            conn = self._connect()
            try:
                row = conn.execute(
                    "SELECT * FROM clients WHERE client_id = ?", (client_id,)
                ).fetchone()
                return self._enrich_client_row(row) if row else None
            finally:
                conn.close()

    def list_clients(self) -> list[dict[str, Any]]:
        with self._lock:
            conn = self._connect()
            try:
                rows = conn.execute(
                    "SELECT * FROM clients ORDER BY updated_at DESC"
                ).fetchall()
                return [self._enrich_client_row(r) for r in rows]
            finally:
                conn.close()

    def list_client_files(self, client_id: str) -> list[dict[str, Any]]:
        with self._lock:
            conn = self._connect()
            try:
                rows = conn.execute(
                    "SELECT * FROM ingested_files WHERE client_id = ? ORDER BY relative_path ASC",
                    (client_id,),
                ).fetchall()
                return [dict(r) for r in rows]
            finally:
                conn.close()

    def list_client_batches(self, client_id: str) -> list[dict[str, Any]]:
        with self._lock:
            conn = self._connect()
            try:
                rows = conn.execute(
                    "SELECT * FROM batches WHERE client_id = ? ORDER BY batch_name ASC",
                    (client_id,),
                ).fetchall()
                return [dict(r) for r in rows]
            finally:
                conn.close()
