"""Sprint 9: Multi-Language Copywriting Engine, Smart Offer Fallback & City-Leakage Fix."""

from __future__ import annotations

import re
from typing import Any, Optional

from schemas import (
    CaptionGenerateResponse,
    CaptionLanguageTone,
    SmartOfferSuggestionsResponse,
)

# Regex matching common Unicode emoji blocks so include_emojis=False strips every emoji cleanly
EMOJI_REGEX = re.compile(
    "["
    "\U0001F300-\U0001F5FF"
    "\U0001F600-\U0001F64F"
    "\U0001F680-\U0001F6FF"
    "\U0001F700-\U0001F77F"
    "\U0001F780-\U0001F7FF"
    "\U0001F800-\U0001F8FF"
    "\U0001F900-\U0001F9FF"
    "\U0001FA00-\U0001FA6F"
    "\U0001FA70-\U0001FAFF"
    "\u2600-\u26FF"
    "\u2700-\u27BF"
    "]+",
    flags=re.UNICODE,
)


def _strip_emojis(text: str) -> str:
    cleaned = EMOJI_REGEX.sub("", text)
    return re.sub(r"[ \t]{2,}", " ", cleaned).strip()


def _city_hashtag(city_name: str) -> str:
    short = city_name.split(",")[0].split("(")[0].split("&")[0].strip()
    # Use the primary city word (e.g. "Bengaluru Urban" -> "#Bengaluru")
    primary = short.split()[0] if short else ""
    alpha = re.sub(r"[^A-Za-z0-9]", "", primary)
    return f"#{alpha}" if alpha else "#IndiaShopping"


def _city_short(city_name: str) -> str:
    return city_name.split(",")[0].split("(")[0].strip() or "your city"


def _resolve_client_city(
    *,
    target_city_override: Optional[str] = None,
    slot_target_city: Optional[str] = None,
    meta_target_city: Optional[str] = None,
) -> str:
    """Strict city resolver guaranteeing ZERO default-Pune leakage.

    Priority:
      1. Explicit request override
      2. Sprint 3 saved calendar slot target_city
      3. meta.json target_market.city
    """
    for candidate in (target_city_override, slot_target_city, meta_target_city):
        if candidate and candidate.strip():
            return candidate.strip()
    return "India"


def get_or_draft_smart_offers(
    *,
    client_id: str,
    client_meta: dict[str, Any],
    resolved_city: str,
) -> SmartOfferSuggestionsResponse:
    """Return saved client offers or auto-draft 3 category-specific Indian retail offers."""
    category = str(client_meta.get("business_category") or "Retail").strip()
    saved_val = str(client_meta.get("offer_value") or "").strip()
    saved_head = str(client_meta.get("offer_headline") or "").strip()

    if saved_val and saved_val.lower() not in ("none", "n/a", "-"):
        offers = [saved_val]
        if saved_head and saved_head != saved_val:
            offers.append(saved_head)
        for sd in client_meta.get("seasonal_discounts") or []:
            label = f"{sd.get('season', '')}: {sd.get('offer_value', '')}".strip(": ")
            if label and label not in offers:
                offers.append(label)
        return SmartOfferSuggestionsResponse(
            client_id=client_id,
            category=category,
            used_fallback=False,
            offers=offers,
        )

    city_label = _city_short(resolved_city)
    cat_lower = category.lower()

    if any(k in cat_lower for k in ("jewel", "gold", "diamond")):
        fallback = [
            f"0% Making Charges on Select Gold Sets in {city_label}",
            "Flat Rs. 500 OFF per gram on Bridal Collections",
            "Free Pearl Studs with Purchases Above Rs. 25,000",
        ]
    elif any(k in cat_lower for k in ("shoe", "footwear", "sport")):
        fallback = [
            "Flat 25% OFF on New Running & Sneaker Drops",
            "Buy 1 Get 1 at 50% OFF — Weekend Special",
            "Free Shoe Care Kit on Orders Above Rs. 2,999",
        ]
    elif any(k in cat_lower for k in ("salon", "spa", "beauty")):
        fallback = [
            "Glow Combo: Facial + Hair Spa at Rs. 1,499",
            "Flat 20% OFF on Weekday Styling Appointments",
            "Free Mini Skincare Kit on Bridal Bookings",
        ]
    elif any(k in cat_lower for k in ("food", "bakery", "cafe", "sweet")):
        fallback = [
            "Festive Family Box — Flat 15% OFF Pre-Orders",
            "Buy 2 Signature Treats, Get 1 Free",
            "Free Local Delivery on Orders Above Rs. 799",
        ]
    elif any(k in cat_lower for k in ("health", "clinic", "ayurved", "pharma")):
        fallback = [
            f"Complimentary Wellness Consultation in {city_label}",
            "Flat 20% OFF on Immunity & Care Bundles",
            "Buy 2 Monthly Packs, Save Rs. 300 Instantly",
        ]
    elif any(k in cat_lower for k in ("nursery", "plant", "garden")):
        fallback = [
            "Balcony Starter Trio — 3 Potted Plants for Rs. 999",
            "Flat 20% OFF Ceramic Planters This Weekend",
            "Free Organic Soil Mix with Orders Above Rs. 1,200",
        ]
    elif any(k in cat_lower for k in ("fashion", "boutique", "saree", "silk", "apparel")):
        fallback = [
            "Festive Edit: Flat 20% OFF Fresh Arrivals",
            "Free Matching Dupatta / Stole on Orders Above Rs. 3,499",
            "Buy 2 Kurtas & Save Rs. 500 Instantly",
        ]
    else:
        fallback = [
            f"Flat 20% OFF — Exclusive {city_label} Offer",
            "Buy 1 Get 1 on Select Bestsellers",
            "Free Gift on In-Store & WhatsApp Orders Above Rs. 1,999",
        ]

    return SmartOfferSuggestionsResponse(
        client_id=client_id,
        category=category,
        used_fallback=True,
        offers=fallback[:3],
    )


