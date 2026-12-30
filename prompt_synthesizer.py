"""Master Prompt Synthesizer, Hands-Free Auto-Fill & Indian Cultural Guardrail."""

from __future__ import annotations

from typing import Any

from schemas import PreProductionPlan, TargetAgeBracket, TargetGender

INDIAN_CULTURAL_GUARDRAIL = (
    "Authentic Indian demographics, natural Indian skin tones, genuine regional attire "
    "and craftsmanship, warm authentic Indian retail/cultural setting."
)

LOCKED_NEGATIVE_PROMPT = (
    "western models, non-indian demographics, caucasian faces, european street backdrops, "
    "cluttered multi-product dump, more than 3 products in frame, distorted text, "
    "misspelled words, warped brand logo, blurry subject, low resolution, harsh flash glare, "
    "watermark, duplicate limbs"
)


def _infer_genders(client_meta: dict[str, Any]) -> list[TargetGender]:
    demo = str(
        (client_meta.get("target_audience") or {}).get("demographics", "")
    ).lower()
    genders: list[TargetGender] = []
    if any(w in demo for w in ("women", "woman", "female", "bridal", "lady", "ladies", "saree")):
        genders.append("Female")
    if any(w in demo for w in ("men", "man", "male", "groom", "gent")):
        genders.append("Male")
    if any(w in demo for w in ("kid", "child", "children", "baby")):
        genders.append("Kids")
    if not genders:
        genders.append("Unisex / All")
    return genders


def _infer_age_brackets(client_meta: dict[str, Any]) -> list[TargetAgeBracket]:
    demo = str(
        (client_meta.get("target_audience") or {}).get("demographics", "")
    ).lower()
    brackets: list[TargetAgeBracket] = []
    if "kid" in demo or "child" in demo or "0-12" in demo:
        brackets.append("Kids (0-12)")
    if "teen" in demo or "13-17" in demo:
        brackets.append("Teens (13-17)")
    if "18-23" in demo or "college" in demo or "young adult" in demo:
        brackets.append("Young Adults (18-23)")
    if "24-34" in demo or "millennial" in demo or "22-" in demo or "25-" in demo:
        brackets.append("Adults (24-34)")
    if "35-54" in demo or "48" in demo or "family" in demo or "families" in demo:
        brackets.append("Mature Adults (35-54)")
    if "senior" in demo or "55+" in demo or "elder" in demo:
        brackets.append("Seniors (55+)")
    if not brackets:
        brackets = ["Adults (24-34)", "Mature Adults (35-54)"]
    return brackets


def default_sub_wizard_params(
    post_type: str,
    client_meta: dict[str, Any],
    calendar_slot: dict[str, Any],
) -> dict[str, str]:
    """Generate sensible, ready-to-render sub-wizard parameters for each of the 8 post types."""
    business_name = client_meta.get("business_name", "Our Store")
    offer_value = client_meta.get("offer_value", "Special Offer")
    offer_headline = client_meta.get("offer_headline", "Limited Period Sale")
    whatsapp = client_meta.get("whatsapp_number", "WhatsApp us")
    catalog = client_meta.get("catalog_items") or []
    first_item = catalog[0] if catalog else {}
    product_name = first_item.get("name", "Signature Collection")
    locality = (client_meta.get("target_market") or {}).get("locality", "your neighbourhood")

    if post_type == "product_spotlight":
        return {
            "surface_stand_style": "Matte sandstone pedestal with subtle brass tray",
            "lighting_mood": "Warm golden directional studio light with soft rim shadow",
            "framing_view": "close_up",
        }
    if post_type == "new_arrival":
        return {
            "collection_name": f"{business_name} Fresh Edit",
            "launch_hook": f"Just landed in-store: {product_name}",
            "stock_tag": "New Arrival · Limited Pieces",
        }
    if post_type == "sale_offer_combo":
        return {
            "discount_amount": offer_value,
            "offer_badge_style": "Bold gold-accent starburst ribbon",
            "urgency_line": f"{offer_headline} · Hurry before stocks run out!",
        }
    if post_type == "festival_greeting":
        return {
            "festival_name": calendar_slot.get("festival_name") or "Festive Celebration",
            "cultural_mood": calendar_slot.get("cultural_mood")
            or "Warm authentic Indian festive radiance",
            "festive_props": calendar_slot.get("festive_props")
            or "Marigold garlands, clay diyas, silk drape accents",
        }
    if post_type == "event_milestone":
        return {
            "milestone_title": f"Celebrating {business_name}",
            "milestone_metric": "5,000+ Happy Local Families",
            "celebration_style": "Elegant warm gold confetti and heirloom brass framing",
        }
    if post_type == "customer_love":
        return {
            "review_quote": f"Loved the quality and warm service at {business_name}!",
            "customer_label": f"Verified Customer · {locality}",
            "trust_badge": "5.0 ★ Local Favourite",
        }
    if post_type == "quick_tip":
        return {
            "tip_title": f"Style & Care Guide: {product_name}",
            "styling_or_care_tip": "Store flat in breathable muslin cloth and pair with subtle antique gold accents",
            "save_share_hook": "Save this tip & share with a friend!",
        }
    if post_type == "store_visit_booking":
        return {
            "visit_cta": f"Visit {business_name} at {locality} today",
            "booking_slot_note": "Private styling / viewing slots open 11 AM – 8 PM",
            "whatsapp_prompt": f"WhatsApp {whatsapp} to reserve your slot",
        }
    raise ValueError(f"Unsupported post_type: {post_type!r}")


