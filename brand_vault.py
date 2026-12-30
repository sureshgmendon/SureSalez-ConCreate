"""Brand color extraction (NumPy K-Means) and Multi-Variant Logo / Auto-Monogram Vault."""

from __future__ import annotations

import colorsys
import re
from pathlib import Path
from typing import Optional

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from schemas import BrandColors, LogoVaultInfo

DEFAULT_COLORS = BrandColors(
    primary_hex="#1E3A8A",
    secondary_hex="#0F172A",
    accent_hex="#F59E0B",
)


def _rgb_to_hex(rgb: np.ndarray | tuple[float, float, float]) -> str:
    r = int(np.clip(round(float(rgb[0])), 0, 255))
    g = int(np.clip(round(float(rgb[1])), 0, 255))
    b = int(np.clip(round(float(rgb[2])), 0, 255))
    return f"#{r:02X}{g:02X}{b:02X}"


def _hex_to_rgb(hex_color: str) -> tuple[int, int, int]:
    cleaned = hex_color.lstrip("#")
    return (int(cleaned[0:2], 16), int(cleaned[2:4], 16), int(cleaned[4:6], 16))


def _relative_luminance(rgb: tuple[int, int, int] | np.ndarray) -> float:
    return (0.299 * float(rgb[0]) + 0.587 * float(rgb[1]) + 0.114 * float(rgb[2])) / 255.0


def _saturation(rgb: np.ndarray) -> float:
    _, s, _ = colorsys.rgb_to_hsv(
        float(rgb[0]) / 255.0, float(rgb[1]) / 255.0, float(rgb[2]) / 255.0
    )
    return s


def _kmeans_numpy(
    pixels: np.ndarray, k: int = 5, max_iter: int = 20, seed: int = 42
) -> tuple[np.ndarray, np.ndarray]:
    """Deterministic pure-NumPy K-Means returning (centroids, counts)."""
    n = pixels.shape[0]
    if n == 0:
        raise ValueError("Cannot cluster empty pixel array")
    actual_k = min(k, n)
    rng = np.random.default_rng(seed)
    indices = rng.choice(n, size=actual_k, replace=False)
    centroids = pixels[indices].astype(np.float32)

    labels = np.zeros(n, dtype=np.int32)
    for _ in range(max_iter):
        dists = np.linalg.norm(pixels[:, None, :] - centroids[None, :, :], axis=2)
        new_labels = np.argmin(dists, axis=1)
        if np.array_equal(new_labels, labels):
            break
        labels = new_labels
        for idx in range(actual_k):
            mask = labels == idx
            if np.any(mask):
                centroids[idx] = pixels[mask].mean(axis=0)

    counts = np.bincount(labels, minlength=actual_k)
    order = np.argsort(-counts)
    return centroids[order], counts[order]


def extract_brand_colors(image_path: Path, k: int = 5) -> BrandColors:
    """Extract clean primary, secondary, and accent hex colors via Pillow + NumPy K-Means."""
    with Image.open(image_path) as img:
        rgb_img = img.convert("RGB")
        rgb_img.thumbnail((200, 200))
        arr = np.asarray(rgb_img, dtype=np.float32).reshape(-1, 3)

    # Filter out near-white and near-black background pixels if enough colorful pixels exist
    lum = (0.299 * arr[:, 0] + 0.587 * arr[:, 1] + 0.114 * arr[:, 2]) / 255.0
    non_bg = arr[(lum > 0.08) & (lum < 0.92)]
    pixels = non_bg if non_bg.shape[0] >= 50 else arr

    # Subsample deterministically for speed on large crops
    if pixels.shape[0] > 4000:
        rng = np.random.default_rng(42)
        pixels = pixels[rng.choice(pixels.shape[0], size=4000, replace=False)]

    centroids, _counts = _kmeans_numpy(pixels, k=k, max_iter=20, seed=42)

    primary = centroids[0]

    # Secondary: centroid most distinct in RGB space from primary
    if len(centroids) > 1:
        dists = np.linalg.norm(centroids[1:] - primary, axis=1)
        sec_idx = int(np.argmax(dists)) + 1
        secondary = centroids[sec_idx]
    else:
        secondary = np.clip(primary * 0.65, 0, 255)

    # Accent: remaining centroid with highest saturation * distance score
    if len(centroids) > 2:
        best_score = -1.0
        accent = centroids[2]
        for idx in range(1, len(centroids)):
            if idx == sec_idx:
                continue
            cand = centroids[idx]
            dist_p = float(np.linalg.norm(cand - primary))
            dist_s = float(np.linalg.norm(cand - secondary))
            sat = _saturation(cand)
            score = (min(dist_p, dist_s) / 255.0) + sat * 1.4
            if score > best_score:
                best_score = score
                accent = cand
    else:
        # Derive a vibrant complementary accent
        r, g, b = float(primary[0]) / 255.0, float(primary[1]) / 255.0, float(primary[2]) / 255.0
        h, s, v = colorsys.rgb_to_hsv(r, g, b)
        ar, ag, ab = colorsys.hsv_to_rgb((h + 0.42) % 1.0, max(s, 0.72), max(v, 0.85))
        accent = np.array([ar * 255.0, ag * 255.0, ab * 255.0], dtype=np.float32)

    return BrandColors(
        primary_hex=_rgb_to_hex(primary),
        secondary_hex=_rgb_to_hex(secondary),
        accent_hex=_rgb_to_hex(accent),
    )


