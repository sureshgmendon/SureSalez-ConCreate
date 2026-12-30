"""Non-destructive watchdog ingestion daemon with 3-cycle byte-stability and SHA-256 verification."""

from __future__ import annotations

import hashlib
import logging
import shutil
import threading
import time
from pathlib import Path
from typing import Any, Optional

from pydantic import ValidationError
from watchdog.events import FileSystemEvent, FileSystemEventHandler
from watchdog.observers import Observer

from config import (
    StudioConfig,
    classify_client_asset,
    parse_client_folder_name,
    validate_batch_folder_name,
)
from schemas import ClientProfileMeta
from state_store import StateStore

logger = logging.getLogger("suresalez.watcher")


def compute_sha256(file_path: Path, chunk_size: int = 65536) -> str:
    """Compute SHA-256 hex digest without modifying the file."""
    digest = hashlib.sha256()
    with open(file_path, "rb") as handle:
        while True:
            chunk = handle.read(chunk_size)
            if not chunk:
                break
            digest.update(chunk)
    return digest.hexdigest()


class IngestionService:
    """Handles stability checks, read-only hashing, safe copying, and schema validation."""

    def __init__(self, config: StudioConfig, state_store: StateStore) -> None:
        self.config = config
        self.state_store = state_store
        self._lock = threading.RLock()

    def check_file_stability(self, file_path: Path) -> bool:
        """Verify 3-cycle byte stability (T=0, T=1.5s, T=3.0s) and file-lock release."""
        cycles = max(1, int(self.config.stability_cycles))
        interval = max(0.0, float(self.config.stability_interval_sec))

        observed_sizes: list[int] = []
        for idx in range(cycles):
            if idx > 0 and interval > 0:
                time.sleep(interval)

            if not file_path.exists() or not file_path.is_file():
                return False

            try:
                size = file_path.stat().st_size
                # Verify file-lock release by opening for read and reading 1 byte
                with open(file_path, "rb") as fh:
                    fh.read(1)
            except OSError:
                return False

            observed_sizes.append(size)

        if not observed_sizes:
            return False
        # Must be identical across all cycles
        return all(s == observed_sizes[0] for s in observed_sizes) and observed_sizes[0] > 0

    def ingest_file(self, source_path: Path) -> Optional[dict[str, Any]]:
        """Non-destructively verify and copy a single file from 01_Incoming/ to 02_Processing/."""
        source_path = Path(source_path).resolve()
        incoming_root = self.config.incoming_dir.resolve()

        if not source_path.exists() or not source_path.is_file():
            return None

        try:
            rel_to_incoming = source_path.relative_to(incoming_root)
        except ValueError:
            logger.warning("Ignoring file outside 01_Incoming: %s", source_path)
            return None

        parts = rel_to_incoming.parts
        if len(parts) < 2:
            logger.warning("Ignoring top-level file outside client folder: %s", rel_to_incoming)
            return None

        client_folder_name = parts[0]
        parsed = parse_client_folder_name(client_folder_name)
        if parsed is None:
            logger.warning("Ignoring invalid client folder name: %s", client_folder_name)
            return None

        batch_name = ""
        if len(parts) >= 3:
            if validate_batch_folder_name(parts[1]):
                batch_name = parts[1]
            else:
                logger.warning(
                    "File %s is inside non-batch subfolder %s; still tracking under client",
                    rel_to_incoming,
                    parts[1],
                )

        # Skip temporary OS / partial download files
        filename = source_path.name
        if filename.startswith(".") or filename.endswith((".tmp", ".part", ".crdownload")):
            return None

        with self._lock:
            if not self.check_file_stability(source_path):
                logger.warning("File failed stability/lock check: %s", source_path)
                return None

            source_sha256 = compute_sha256(source_path)
            source_size = source_path.stat().st_size

            # Prepare 02_Processing execution sandbox (never touch 01_Incoming!)
            proc_dirs = self.config.ensure_client_processing_dirs(client_folder_name)
            relative_in_client = Path(*parts[1:])
            dest_path = proc_dirs["client_dir"] / relative_in_client
            dest_path.parent.mkdir(parents=True, exist_ok=True)

            shutil.copy2(source_path, dest_path)

            dest_sha256 = compute_sha256(dest_path)
            if source_sha256 != dest_sha256:
                raise RuntimeError(
                    f"SHA-256 mismatch after copy for {filename}: "
                    f"source={source_sha256} dest={dest_sha256}"
                )

            classification = classify_client_asset(filename, parsed.client_id)

            self.state_store.record_ingested_file(
                client_id=parsed.client_id,
                folder_name=client_folder_name,
                slug=parsed.slug,
                locality=parsed.locality,
                batch_name=batch_name,
                relative_path=str(relative_in_client).replace("\\", "/"),
                filename=filename,
                asset_kind=classification.kind,
                source_path=str(source_path),
                dest_path=str(dest_path),
                sha256=dest_sha256,
                size_bytes=source_size,
                stability_verified=True,
                sha256_verified=True,
            )

            if classification.kind == "meta":
                self._validate_and_apply_meta(parsed.client_id, dest_path)

            return {
                "client_id": parsed.client_id,
                "folder_name": client_folder_name,
                "batch_name": batch_name,
                "filename": filename,
                "asset_kind": classification.kind,
                "source_path": str(source_path),
                "dest_path": str(dest_path),
                "sha256": dest_sha256,
                "size_bytes": source_size,
                "sha256_verified": True,
            }

    def _validate_and_apply_meta(self, client_id: str, meta_path: Path) -> None:
        try:
            raw_text = meta_path.read_text(encoding="utf-8")
            profile = ClientProfileMeta.model_validate_json(raw_text)
        except (OSError, ValidationError, ValueError) as exc:
            self.state_store.update_schema_status(
                client_id,
                valid=False,
                error=str(exc),
                meta_path=str(meta_path),
            )
            return

        if profile.client_id != client_id:
            self.state_store.update_schema_status(
                client_id,
                valid=False,
                error=f"meta.json client_id {profile.client_id!r} does not match folder client_id {client_id!r}",
                meta_path=str(meta_path),
            )
            return

        self.state_store.update_schema_status(
            client_id,
            valid=True,
            error=None,
            business_name=profile.business_name,
            slug=profile.slug,
            locality=profile.target_market.locality,
            meta_path=str(meta_path),
        )

        if profile.brand_colors is not None:
            self.state_store.update_brand_colors(
                client_id,
                primary_hex=profile.brand_colors.primary_hex,
                secondary_hex=profile.brand_colors.secondary_hex,
                accent_hex=profile.brand_colors.accent_hex,
            )

    def scan_existing(self) -> list[dict[str, Any]]:
        """Scan 01_Incoming/ and ingest all existing valid client files."""
        results: list[dict[str, Any]] = []
        if not self.config.incoming_dir.exists():
            return results
        for path in sorted(self.config.incoming_dir.rglob("*")):
            if path.is_file():
                record = self.ingest_file(path)
                if record is not None:
                    results.append(record)
        return results