def generate_social_caption(
    *,
    slot_id: int | str,
    client_meta: dict[str, Any],
    language_tone: CaptionLanguageTone = "english",
    include_emojis: bool = True,
    target_city_override: Optional[str] = None,
    slot_target_city: Optional[str] = None,
    product_name: str = "Signature Collection",
    headline_text: str = "",
    offer_text: str = "",
    show_headline_on_poster: bool = True,
) -> CaptionGenerateResponse:
    """Generate culturally authentic localized captions with city lock, hidden-headline preservation & display permissions."""
    meta_city = (client_meta.get("target_market") or {}).get("city")
    resolved_city = _resolve_client_city(
        target_city_override=target_city_override,
        slot_target_city=slot_target_city,
        meta_target_city=meta_city,
    )
    city_label = _city_short(resolved_city)
    city_tag = _city_hashtag(resolved_city)
    business_name = str(client_meta.get("business_name") or "Our Store").strip()
    whatsapp = str(client_meta.get("whatsapp_number") or "").strip()
    instagram = str(client_meta.get("instagram") or "").strip()
    address = str(client_meta.get("physical_address") or "").strip()

    perms = client_meta.get("poster_display_permissions") or {}
    show_wa = bool(perms.get("show_whatsapp_on_poster", True)) and bool(whatsapp)
    show_ig = bool(perms.get("show_instagram_on_poster", True)) and bool(instagram)
    show_addr = bool(perms.get("show_address_on_poster", False)) and bool(address)
    show_offer = bool(perms.get("show_offer_on_poster", True))

    ig_handle = (instagram if instagram.startswith("@") else f"@{instagram}") if instagram else ""
    cat_tag = "#" + re.sub(r"[^A-Za-z0-9]", "", str(client_meta.get("business_category") or "Retail"))
    effective_offer = offer_text.strip() or str(client_meta.get("offer_value") or "Special Offer").strip()

    hidden_preserved = False
    preserved_text: Optional[str] = None
    if not show_headline_on_poster and headline_text.strip():
        hidden_preserved = True
        preserved_text = headline_text.strip()

    if language_tone == "english":
        offer_clause = f" Enjoy {effective_offer} for a limited time." if show_offer else ""
        addr_clause = f" Visit us at {address}." if show_addr else ""
        body = (
            f"Elevate your style in {city_label} with {product_name} from {business_name}."
            f"{offer_clause}{addr_clause} ✨🛍️"
        )
        if show_wa:
            wa_cta = f"📲 WhatsApp {whatsapp} to reserve yours today!"
        elif show_ig:
            wa_cta = f"📲 DM us on Instagram ({ig_handle}) to order!"
        else:
            wa_cta = "📲 Send us a message to order today!"
    elif language_tone == "hinglish":
        offer_clause = f" — paayein {effective_offer}." if show_offer else "."
        addr_clause = f" Address: {address}." if show_addr else ""
        body = (
            f"Iss season ka sabse fresh collection ab {city_label} mein! "
            f"{business_name} lekar aaya hai {product_name}{offer_clause}{addr_clause} Jaldi book karein! 🔥✨"
        )
        if show_wa:
            wa_cta = f"📲 Abhi WhatsApp karein: {whatsapp}!"
        elif show_ig:
            wa_cta = f"📲 DM us on Instagram ({ig_handle}) to order!"
        else:
            wa_cta = "📲 Abhi message karein order karne ke liye!"
    else:
        offer_clause = f" मिळवा {effective_offer}." if show_offer else ""
        addr_clause = f" पत्ता: {address}." if show_addr else ""
        body = (
            f"तुमच्यासाठी खास कलेक्शन — {product_name}, आता {city_label} मध्ये {business_name} येथे!"
            f"{offer_clause}{addr_clause} आजच नक्की भेट द्या! ✨🙏"
        )
        if show_wa:
            wa_cta = f"📲 WhatsApp वर लगेच ऑर्डर करा: {whatsapp}!"
        elif show_ig:
            wa_cta = f"📲 DM us on Instagram ({ig_handle}) to order!"
        else:
            wa_cta = "📲 ऑर्डरसाठी आत्ताच मेसेज करा!"

    if hidden_preserved and preserved_text:
        prefix = f"★ {preserved_text} ★" if include_emojis else preserved_text
        body = f"{prefix}\n\n{body}"

    biz_tag = "#" + re.sub(r"[^A-Za-z0-9]", "", business_name)
    hashtags = [
        city_tag,
        f"{city_tag}Shopping",
        cat_tag,
        biz_tag,
        "#ShopLocalIndia",
    ]
    hashtags = list(dict.fromkeys(h for h in hashtags if len(h) > 1))

    if not include_emojis:
        body = _strip_emojis(body)
        wa_cta = _strip_emojis(wa_cta)

    full_text = f"{body}\n\n{wa_cta}\n\n{' '.join(hashtags)}"
    if not include_emojis:
        full_text = _strip_emojis(full_text)

    return CaptionGenerateResponse(
        slot_id=slot_id,
        resolved_city=resolved_city,
        language_tone=language_tone,
        include_emojis=include_emojis,
        hidden_headline_preserved=hidden_preserved,
        preserved_headline_text=preserved_text,
        caption_body=body,
        whatsapp_cta=wa_cta,
        hashtags=hashtags,
        full_text=full_text,
        copy_engine="deterministic_local",
    )