def derive_initials(business_name: str) -> str:
    """Derive clean 1-2 uppercase initials from a business name."""
    words = re.findall(r"[A-Za-z0-9]+", business_name)
    if not words:
        return "SS"
    if len(words) == 1:
        return words[0][:2].upper()
    return (words[0][0] + words[1][0]).upper()


def _load_font(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    candidates = [
        "C:/Windows/Fonts/segoeuib.ttf",
        "C:/Windows/Fonts/arialbd.ttf",
        "C:/Windows/Fonts/calibrib.ttf",
        "DejaVuSans-Bold.ttf",
    ]
    for candidate in candidates:
        try:
            return ImageFont.truetype(candidate, size=size)
        except OSError:
            continue
    return ImageFont.load_default()


def _render_monogram_badge(
    *,
    initials: str,
    business_name: str,
    bg_hex: str,
    fg_hex: str,
    accent_hex: str,
    variant: str,
    output_path: Path,
) -> Path:
    """Render a crisp anti-aliased transparent PNG monogram badge via 2x supersampling."""
    bg_rgb = _hex_to_rgb(bg_hex)
    fg_rgb = _hex_to_rgb(fg_hex)
    accent_rgb = _hex_to_rgb(accent_hex)

    if variant == "icon":
        size = 1024  # 2x supersampled -> 512x512
        img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
        draw = ImageDraw.Draw(img)

        pad = 64
        draw.rounded_rectangle(
            [pad, pad, size - pad, size - pad],
            radius=200,
            fill=(*bg_rgb, 255),
            outline=(*accent_rgb, 255),
            width=26,
        )

        font = _load_font(380)
        bbox = draw.textbbox((0, 0), initials, font=font)
        tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
        tx = (size - tw) / 2 - bbox[0]
        ty = (size - th) / 2 - bbox[1]
        draw.text((tx, ty), initials, fill=(*fg_rgb, 255), font=font)

        final = img.resize((512, 512), Image.Resampling.LANCZOS)
        final.save(output_path, format="PNG")
        return output_path

    # Horizontal wordmark/monogram badge for light & dark variants
    w, h = 1600, 480  # 2x -> 800x240
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    # Outer pill badge
    draw.rounded_rectangle(
        [24, 24, w - 24, h - 24],
        radius=96,
        fill=(*bg_rgb, 255),
        outline=(*accent_rgb, 255),
        width=14,
    )

    # Circular monogram emblem on the left
    cx, cy, r = 240, 240, 148
    draw.ellipse(
        [cx - r, cy - r, cx + r, cy + r],
        fill=(*accent_rgb, 255),
    )
    emblem_fg = (15, 23, 42, 255) if _relative_luminance(accent_rgb) > 0.55 else (255, 255, 255, 255)
    init_font = _load_font(124)
    ibbox = draw.textbbox((0, 0), initials, font=init_font)
    iw, ih = ibbox[2] - ibbox[0], ibbox[3] - ibbox[1]
    draw.text((cx - iw / 2 - ibbox[0], cy - ih / 2 - ibbox[1]), initials, fill=emblem_fg, font=init_font)

    # Business name text on the right
    display_name = business_name.strip().upper()
    if len(display_name) > 26:
        display_name = display_name[:25] + "…"
    name_font = _load_font(78)
    nbbox = draw.textbbox((0, 0), display_name, font=name_font)
    nh = nbbox[3] - nbbox[1]
    draw.text((438, cy - nh / 2 - nbbox[1]), display_name, fill=(*fg_rgb, 255), font=name_font)

    final = img.resize((800, 240), Image.Resampling.LANCZOS)
    final.save(output_path, format="PNG")
    return output_path


def _generate_variants_from_logo(
    logo_path: Path,
    client_id: str,
    vault_dir: Path,
    brand_colors: BrandColors,
) -> LogoVaultInfo:
    """Create standardized dark, light, and icon RGBA PNG variants from a digital logo."""
    vault_dir.mkdir(parents=True, exist_ok=True)
    dark_path = vault_dir / f"{client_id}_logo_dark.png"
    light_path = vault_dir / f"{client_id}_logo_light.png"
    icon_path = vault_dir / f"{client_id}_logo_icon.png"

    primary_rgb = _hex_to_rgb(brand_colors.primary_hex)

    with Image.open(logo_path) as raw:
        logo_rgba = raw.convert("RGBA")

        # Dark variant (logo on dark transparent-framed pill / canvas)
        dark_canvas = Image.new("RGBA", (800, 240), (15, 23, 42, 235))
        l_copy = logo_rgba.copy()
        l_copy.thumbnail((720, 190), Image.Resampling.LANCZOS)
        dx = (800 - l_copy.width) // 2
        dy = (240 - l_copy.height) // 2
        dark_canvas.alpha_composite(l_copy, (dx, dy))
        dark_canvas.save(dark_path, format="PNG")

        # Light variant (logo on clean white canvas)
        light_canvas = Image.new("RGBA", (800, 240), (255, 255, 255, 245))
        l_copy2 = logo_rgba.copy()
        l_copy2.thumbnail((720, 190), Image.Resampling.LANCZOS)
        lx = (800 - l_copy2.width) // 2
        ly = (240 - l_copy2.height) // 2
        light_canvas.alpha_composite(l_copy2, (lx, ly))
        light_canvas.save(light_path, format="PNG")

        # Icon variant (square 512x512 RGBA)
        icon_canvas = Image.new("RGBA", (512, 512), (*primary_rgb, 255))
        l_copy3 = logo_rgba.copy()
        l_copy3.thumbnail((420, 420), Image.Resampling.LANCZOS)
        ix = (512 - l_copy3.width) // 2
        iy = (512 - l_copy3.height) // 2
        icon_canvas.alpha_composite(l_copy3, (ix, iy))
        icon_canvas.save(icon_path, format="PNG")

    return LogoVaultInfo(
        dark_path=str(dark_path),
        light_path=str(light_path),
        icon_path=str(icon_path),
        is_auto_monogram=False,
    )


def build_brand_vault(
    *,
    client_id: str,
    business_name: str,
    vault_dir: Path,
    brand_colors: Optional[BrandColors] = None,
    brand_source_path: Optional[Path] = None,
    fallback_photo_path: Optional[Path] = None,
    raw_logo_path: Optional[Path] = None,
) -> tuple[BrandColors, LogoVaultInfo]:
    """Ensure brand colors + dark/light/icon PNG logo vault assets exist."""
    vault_dir.mkdir(parents=True, exist_ok=True)

    # 1. Color Extraction (if missing in meta)
    colors = brand_colors
    if colors is None:
        source_for_colors: Optional[Path] = None
        if brand_source_path and brand_source_path.exists():
            source_for_colors = brand_source_path
        elif fallback_photo_path and fallback_photo_path.exists():
            source_for_colors = fallback_photo_path

        if source_for_colors is not None:
            colors = extract_brand_colors(source_for_colors)
        else:
            colors = DEFAULT_COLORS

    # 2. Multi-Variant Logo Vault or Auto-Monogram Fallback
    if raw_logo_path and raw_logo_path.exists() and raw_logo_path.suffix.lower() in {".png", ".jpg", ".jpeg"}:
        vault = _generate_variants_from_logo(raw_logo_path, client_id, vault_dir, colors)
        return colors, vault

    initials = derive_initials(business_name)
    dark_path = _render_monogram_badge(
        initials=initials,
        business_name=business_name,
        bg_hex="#0F172A",
        fg_hex="#FFFFFF",
        accent_hex=colors.accent_hex,
        variant="dark",
        output_path=vault_dir / f"{client_id}_logo_dark.png",
    )
    light_path = _render_monogram_badge(
        initials=initials,
        business_name=business_name,
        bg_hex="#FFFFFF",
        fg_hex=colors.primary_hex,
        accent_hex=colors.accent_hex,
        variant="light",
        output_path=vault_dir / f"{client_id}_logo_light.png",
    )
    icon_path = _render_monogram_badge(
        initials=initials,
        business_name=business_name,
        bg_hex=colors.primary_hex,
        fg_hex="#FFFFFF",
        accent_hex=colors.accent_hex,
        variant="icon",
        output_path=vault_dir / f"{client_id}_logo_icon.png",
    )

    vault = LogoVaultInfo(
        dark_path=str(dark_path),
        light_path=str(light_path),
        icon_path=str(icon_path),
        is_auto_monogram=True,
    )
    return colors, vault
