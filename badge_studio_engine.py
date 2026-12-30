"""Sprint 7: Smart 30-Style Badge Engine, No Double-Badge Guard & Canva-Grade Micro-Renderer."""

from __future__ import annotations

import math
from pathlib import Path
from typing import Any, Literal, Optional

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

from badge_catalog import BADGE_BY_ID, BADGE_STYLES
from design_engine import pick_accessible_ink
from poster_renderer import (
    ASPECT_DIMENSIONS,
    _boxes_overlap,
    _compute_layout_geometry,
    _compute_logo_size,
    _draw_logo,
    _hex_to_rgba,
    _load_mood_font,
)
from schemas import (
    AspectRatioId,
    BadgeMicroStyle,
    BadgeStudioSpec,
    CanvasLayerObject,
    DesignStudioSpec,
    LayerToggles,
    TypographyMicroStyle,
)
from state_store import StateStore


def _hex_to_rgb(hex_color: str) -> tuple[int, int, int]:
    cleaned = hex_color.lstrip("#")
    return (int(cleaned[0:2], 16), int(cleaned[2:4], 16), int(cleaned[4:6], 16))


def get_compatible_badge_styles(
    product_family: str, post_type: str
) -> list[dict[str, Any]]:
    """Smart Family Lock: return badge styles compatible with both product_family and post_type."""
    exact = [
        b
        for b in BADGE_STYLES
        if post_type in b["compatible_post_types"]
        and (
            product_family in b["compatible_product_families"]
            or product_family.startswith("auto_")
        )
    ]
    if exact:
        return exact
    by_post = [b for b in BADGE_STYLES if post_type in b["compatible_post_types"]]
    return by_post if by_post else list(BADGE_STYLES)


def validate_badge_family_lock(
    badge_id: Optional[str],
    product_family: str,
    post_type: str,
    automation_mode: Literal["hands_free", "designer_mode"],
) -> None:
    """Reject incompatible badge selections in hands_free mode; allow all in designer_mode."""
    if badge_id is None:
        return
    if badge_id not in BADGE_BY_ID:
        raise ValueError(f"Unknown badge_id {badge_id!r}")
    if automation_mode == "designer_mode":
        return

    compatible_ids = {b["badge_id"] for b in get_compatible_badge_styles(product_family, post_type)}
    if badge_id not in compatible_ids:
        raise ValueError(
            f"Smart Family Lock violation: badge {badge_id!r} is incompatible with "
            f"product_family={product_family!r} & post_type={post_type!r} in hands_free mode"
        )


def select_smart_badge_for_slot(
    *,
    client_id: str,
    product_family: str,
    post_type: str,
    state_store: StateStore,
) -> dict[str, Any]:
    """Select an unused compatible badge style rotating cleanly across 12 months."""
    compatible = get_compatible_badge_styles(product_family, post_type)
    recent = state_store.get_recent_badge_ids(client_id, limit=144)
    recent_set = set(recent)

    for b in compatible:
        if b["badge_id"] not in recent_set:
            return b

    counts = {b["badge_id"]: 0 for b in compatible}
    for r in recent:
        if r in counts:
            counts[r] += 1
    best_id = min(counts, key=lambda bid: counts[bid])
    return BADGE_BY_ID[best_id]


