"""Frozen Stage 4 Design Catalog: 10 Universal Layouts, 5-Mood Font System & 80-Palette Color Definitions."""

from __future__ import annotations

from typing import Any

UNIVERSAL_LAYOUTS: list[dict[str, str]] = [
    {
        "id": "full_photo_editorial",
        "name": "Full-Photo Editorial",
        "description": "Full product photo + soft see-through text card at bottom.",
    },
    {
        "id": "split_panel_50_50",
        "name": "50/50 Split Panel",
        "description": "Product on one half; clean brand-color text panel on opposite half.",
    },
    {
        "id": "framed_border",
        "name": "Framed Border",
        "description": "Thin decorative border around photo, logo top-center, text at base.",
    },
    {
        "id": "top_banner_showcase",
        "name": "Top-Banner Showcase",
        "description": "Slim header bar at top, preserving 80% open canvas for product.",
    },
    {
        "id": "corner_ribbon_offer",
        "name": "Corner Ribbon Offer",
        "description": "Full photo with slanted offer ribbon in corner + slim footer.",
    },
    {
        "id": "floating_center_card",
        "name": "Floating Center Card",
        "description": "Soft blurred backdrop with product framed neatly in middle.",
    },
    {
        "id": "magazine_cover",
        "name": "Magazine Cover",
        "description": "Bold title typography across top, hero product centered, slim contact bar below.",
    },
    {
        "id": "badge_spotlight",
        "name": "Badge Spotlight",
        "description": "Clean full photo with round offer seal beside product, never touching it.",
    },
    {
        "id": "bottom_gradient_fade",
        "name": "Bottom Gradient Fade",
        "description": "Photo melts smoothly into solid brand-color zone at bottom.",
    },
    {
        "id": "minimalist_gallery",
        "name": "Minimalist Gallery",
        "description": "Wide clean margin surrounding photo, logo on top, short line underneath.",
    },
]

LAYOUT_BY_ID: dict[str, dict[str, str]] = {l["id"]: l for l in UNIVERSAL_LAYOUTS}

FONT_MOODS: dict[str, dict[str, Any]] = {
    "luxury_royal_serif": {
        "name": "Luxury Royal Serif",
        "fonts": [
            "Playfair Display",
            "Cinzel",
            "Bodoni MT",
            "Cormorant Garamond",
            "Libre Baskerville",
            "Prata",
        ],
        "is_script": False,
        "local_fallback": ["C:/Windows/Fonts/georgiab.ttf", "C:/Windows/Fonts/timesbd.ttf"],
    },
    "bold_commercial_punch": {
        "name": "Bold Commercial Punch",
        "fonts": [
            "Montserrat Black",
            "Bebas Neue",
            "Anton",
            "Oswald",
            "Teko",
            "Archivo Black",
        ],
        "is_script": False,
        "local_fallback": ["C:/Windows/Fonts/impact.ttf", "C:/Windows/Fonts/arialbd.ttf"],
    },
    "modern_clean_sans": {
        "name": "Modern Clean Sans",
        "fonts": [
            "Poppins",
            "Inter",
            "Outfit",
            "DM Sans",
            "Plus Jakarta Sans",
            "Manrope",
        ],
        "is_script": False,
        "local_fallback": ["C:/Windows/Fonts/segoeuib.ttf", "C:/Windows/Fonts/arial.ttf"],
    },
    "festive_traditional": {
        "name": "Festive Traditional",
        "fonts": [
            "Rozha One",
            "Yatra One",
            "Samarkan",
            "Tiro Devanagari Hindi",
            "Martel",
            "Kalam",
        ],
        "is_script": False,
        "local_fallback": ["C:/Windows/Fonts/georgiab.ttf", "C:/Windows/Fonts/segoeuib.ttf"],
    },
    "calligraphic_script": {
        "name": "Calligraphic Script (1-3 Word Accent Only)",
        "fonts": [
            "Great Vibes",
            "Dancing Script",
            "Satisfy",
            "Pacifico",
            "Allura",
            "Alex Brush",
        ],
        "is_script": True,
        "local_fallback": ["C:/Windows/Fonts/georgiai.ttf", "C:/Windows/Fonts/segoeuii.ttf"],
    },
}

FONT_TO_MOOD: dict[str, str] = {
    font: mood_id
    for mood_id, info in FONT_MOODS.items()
    for font in info["fonts"]
}