class _IncomingEventHandler(FileSystemEventHandler):
    def __init__(self, service: IngestionService) -> None:
        super().__init__()
        self.service = service

    def on_created(self, event: FileSystemEvent) -> None:
        if not event.is_directory:
            self.service.ingest_file(Path(event.src_path))

    def on_modified(self, event: FileSystemEvent) -> None:
        if not event.is_directory:
            self.service.ingest_file(Path(event.src_path))


class IncomingWatcher:
    """Manages the lifecycle of the watchdog Observer daemon on 01_Incoming/."""

    def __init__(self, config: StudioConfig, service: IngestionService) -> None:
        self.config = config
        self.service = service
        self._observer: Optional[Observer] = None

    @property
    def is_running(self) -> bool:
        return self._observer is not None and self._observer.is_alive()

    def start(self) -> None:
        self.config.ensure_directories()
        if self.is_running:
            return
        handler = _IncomingEventHandler(self.service)
        observer = Observer()
        observer.schedule(handler, str(self.config.incoming_dir), recursive=True)
        observer.daemon = True
        observer.start()
        self._observer = observer
        logger.info("Started watchdog ingestion daemon on %s", self.config.incoming_dir)

    def stop(self) -> None:
        if self._observer is not None:
            self._observer.stop()
            self._observer.join(timeout=5.0)
            self._observer = None
            logger.info("Stopped watchdog ingestion daemon")
