"""Sprint 6: 80-Palette Dynamic Color Engine, Smart Font Matcher & Contrast Guard."""

from __future__ import annotations

from typing import Any, Optional

from design_catalog import (
    FONT_MOODS,
    PALETTE_MOODS,
    PALETTE_MOOD_BY_ID,
    UNIVERSAL_LAYOUTS,
)
from schemas import (
    ColorLayerControl,
    DesignStudioSpec,
    FontPairSpec,
    LayerToggles,
    LogoBoxSpec,
    PostCategory,
    PosterDisplayPermissions,
    SevenLayerPalette,
)
from state_store import StateStore


def _hex_to_rgb(hex_color: str) -> tuple[int, int, int]:
    cleaned = hex_color.lstrip("#")
    return (int(cleaned[0:2], 16), int(cleaned[2:4], 16), int(cleaned[4:6], 16))


def _rgb_to_hex(rgb: tuple[float, float, float]) -> str:
    r = max(0, min(255, int(round(rgb[0]))))
    g = max(0, min(255, int(round(rgb[1]))))
    b = max(0, min(255, int(round(rgb[2]))))
    return f"#{r:02X}{g:02X}{b:02X}"


def _blend_hex(hex_a: str, hex_b: str, weight_b: float) -> str:
    ra, ga, ba = _hex_to_rgb(hex_a)
    rb, gb, bb = _hex_to_rgb(hex_b)
    w = max(0.0, min(1.0, weight_b))
    return _rgb_to_hex(
        (
            ra * (1.0 - w) + rb * w,
            ga * (1.0 - w) + gb * w,
            ba * (1.0 - w) + bb * w,
        )
    )


def relative_luminance(hex_color: str) -> float:
    """WCAG 2.1 relative luminance in [0.0, 1.0]."""
    r, g, b = _hex_to_rgb(hex_color)
    channels = []
    for c in (r, g, b):
        s = c / 255.0
        channels.append(s / 12.92 if s <= 0.03928 else ((s + 0.055) / 1.055) ** 2.4)
    return 0.2126 * channels[0] + 0.7152 * channels[1] + 0.0722 * channels[2]


def wcag_contrast_ratio(hex1: str, hex2: str) -> float:
    """WCAG 2.1 contrast ratio between two #RRGGBB colors."""
    l1 = relative_luminance(hex1)
    l2 = relative_luminance(hex2)
    lighter = max(l1, l2)
    darker = min(l1, l2)
    return (lighter + 0.05) / (darker + 0.05)


def pick_accessible_ink(bg_hex: str) -> str:
    """Minimum Contrast Guard: dynamically pick #FFFFFF or #1A1A1A for crisp legibility."""
    white_ratio = wcag_contrast_ratio(bg_hex, "#FFFFFF")
    dark_ratio = wcag_contrast_ratio(bg_hex, "#1A1A1A")
    return "#FFFFFF" if white_ratio >= dark_ratio else "#1A1A1A"


def generate_client_palette(
    *,
    primary_hex: str,
    post_type: PostCategory,
    mood_id: str,
    is_festival_slot: bool = False,
) -> SevenLayerPalette:
    """Generate a tailored 7-layer palette locking brand_anchor to the client's primary_hex."""
    anchor_hex = primary_hex.upper()
    mood = PALETTE_MOOD_BY_ID.get(mood_id, PALETTE_MOODS[0])

    backdrop_hex = mood["main_backdrop"]
    card_hex = mood["card_surface"]
    offer_hex = mood["offer_highlight"]
    glow_hex = mood["border_glow_tint"]

    # Monochrome brand shades harmonize directly from brand anchor
    if mood["mood_id"] == "monochrome_brand_shades":
        backdrop_hex = _blend_hex(anchor_hex, "#0F172A", 0.55)
        card_hex = _blend_hex(anchor_hex, "#1E293B", 0.35)
        offer_hex = _blend_hex(anchor_hex, "#FFFFFF", 0.45)
        glow_hex = _blend_hex(anchor_hex, "#FFFFFF", 0.25)

    # Festival Color Shift: blend warm gold / marigold into highlight & border glow
    festival_shift = bool(is_festival_slot or post_type == "festival_greeting")
    if festival_shift:
        offer_hex = _blend_hex(offer_hex, "#D4AF37", 0.55)
        glow_hex = _blend_hex(glow_hex, "#F59E0B", 0.60)

    headline_ink_hex = pick_accessible_ink(card_hex)
    body_ink_hex = pick_accessible_ink(card_hex)
    if headline_ink_hex == "#FFFFFF":
        body_ink_hex = "#E2E8F0" if wcag_contrast_ratio(card_hex, "#E2E8F0") >= 4.5 else "#FFFFFF"
    else:
        body_ink_hex = "#1A1A1A"

    return SevenLayerPalette(
        palette_key=f"{post_type}__{mood['mood_id']}",
        post_type=post_type,
        mood_id=mood["mood_id"],
        mood_name=mood["mood_name"],
        brand_anchor_locked=True,
        festival_shift_applied=festival_shift,
        main_backdrop=ColorLayerControl(
            hex_color=backdrop_hex,
            gradient_hex=_blend_hex(backdrop_hex, anchor_hex, 0.22),
            gradient_direction=mood["gradient_direction"],
            opacity=100,
        ),
        card_surface=ColorLayerControl(
            hex_color=card_hex,
            gradient_hex=None,
            gradient_direction=mood["gradient_direction"],
            opacity=mood["card_opacity"],
        ),
        brand_anchor=ColorLayerControl(
            hex_color=anchor_hex,
            gradient_hex=None,
            gradient_direction=0,
            opacity=100,
        ),
        offer_highlight=ColorLayerControl(
            hex_color=offer_hex,
            gradient_hex=_blend_hex(offer_hex, "#F59E0B", 0.25),
            gradient_direction=90,
            opacity=100,
        ),
        headline_ink=ColorLayerControl(
            hex_color=headline_ink_hex,
            gradient_hex=None,
            gradient_direction=0,
            opacity=100,
        ),
        body_ink=ColorLayerControl(
            hex_color=body_ink_hex,
            gradient_hex=None,
            gradient_direction=0,
            opacity=95,
        ),
        border_glow_tint=ColorLayerControl(
            hex_color=glow_hex,
            gradient_hex=None,
            gradient_direction=0,
            opacity=75,
        ),
    )