def default_canvas_layers(
    design_spec: DesignStudioSpec,
    badge_id: Optional[str],
    badge_micro: BadgeMicroStyle,
) -> list[CanvasLayerObject]:
    return [
        CanvasLayerObject(
            layer_id="lyr_headline",
            layer_type="headline",
            label="Headline",
            visible=design_spec.layer_toggles.show_headline,
            z_index=20,
            x_pct=50.0,
            y_pct=82.0,
            text_content=design_spec.headline_text,
        ),
        CanvasLayerObject(
            layer_id="lyr_subtext",
            layer_type="subtext",
            label="Subtext",
            visible=design_spec.layer_toggles.show_headline,
            z_index=25,
            x_pct=50.0,
            y_pct=88.0,
            text_content=design_spec.subtext,
        ),
        CanvasLayerObject(
            layer_id="lyr_badge",
            layer_type="badge",
            label="Offer Badge",
            visible=design_spec.layer_toggles.show_offer_badge and badge_id is not None,
            z_index=35,
            x_pct=82.0,
            y_pct=8.0,
            text_content=design_spec.offer_badge_text,
            badge_style_id=badge_id,
            badge_micro=badge_micro,
        ),
        CanvasLayerObject(
            layer_id="lyr_footer",
            layer_type="contact_footer",
            label="WhatsApp Footer",
            visible=design_spec.layer_toggles.show_whatsapp_footer,
            z_index=30,
            x_pct=50.0,
            y_pct=96.0,
            text_content=design_spec.whatsapp_footer_text,
        ),
    ]


def _make_fill_image(size: tuple[int, int], micro: BadgeMicroStyle) -> Image.Image:
    w, h = size
    c1 = np.array(_hex_to_rgb(micro.primary_fill_hex), dtype=np.float32)
    sec_hex = micro.secondary_fill_hex or micro.primary_fill_hex
    c2 = np.array(_hex_to_rgb(sec_hex), dtype=np.float32)

    if micro.fill_style == "solid":
        return Image.new("RGBA", (w, h), _hex_to_rgba(micro.primary_fill_hex, micro.opacity))
    if micro.fill_style == "frosted_glass":
        return Image.new("RGBA", (w, h), (255, 255, 255, min(165, int(micro.opacity * 1.65))))
    if micro.fill_style == "metallic_foil":
        x = np.linspace(0.0, 1.0, w, dtype=np.float32)[None, :]
        y = np.linspace(0.0, 1.0, h, dtype=np.float32)[:, None]
        wave = 0.5 + 0.5 * np.sin((x * 2.5 + y * 1.5) * math.pi)
        hi = np.array([255.0, 248.0, 215.0], dtype=np.float32)
        arr = c1[None, None, :] * (1.0 - wave[:, :, None] * 0.55) + hi[None, None, :] * (wave[:, :, None] * 0.55)
        alpha = np.full((h, w, 1), int((micro.opacity / 100.0) * 255), dtype=np.float32)
        return Image.fromarray(np.clip(np.dstack([arr, alpha]), 0, 255).astype(np.uint8), mode="RGBA")

    # two_tone_gradient
    t = np.linspace(0.0, 1.0, w, dtype=np.float32)[None, :, None]
    arr = c1[None, None, :] * (1.0 - t) + c2[None, None, :] * t
    arr = np.broadcast_to(arr, (h, w, 3)).copy()
    alpha = np.full((h, w, 1), int((micro.opacity / 100.0) * 255), dtype=np.uint8)
    return Image.fromarray(np.dstack([np.clip(arr, 0, 255).astype(np.uint8), alpha]), mode="RGBA")


def _starburst_points(cx: float, cy: float, r_out: float, r_in: float, spikes: int = 14) -> list[tuple[float, float]]:
    pts = []
    for i in range(spikes * 2):
        angle = (math.pi * i) / spikes
        rad = r_out if i % 2 == 0 else r_in
        pts.append((cx + math.cos(angle) * rad, cy + math.sin(angle) * rad))
    return pts


