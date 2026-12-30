"""Sprint 6: Multi-Aspect Poster Renderer (10 Universal Layouts across 4:5, 9:16 & 1:1)."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Optional

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

from design_catalog import FONT_MOODS, FONT_TO_MOOD
from design_engine import pick_accessible_ink, relative_luminance
from schemas import AspectRatioId, DesignStudioSpec

ASPECT_DIMENSIONS: dict[AspectRatioId, tuple[int, int]] = {
    "4:5": (1080, 1350),
    "9:16": (1080, 1920),
    "1:1": (1080, 1080),
}


def _hex_to_rgba(hex_color: str, opacity_pct: int = 100) -> tuple[int, int, int, int]:
    cleaned = hex_color.lstrip("#")
    r, g, b = int(cleaned[0:2], 16), int(cleaned[2:4], 16), int(cleaned[4:6], 16)
    a = int(round((max(0, min(100, opacity_pct)) / 100.0) * 255))
    return (r, g, b, a)


def _load_mood_font(font_name: str, size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    mood_id = FONT_TO_MOOD.get(font_name, "modern_clean_sans")
    candidates = list(FONT_MOODS[mood_id]["local_fallback"]) + [
        "C:/Windows/Fonts/segoeuib.ttf",
        "C:/Windows/Fonts/arialbd.ttf",
        "DejaVuSans-Bold.ttf",
    ]
    for path in candidates:
        try:
            return ImageFont.truetype(path, size=max(12, int(size)))
        except OSError:
            continue
    return ImageFont.load_default()


def _fit_text_font(
    draw: ImageDraw.ImageDraw,
    text: str,
    font_name: str,
    max_width: int,
    max_height: int,
    start_size: int,
    min_size: int = 20,
) -> tuple[ImageFont.FreeTypeFont | ImageFont.ImageFont, int]:
    """Auto-Shrink to Fit (Font Rule 2): step font size down so text never clips."""
    size = start_size
    while size >= min_size:
        font = _load_mood_font(font_name, size)
        bbox = draw.textbbox((0, 0), text, font=font)
        tw = bbox[2] - bbox[0]
        th = bbox[3] - bbox[1]
        if tw <= max_width and th <= max_height:
            return font, size
        size -= 2
    return _load_mood_font(font_name, min_size), min_size


def _boxes_overlap(a: tuple[int, int, int, int], b: tuple[int, int, int, int]) -> bool:
    ax1, ay1, ax2, ay2 = a
    bx1, by1, bx2, by2 = b
    return not (ax2 <= bx1 or bx2 <= ax1 or ay2 <= by1 or by2 <= ay1)


def _compute_logo_size(spec: DesignStudioSpec, canvas_w: int, aspect: AspectRatioId) -> int:
    """Identical Fixed Logo Size rule: 110x110 on 4:5, proportional ~10% width on 9:16 & 1:1."""
    if spec.logo_spec.designer_size_override and spec.logo_spec.custom_size_px is not None:
        return int(spec.logo_spec.custom_size_px)
    if aspect == "4:5":
        return 110
    return int(round(canvas_w * 0.10))  # ~108 px on 1080w


def _sample_region_luminance(canvas: Image.Image, box: tuple[int, int, int, int]) -> float:
    x1, y1, x2, y2 = box
    crop = canvas.crop((max(0, x1), max(0, y1), min(canvas.width, x2), min(canvas.height, y2))).convert("RGB")
    arr = np.asarray(crop, dtype=np.float32)
    if arr.size == 0:
        return 0.5
    mean_lum = (0.299 * arr[:, :, 0] + 0.587 * arr[:, :, 1] + 0.114 * arr[:, :, 2]).mean() / 255.0
    return float(mean_lum)


def _draw_logo(
    canvas: Image.Image,
    *,
    logo_box: tuple[int, int, int, int],
    logo_dark_path: Optional[Path],
    logo_light_path: Optional[Path],
    logo_icon_path: Optional[Path],
    brand_anchor_hex: str,
) -> None:
    x1, y1, x2, y2 = logo_box
    bw, bh = x2 - x1, y2 - y1
    local_lum = _sample_region_luminance(canvas, logo_box)
    chosen = logo_light_path if local_lum > 0.55 else logo_dark_path
    if chosen is None or not chosen.exists():
        chosen = logo_icon_path

    if chosen is not None and chosen.exists():
        with Image.open(chosen) as lg:
            icon = lg.convert("RGBA")
            icon.thumbnail((bw, bh), Image.Resampling.LANCZOS)
            px = x1 + (bw - icon.width) // 2
            py = y1 + (bh - icon.height) // 2
            canvas.alpha_composite(icon, (px, py))
            return

    # Minimal clean monogram fallback square
    draw = ImageDraw.Draw(canvas)
    draw.rounded_rectangle(logo_box, radius=14, fill=_hex_to_rgba(brand_anchor_hex, 100))
    font = _load_mood_font("Montserrat Black", int(bh * 0.42))
    text = "SS"
    bb = draw.textbbox((0, 0), text, font=font)
    tw, th = bb[2] - bb[0], bb[3] - bb[1]
    draw.text((x1 + (bw - tw) / 2 - bb[0], y1 + (bh - th) / 2 - bb[1]), text, fill=(255, 255, 255, 255), font=font)


def _compute_layout_geometry(
    layout_id: str, cw: int, ch: int, logo_sz: int, aspect: AspectRatioId
) -> dict[str, tuple[int, int, int, int]]:
    """Compute guaranteed non-overlapping bounding boxes for every layout across 4:5, 9:16, 1:1."""
    safe_top = 120 if aspect == "9:16" else 36
    safe_bot = 150 if aspect == "9:16" else 36
    margin = 44
    footer_h = 68

    footer_box = (margin, ch - safe_bot - footer_h, cw - margin, ch - safe_bot)
    logo_box = (margin, safe_top, margin + logo_sz, safe_top + logo_sz)

    # Distinct geometry variations for all 10 universal layouts
    if layout_id == "split_panel_50_50":
        subject_box = (margin, safe_top + logo_sz + 24, cw // 2 - 12, footer_box[1] - 24)
        headline_box = (cw // 2 + 16, safe_top + logo_sz + 40, cw - margin, footer_box[1] - 110)
        badge_box = (cw // 2 + 16, footer_box[1] - 96, cw - margin, footer_box[1] - 20)
    elif layout_id in ("top_banner_showcase", "magazine_cover"):
        headline_box = (margin + logo_sz + 20, safe_top, cw - margin, safe_top + 130)
        subject_box = (margin, headline_box[3] + 20, cw - margin, footer_box[1] - 20)
        badge_box = (cw - margin - 240, footer_box[1] - 92, cw - margin, footer_box[1] - 18)
        # Ensure badge sits beside/below subject without overlapping
        subject_box = (margin, headline_box[3] + 20, cw - margin, badge_box[1] - 16)
    elif layout_id == "framed_border":
        logo_cx = cw // 2
        logo_box = (logo_cx - logo_sz // 2, safe_top + 12, logo_cx + logo_sz // 2, safe_top + 12 + logo_sz)
        headline_box = (margin + 24, footer_box[1] - 168, cw - margin - 24, footer_box[1] - 22)
        subject_box = (margin + 24, logo_box[3] + 20, cw - margin - 24, headline_box[1] - 20)
        badge_box = (cw - margin - 250, safe_top + 18, cw - margin - 24, safe_top + 82)
    elif layout_id in ("corner_ribbon_offer", "badge_spotlight"):
        badge_box = (cw - margin - 240, safe_top + 8, cw - margin, safe_top + 80)
        headline_box = (margin, footer_box[1] - 160, cw - margin, footer_box[1] - 18)
        top_limit = max(logo_box[3], badge_box[3]) + 20
        subject_box = (margin, top_limit, cw - margin, headline_box[1] - 20)
    else:
        # full_photo_editorial, floating_center_card, bottom_gradient_fade, minimalist_gallery
        badge_box = (cw - margin - 250, safe_top + 10, cw - margin, safe_top + 78)
        headline_box = (margin, footer_box[1] - 164, cw - margin, footer_box[1] - 18)
        top_limit = max(logo_box[3], badge_box[3]) + 22
        subject_box = (margin, top_limit, cw - margin, headline_box[1] - 20)

    return {
        "logo_box": logo_box,
        "badge_box": badge_box,
        "subject_box": subject_box,
        "headline_box": headline_box,
        "footer_box": footer_box,
    }


def render_poster_aspect(
    *,
    spec: DesignStudioSpec,
    source_image_path: Path,
    output_path: Path,
    aspect: AspectRatioId,
    logo_dark_path: Optional[Path] = None,
    logo_light_path: Optional[Path] = None,
    logo_icon_path: Optional[Path] = None,
) -> dict[str, Any]:
    """Render a single poster PNG for one aspect ratio and return geometry verification metadata."""
    cw, ch = ASPECT_DIMENSIONS[aspect]
    output_path.parent.mkdir(parents=True, exist_ok=True)
    pal = spec.palette

    # Full-bleed blurred backdrop extension (guarantees zero blank/cropped margins on 9:16 & 1:1)
    with Image.open(source_image_path) as src_raw:
        src_img = src_raw.convert("RGBA")

    backdrop = src_img.convert("RGB").resize((cw, ch), Image.Resampling.LANCZOS)
    backdrop = backdrop.filter(ImageFilter.GaussianBlur(radius=28 if aspect != "4:5" else 18))
    tint = Image.new("RGBA", (cw, ch), _hex_to_rgba(pal.main_backdrop.hex_color, 55))
    canvas = Image.alpha_composite(backdrop.convert("RGBA"), tint)

    logo_sz = _compute_logo_size(spec, cw, aspect)
    boxes = _compute_layout_geometry(spec.layout_id, cw, ch, logo_sz, aspect)
    draw = ImageDraw.Draw(canvas)

    # Framed border layout ornament
    if spec.layout_id == "framed_border":
        draw.rectangle(
            [20, 20, cw - 20, ch - 20],
            outline=_hex_to_rgba(pal.border_glow_tint.hex_color, pal.border_glow_tint.opacity),
            width=6,
        )

    # Place product visual cleanly inside subject_box (100% uncovered)
    sx1, sy1, sx2, sy2 = boxes["subject_box"]
    sw, sh = max(40, sx2 - sx1), max(40, sy2 - sy1)
    prod = src_img.copy()
    prod.thumbnail((sw, sh), Image.Resampling.LANCZOS)
    px = sx1 + (sw - prod.width) // 2
    py = sy1 + (sh - prod.height) // 2
    if spec.layout_id == "floating_center_card":
        draw.rounded_rectangle(
            [px - 18, py - 18, px + prod.width + 18, py + prod.height + 18],
            radius=24,
            fill=_hex_to_rgba(pal.card_surface.hex_color, 95),
            outline=_hex_to_rgba(pal.border_glow_tint.hex_color, 80),
            width=4,
        )
    canvas.alpha_composite(prod, (px, py))

    # Layer 1: Logo (fixed 110x110 on 4:5)
    if spec.layer_toggles.show_logo:
        _draw_logo(
            canvas,
            logo_box=boxes["logo_box"],
            logo_dark_path=logo_dark_path,
            logo_light_path=logo_light_path,
            logo_icon_path=logo_icon_path,
            brand_anchor_hex=pal.brand_anchor.hex_color,
        )

    # Layer 2: Offer Badge
    if spec.layer_toggles.show_offer_badge and spec.offer_badge_text.strip():
        bx1, by1, bx2, by2 = boxes["badge_box"]
        draw.rounded_rectangle(
            boxes["badge_box"],
            radius=20,
            fill=_hex_to_rgba(pal.offer_highlight.hex_color, pal.offer_highlight.opacity),
        )
        badge_ink = pick_accessible_ink(pal.offer_highlight.hex_color)
        b_font, _ = _fit_text_font(
            draw, spec.offer_badge_text, spec.font_pair.headline_font, bx2 - bx1 - 24, by2 - by1 - 12, 34
        )
        bb = draw.textbbox((0, 0), spec.offer_badge_text, font=b_font)
        draw.text(
            (bx1 + ((bx2 - bx1) - (bb[2] - bb[0])) / 2 - bb[0], by1 + ((by2 - by1) - (bb[3] - bb[1])) / 2 - bb[1]),
            spec.offer_badge_text,
            fill=_hex_to_rgba(badge_ink, 100),
            font=b_font,
        )

    # Layer 3: Headline + Subtext with Auto-Readability Guard & Auto-Shrink
    if spec.layer_toggles.show_headline:
        hx1, hy1, hx2, hy2 = boxes["headline_box"]
        # Draw soft backing card surface for guaranteed contrast
        draw.rounded_rectangle(
            boxes["headline_box"],
            radius=20,
            fill=_hex_to_rgba(pal.card_surface.hex_color, max(78, pal.card_surface.opacity)),
            outline=_hex_to_rgba(pal.border_glow_tint.hex_color, 55),
            width=2,
        )
        h_ink = pick_accessible_ink(pal.card_surface.hex_color)
        senior_boost = 1.2 if spec.font_pair.senior_readability_active else 1.0
        h_font, h_size = _fit_text_font(
            draw,
            spec.headline_text,
            spec.font_pair.headline_font,
            hx2 - hx1 - 40,
            int((hy2 - hy1) * 0.56),
            int(round(52 * senior_boost)),
        )
        draw.text((hx1 + 22, hy1 + 18), spec.headline_text, fill=_hex_to_rgba(h_ink, 100), font=h_font)

        if spec.subtext.strip():
            s_font, _ = _fit_text_font(
                draw,
                spec.subtext,
                spec.font_pair.body_font,
                hx2 - hx1 - 40,
                int((hy2 - hy1) * 0.34),
                int(round(26 * senior_boost)),
                min_size=16,
            )
            draw.text(
                (hx1 + 22, hy1 + 28 + h_size),
                spec.subtext,
                fill=_hex_to_rgba(h_ink, 90),
                font=s_font,
            )

    # Layer 4: WhatsApp Footer
    if spec.layer_toggles.show_whatsapp_footer and spec.whatsapp_footer_text.strip():
        fx1, fy1, fx2, fy2 = boxes["footer_box"]
        draw.rounded_rectangle(
            boxes["footer_box"],
            radius=16,
            fill=_hex_to_rgba(pal.brand_anchor.hex_color, 100),
        )
        f_ink = pick_accessible_ink(pal.brand_anchor.hex_color)
        f_font, _ = _fit_text_font(
            draw, spec.whatsapp_footer_text, spec.font_pair.body_font, fx2 - fx1 - 36, fy2 - fy1 - 12, 26, min_size=16
        )
        fb = draw.textbbox((0, 0), spec.whatsapp_footer_text, font=f_font)
        draw.text(
            (fx1 + ((fx2 - fx1) - (fb[2] - fb[0])) / 2 - fb[0], fy1 + ((fy2 - fy1) - (fb[3] - fb[1])) / 2 - fb[1]),
            spec.whatsapp_footer_text,
            fill=_hex_to_rgba(f_ink, 100),
            font=f_font,
        )

    canvas.convert("RGB").save(output_path, format="PNG")

    # Verify 100% uncovered product guarantee
    overlay_keys = ["logo_box", "badge_box", "headline_box", "footer_box"]
    uncovered = all(not _boxes_overlap(boxes["subject_box"], boxes[k]) for k in overlay_keys)

    return {
        "aspect": aspect,
        "width": cw,
        "height": ch,
        "output_path": str(output_path),
        "logo_size_px": logo_sz,
        "boxes": {k: list(v) for k, v in boxes.items()},
        "product_uncovered_verified": uncovered,
    }


def render_multi_aspect_posters(
    *,
    spec: DesignStudioSpec,
    source_image_path: Path,
    posters_dir: Path,
    logo_dark_path: Optional[Path] = None,
    logo_light_path: Optional[Path] = None,
    logo_icon_path: Optional[Path] = None,
) -> dict[str, Any]:
    """Render all requested aspect ratios (4:5, 9:16, 1:1) for a slot."""
    safe_slot = "".join(c if c.isalnum() or c in ("-", "_") else "_" for c in str(spec.slot_id))
    results: dict[str, Any] = {}
    for aspect in spec.aspect_ratios:
        asp_tag = aspect.replace(":", "x")
        out_path = posters_dir / f"slot_{safe_slot}_{spec.layout_id}_{asp_tag}.png"
        results[aspect] = render_poster_aspect(
            spec=spec,
            source_image_path=source_image_path,
            output_path=out_path,
            aspect=aspect,
            logo_dark_path=logo_dark_path,
            logo_light_path=logo_light_path,
            logo_icon_path=logo_icon_path,
        )
    return results
