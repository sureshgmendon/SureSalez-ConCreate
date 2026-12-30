"""Sprint 5: Candidate Variation Picker, Node-Level Dice Refresh & Hybrid Grounding Engine."""

from __future__ import annotations

import hashlib
import math
from pathlib import Path
from typing import Any, Literal, Optional

import numpy as np
from PIL import Image, ImageDraw, ImageEnhance, ImageFilter

from scene_presets_catalog import COLOR_MOOD_LUTS, PRESET_BY_ID, SCENE_PRESETS
from schemas import CameraSliders, ShadowConfig

CANVAS_W = 1080
CANVAS_H = 1350


def _hex_to_rgb(hex_color: str) -> tuple[int, int, int]:
    cleaned = hex_color.lstrip("#")
    return (int(cleaned[0:2], 16), int(cleaned[2:4], 16), int(cleaned[4:6], 16))


def _sanitize_slot_id(slot_id: int | str) -> str:
    return "".join(c if c.isalnum() or c in ("-", "_") else "_" for c in str(slot_id))


def apply_color_mood_lut(img: Image.Image, color_mood: str) -> Image.Image:
    """Apply deterministic Color Mood / LUT grading to an RGB image."""
    lut = COLOR_MOOD_LUTS.get(color_mood, COLOR_MOOD_LUTS["crisp_daylight_studio"])
    rgb = img.convert("RGB")
    arr = np.asarray(rgb, dtype=np.float32)
    gains = np.array(lut["rgb_gain"], dtype=np.float32)[None, None, :]
    arr = np.clip(arr * gains, 0, 255).astype(np.uint8)
    graded = Image.fromarray(arr, mode="RGB")
    graded = ImageEnhance.Contrast(graded).enhance(float(lut["contrast"]))
    graded = ImageEnhance.Color(graded).enhance(float(lut["saturation"]))
    return graded


def _render_procedural_candidate(
    *,
    width: int,
    height: int,
    palette_hex: list[str],
    variant_index: int,
    color_mood: str,
) -> Image.Image:
    """Render a distinct, rich 4:5 studio backdrop PNG with lighting, arch, surface & bokeh."""
    c1 = np.array(_hex_to_rgb(palette_hex[0]), dtype=np.float32)
    c2 = np.array(_hex_to_rgb(palette_hex[1]), dtype=np.float32)
    c3 = np.array(_hex_to_rgb(palette_hex[2]), dtype=np.float32)

    y_idx = np.linspace(0.0, 1.0, height, dtype=np.float32)[:, None]
    x_idx = np.linspace(0.0, 1.0, width, dtype=np.float32)[None, :]

    # Vary gradient angle across candidates so each variation is visually distinct
    if variant_index % 3 == 0:
        t = 0.7 * y_idx + 0.3 * x_idx
    elif variant_index % 3 == 1:
        t = 0.65 * y_idx + 0.35 * (1.0 - x_idx)
    else:
        cx, cy = 0.5, 0.38
        dist = np.sqrt((x_idx - cx) ** 2 + (y_idx - cy) ** 2)
        t = np.clip(dist * 1.25, 0.0, 1.0)

    grad = c1[None, None, :] * (1.0 - t[:, :, None]) + c2[None, None, :] * t[:, :, None]

    # Floor surface band at bottom 28%
    floor_mask = y_idx >= 0.72
    floor_t = np.clip((y_idx - 0.72) / 0.28, 0.0, 1.0)
    floor_col = c2[None, None, :] * (1.0 - floor_t[:, :, None] * 0.35) + c3[None, None, :] * (floor_t[:, :, None] * 0.28)
    grad = np.where(floor_mask[:, :, None], floor_col, grad)

    img = Image.fromarray(np.clip(grad, 0, 255).astype(np.uint8), mode="RGB").convert("RGBA")
    overlay = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)

    # Architectural motif varies per candidate
    accent_rgb = tuple(int(v) for v in c3)
    if variant_index % 3 == 0:
        draw.rounded_rectangle(
            [int(width * 0.14), int(height * 0.12), int(width * 0.86), int(height * 0.73)],
            radius=int(width * 0.36),
            fill=(255, 255, 255, 26),
            outline=(*accent_rgb, 75),
            width=4,
        )
    elif variant_index % 3 == 1:
        draw.ellipse(
            [int(width * 0.12), int(height * 0.08), int(width * 0.88), int(height * 0.64)],
            fill=(255, 255, 255, 30),
        )
        draw.rectangle(
            [int(width * 0.22), int(height * 0.70), int(width * 0.78), int(height * 0.76)],
            fill=(*accent_rgb, 110),
        )
    else:
        for i in range(4):
            rx = int(width * (0.18 + i * 0.21))
            ry = int(height * (0.18 + (i % 2) * 0.12))
            rad = int(width * (0.09 + (i % 3) * 0.03))
            draw.ellipse([rx - rad, ry - rad, rx + rad, ry + rad], fill=(*accent_rgb, 42))

    # Crisp horizon line separating backdrop & studio surface
    draw.line([(0, int(height * 0.72)), (width, int(height * 0.72))], fill=(255, 255, 255, 50), width=3)

    overlay = overlay.filter(ImageFilter.GaussianBlur(radius=6 if variant_index % 3 == 2 else 2))
    img = Image.alpha_composite(img, overlay).convert("RGB")
    return apply_color_mood_lut(img, color_mood)


