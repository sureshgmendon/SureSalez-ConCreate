"""Frozen 30-Style Badge, Tag & Shape Catalog (6 Families x 5 Styles)."""

from __future__ import annotations

import base64
from typing import Any

BADGE_FAMILIES: dict[str, dict[str, Any]] = {
    "ribbons_banners": {
        "family_id": "ribbons_banners",
        "family_name": "Ribbons & Banners",
        "accent_hex": "#B45309",
    },
    "seals_stamps": {
        "family_id": "seals_stamps",
        "family_name": "Seals & Stamps",
        "accent_hex": "#D4AF37",
    },
    "modern_glass_pills": {
        "family_id": "modern_glass_pills",
        "family_name": "Modern Glass & Pills",
        "accent_hex": "#0EA5E9",
    },
    "high_impact_sale_bursts": {
        "family_id": "high_impact_sale_bursts",
        "family_name": "High-Impact Sale Bursts",
        "accent_hex": "#DC2626",
    },
    "indian_festive_ornate": {
        "family_id": "indian_festive_ornate",
        "family_name": "Indian Festive & Ornate",
        "accent_hex": "#EA580C",
    },
    "editorial_minimalist": {
        "family_id": "editorial_minimalist",
        "family_name": "Editorial & Minimalist",
        "accent_hex": "#475569",
    },
}

