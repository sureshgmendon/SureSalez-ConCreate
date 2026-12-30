"""Workspace configuration and naming validation for SureSalez Poster Studio v2."""

from __future__ import annotations

import os
import re
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Literal, Optional

PROJECT_ROOT: Path = Path(__file__).resolve().parent

CLIENT_FOLDER_REGEX = re.compile(
    r"^(?P<date>\d{8})_(?P<client_id>[A-Za-z0-9-]+)_(?P<slug>[a-z0-9-]+)_(?P<locality>[a-z0-9-]+)$"
)
BATCH_FOLDER_REGEX = re.compile(r"^Batch_(?P<batch_num>\d{2,})$")

AssetKind = Literal["meta", "logo", "brand_source", "shot", "unknown"]


@dataclass(frozen=True)
class ParsedClientFolder:
    folder_name: str
    date_str: str
    client_id: str
    slug: str
    locality: str


@dataclass(frozen=True)
class AssetClassification:
    filename: str
    kind: AssetKind
    valid: bool
    ext: str


@dataclass
class StudioConfig:
    """Configuration for the 4-stage non-destructive workspace and ingestion daemon."""

    workspace_root: Path
    stability_cycles: int = 3
    stability_interval_sec: float = 1.5
    enable_watcher: bool = True

    @property
    def incoming_dir(self) -> Path:
        return self.workspace_root / "01_Incoming"

    @property
    def processing_dir(self) -> Path:
        return self.workspace_root / "02_Processing"

    @property
    def staging_dir(self) -> Path:
        return self.workspace_root / "03_Staging"

    @property
    def exports_dir(self) -> Path:
        return self.workspace_root / "04_Exports"

    @property
    def db_path(self) -> Path:
        return self.workspace_root / "suresalez_state.db"

    def ensure_directories(self) -> dict[str, Path]:
        """Create the 4 isolated workspace stages if they do not exist."""
        stages = {
            "01_Incoming": self.incoming_dir,
            "02_Processing": self.processing_dir,
            "03_Staging": self.staging_dir,
            "04_Exports": self.exports_dir,
        }
        self.workspace_root.mkdir(parents=True, exist_ok=True)
        for path in stages.values():
            path.mkdir(parents=True, exist_ok=True)
        return stages

    def ensure_client_processing_dirs(self, client_folder_name: str) -> dict[str, Path]:
        """Create client execution sandbox subfolders in 02_Processing/."""
        client_proc = self.processing_dir / client_folder_name
        enhanced_dir = client_proc / "enhanced_shots"
        brand_vault_dir = client_proc / "brand_vault"
        client_proc.mkdir(parents=True, exist_ok=True)
        enhanced_dir.mkdir(parents=True, exist_ok=True)
        brand_vault_dir.mkdir(parents=True, exist_ok=True)
        return {
            "client_dir": client_proc,
            "enhanced_shots": enhanced_dir,
            "brand_vault": brand_vault_dir,
        }


def get_default_config() -> StudioConfig:
    raw_root = os.getenv("SURESALEZ_WORKSPACE_ROOT")
    workspace_root = Path(raw_root) if raw_root else PROJECT_ROOT / "SureSalez_Studio_V2"
    cycles = int(os.getenv("SURESALEZ_STABILITY_CYCLES", "3"))
    interval = float(os.getenv("SURESALEZ_STABILITY_INTERVAL_SEC", "1.5"))
    enable_watcher = os.getenv("SURESALEZ_ENABLE_WATCHER", "true").lower() not in (
        "0",
        "false",
        "no",
    )
    return StudioConfig(
        workspace_root=workspace_root,
        stability_cycles=cycles,
        stability_interval_sec=interval,
        enable_watcher=enable_watcher,
    )


def slugify_segment(value: str) -> str:
    """Convert arbitrary text into a lowercase hyphenated folder segment."""
    cleaned = re.sub(r"[^a-zA-Z0-9]+", "-", value.strip().lower())
    cleaned = re.sub(r"-+", "-", cleaned).strip("-")
    if not cleaned:
        raise ValueError(f"Cannot derive valid folder segment from {value!r}")
    return cleaned


def validate_real_date(date_str: str) -> bool:
    """Return True if date_str is a valid YYYYMMDD calendar date."""
    if not re.fullmatch(r"\d{8}", date_str):
        return False
    try:
        datetime.strptime(date_str, "%Y%m%d")
        return True
    except ValueError:
        return False


def parse_client_folder_name(name: str) -> Optional[ParsedClientFolder]:
    """Parse YYYYMMDD_[client_id]_[slug]_[locality], returning None if invalid."""
    match = CLIENT_FOLDER_REGEX.fullmatch(name)
    if not match:
        return None
    date_str = match.group("date")
    if not validate_real_date(date_str):
        return None
    return ParsedClientFolder(
        folder_name=name,
        date_str=date_str,
        client_id=match.group("client_id"),
        slug=match.group("slug"),
        locality=match.group("locality"),
    )


def validate_client_folder_name(name: str) -> ParsedClientFolder:
    """Validate YYYYMMDD_[client_id]_[slug]_[locality] or raise ValueError."""
    parsed = parse_client_folder_name(name)
    if parsed is None:
        raise ValueError(
            f"Invalid client folder name {name!r}. "
            "Expected YYYYMMDD_[client_id]_[slug]_[locality] with a real calendar date."
        )
    return parsed


def build_client_folder_name(
    date_str: str,
    client_id: str,
    slug: str,
    locality: str,
) -> str:
    """Construct and validate a canonical client folder name."""
    norm_slug = slugify_segment(slug)
    norm_locality = slugify_segment(locality)
    norm_id = re.sub(r"[^A-Za-z0-9-]+", "-", client_id.strip()).strip("-")
    candidate = f"{date_str}_{norm_id}_{norm_slug}_{norm_locality}"
    validate_client_folder_name(candidate)
    return candidate


def validate_batch_folder_name(name: str) -> bool:
    """Return True for valid weekly staggered batch folders (e.g. Batch_01, Batch_02)."""
    return BATCH_FOLDER_REGEX.fullmatch(name) is not None


def classify_client_asset(filename: str, client_id: str) -> AssetClassification:
    """Classify and validate client-ID bound asset naming.

    Supported patterns:
      - [client_id]_meta.json
      - [client_id]_logo.(png|jpg|svg)
      - [client_id]_brand_source.(jpg|png)
      - [client_id]_shot_XX.(jpg|jpeg|png)
    """
    escaped = re.escape(client_id)
    ext = Path(filename).suffix.lower().lstrip(".")

    if re.fullmatch(rf"{escaped}_meta\.json", filename, flags=re.IGNORECASE):
        return AssetClassification(filename=filename, kind="meta", valid=True, ext=ext)

    if re.fullmatch(rf"{escaped}_logo\.(png|jpg|svg)", filename, flags=re.IGNORECASE):
        return AssetClassification(filename=filename, kind="logo", valid=True, ext=ext)

    if re.fullmatch(
        rf"{escaped}_brand_source\.(jpg|png)", filename, flags=re.IGNORECASE
    ):
        return AssetClassification(
            filename=filename, kind="brand_source", valid=True, ext=ext
        )

    if re.fullmatch(
        rf"{escaped}_shot_\d{{2,}}\.(jpg|jpeg|png)", filename, flags=re.IGNORECASE
    ):
        return AssetClassification(filename=filename, kind="shot", valid=True, ext=ext)

    return AssetClassification(filename=filename, kind="unknown", valid=False, ext=ext)