def generate_background_candidates(
    *,
    staging_client_dir: Path,
    slot_id: int | str,
    preset_id: str,
    color_mood: str,
    count: int = 3,
    client_palette_hex: Optional[list[str]] = None,
    size: tuple[int, int] = (CANVAS_W, CANVAS_H),
) -> list[dict[str, Any]]:
    """Generate 2-3 distinct 4:5 candidate studio backdrops inside 03_Staging/<client>/candidates/slot_<id>/."""
    preset = PRESET_BY_ID.get(preset_id, SCENE_PRESETS[0])
    palette = list(preset["palette_preview_hex"])
    if client_palette_hex and len(client_palette_hex) == 3:
        # Gently blend client accent into palette slot 3
        palette[2] = client_palette_hex[2]

    safe_slot = _sanitize_slot_id(slot_id)
    out_dir = staging_client_dir / "candidates" / f"slot_{safe_slot}"
    out_dir.mkdir(parents=True, exist_ok=True)

    n = max(2, min(3, int(count)))
    candidates: list[dict[str, Any]] = []
    for idx in range(n):
        cand_id = f"cand_{idx + 1}"
        filename = f"{cand_id}.png"
        out_path = out_dir / filename
        img = _render_procedural_candidate(
            width=size[0],
            height=size[1],
            palette_hex=palette,
            variant_index=idx,
            color_mood=color_mood,
        )
        img.save(out_path, format="PNG")
        rel_subpath = f"candidates/slot_{safe_slot}/{filename}"
        candidates.append(
            {
                "candidate_id": cand_id,
                "label": f"Variation {idx + 1}",
                "path": str(out_path),
                "relative_subpath": rel_subpath,
                "width": size[0],
                "height": size[1],
            }
        )
    return candidates