def synthesize_master_prompt(
    client_meta: dict[str, Any],
    plan: PreProductionPlan,
    market_info: dict[str, Any],
) -> tuple[str, str]:
    """Fuse Stage 1 Client Setup + Brand Colors + Market Vibe + Steps 1-5 + Guardrail."""
    business_name = client_meta.get("business_name", "Client Business")
    business_category = client_meta.get("business_category", "Retail")
    brand_colors = client_meta.get("brand_colors") or {}
    color_line = (
        f"Primary {brand_colors.get('primary_hex', '#1E3A8A')}, "
        f"Secondary {brand_colors.get('secondary_hex', '#0F172A')}, "
        f"Accent {brand_colors.get('accent_hex', '#F59E0B')}"
    )
    city_name = market_info.get("city_name", plan.target_city)
    vibe = market_info.get("vibe", "modern_indian_retail")
    tone = market_info.get("tone_description", "Warm premium retail aesthetic")
    languages = ", ".join(market_info.get("languages", ["en"]))

    sub_details = "; ".join(f"{k.replace('_', ' ')}: {v}" for k, v in plan.sub_wizard_params.items())
    senior_clause = (
        "SENIOR READABILITY MODE (55+): Use extra-large clean sans-serif headline typography, "
        "high-contrast text-on-background ratios (WCAG AAA), generous spacing, and zero clutter. "
        if plan.senior_readability_mode
        else ""
    )

    ratios_str = ", ".join(plan.aspect_ratios)
    shot_count = len(plan.selected_shots)

    master_prompt = (
        f"Create a high-converting retail poster for '{business_name}' ({business_category}) "
        f"targeting {city_name} [market vibe: {vibe}; tone: {tone}; languages: {languages}]. "
        f"Hero product: {plan.product_name} ({plan.product_type}, material: {plan.product_material}) "
        f"featuring exactly {shot_count} clean hero shot(s) [{', '.join(plan.selected_shots)}]. "
        f"Post category: {plan.post_type.replace('_', ' ').title()} scheduled for {plan.scheduled_date}. "
        f"Audience: genders {', '.join(plan.target_genders)}; age groups {', '.join(plan.target_age_brackets)}. "
        f"Creative direction: {sub_details}. "
        f"Brand palette: {color_line}. "
        f"Composition & Framing: Design primary 4:5 (1080x1350) poster with safe zones for "
        f"auto-reflow ({ratios_str}); reserve clean header band for brand logo/monogram and clear footer band for offer CTA. "
        f"{senior_clause}"
        f"CULTURAL GUARDRAIL: {INDIAN_CULTURAL_GUARDRAIL}"
    ).strip()

    return master_prompt, LOCKED_NEGATIVE_PROMPT


def autofill_plan_from_client(
    client_meta: dict[str, Any],
    calendar_slot: dict[str, Any],
    available_shots: list[str],
    market_info: dict[str, Any],
) -> PreProductionPlan:
    """Hands-Free Auto-Fill: derive a complete validated PreProductionPlan from saved client meta."""
    catalog = client_meta.get("catalog_items") or []
    product_types = client_meta.get("product_types") or ["Featured Product"]

    if catalog:
        first_item = catalog[0]
        product_name = str(first_item.get("name", product_types[0]))
        product_type = str(first_item.get("category", product_types[0]))
        product_material = str(first_item.get("material", "Premium Craft"))
    else:
        product_name = str(product_types[0])
        product_type = str(product_types[0])
        product_material = "Signature Material"

    # Default 1 hero shot per strict 1-Product-Per-Poster rule
    selected_shots = [available_shots[0]] if available_shots else ["placeholder_shot_01.jpg"]

    genders = _infer_genders(client_meta)
    age_brackets = _infer_age_brackets(client_meta)
    senior_mode = "Seniors (55+)" in age_brackets
    post_type = str(calendar_slot["post_type"])
    sub_params = default_sub_wizard_params(post_type, client_meta, calendar_slot)

    plan = PreProductionPlan(
        product_name=product_name,
        product_type=product_type,
        product_material=product_material,
        selected_shots=selected_shots,
        target_genders=genders,
        target_age_brackets=age_brackets,
        senior_readability_mode=senior_mode,
        post_type=post_type,  # type: ignore[arg-type]
        sub_wizard_params=sub_params,
        automation_mode="hands_free",
        target_city=str(calendar_slot["target_city"]),
        scheduled_date=str(calendar_slot["scheduled_date"]),
        is_festival_slot=bool(calendar_slot.get("is_festival", False)),
        aspect_ratios=["4:5", "9:16", "1:1"],
    )

    master_prompt, negative_prompt = synthesize_master_prompt(client_meta, plan, market_info)
    plan.master_prompt = master_prompt
    plan.negative_prompt = negative_prompt
    return plan