def select_next_palette(
    *,
    client_id: str,
    primary_hex: str,
    post_type: PostCategory,
    is_festival_slot: bool,
    state_store: StateStore,
) -> SevenLayerPalette:
    """1-Year / 144-Post Anti-Repeat Memory: pick an unused mood for this post_type."""
    recent_keys = state_store.get_recent_palette_keys(client_id, limit=144)
    recent_set = set(recent_keys)

    chosen_mood = PALETTE_MOODS[0]["mood_id"]
    # Prefer rich_festive_jewel or metallic_foil_glow on festival slots first if unused
    if is_festival_slot or post_type == "festival_greeting":
        priority_moods = ["rich_festive_jewel", "metallic_foil_glow", "editorial_warm_cream"]
        ordered_moods = [
            *[m for m in PALETTE_MOODS if m["mood_id"] in priority_moods],
            *[m for m in PALETTE_MOODS if m["mood_id"] not in priority_moods],
        ]
    else:
        ordered_moods = list(PALETTE_MOODS)

    for mood in ordered_moods:
        key = f"{post_type}__{mood['mood_id']}"
        if key not in recent_set:
            chosen_mood = mood["mood_id"]
            break
    else:
        # All 10 moods used for this post_type: pick least recently used
        usage_counts = {m["mood_id"]: 0 for m in ordered_moods}
        for k in recent_keys:
            if k.startswith(f"{post_type}__"):
                m_id = k.split("__", 1)[1]
                if m_id in usage_counts:
                    usage_counts[m_id] += 1
        chosen_mood = min(usage_counts, key=lambda mid: usage_counts[mid])

    return generate_client_palette(
        primary_hex=primary_hex,
        post_type=post_type,
        mood_id=chosen_mood,
        is_festival_slot=is_festival_slot,
    )


def match_fonts_for_slot(
    *,
    product_type: str,
    post_type: PostCategory,
    target_age_brackets: Optional[list[str]] = None,
) -> FontPairSpec:
    """Smart Font Matcher adhering to max 2 fonts & Seniors (55+) readability boost."""
    ages = target_age_brackets or []
    senior_active = "Seniors (55+)" in ages
    pt_lower = product_type.lower()

    if senior_active:
        return FontPairSpec(
            headline_mood="modern_clean_sans",
            headline_font="Poppins",
            body_font="Inter",
            accent_script_tag=None,
            senior_readability_active=True,
        )

    if post_type == "festival_greeting":
        return FontPairSpec(
            headline_mood="festive_traditional",
            headline_font="Rozha One",
            body_font="Poppins",
            accent_script_tag="Festive Wishes",
            senior_readability_active=False,
        )
    if post_type == "sale_offer_combo" or any(w in pt_lower for w in ("shoe", "sport", "gym")):
        return FontPairSpec(
            headline_mood="bold_commercial_punch",
            headline_font="Montserrat Black",
            body_font="Inter",
            accent_script_tag=None,
            senior_readability_active=False,
        )
    if any(w in pt_lower for w in ("jewel", "silk", "saree", "gold", "bridal", "luxury")):
        return FontPairSpec(
            headline_mood="luxury_royal_serif",
            headline_font="Playfair Display",
            body_font="DM Sans",
            accent_script_tag="Limited Edit",
            senior_readability_active=False,
        )

    return FontPairSpec(
        headline_mood="modern_clean_sans",
        headline_font="Poppins",
        body_font="Inter",
        accent_script_tag=None,
        senior_readability_active=False,
    )


