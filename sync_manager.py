"""Sprint 10: Offline-Safe Remote Designer Folder Sync & SHA-256 Manifest Builder."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from watcher import compute_sha256


def build_client_sync_manifest(
    *,
    client_id: str,
    folder_name: str,
    processing_dir: Path,
    staging_dir: Path,
) -> dict[str, Any]:
    """Generate a SHA-256 manifest of working & staging files for offline-safe designer sync."""
    files: list[dict[str, Any]] = []
    total_bytes = 0

    for label, base_dir in (("02_Processing", processing_dir / folder_name), ("03_Staging", staging_dir / folder_name)):
        if not base_dir.exists():
            continue
        for item in sorted(base_dir.rglob("*")):
            if not item.is_file():
                continue
            rel = str(item.relative_to(base_dir)).replace("\\", "/")
            sz = item.stat().st_size
            total_bytes += sz
            files.append(
                {
                    "stage": label,
                    "relative_path": rel,
                    "filename": item.name,
                    "size_bytes": sz,
                    "sha256": compute_sha256(item),
                }
            )

    return {
        "client_id": client_id,
        "folder_name": folder_name,
        "file_count": len(files),
        "total_bytes": total_bytes,
        "files": files,
    }
