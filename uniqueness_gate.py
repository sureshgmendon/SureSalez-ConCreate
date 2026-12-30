"""Sprint 8: Master Global Uniqueness Gate (Per-Layer Computer Vision Similarity Engine)."""

from __future__ import annotations

import uuid
from pathlib import Path
from typing import Any, Callable, Optional

import cv2
import numpy as np
from PIL import Image

from schemas import (
    LayerSimilarityBreakdown,
    UniquenessScanResult,
    VisualLayerKey,
)
from state_store import StateStore

LAYER_WEIGHTS: dict[VisualLayerKey, float] = {
    "background_canvas": 0.25,
    "foreground_elements": 0.20,
    "color_palette_balance": 0.25,
    "typographic_grid_layout": 0.15,
    "directional_lighting": 0.15,
}

LAYER_LABELS: dict[VisualLayerKey, str] = {
    "background_canvas": "Background Canvas",
    "foreground_elements": "Foreground Elements",
    "color_palette_balance": "Color Palette Balance",
    "typographic_grid_layout": "Typographic Grid Layout",
    "directional_lighting": "Directional Lighting",
}


def _normalize_64(vec: np.ndarray) -> list[float]:
    flat = vec.astype(np.float32).reshape(-1)
    if flat.shape[0] < 64:
        flat = np.pad(flat, (0, 64 - flat.shape[0]))
    elif flat.shape[0] > 64:
        flat = flat[:64]
    norm = float(np.linalg.norm(flat))
    if norm > 1e-8:
        flat = flat / norm
    return [round(float(x), 6) for x in flat]


def extract_poster_visual_vectors(poster_path: Path) -> dict[str, list[float]]:
    """Extract text-agnostic 64-dim CV vectors across all 5 visual layers."""
    with Image.open(poster_path) as raw:
        rgb_small = np.asarray(raw.convert("RGB").resize((128, 160), Image.Resampling.LANCZOS), dtype=np.uint8)

    bgr = cv2.cvtColor(rgb_small, cv2.COLOR_RGB2BGR)
    hsv = cv2.cvtColor(bgr, cv2.COLOR_BGR2HSV)
    gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY).astype(np.float32)

    h, w = gray.shape

    # 1. background_canvas: outer border pixels color distribution (8x8 RGB mean thumbnail of border)
    border_mask = np.zeros((h, w), dtype=bool)
    border_mask[:22, :] = True
    border_mask[h - 22 :, :] = True
    border_mask[:, :18] = True
    border_mask[:, w - 18 :] = True
    border_rgb = rgb_small[border_mask]
    h_r = np.histogram(border_rgb[:, 0], bins=22, range=(0, 256))[0]
    h_g = np.histogram(border_rgb[:, 1], bins=21, range=(0, 256))[0]
    h_b = np.histogram(border_rgb[:, 2], bins=21, range=(0, 256))[0]
    bg_vec = _normalize_64(np.concatenate([h_r, h_g, h_b]))

    # 2. foreground_elements: central region edge energy 8x8 grid
    center = gray[24 : h - 24, 20 : w - 20]
    edges = cv2.Canny(center.astype(np.uint8), 80, 180).astype(np.float32)
    fg_grid = cv2.resize(edges, (8, 8), interpolation=cv2.INTER_AREA)
    fg_vec = _normalize_64(fg_grid)

    # 3. color_palette_balance: full-image HSV distribution (H=32, S=16, V=16 -> 64)
    hh = np.histogram(hsv[:, :, 0], bins=32, range=(0, 180))[0]
    hs = np.histogram(hsv[:, :, 1], bins=16, range=(0, 256))[0]
    hv = np.histogram(hsv[:, :, 2], bins=16, range=(0, 256))[0]
    pal_vec = _normalize_64(np.concatenate([hh, hs, hv]))

    # 4. typographic_grid_layout: coarse structural silhouette (NOT text strings)
    sobel_y = np.abs(cv2.Sobel(gray, cv2.CV_32F, 0, 1, ksize=3))
    row_proj = cv2.resize(sobel_y.mean(axis=1, keepdims=True), (1, 32), interpolation=cv2.INTER_AREA).reshape(-1)
    col_proj = cv2.resize(sobel_y.mean(axis=0, keepdims=True), (32, 1), interpolation=cv2.INTER_AREA).reshape(-1)
    grid_vec = _normalize_64(np.concatenate([row_proj, col_proj]))

    # 5. directional_lighting: 8x8 low-pass luminance map
    lum_grid = cv2.resize(gray, (8, 8), interpolation=cv2.INTER_AREA)
    light_vec = _normalize_64(lum_grid)

    return {
        "background_canvas": bg_vec,
        "foreground_elements": fg_vec,
        "color_palette_balance": pal_vec,
        "typographic_grid_layout": grid_vec,
        "directional_lighting": light_vec,
    }