def pick_layout_for_post_type(post_type: PostCategory) -> str:
    mapping = {
        "product_spotlight": "full_photo_editorial",
        "new_arrival": "floating_center_card",
        "sale_offer_combo": "corner_ribbon_offer",
        "festival_greeting": "framed_border",
        "event_milestone": "magazine_cover",
        "customer_love": "split_panel_50_50",
        "quick_tip": "top_banner_showcase",
        "store_visit_booking": "bottom_gradient_fade",
    }
    layout_id = mapping.get(post_type, UNIVERSAL_LAYOUTS[0]["id"])
    return layout_id


def resolve_display_permissions(
    client_meta: dict[str, Any] | None,
) -> PosterDisplayPermissions:
    """Extract PosterDisplayPermissions from client metadata with safe backward-compatible defaults."""
    raw = (client_meta or {}).get("poster_display_permissions")
    if isinstance(raw, PosterDisplayPermissions):
        return raw
    if isinstance(raw, dict):
        try:
            return PosterDisplayPermissions.model_validate(raw)
        except Exception:
            pass
    return PosterDisplayPermissions()


def build_contact_footer_text(
    client_meta: dict[str, Any],
    permissions: Optional[PosterDisplayPermissions] = None,
) -> tuple[str, bool]:
    """Build poster contact footer strictly honoring poster_display_permissions.

    Returns (footer_text, should_show_footer).
    """
    perms = permissions or resolve_display_permissions(client_meta)
    whatsapp = str(client_meta.get("whatsapp_number") or "").strip()
    instagram = str(client_meta.get("instagram") or "").strip()
    address = str(client_meta.get("physical_address") or "").strip()
    business_name = str(client_meta.get("business_name") or "").strip()

    parts: list[str] = []
    if perms.show_whatsapp_on_poster and whatsapp:
        parts.append(f"WhatsApp {whatsapp}")
    elif perms.show_instagram_on_poster and instagram:
        handle = instagram if instagram.startswith("@") else f"@{instagram}"
        parts.append(f"DM {handle} to order")

    if perms.show_address_on_poster and address:
        parts.append(address)

    if not parts:
        return "", False

    if perms.show_business_name_on_poster and business_name:
        parts.append(business_name)

    return " · ".join(parts), True


def resolve_offer_visibility(
    client_meta: dict[str, Any],
    offer_text: str,
    permissions: Optional[PosterDisplayPermissions] = None,
) -> tuple[str, bool]:
    perms = permissions or resolve_display_permissions(client_meta)
    if not perms.show_offer_on_poster:
        return "", False
    cleaned = offer_text.strip()
    return cleaned, bool(cleaned)


def autofill_design_spec(
    *,
    client_id: str,
    slot_id: int | str,
    primary_hex: str,
    post_type: PostCategory,
    product_type: str,
    target_age_brackets: list[str],
    is_festival_slot: bool,
    headline_text: str,
    subtext: str,
    offer_badge_text: str,
    whatsapp_footer_text: str,
    state_store: StateStore,
    show_offer_badge: bool = True,
    show_whatsapp_footer: bool = True,
) -> DesignStudioSpec:
    """Hands-Free Stage 4 design spec assembly using 1-year palette memory & font matcher."""
    layout_id = pick_layout_for_post_type(post_type)
    font_pair = match_fonts_for_slot(
        product_type=product_type,
        post_type=post_type,
        target_age_brackets=target_age_brackets,
    )
    palette = select_next_palette(
        client_id=client_id,
        primary_hex=primary_hex,
        post_type=post_type,
        is_festival_slot=is_festival_slot,
        state_store=state_store,
    )

    spec = DesignStudioSpec(
        slot_id=slot_id,
        layout_id=layout_id,
        aspect_ratios=["4:5", "9:16", "1:1"],
        layer_toggles=LayerToggles(
            show_offer_badge=show_offer_badge,
            show_whatsapp_footer=show_whatsapp_footer and bool(whatsapp_footer_text.strip()),
        ),
        logo_spec=LogoBoxSpec(locked_size_px=110, designer_size_override=False),
        font_pair=font_pair,
        palette=palette,
        headline_text=headline_text,
        subtext=subtext,
        offer_badge_text=offer_badge_text if show_offer_badge else "",
        whatsapp_footer_text=whatsapp_footer_text if show_whatsapp_footer else "",
        automation_mode="hands_free",
    )
    state_store.upsert_design_spec(
        client_id=client_id,
        slot_id=slot_id,
        spec=spec.model_dump(),
    )
    return spec