BADGE_STYLES: list[dict[str, Any]] = [
    # Family 1 — ribbons_banners (5)
    {
        "badge_id": "corner_fold",
        "family_id": "ribbons_banners",
        "family_name": "Ribbons & Banners",
        "style_name": "Corner Fold",
        "visual_characteristics": "Angular fold hugging the upper edge",
        "best_category_match": "Product Spotlight / New Arrival",
        "compatible_post_types": ["product_spotlight", "new_arrival", "sale_offer_combo"],
        "compatible_product_families": ["footwear_sports", "jewelry_luxury", "fashion_apparel", "home_decor", "food_bakery"],
    },
    {
        "badge_id": "slanted_sash",
        "family_id": "ribbons_banners",
        "family_name": "Ribbons & Banners",
        "style_name": "Slanted Sash",
        "visual_characteristics": "Diagonal band spanning poster corners",
        "best_category_match": "Flash Sales / Clearance",
        "compatible_post_types": ["sale_offer_combo", "new_arrival"],
        "compatible_product_families": ["footwear_sports", "fashion_apparel", "home_decor", "food_bakery"],
    },
    {
        "badge_id": "double_tail_flag",
        "family_id": "ribbons_banners",
        "family_name": "Ribbons & Banners",
        "style_name": "Double-Tail Flag",
        "visual_characteristics": "Classic pennant flag with swallowtail cuts",
        "best_category_match": "Anniversaries / Events",
        "compatible_post_types": ["event_milestone", "festival_greeting", "customer_love"],
        "compatible_product_families": ["jewelry_luxury", "fashion_apparel", "home_decor", "food_bakery"],
    },
    {
        "badge_id": "hanging_bookmark",
        "family_id": "ribbons_banners",
        "family_name": "Ribbons & Banners",
        "style_name": "Hanging Bookmark",
        "visual_characteristics": "Vertical downward ribbon with sharp tail",
        "best_category_match": "Catalog Features / Bestsellers",
        "compatible_post_types": ["product_spotlight", "new_arrival", "quick_tip"],
        "compatible_product_families": ["fashion_apparel", "home_decor", "jewelry_luxury", "food_bakery"],
    },
    {
        "badge_id": "curved_top_swash",
        "family_id": "ribbons_banners",
        "family_name": "Ribbons & Banners",
        "style_name": "Curved Top Swash",
        "visual_characteristics": "Arched banner ribbon with dimensional shadow",
        "best_category_match": "Premium Introductions",
        "compatible_post_types": ["new_arrival", "event_milestone", "product_spotlight"],
        "compatible_product_families": ["jewelry_luxury", "fashion_apparel", "home_decor", "food_bakery"],
    },
    # Family 2 — seals_stamps (5)
    {
        "badge_id": "wax_heritage_seal",
        "family_id": "seals_stamps",
        "family_name": "Seals & Stamps",
        "style_name": "Wax Heritage Seal",
        "visual_characteristics": "Melted edge organic crest with embossed core",
        "best_category_match": "Luxury Artifacts / Royal Silk",
        "compatible_post_types": ["product_spotlight", "festival_greeting", "event_milestone", "customer_love"],
        "compatible_product_families": ["jewelry_luxury", "fashion_apparel", "home_decor"],
    },
    {
        "badge_id": "scalloped_gold_stamp",
        "family_id": "seals_stamps",
        "family_name": "Seals & Stamps",
        "style_name": "Scalloped Gold Stamp",
        "visual_characteristics": "Notched outer perimeter with radiant metallic fill",
        "best_category_match": "High-Value Festive Offers",
        "compatible_post_types": ["festival_greeting", "sale_offer_combo", "product_spotlight"],
        "compatible_product_families": ["jewelry_luxury", "fashion_apparel", "food_bakery"],
    },
    {
        "badge_id": "double_ring_crest",
        "family_id": "seals_stamps",
        "family_name": "Seals & Stamps",
        "style_name": "Double-Ring Crest",
        "visual_characteristics": "Crisp concentric rings with micro text run",
        "best_category_match": "Verified Proof / Certifications",
        "compatible_post_types": ["customer_love", "event_milestone", "store_visit_booking"],
        "compatible_product_families": ["jewelry_luxury", "fashion_apparel", "home_decor", "food_bakery", "footwear_sports"],
    },
    {
        "badge_id": "sunburst_badge",
        "family_id": "seals_stamps",
        "family_name": "Seals & Stamps",
        "style_name": "Sunburst Badge",
        "visual_characteristics": "Radial spires pointing outwards",
        "best_category_match": "Limited-Period Launches",
        "compatible_post_types": ["new_arrival", "sale_offer_combo", "festival_greeting"],
        "compatible_product_families": ["jewelry_luxury", "footwear_sports", "food_bakery", "fashion_apparel"],
    },
    {
        "badge_id": "dotted_luxury_coin",
        "family_id": "seals_stamps",
        "family_name": "Seals & Stamps",
        "style_name": "Dotted Luxury Coin",
        "visual_characteristics": "Circular metallic disc framed by perimeter beading",
        "best_category_match": "Premium Gold / Diamond Jewelry",
        "compatible_post_types": ["product_spotlight", "festival_greeting", "event_milestone"],
        "compatible_product_families": ["jewelry_luxury", "fashion_apparel"],
    },
    # Family 3 — modern_glass_pills (5)
    {
        "badge_id": "frosted_glass_pill",
        "family_id": "modern_glass_pills",
        "family_name": "Modern Glass & Pills",
        "style_name": "Frosted Glass Pill",
        "visual_characteristics": "Translucent blur background with hairline white stroke",
        "best_category_match": "Modern Lifestyle / Cosmetics",
        "compatible_post_types": ["product_spotlight", "new_arrival", "quick_tip", "store_visit_booking"],
        "compatible_product_families": ["footwear_sports", "fashion_apparel", "home_decor", "food_bakery"],
    },
    {
        "badge_id": "glowing_neon_outline",
        "family_id": "modern_glass_pills",
        "family_name": "Modern Glass & Pills",
        "style_name": "Glowing Neon Outline",
        "visual_characteristics": "High-emission perimeter glow on dark substrate",
        "best_category_match": "Youth Footwear / Tech Gadgets",
        "compatible_post_types": ["product_spotlight", "new_arrival", "sale_offer_combo"],
        "compatible_product_families": ["footwear_sports"],
    },
    {
        "badge_id": "split_two_tone_tag",
        "family_id": "modern_glass_pills",
        "family_name": "Modern Glass & Pills",
        "style_name": "Split Two-Tone Tag",
        "visual_characteristics": "Dual-color segmented pill separating title from value",
        "best_category_match": "Flat Rate Pricing Promos",
        "compatible_post_types": ["sale_offer_combo", "store_visit_booking", "product_spotlight"],
        "compatible_product_families": ["footwear_sports", "fashion_apparel", "food_bakery", "home_decor"],
    },
    {
        "badge_id": "floating_shadow_capsule",
        "family_id": "modern_glass_pills",
        "family_name": "Modern Glass & Pills",
        "style_name": "Floating Shadow Capsule",
        "visual_characteristics": "Elevated pill tag casting soft directional shadow",
        "best_category_match": "Clean Minimalist Showcases",
        "compatible_post_types": ["product_spotlight", "new_arrival", "quick_tip", "customer_love"],
        "compatible_product_families": ["footwear_sports", "fashion_apparel", "home_decor", "jewelry_luxury"],
    },
    {
        "badge_id": "soft_gradient_lozenge",
        "family_id": "modern_glass_pills",
        "family_name": "Modern Glass & Pills",
        "style_name": "Soft Gradient Lozenge",
        "visual_characteristics": "Smooth horizontal multi-hue blend",
        "best_category_match": "Casual Apparel / Fresh Stock",
        "compatible_post_types": ["new_arrival", "quick_tip", "store_visit_booking"],
        "compatible_product_families": ["fashion_apparel", "footwear_sports", "food_bakery", "home_decor"],
    },
    # Family 4 — high_impact_sale_bursts (5)
    {
        "badge_id": "sharp_zigzag_starburst",
        "family_id": "high_impact_sale_bursts",
        "family_name": "High-Impact Sale Bursts",
        "style_name": "Sharp Zigzag Starburst",
        "visual_characteristics": "Multi-point explosive star geometry",
        "best_category_match": "Clearance / Mega Flash Deals",
        "compatible_post_types": ["sale_offer_combo"],
        "compatible_product_families": ["footwear_sports", "fashion_apparel", "food_bakery", "home_decor"],
    },
    {
        "badge_id": "torn_paper_strip",
        "family_id": "high_impact_sale_bursts",
        "family_name": "High-Impact Sale Bursts",
        "style_name": "Torn Paper Strip",
        "visual_characteristics": "Distressed mechanical rip texture across card",
        "best_category_match": "Aggressive Price Slash Promos",
        "compatible_post_types": ["sale_offer_combo", "new_arrival"],
        "compatible_product_families": ["footwear_sports", "fashion_apparel", "food_bakery"],
    },
    {
        "badge_id": "slanted_discount_block",
        "family_id": "high_impact_sale_bursts",
        "family_name": "High-Impact Sale Bursts",
        "style_name": "Slanted Discount Block",
        "visual_characteristics": "Dynamic tilted rectangle with heavy contrast",
        "best_category_match": "BUY 1 GET 1 Offers",
        "compatible_post_types": ["sale_offer_combo"],
        "compatible_product_families": ["footwear_sports", "fashion_apparel", "food_bakery", "home_decor"],
    },
    {
        "badge_id": "ticket_stub_cutout",
        "family_id": "high_impact_sale_bursts",
        "family_name": "High-Impact Sale Bursts",
        "style_name": "Ticket Stub Cutout",
        "visual_characteristics": "Inset semicircular punch notches on side flanks",
        "best_category_match": "Event Vouchers / Limited Bookings",
        "compatible_post_types": ["sale_offer_combo", "store_visit_booking", "event_milestone"],
        "compatible_product_families": ["footwear_sports", "fashion_apparel", "food_bakery", "home_decor", "jewelry_luxury"],
    },
    {
        "badge_id": "bold_price_arrow",
        "family_id": "high_impact_sale_bursts",
        "family_name": "High-Impact Sale Bursts",
        "style_name": "Bold Price Arrow",
        "visual_characteristics": "Direct directional block pointing to hero item",
        "best_category_match": "Direct Product Conversion Ads",
        "compatible_post_types": ["sale_offer_combo", "product_spotlight"],
        "compatible_product_families": ["footwear_sports", "fashion_apparel", "home_decor", "food_bakery"],
    },
    # Family 5 — indian_festive_ornate (5)
    {
        "badge_id": "archway_lotus_frame",
        "family_id": "indian_festive_ornate",
        "family_name": "Indian Festive & Ornate",
        "style_name": "Archway Lotus Frame",
        "visual_characteristics": "Traditional floral crest inspired by classic temple motifs",
        "best_category_match": "Diwali / Dussehra Greetings",
        "compatible_post_types": ["festival_greeting", "event_milestone"],
        "compatible_product_families": ["jewelry_luxury", "fashion_apparel", "home_decor", "food_bakery"],
    },
    {
        "badge_id": "paisley_corner_tag",
        "family_id": "indian_festive_ornate",
        "family_name": "Indian Festive & Ornate",
        "style_name": "Paisley Corner Tag",
        "visual_characteristics": "Traditional Kalka/Paisley flourish anchored at edge",
        "best_category_match": "Ethnic Apparel / Sarees",
        "compatible_post_types": ["festival_greeting", "new_arrival", "product_spotlight"],
        "compatible_product_families": ["fashion_apparel", "jewelry_luxury", "home_decor"],
    },
    {
        "badge_id": "temple_border_plaque",
        "family_id": "indian_festive_ornate",
        "family_name": "Indian Festive & Ornate",
        "style_name": "Temple Border Plaque",
        "visual_characteristics": "Architectural silhouette reminiscent of South stone arches",
        "best_category_match": "Heritage Temple Jewelry",
        "compatible_post_types": ["festival_greeting", "product_spotlight", "event_milestone"],
        "compatible_product_families": ["jewelry_luxury", "fashion_apparel"],
    },
    {
        "badge_id": "scalloped_rangoli_crest",
        "family_id": "indian_festive_ornate",
        "family_name": "Indian Festive & Ornate",
        "style_name": "Scalloped Rangoli Crest",
        "visual_characteristics": "Symmetrical ornamental ring mimicking floor rangoli",
        "best_category_match": "Regional Holiday Celebrations",
        "compatible_post_types": ["festival_greeting", "sale_offer_combo"],
        "compatible_product_families": ["jewelry_luxury", "fashion_apparel", "food_bakery", "home_decor"],
    },
    {
        "badge_id": "brass_filigree_seal",
        "family_id": "indian_festive_ornate",
        "family_name": "Indian Festive & Ornate",
        "style_name": "Brass Filigree Seal",
        "visual_characteristics": "Intricate metallic openwork medallion",
        "best_category_match": "Festive Gifting Combos",
        "compatible_post_types": ["festival_greeting", "sale_offer_combo", "product_spotlight"],
        "compatible_product_families": ["jewelry_luxury", "home_decor", "food_bakery", "fashion_apparel"],
    },
    # Family 6 — editorial_minimalist (5)
    {
        "badge_id": "hairline_wire_box",
        "family_id": "editorial_minimalist",
        "family_name": "Editorial & Minimalist",
        "style_name": "Hairline Wire Box",
        "visual_characteristics": "Ultra-light 1px bounding rectangle",
        "best_category_match": "High-End Editorial Fashion",
        "compatible_post_types": ["product_spotlight", "new_arrival", "quick_tip"],
        "compatible_product_families": ["fashion_apparel", "jewelry_luxury", "home_decor", "footwear_sports"],
    },
    {
        "badge_id": "bracketed_corner_frame",
        "family_id": "editorial_minimalist",
        "family_name": "Editorial & Minimalist",
        "style_name": "Bracketed Corner Frame",
        "visual_characteristics": "Open structural frame capturing corners only",
        "best_category_match": "Contemporary Interior Decor",
        "compatible_post_types": ["product_spotlight", "quick_tip", "customer_love"],
        "compatible_product_families": ["home_decor", "fashion_apparel", "footwear_sports"],
    },
    {
        "badge_id": "sideways_vertical_tab",
        "family_id": "editorial_minimalist",
        "family_name": "Editorial & Minimalist",
        "style_name": "Sideways Vertical Tab",
        "visual_characteristics": "Rotated margin indicator strip",
        "best_category_match": "Architectural / Modern Design",
        "compatible_post_types": ["new_arrival", "product_spotlight", "event_milestone"],
        "compatible_product_families": ["home_decor", "fashion_apparel", "footwear_sports"],
    },
    {
        "badge_id": "clean_underline_callout",
        "family_id": "editorial_minimalist",
        "family_name": "Editorial & Minimalist",
        "style_name": "Clean Underline Callout",
        "visual_characteristics": "Minimal baseline divider highlighting offer terms",
        "best_category_match": "Clean Everyday Retailing",
        "compatible_post_types": ["quick_tip", "store_visit_booking", "customer_love"],
        "compatible_product_families": ["fashion_apparel", "home_decor", "food_bakery", "footwear_sports", "jewelry_luxury"],
    },
    {
        "badge_id": "split_line_monogram_tag",
        "family_id": "editorial_minimalist",
        "family_name": "Editorial & Minimalist",
        "style_name": "Split-Line Monogram Tag",
        "visual_characteristics": "Center-divided ruled stroke with anchor typography",
        "best_category_match": "Heritage Retail Signatures",
        "compatible_post_types": ["event_milestone", "customer_love", "product_spotlight", "store_visit_booking"],
        "compatible_product_families": ["jewelry_luxury", "fashion_apparel", "home_decor"],
    },
]