def cosine_similarity_pct(vec_a: list[float], vec_b: list[float]) -> float:
    a = np.asarray(vec_a, dtype=np.float32)
    b = np.asarray(vec_b, dtype=np.float32)
    denom = float(np.linalg.norm(a) * np.linalg.norm(b))
    if denom < 1e-8:
        return 0.0
    sim = float(np.dot(a, b) / denom)
    return round(float(np.clip(sim * 100.0, 0.0, 100.0)), 2)


def scan_poster_against_global_vault(
    *,
    client_id: str,
    slot_id: int | str,
    poster_path: Path,
    state_store: StateStore,
    auto_rebuild_attempts: int = 0,
    human_designer_alert: bool = False,
) -> UniquenessScanResult:
    """Compare poster visual vectors against every entry in the Global Visual Vault."""
    vault_entries = state_store.list_vault_entries()
    if not vault_entries:
        zero_scores = LayerSimilarityBreakdown(
            background_canvas=0.0,
            foreground_elements=0.0,
            color_palette_balance=0.0,
            typographic_grid_layout=0.0,
            directional_lighting=0.0,
        )
        result = UniquenessScanResult(
            slot_id=slot_id,
            client_id=client_id,
            overall_similarity_pct=0.0,
            zone="GREEN",
            verdict_label="Certified Pass",
            vault_was_empty=True,
            layer_scores=zero_scores,
            delivery_blocked=False,
            auto_rebuild_attempts=auto_rebuild_attempts,
            human_designer_alert=human_designer_alert,
        )
        state_store.record_uniqueness_scan(
            scan_id=f"scan_{uuid.uuid4().hex[:8]}",
            client_id=client_id,
            slot_id=slot_id,
            overall_similarity_pct=0.0,
            zone="GREEN",
            colliding_layer=None,
            matched_client_id=None,
            layer_scores=zero_scores.model_dump(),
            auto_rebuild_attempts=auto_rebuild_attempts,
            human_designer_alert=human_designer_alert,
            delivery_blocked=False,
        )
        return result

    cand_vecs = extract_poster_visual_vectors(poster_path)
    best_overall = -1.0
    best_entry: Optional[dict[str, Any]] = None
    best_scores: dict[str, float] = {}

    for entry in vault_entries:
        entry_vecs = entry["vectors"]
        scores: dict[str, float] = {}
        weighted = 0.0
        for layer_key, weight in LAYER_WEIGHTS.items():
            pct = cosine_similarity_pct(cand_vecs[layer_key], entry_vecs.get(layer_key, []))
            scores[layer_key] = pct
            weighted += pct * weight
        overall = round(weighted, 2)
        if overall > best_overall:
            best_overall = overall
            best_entry = entry
            best_scores = scores

    colliding_layer: VisualLayerKey = max(
        best_scores, key=lambda k: best_scores[k]
    )  # type: ignore[assignment]

    if best_overall >= 80.0:
        zone = "RED"
        verdict = "Auto-Reject"
        blocked = True
        msg = (
            f"Absolute collision ({best_overall:.1f}%) with client {best_entry['client_id']} "
            f"in {best_entry.get('target_city') or 'regional vault'} — highest overlap on "
            f"{LAYER_LABELS[colliding_layer]} ({best_scores[colliding_layer]:.1f}%)."
        )
    elif best_overall >= 60.0:
        zone = "YELLOW"
        verdict = "Similarity Warning"
        blocked = False
        msg = (
            f"{LAYER_LABELS[colliding_layer]} ({best_scores[colliding_layer]:.1f}%) matches "
            f"an active poster from {best_entry['client_id']} "
            f"({best_entry.get('target_city') or 'vault'}) — swap {LAYER_LABELS[colliding_layer]} layer only."
        )
    else:
        zone = "GREEN"
        verdict = "Certified Pass"
        blocked = False
        msg = None

    breakdown = LayerSimilarityBreakdown(**best_scores)
    result = UniquenessScanResult(
        slot_id=slot_id,
        client_id=client_id,
        overall_similarity_pct=best_overall,
        zone=zone,  # type: ignore[arg-type]
        verdict_label=verdict,  # type: ignore[arg-type]
        vault_was_empty=False,
        matched_client_id=best_entry["client_id"] if best_entry else None,
        matched_vault_id=best_entry["vault_id"] if best_entry else None,
        matched_city=best_entry.get("target_city") if best_entry else None,
        layer_scores=breakdown,
        colliding_layer=colliding_layer if zone != "GREEN" else None,
        warning_message=msg,
        delivery_blocked=blocked,
        auto_rebuild_attempts=auto_rebuild_attempts,
        human_designer_alert=human_designer_alert,
    )

    state_store.record_uniqueness_scan(
        scan_id=f"scan_{uuid.uuid4().hex[:8]}",
        client_id=client_id,
        slot_id=slot_id,
        overall_similarity_pct=best_overall,
        zone=zone,
        colliding_layer=result.colliding_layer,
        matched_client_id=result.matched_client_id,
        layer_scores=breakdown.model_dump(),
        auto_rebuild_attempts=auto_rebuild_attempts,
        human_designer_alert=human_designer_alert,
        delivery_blocked=blocked,
    )
    return result