POST_CATEGORIES: list[str] = [
    "product_spotlight",
    "new_arrival",
    "sale_offer_combo",
    "festival_greeting",
    "event_milestone",
    "customer_love",
    "quick_tip",
    "store_visit_booking",
]

PALETTE_MOODS: list[dict[str, Any]] = [
    {
        "mood_id": "deep_luxury_dark",
        "mood_name": "Deep Luxury Dark",
        "main_backdrop": "#0B0F19",
        "card_surface": "#111827",
        "card_opacity": 88,
        "offer_highlight": "#D4AF37",
        "border_glow_tint": "#F59E0B",
        "gradient_direction": 180,
    },
    {
        "mood_id": "editorial_warm_cream",
        "mood_name": "Editorial Warm Cream",
        "main_backdrop": "#FBF7F0",
        "card_surface": "#F3ECE0",
        "card_opacity": 92,
        "offer_highlight": "#B45309",
        "border_glow_tint": "#D6C5A9",
        "gradient_direction": 135,
    },
    {
        "mood_id": "soft_pastel_wash",
        "mood_name": "Soft Pastel Wash",
        "main_backdrop": "#FDF2F8",
        "card_surface": "#FFFFFF",
        "card_opacity": 86,
        "offer_highlight": "#BE185D",
        "border_glow_tint": "#F9A8D4",
        "gradient_direction": 160,
    },
    {
        "mood_id": "bold_high_contrast",
        "mood_name": "Bold High-Contrast",
        "main_backdrop": "#09090B",
        "card_surface": "#18181B",
        "card_opacity": 95,
        "offer_highlight": "#EF4444",
        "border_glow_tint": "#FACC15",
        "gradient_direction": 90,
    },
    {
        "mood_id": "metallic_foil_glow",
        "mood_name": "Metallic Foil Glow",
        "main_backdrop": "#1C1917",
        "card_surface": "#292524",
        "card_opacity": 90,
        "offer_highlight": "#EAB308",
        "border_glow_tint": "#FDE68A",
        "gradient_direction": 45,
    },
    {
        "mood_id": "earthy_matte_stone",
        "mood_name": "Earthy Matte Stone",
        "main_backdrop": "#E7E5E4",
        "card_surface": "#F5F5F4",
        "card_opacity": 90,
        "offer_highlight": "#9A3412",
        "border_glow_tint": "#A8A29E",
        "gradient_direction": 180,
    },
    {
        "mood_id": "frosted_glass_tint",
        "mood_name": "Frosted Glass Tint",
        "main_backdrop": "#E0F2FE",
        "card_surface": "#FFFFFF",
        "card_opacity": 78,
        "offer_highlight": "#0369A1",
        "border_glow_tint": "#7DD3FC",
        "gradient_direction": 145,
    },
    {
        "mood_id": "monochrome_brand_shades",
        "mood_name": "Monochrome Brand Shades",
        "main_backdrop": "#0F172A",
        "card_surface": "#1E293B",
        "card_opacity": 88,
        "offer_highlight": "#94A3B8",
        "border_glow_tint": "#CBD5E1",
        "gradient_direction": 180,
    },
    {
        "mood_id": "rich_festive_jewel",
        "mood_name": "Rich Festive Jewel",
        "main_backdrop": "#450A0A",
        "card_surface": "#5C1010",
        "card_opacity": 90,
        "offer_highlight": "#F59E0B",
        "border_glow_tint": "#FDE047",
        "gradient_direction": 120,
    },
    {
        "mood_id": "vibrant_commercial_pop",
        "mood_name": "Vibrant Commercial Pop",
        "main_backdrop": "#1E1B4B",
        "card_surface": "#FFFFFF",
        "card_opacity": 92,
        "offer_highlight": "#F97316",
        "border_glow_tint": "#22D3EE",
        "gradient_direction": 110,
    },
]

PALETTE_MOOD_BY_ID: dict[str, dict[str, Any]] = {m["mood_id"]: m for m in PALETTE_MOODS}


def get_design_catalog_payload() -> dict[str, Any]:
    palettes_index = [
        {
            "palette_key": f"{pt}__{m['mood_id']}",
            "post_type": pt,
            "mood_id": m["mood_id"],
            "mood_name": m["mood_name"],
        }
        for pt in POST_CATEGORIES
        for m in PALETTE_MOODS
    ]
    return {
        "layouts": UNIVERSAL_LAYOUTS,
        "font_moods": FONT_MOODS,
        "palette_moods": PALETTE_MOODS,
        "total_palette_count": len(palettes_index),
        "palettes": palettes_index,
    }