BADGE_BY_ID: dict[str, dict[str, Any]] = {b["badge_id"]: b for b in BADGE_STYLES}


def build_badge_svg_data_uri(badge: dict[str, Any]) -> str:
    """Deterministic inline SVG thumbnail preview for each of the 30 badge styles."""
    fam = badge["family_id"]
    accent = BADGE_FAMILIES[fam]["accent_hex"]
    shape_svg = ""
    if fam == "seals_stamps":
        shape_svg = f'<circle cx="60" cy="40" r="26" fill="{accent}" fill-opacity="0.9" stroke="#FDE68A" stroke-width="2" stroke-dasharray="4 3"/>'
    elif fam == "modern_glass_pills":
        shape_svg = f'<rect x="18" y="22" width="84" height="36" rx="18" fill="{accent}" fill-opacity="0.55" stroke="#FFFFFF" stroke-width="1.5"/>'
    elif fam == "high_impact_sale_bursts":
        shape_svg = f'<polygon points="60,8 70,22 88,14 84,32 102,40 84,48 88,66 70,58 60,72 50,58 32,66 36,48 18,40 36,32 32,14 50,22" fill="{accent}"/>'
    elif fam == "indian_festive_ornate":
        shape_svg = f'<path d="M22 60 L22 36 Q60 6 98 36 L98 60 Z" fill="{accent}" stroke="#FDE047" stroke-width="2"/>'
    elif fam == "editorial_minimalist":
        shape_svg = f'<rect x="20" y="22" width="80" height="36" fill="none" stroke="{accent}" stroke-width="2"/>'
    else:
        shape_svg = f'<polygon points="16,22 104,22 94,40 104,58 16,58 26,40" fill="{accent}"/>'

    svg = (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 120 80">'
        '<rect width="120" height="80" rx="8" fill="#0F172A"/>'
        f"{shape_svg}"
        '<text x="60" y="43" font-family="sans-serif" font-size="8" font-weight="700" fill="#FFFFFF" text-anchor="middle">OFFER</text>'
        "</svg>"
    )
    b64 = base64.b64encode(svg.encode("utf-8")).decode("ascii")
    return f"data:image/svg+xml;base64,{b64}"


def get_badge_catalog_payload() -> dict[str, Any]:
    styles = [{**b, "thumbnail_url": build_badge_svg_data_uri(b)} for b in BADGE_STYLES]
    return {
        "families": BADGE_FAMILIES,
        "styles": styles,
        "total_styles": len(styles),
        "family_count": len(BADGE_FAMILIES),
    }