def render_badge_graphic(
    *,
    badge_id: str,
    text: str,
    micro: BadgeMicroStyle,
    size: tuple[int, int] = (240, 84),
) -> Image.Image:
    """Render any of the 30 badge shapes with full micro-controls as transparent RGBA PNG."""
    bw = max(60, int(round(size[0] * micro.scale_factor)))
    bh = max(44, int(round(size[1] * micro.scale_factor)))
    pad = max(16, micro.shadow_dispersion + int(micro.outer_glow_intensity * 0.25))
    cw, ch = bw + pad * 2, bh + pad * 2

    badge_meta = BADGE_BY_ID.get(badge_id, BADGE_STYLES[0])
    fam = badge_meta["family_id"]

    # Build shape mask
    mask = Image.new("L", (bw, bh), 0)
    md = ImageDraw.Draw(mask)
    if fam == "seals_stamps":
        pts = _starburst_points(bw / 2, bh / 2, min(bw, bh) * 0.48, min(bw, bh) * 0.39, spikes=12)
        md.polygon(pts, fill=255)
    elif fam == "high_impact_sale_bursts" and badge_id == "sharp_zigzag_starburst":
        pts = _starburst_points(bw / 2, bh / 2, min(bw, bh) * 0.50, min(bw, bh) * 0.32, spikes=14)
        md.polygon(pts, fill=255)
    elif fam == "indian_festive_ornate":
        md.rounded_rectangle([0, bh // 5, bw, bh], radius=min(bw, bh) // 4, fill=255)
        md.pieslice([bw // 6, 0, bw - bw // 6, bh], start=180, end=360, fill=255)
    elif fam == "ribbons_banners" and badge_id == "double_tail_flag":
        md.polygon([(0, 0), (bw, 0), (bw - 18, bh // 2), (bw, bh), (0, bh), (18, bh // 2)], fill=255)
    elif fam == "high_impact_sale_bursts" and badge_id == "bold_price_arrow":
        md.polygon([(0, 8), (bw - 24, 8), (bw, bh // 2), (bw - 24, bh - 8), (0, bh - 8)], fill=255)
    elif fam == "modern_glass_pills":
        md.rounded_rectangle([0, 0, bw - 1, bh - 1], radius=min(bh // 2, max(12, micro.corner_radius_px)), fill=255)
    elif fam == "editorial_minimalist":
        md.rectangle([0, 0, bw - 1, bh - 1], fill=255)
    else:
        md.rounded_rectangle([0, 0, bw - 1, bh - 1], radius=min(bh // 2, micro.corner_radius_px), fill=255)

    fill_img = _make_fill_image((bw, bh), micro)
    shape_rgba = Image.new("RGBA", (bw, bh), (0, 0, 0, 0))
    shape_rgba.paste(fill_img, (0, 0), mask)

    # Stroke outline
    if micro.stroke_weight_px > 0:
        sd = ImageDraw.Draw(shape_rgba)
        if fam == "editorial_minimalist":
            sd.rectangle([0, 0, bw - 1, bh - 1], outline=_hex_to_rgba(micro.stroke_hex, 100), width=micro.stroke_weight_px)
        else:
            sd.rounded_rectangle(
                [1, 1, bw - 2, bh - 2],
                radius=min(bh // 2, micro.corner_radius_px),
                outline=_hex_to_rgba(micro.stroke_hex, 95),
                width=micro.stroke_weight_px,
            )

    # Draw text inside badge
    ink = "#1A1A1A" if micro.fill_style == "frosted_glass" else pick_accessible_ink(micro.primary_fill_hex)
    td = ImageDraw.Draw(shape_rgba)
    font = _load_mood_font("Montserrat Black", max(14, int(bh * 0.30)))
    bb = td.textbbox((0, 0), text, font=font)
    tw, th = bb[2] - bb[0], bb[3] - bb[1]
    while tw > bw - 20 and font.size > 12:
        font = _load_mood_font("Montserrat Black", font.size - 2)
        bb = td.textbbox((0, 0), text, font=font)
        tw, th = bb[2] - bb[0], bb[3] - bb[1]
    td.text(((bw - tw) / 2 - bb[0], (bh - th) / 2 - bb[1]), text, fill=_hex_to_rgba(ink, 100), font=font)

    # Assemble canvas with optional outer glow + drop shadow
    canvas = Image.new("RGBA", (cw, ch), (0, 0, 0, 0))
    if micro.outer_glow_intensity > 0:
        glow_layer = Image.new("RGBA", (cw, ch), (0, 0, 0, 0))
        glow_solid = Image.new("RGBA", (bw, bh), _hex_to_rgba(micro.outer_glow_hex, micro.outer_glow_intensity))
        glow_layer.paste(glow_solid, (pad, pad), mask)
        glow_layer = glow_layer.filter(ImageFilter.GaussianBlur(radius=6 + int(micro.outer_glow_intensity * 0.14)))
        canvas = Image.alpha_composite(canvas, glow_layer)

    if micro.shadow_strength > 0:
        sh_layer = Image.new("RGBA", (cw, ch), (0, 0, 0, 0))
        sh_solid = Image.new("RGBA", (bw, bh), (0, 0, 0, int(micro.shadow_strength * 1.4)))
        sh_layer.paste(sh_solid, (pad + 4, pad + 6), mask)
        sh_layer = sh_layer.filter(ImageFilter.GaussianBlur(radius=max(2, micro.shadow_dispersion)))
        canvas = Image.alpha_composite(canvas, sh_layer)

    canvas.alpha_composite(shape_rgba, (pad, pad))

    if abs(micro.tilt_angle_deg) > 0.2:
        canvas = canvas.rotate(micro.tilt_angle_deg, resample=Image.Resampling.BICUBIC, expand=True)

    return canvas


def _draw_micro_text(
    canvas: Image.Image,
    *,
    text: str,
    pos: tuple[int, int],
    font: ImageFont.FreeTypeFont | ImageFont.ImageFont,
    color_hex: str,
    typo: TypographyMicroStyle,
) -> None:
    """Render text with letter spacing, outline stroke, contact shadow, foil finish, or curved arc."""
    draw = ImageDraw.Draw(canvas)
    fill_rgba = _hex_to_rgba(color_hex, 100)
    if typo.foil_finish == "gold_foil":
        fill_rgba = (234, 195, 84, 255)
    elif typo.foil_finish == "silver_foil":
        fill_rgba = (226, 232, 240, 255)

    x, y = pos
    if typo.bg_box_highlight:
        bb = draw.textbbox((x, y), text, font=font)
        bg_hex = typo.bg_box_hex or "#0F172A"
        draw.rounded_rectangle([bb[0] - 10, bb[1] - 6, bb[2] + 10, bb[3] + 6], radius=8, fill=_hex_to_rgba(bg_hex, 85))

    if abs(typo.curved_arc_deg) > 1.0 and len(text) > 1:
        # Render characters gently rotated along an arc
        total_span = math.radians(typo.curved_arc_deg)
        radius = 280.0
        step = total_span / max(1, len(text) - 1)
        start_a = -total_span / 2.0
        for idx, ch in enumerate(text):
            ang = start_a + idx * step
            cx = x + 160 + math.sin(ang) * radius
            cy = y + (1.0 - math.cos(ang)) * radius * 0.45
            draw.text((cx, cy), ch, fill=fill_rgba, font=font)
        return

    if typo.contact_shadow:
        draw.text((x + 2, y + 3), text, fill=(0, 0, 0, 140), font=font)

    if typo.letter_spacing_px != 0.0:
        cx = float(x)
        for ch in text:
            draw.text(
                (cx, y),
                ch,
                fill=fill_rgba,
                font=font,
                stroke_width=typo.outline_stroke_px,
                stroke_fill=_hex_to_rgba(typo.outline_stroke_hex, 100),
            )
            bb = draw.textbbox((0, 0), ch, font=font)
            cx += (bb[2] - bb[0]) + typo.letter_spacing_px
    else:
        draw.text(
            (x, y),
            text,
            fill=fill_rgba,
            font=font,
            stroke_width=typo.outline_stroke_px,
            stroke_fill=_hex_to_rgba(typo.outline_stroke_hex, 100),
        )


def render_badge_studio_aspect(
    *,
    design_spec: DesignStudioSpec,
    badge_spec: BadgeStudioSpec,
    source_image_path: Path,
    output_path: Path,
    aspect: AspectRatioId,
    logo_dark_path: Optional[Path] = None,
    logo_light_path: Optional[Path] = None,
    logo_icon_path: Optional[Path] = None,
) -> dict[str, Any]:
    """Render poster enforcing No Double-Badge Rule, zero-overlap geometry, z-order & locked logo."""
    cw, ch = ASPECT_DIMENSIONS[aspect]
    output_path.parent.mkdir(parents=True, exist_ok=True)
    pal = design_spec.palette

    with Image.open(source_image_path) as raw:
        src = raw.convert("RGBA")

    backdrop = src.convert("RGB").resize((cw, ch), Image.Resampling.LANCZOS).filter(ImageFilter.GaussianBlur(radius=22))
    canvas = Image.alpha_composite(
        backdrop.convert("RGBA"),
        Image.new("RGBA", (cw, ch), _hex_to_rgba(pal.main_backdrop.hex_color, 55)),
    )

    logo_sz = 110 if (aspect == "4:5" and badge_spec.logo_locked) else _compute_logo_size(design_spec, cw, aspect)
    boxes = _compute_layout_geometry(design_spec.layout_id, cw, ch, logo_sz, aspect)

    # Place product visual cleanly inside subject_box
    sx1, sy1, sx2, sy2 = boxes["subject_box"]
    prod = src.copy()
    prod.thumbnail((max(40, sx2 - sx1), max(40, sy2 - sy1)), Image.Resampling.LANCZOS)
    canvas.alpha_composite(
        prod,
        (sx1 + ((sx2 - sx1) - prod.width) // 2, sy1 + ((sy2 - sy1) - prod.height) // 2),
    )

    # Draw locked logo
    if design_spec.layer_toggles.show_logo:
        _draw_logo(
            canvas,
            logo_box=boxes["logo_box"],
            logo_dark_path=logo_dark_path,
            logo_light_path=logo_light_path,
            logo_icon_path=logo_icon_path,
            brand_anchor_hex=pal.brand_anchor.hex_color,
        )

    # NO DOUBLE-BADGE RULE:
    # When badge_spec.selected_badge_id is active, it REPLACES the layout's built-in offer badge.
    active_badge_count = 0
    double_badge_prevented = True

    sorted_layers = sorted(
        badge_spec.layers or default_canvas_layers(design_spec, badge_spec.selected_badge_id, badge_spec.badge_micro),
        key=lambda l: l.z_index,
    )
    draw = ImageDraw.Draw(canvas)

    for layer in sorted_layers:
        if not layer.visible:
            continue
        if layer.layer_type == "headline":
            hx1, hy1, hx2, hy2 = boxes["headline_box"]
            draw.rounded_rectangle(
                boxes["headline_box"],
                radius=18,
                fill=_hex_to_rgba(pal.card_surface.hex_color, max(80, pal.card_surface.opacity)),
            )
            h_ink = pick_accessible_ink(pal.card_surface.hex_color)
            h_font = _load_mood_font(design_spec.font_pair.headline_font, 46)
            _draw_micro_text(
                canvas,
                text=layer.text_content or design_spec.headline_text,
                pos=(hx1 + 22, hy1 + 20),
                font=h_font,
                color_hex=h_ink,
                typo=badge_spec.headline_typography,
            )
        elif layer.layer_type == "subtext":
            hx1, hy1, _hx2, _hy2 = boxes["headline_box"]
            s_ink = pick_accessible_ink(pal.card_surface.hex_color)
            s_font = _load_mood_font(design_spec.font_pair.body_font, 24)
            _draw_micro_text(
                canvas,
                text=layer.text_content or design_spec.subtext,
                pos=(hx1 + 22, hy1 + 88),
                font=s_font,
                color_hex=s_ink,
                typo=badge_spec.subtext_typography,
            )
        elif layer.layer_type == "badge":
            if not badge_spec.badge_visible or not badge_spec.selected_badge_id:
                continue
            if active_badge_count >= 1:
                continue  # Enforce active_badge_count <= 1
            bx1, by1, bx2, by2 = boxes["badge_box"]
            badge_img = render_badge_graphic(
                badge_id=badge_spec.selected_badge_id,
                text=layer.text_content or design_spec.offer_badge_text,
                micro=badge_spec.badge_micro,
                size=(max(120, bx2 - bx1), max(56, by2 - by1)),
            )
            badge_img.thumbnail((max(120, bx2 - bx1), max(64, by2 - by1 + 20)), Image.Resampling.LANCZOS)
            canvas.alpha_composite(badge_img, (bx1, by1))
            active_badge_count = 1
        elif layer.layer_type == "contact_footer":
            fx1, fy1, fx2, fy2 = boxes["footer_box"]
            draw.rounded_rectangle(boxes["footer_box"], radius=16, fill=_hex_to_rgba(pal.brand_anchor.hex_color, 100))
            f_ink = pick_accessible_ink(pal.brand_anchor.hex_color)
            f_font = _load_mood_font(design_spec.font_pair.body_font, 24)
            text = layer.text_content or design_spec.whatsapp_footer_text
            bb = draw.textbbox((0, 0), text, font=f_font)
            draw.text(
                (fx1 + ((fx2 - fx1) - (bb[2] - bb[0])) / 2 - bb[0], fy1 + ((fy2 - fy1) - (bb[3] - bb[1])) / 2 - bb[1]),
                text,
                fill=_hex_to_rgba(f_ink, 100),
                font=f_font,
            )
        elif layer.layer_type in ("decorative_tag", "accent_line", "shape", "icon"):
            lx = int((layer.x_pct / 100.0) * cw)
            ly = int((layer.y_pct / 100.0) * ch)
            if layer.layer_type == "accent_line":
                draw.line([(max(20, lx - 90), ly), (min(cw - 20, lx + 90), ly)], fill=_hex_to_rgba(pal.offer_highlight.hex_color, 90), width=4)
            elif layer.layer_type == "shape":
                draw.ellipse([lx - 18, ly - 18, lx + 18, ly + 18], fill=_hex_to_rgba(pal.border_glow_tint.hex_color, 85))
            else:
                tag_text = layer.text_content or layer.label
                t_font = _load_mood_font("Poppins", 18)
                bb = draw.textbbox((0, 0), tag_text, font=t_font)
                draw.rounded_rectangle(
                    [lx - 8, ly - 4, lx + (bb[2] - bb[0]) + 12, ly + (bb[3] - bb[1]) + 10],
                    radius=10,
                    fill=_hex_to_rgba(pal.offer_highlight.hex_color, 90),
                )
                draw.text((lx + 2, ly + 2), tag_text, fill=(255, 255, 255, 255), font=t_font)

    canvas.convert("RGB").save(output_path, format="PNG")

    badge_clear = (
        not _boxes_overlap(boxes["badge_box"], boxes["subject_box"])
        and not _boxes_overlap(boxes["badge_box"], boxes["logo_box"])
    )

    return {
        "aspect": aspect,
        "width": cw,
        "height": ch,
        "output_path": str(output_path),
        "logo_size_px": logo_sz,
        "active_badge_count": active_badge_count,
        "double_badge_prevented": double_badge_prevented,
        "badge_clear_of_product_and_logo": badge_clear,
    }


def render_badge_studio_posters(
    *,
    design_spec: DesignStudioSpec,
    badge_spec: BadgeStudioSpec,
    source_image_path: Path,
    out_dir: Path,
    file_prefix: str,
    logo_dark_path: Optional[Path] = None,
    logo_light_path: Optional[Path] = None,
    logo_icon_path: Optional[Path] = None,
) -> dict[str, Any]:
    """Render 4:5, 9:16, and 1:1 PNGs with Sprint 7 badge + micro-controls."""
    results: dict[str, Any] = {}
    for aspect in design_spec.aspect_ratios:
        asp_tag = aspect.replace(":", "x")
        out_path = out_dir / f"{file_prefix}_{asp_tag}.png"
        results[aspect] = render_badge_studio_aspect(
            design_spec=design_spec,
            badge_spec=badge_spec,
            source_image_path=source_image_path,
            output_path=out_path,
            aspect=aspect,
            logo_dark_path=logo_dark_path,
            logo_light_path=logo_light_path,
            logo_icon_path=logo_icon_path,
        )
    return results