def auto_rebuild_until_unique(
    *,
    client_id: str,
    slot_id: int | str,
    state_store: StateStore,
    rebuild_fn: Callable[[int], Path],
    max_attempts: int = 5,
) -> UniquenessScanResult:
    """Hands-Free Auto-Rebuild Protocol strictly capped at max 5 attempts."""
    capped = max(1, min(5, int(max_attempts)))
    last_result: Optional[UniquenessScanResult] = None

    for attempt in range(1, capped + 1):
        new_poster_path = rebuild_fn(attempt)
        last_result = scan_poster_against_global_vault(
            client_id=client_id,
            slot_id=slot_id,
            poster_path=new_poster_path,
            state_store=state_store,
            auto_rebuild_attempts=attempt,
            human_designer_alert=False,
        )
        if last_result.zone == "GREEN":
            return last_result

    assert last_result is not None
    # Still >= 60% after max attempts -> halt cleanly and alert human designer
    last_result.human_designer_alert = True
    last_result.delivery_blocked = True
    last_result.auto_rebuild_attempts = capped
    last_result.warning_message = (
        f"Auto-rebuild cap ({capped} attempts) reached at {last_result.overall_similarity_pct:.1f}% similarity. "
        "Human designer intervention required."
    )
    state_store.record_uniqueness_scan(
        scan_id=f"scan_{uuid.uuid4().hex[:8]}",
        client_id=client_id,
        slot_id=slot_id,
        overall_similarity_pct=last_result.overall_similarity_pct,
        zone=last_result.zone,
        colliding_layer=last_result.colliding_layer,
        matched_client_id=last_result.matched_client_id,
        layer_scores=last_result.layer_scores.model_dump(),
        auto_rebuild_attempts=capped,
        human_designer_alert=True,
        delivery_blocked=True,
    )
    return last_result


def commit_to_global_vault(
    *,
    client_id: str,
    slot_id: int | str,
    target_city: str,
    post_type: str,
    blueprint_id: str,
    poster_path: Path,
    layout_id: str,
    palette_key: str,
    lighting_style_id: int,
    state_store: StateStore,
) -> dict[str, Any]:
    """Commit a verified poster to Global Visual Vault; strictly blocks RED."""
    scan = scan_poster_against_global_vault(
        client_id=client_id,
        slot_id=slot_id,
        poster_path=poster_path,
        state_store=state_store,
    )
    if scan.zone == "RED" or scan.delivery_blocked:
        raise PermissionError(
            f"Cannot commit RED-zone colliding poster ({scan.overall_similarity_pct:.1f}%) to Global Visual Vault"
        )

    vectors = extract_poster_visual_vectors(poster_path)
    return state_store.add_vault_entry(
        vault_id=f"vault_{uuid.uuid4().hex[:10]}",
        client_id=client_id,
        slot_id=slot_id,
        target_city=target_city,
        post_type=post_type,
        blueprint_id=blueprint_id,
        poster_path=str(poster_path),
        vectors=vectors,
        layout_id=layout_id,
        palette_key=palette_key,
        lighting_style_id=lighting_style_id,
    )