def dice_refresh_node(
    *,
    node_type: Literal["headline", "caption", "background"],
    current_value: str,
    seed_offset: int,
    business_name: str,
    product_name: str,
    offer_value: str,
    target_city: str,
) -> str:
    """Independently refresh a single node (headline, caption, or background) without mutating others."""
    city_short = target_city.split(",")[0].split("(")[0].strip() or "your city"

    pool: dict[str, list[str]] = {
        "headline": [
            f"Unwrap {offer_value} on {product_name}",
            f"{city_short}'s Finest: {product_name}",
            f"Festive Edition · {offer_value} Today",
            f"Handpicked {product_name} — {business_name}",
            f"Celebrate in Style · Save {offer_value}",
        ],
        "caption": [
            f"Discover authentic Indian craftsmanship at {business_name}, {city_short}. Enjoy {offer_value} on {product_name} — WhatsApp us to reserve yours!",
            f"Crafted for moments that matter in {city_short}. Explore {product_name} with {offer_value} exclusively at {business_name}.",
            f"Limited festive edit now in-store at {business_name}! Claim {offer_value} on {product_name} before stocks sell out.",
            f"Elevate your collection with {product_name} from {business_name}. DM or visit us in {city_short} for {offer_value}.",
        ],
        "background": [
            f"Warm sunlit {city_short} heritage sandstone arch with soft golden bokeh and clean floor horizon",
            f"Refined studio marble plinth framed by subtle marigold warmth and soft directional rim light",
            f"Minimalist ivory limewash boutique wall with gentle window shadow and crisp commercial depth",
            f"Rich festive silk drape backdrop bathed in warm evening lamp glow with uncluttered center framing",
        ],
    }

    options = pool[node_type]
    digest = int(hashlib.sha256(f"{node_type}:{current_value}:{seed_offset}".encode()).hexdigest(), 16)
    pick = options[digest % len(options)]
    if pick == current_value:
        pick = options[(digest + 1) % len(options)]
    return pick


def _build_two_tier_shadow_layer(
    *,
    cutout_size: tuple[int, int],
    canvas_size: tuple[int, int],
    center_x: int,
    base_y: int,
    lighting_direction: int,
    shadow: ShadowConfig,
    backdrop_tint: tuple[int, int, int],
) -> Image.Image:
    """Two-tier programmatic AO shadow: Tier 1 Contact Occlusion + Tier 2 Ambient Falloff."""
    layer = Image.new("RGBA", canvas_size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(layer)

    cw, _ch = cutout_size
    intensity = shadow.grounding_intensity / 100.0
    contact_op = int(np.clip((shadow.contact_opacity / 100.0) * intensity * 210, 0, 220))
    ambient_spread = shadow.ambient_spread / 100.0

    # Offset ambient shadow horizontally opposite to lighting direction (-100..+100)
    dx = int(-(lighting_direction / 100.0) * (cw * 0.24))

    # Tier 2: Ambient Diffusion Falloff (wide, soft, directional)
    amb_rx = int(cw * (0.42 + ambient_spread * 0.26))
    amb_ry = int(max(14, cw * (0.06 + ambient_spread * 0.05)))
    amb_alpha = int(np.clip(intensity * 95, 0, 130))
    if shadow.mode == "ai_shadow_upgrade":
        # Blend subtle surface bounce tint into upgraded shadow
        sr = int(backdrop_tint[0] * 0.16)
        sg = int(backdrop_tint[1] * 0.16)
        sb = int(backdrop_tint[2] * 0.16)
    else:
        sr, sg, sb = 10, 12, 16

    amb_layer = Image.new("RGBA", canvas_size, (0, 0, 0, 0))
    amb_draw = ImageDraw.Draw(amb_layer)
    amb_draw.ellipse(
        [center_x + dx - amb_rx, base_y - amb_ry, center_x + dx + amb_rx, base_y + amb_ry],
        fill=(sr, sg, sb, amb_alpha),
    )
    amb_layer = amb_layer.filter(ImageFilter.GaussianBlur(radius=22 + int(ambient_spread * 14)))
    layer = Image.alpha_composite(layer, amb_layer)

    # Tier 1: Contact Occlusion (dark, crisp, narrow directly under base)
    con_layer = Image.new("RGBA", canvas_size, (0, 0, 0, 0))
    con_draw = ImageDraw.Draw(con_layer)
    con_rx = int(cw * 0.34)
    con_ry = int(max(6, cw * 0.025))
    con_draw.ellipse(
        [center_x - con_rx, base_y - con_ry, center_x + con_rx, base_y + con_ry],
        fill=(0, 0, 0, contact_op),
    )
    con_layer = con_layer.filter(ImageFilter.GaussianBlur(radius=5))
    layer = Image.alpha_composite(layer, con_layer)
    return layer


def render_grounded_composite(
    *,
    backdrop_path: Path,
    product_cutout_path: Path,
    output_path: Path,
    color_mood: str,
    camera: CameraSliders,
    shadow: ShadowConfig,
    canvas_size: tuple[int, int] = (CANVAS_W, CANVAS_H),
) -> Path:
    """Composite framed product cutout onto graded backdrop with Hybrid Grounding shadows."""
    cw, ch = canvas_size
    output_path.parent.mkdir(parents=True, exist_ok=True)

    # 1. Prepare backdrop + LUT + DOF blur
    with Image.open(backdrop_path) as bg_raw:
        bg = bg_raw.convert("RGB").resize((cw, ch), Image.Resampling.LANCZOS)
    bg = apply_color_mood_lut(bg, color_mood)

    if camera.aperture_dof > 0:
        blur_radius = (camera.aperture_dof / 100.0) * 14.0
        bg = bg.filter(ImageFilter.GaussianBlur(radius=blur_radius))

    # Sample average lower surface color for AI shadow bounce-light tint
    bg_arr = np.asarray(bg, dtype=np.float32)
    surface_strip = bg_arr[int(ch * 0.72):, :, :]
    tint_rgb = tuple(int(v) for v in surface_strip.mean(axis=(0, 1)))

    canvas = bg.convert("RGBA")

    # 2. Load product cutout & apply virtual camera framing (zoom, pan, rotation)
    with Image.open(product_cutout_path) as prod_raw:
        prod = prod_raw.convert("RGBA")

    base_fit_scale = min((cw * 0.62) / max(1, prod.width), (ch * 0.56) / max(1, prod.height))
    zoom_factor = 1.0 + (camera.zoom / 100.0) * 0.35
    target_w = max(80, int(round(prod.width * base_fit_scale * zoom_factor)))
    target_h = max(80, int(round(prod.height * base_fit_scale * zoom_factor)))
    prod_resized = prod.resize((target_w, target_h), Image.Resampling.LANCZOS)

    tilt_deg = (camera.rotation_tilt / 100.0) * 18.0
    if abs(tilt_deg) > 0.1:
        prod_final = prod_resized.rotate(-tilt_deg, resample=Image.Resampling.BICUBIC, expand=True)
    else:
        prod_final = prod_resized

    pan_offset_x = int((camera.pan_x / 100.0) * (cw * 0.18))
    pan_offset_y = int((camera.pan_y / 100.0) * (ch * 0.14))

    center_x = cw // 2 + pan_offset_x
    base_y = int(ch * 0.77) + pan_offset_y
    paste_x = center_x - prod_final.width // 2
    paste_y = base_y - prod_final.height

    # 3. Hybrid Grounding: Two-Tier AO Shadow
    shadow_layer = _build_two_tier_shadow_layer(
        cutout_size=(target_w, target_h),
        canvas_size=canvas_size,
        center_x=center_x,
        base_y=base_y,
        lighting_direction=camera.lighting_direction,
        shadow=shadow,
        backdrop_tint=tint_rgb,
    )
    canvas = Image.alpha_composite(canvas, shadow_layer)

    # 4. Optional AI Shadow Upgrade: subtle floor reflection + surface bounce tint
    if shadow.mode == "ai_shadow_upgrade" and shadow.surface_reflection > 0:
        refl = prod_final.transpose(Image.Transpose.FLIP_TOP_BOTTOM)
        refl_arr = np.asarray(refl, dtype=np.float32)
        rh = refl_arr.shape[0]
        fade = np.linspace(shadow.surface_reflection / 100.0 * 0.34, 0.0, rh, dtype=np.float32)[:, None]
        refl_arr[:, :, 3] *= fade
        refl_img = Image.fromarray(np.clip(refl_arr, 0, 255).astype(np.uint8), mode="RGBA")
        refl_img = refl_img.filter(ImageFilter.GaussianBlur(radius=2.5))
        canvas.alpha_composite(refl_img, (paste_x, base_y - 4))

    # 5. Composite product cutout cleanly on top
    canvas.alpha_composite(prod_final, (paste_x, paste_y))

    canvas.convert("RGB").save(output_path, format="PNG")
    return output_path
