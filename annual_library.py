"""Sprint 8: 144-Post Annual Admin Library (8 Categories x 18 Unique Angles) & Combinatorial Metric."""

from __future__ import annotations

from typing import Any

from badge_catalog import BADGE_STYLES
from design_catalog import PALETTE_MOODS, POST_CATEGORIES, UNIVERSAL_LAYOUTS
from photography_catalog import FROZEN_SCENE_KITS, LIGHTING_STYLES

# Exactly 18 distinct named creative angles per category (8 * 18 = 144 blueprints)
CATEGORY_ANGLES: dict[str, list[tuple[str, str]]] = {
    "product_spotlight": [
        ("Close-Up Detail", "Zoom into signature craftsmanship, finish, and texture."),
        ("Behind the Craft", "Show the artisan skill and care behind every piece."),
        ("Material & Craftsmanship", "Highlight pure raw materials and quality standards."),
        ("Hero Studio Reveal", "Bold centered hero showcase with minimal distractions."),
        ("360 Angle Showcase", "Present the product from its most flattering perspective."),
        ("Why Customers Pick This", "Spotlights the #1 reason locals love this item."),
        ("Color & Finish Edit", "Showcase vibrant color richness and surface luster."),
        ("Everyday Luxury Fit", "Demonstrate effortless daily wear or home placement."),
        ("Size & Scale Guide", "Help shoppers visualize proportions instantly."),
        ("Care & Longevity Note", "Pair hero shot with durability confidence."),
        ("Gift-Worthy Presentation", "Frame the item as an unforgettable gift choice."),
        ("Compare Quality Tier", "Show what sets premium grade apart from ordinary."),
        ("Light & Shadow Drama", "High-impact directional lighting accentuating contours."),
        ("Texture Macro Mood", "Tactile elegance highlighting weave, polish, or grain."),
        ("Editor's Top Pick", "Curated hero badge celebrating our bestseller."),
        ("Minimalist Gallery Frame", "Wide breathing room for high-end boutique appeal."),
        ("Signature Detail Callout", "Point cleanly to the defining design motif."),
        ("Timeless Classic Feature", "Celebrate enduring Indian style that never fades."),
    ],
    "new_arrival": [
        ("Weekend Drop", "Fresh stock just arrived for the weekend rush."),
        ("Unbox & Reveal", "First-look unveiling of our newest collection box."),
        ("Limited Batch Alert", "Only a handful of handpicked pieces available."),
        ("Seasonal Pairing", "Style the new arrival with classic wardrobe staples."),
        ("First Look Teaser", "Build excitement for our latest showroom launch."),
        ("Just Landed In-Store", "Fresh off the loom/workshop onto our shelves."),
        ("New Season Palette", "Spotlight trending seasonal shades and tones."),
        ("Fresh Edit Spotlight", "Curated trio of standout arrivals this week."),
        ("Early Access Preview", "Exclusive peek for loyal WhatsApp VIP shoppers."),
        ("Collector's Edition Drop", "Rare limited-run piece for true connoisseurs."),
        ("Trend Forecast Edit", "How this new release matches current city trends."),
        ("Crafted This Week", "Highlight freshly finished artisan stock."),
        ("Back By Demand", "Popular favorite restocked in fresh hues."),
        ("Boutique Rack Highlight", "Direct showroom arrival ready to try today."),
        ("Modern Twist Classic", "Traditional Indian silhouette refreshed for today."),
        ("Mini Capsule Launch", "Coordinated small-batch collection debut."),
        ("Sneak Peek Detail", "Macro glimpse before the full reveal."),
        ("New Arrival Countdown", "Countdown banner driving launch-day footfall."),
    ],
    "sale_offer_combo": [
        ("Flash Weekend Slash", "Urgent 48-hour deal driving instant enquiries."),
        ("Before & After Value", "Show regular price vs festive combo savings."),
        ("Bundle & Save Combo", "Pair complementary products for extra value."),
        ("Buy More Save More", "Tiered shopping reward motivating bigger baskets."),
        ("Zero Making / Fee Offer", "Highlight transparent fee-waiver savings."),
        ("Payday Special Drop", "Timely month-start offer for urban shoppers."),
        ("Clearance Last Call", "Final few sizes/pieces at unbeatable rates."),
        ("Early Bird Privilege", "Reward shoppers who book before peak rush."),
        ("Family Pack Combo", "Festive value bundle curated for Indian families."),
        ("Flat Rate Showstopper", "Crystal-clear single-price promotion."),
        ("Percentage Off Spotlight", "Bold discount percentage anchored cleanly."),
        ("Free Gift With Purchase", "Surprise bonus item unlocking instant delight."),
        ("Mid-Month Refresh Deal", "Energize mid-month retail conversions."),
        ("WhatsApp Exclusive Code", "Claim a private discount via WhatsApp chat."),
        ("Bridal Combo Value", "Complete wedding-ready package pricing."),
        ("Weekend Combo Madness", "High-energy offer built for Sat–Sun footfall."),
        ("Price Drop Alert", "Direct conversion ad on hero bestseller."),
        ("Last Day Reminder", "Clean urgency nudge before the offer closes."),
    ],
    "festival_greeting": [
        ("Festive Countdown", "Countdown poster building excitement before the festival."),
        ("Local Heritage Pride", "Celebrate regional city traditions and motifs."),
        ("Morning Auspicious Wish", "Warm golden sunrise greeting for festival day."),
        ("Family Celebration Mood", "Heartwarming wish celebrating togetherness."),
        ("Traditional Props Edit", "Highlight marigold, diyas, silk, and brass elegance."),
        ("Festive Gifting Guide", "Curated festive gift ideas ready in-store."),
        ("Eve of Celebration", "Sparkling evening wish setting festive warmth."),
        ("Muhurat / Shubh Special", "Auspicious timing wish honoring Indian custom."),
        ("Regional Language Touch", "Warm greeting embracing local city vibe."),
        ("Festive Color Story", "Celebrate iconic festive hues with brand anchor."),
        ("Light & Joy Wishes", "Minimalist luminous greeting card."),
        ("Community Gratitude Wish", "Thank loyal patrons during the festive season."),
        ("Artisan Tribute Greeting", "Honor local weavers and craftspeople this season."),
        ("Festive Doorstep Styling", "Pair product seamlessly with festive decor."),
        ("New Beginnings Blessing", "Auspicious new-year wish (Gudi Padwa / Ugadi)."),
        ("Midnight Sparkle Wish", "Rich deep-toned evening celebration visual."),
        ("Sweet Traditions Wish", "Warm celebratory note evoking festive hospitality."),
        ("Grand Finale Greeting", "Closing festive wish with subtle store invite."),
    ],
    "event_milestone": [
        ("Founder Spotlight", "Celebrate the story and vision behind the brand."),
        ("Anniversary Celebration", "Mark another proud year serving the community."),
        ("5,000+ Happy Families", "Social proof milestone anchored with gratitude."),
        ("Store Expansion Reveal", "Announce our refreshed or newly opened wing."),
        ("Award & Recognition", "Share proud local press or craft honors."),
        ("Exhibition / Pop-Up Invite", "Invite shoppers to our upcoming city showcase."),
        ("100% Verified Quality", "Spotlight hallmark/purity milestone badge."),
        ("Team Behind the Magic", "Salute the stylists, artisans, and staff."),
        ("Year-in-Review Highlight", "Celebrate top moments from the past 12 months."),
        ("VIP Preview Evening", "Exclusive invitation for repeat patrons."),
        ("Masterclass / Workshop", "Host a styling, care, or craft demo event."),
        ("Milestone Thank-You Note", "Clean editorial card expressing heartfelt thanks."),
        ("Heritage Journey Timeline", "Honor decades of local trust and craft."),
        ("New City Launch", "Celebrate opening doors in a new locality."),
        ("Artisan Partnership Day", "Spotlight direct collaboration with craft clusters."),
        ("Charity & Community Drive", "Share meaningful local giving initiatives."),
        ("Festival Bazaar Stall", "Direct directions to our seasonal event booth."),
        ("Golden Jubilee Classic", "Heritage crest honoring enduring excellence."),
    ],
    "customer_love": [
        ("Customer Story", "Heartfelt snippet sharing a buyer's celebration."),
        ("5-Star Review Card", "Clean quote card highlighting verified rating."),
        ("Bridal Real Look", "Real wedding-day happiness and pride."),
        ("Repeat Patron Salute", "Honor loyal multi-year customers."),
        ("Before & After Transformation", "Show the instant confidence upgrade."),
        ("WhatsApp Praise Screenshot", "Authentic short praise message highlight."),
        ("Google Review Spotlight", "Feature glowing local Google Maps feedback."),
        ("Family Shopping Moment", "Celebrate multi-generational trust."),
        ("Gift Recipient Reaction", "Joy of receiving a thoughtfully chosen gift."),
        ("Top Local Favourite", "Community vote & neighbourhood badge."),
        ("Fast Delivery Appreciation", "Highlight prompt, careful WhatsApp fulfilment."),
        ("Styling Support Praise", "Praise attentive in-store & remote assistance."),
        ("Quality Durability Story", "Customer sharing how well it lasts over years."),
        ("Festival Delivery Joy", "On-time festive order delight."),
        ("First-Time Buyer Welcome", "Show how easy and warm the first visit feels."),
        ("Word-of-Mouth Thank You", "Thank patrons who refer friends and family."),
        ("Verified Craft Authenticity", "Customer celebrating genuine material feel."),
        ("Weekend Shopper Snap", "Clean proof-focused social card."),
    ],
    "quick_tip": [
        ("Styling How-To", "Simple 1-step way to elevate your look."),
        ("Care & Storage Tip", "Preserve shine, drape, or finish for years."),
        ("Pairing Color Guide", "Instant shade combinations that always work."),
        ("3-Second Authenticity Check", "Educate shoppers on spotting real quality."),
        ("Occasion Match Guide", "Pick the right piece for daytime vs evening."),
        ("Gifting Etiquette Tip", "Thoughtful ways to personalize festive gifts."),
        ("Monsoon Care Checklist", "Keep prized items safe in humid Indian weather."),
        ("Travel Packing Hack", "Pack neatly without creases or tangles."),
        ("Fit & Comfort Advice", "Quick tip for effortless all-day comfort."),
        ("Cleaning Do's & Don'ts", "Safe home care to maintain showroom sparkle."),
        ("Layering Formula", "Easy visual balance for festive gatherings."),
        ("Day-to-Night Switch", "Transition smoothly from office to celebration."),
        ("Trending Silhouette Note", "Why this cut/form flatters every occasion."),
        ("Budget Smart Buying", "Invest smartly in versatile timeless pieces."),
        ("Local Climate Tip", "Breathable comfort tailored to Indian cities."),
        ("Accessorizing Balance", "Let one hero piece shine without clutter."),
        ("Save-For-Later Checklist", "High-save carousel cover teaser."),
        ("Quick Maintenance Reminder", "Seasonal tune-up reminder for loyal buyers."),
    ],
    "store_visit_booking": [
        ("Weekend Walk-In Invite", "Warm invitation for Saturday & Sunday visits."),
        ("Private Styling Slot", "Book a calm 1-on-1 showroom appointment."),
        ("WhatsApp Video Shopping", "Shop live from home with our team."),
        ("Easy Parking & Directions", "Highlight convenient neighbourhood access."),
        ("Express Pickup Ready", "Reserve on WhatsApp and pick up in 10 mins."),
        ("Bridal Consultation Open", "Schedule dedicated wedding trousseau sessions."),
        ("Extended Festive Hours", "Alert shoppers about late-evening open hours."),
        ("Try-Before-You-Buy", "Celebrate tactile in-store assurance."),
        ("Same-Day Local Dispatch", "Fast neighbourhood delivery via WhatsApp."),
        ("Custom Sizing Service", "Alterations and tailored fits available in-house."),
        ("Gift Wrapping Counter", "Complimentary festive wrapping on store visits."),
        ("Family Lounge Welcome", "Comfortable seating for relaxed family shopping."),
        ("Early Morning Calm Slot", "Beat the crowd with peaceful morning viewing."),
        ("Call To Reserve Piece", "Hold your favorite item for 24 hours."),
        ("Refreshments & Warmth", "Highlight authentic Indian hospitality in-store."),
        ("Limited Slot Reminder", "Only a few weekend booking slots left."),
        ("New Display Floor Ready", "Come experience our freshly styled showroom."),
        ("Tap WhatsApp To Book", "Direct single-tap action footer reminder."),
    ],
}

_LAYOUT_CYCLE = [l["id"] for l in UNIVERSAL_LAYOUTS]
_LIGHT_CYCLE = [l["id"] for l in LIGHTING_STYLES]
_MOOD_CYCLE = [m["mood_id"] for m in PALETTE_MOODS]
_BADGE_FAMILY_MAP: dict[str, str] = {
    "product_spotlight": "seals_stamps",
    "new_arrival": "ribbons_banners",
    "sale_offer_combo": "high_impact_sale_bursts",
    "festival_greeting": "indian_festive_ornate",
    "event_milestone": "seals_stamps",
    "customer_love": "editorial_minimalist",
    "quick_tip": "modern_glass_pills",
    "store_visit_booking": "modern_glass_pills",
}


def build_annual_library() -> list[dict[str, Any]]:
    """Return exactly 144 unique post blueprints (8 categories x 18 unique angles)."""
    blueprints: list[dict[str, Any]] = []
    idx = 1
    for cat_idx, post_type in enumerate(POST_CATEGORIES):
        angles = CATEGORY_ANGLES[post_type]
        for angle_idx, (title, hook) in enumerate(angles, start=1):
            blueprints.append(
                {
                    "blueprint_id": f"LIB_{idx:03d}",
                    "post_type": post_type,
                    "angle_index": angle_idx,
                    "angle_title": title,
                    "creative_hook": hook,
                    "recommended_layout_id": _LAYOUT_CYCLE[(cat_idx + angle_idx) % len(_LAYOUT_CYCLE)],
                    "recommended_lighting_id": _LIGHT_CYCLE[(cat_idx * 2 + angle_idx) % len(_LIGHT_CYCLE)],
                    "recommended_mood_id": _MOOD_CYCLE[(cat_idx + angle_idx) % len(_MOOD_CYCLE)],
                    "recommended_badge_family": _BADGE_FAMILY_MAP[post_type],
                    "festival_anchor_compatible": post_type in ("festival_greeting", "sale_offer_combo", "event_milestone"),
                }
            )
            idx += 1
    return blueprints


ANNUAL_LIBRARY_144: list[dict[str, Any]] = build_annual_library()


def assign_144_blueprints_to_calendar(
    calendar_slots: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Assign unique non-repeating blueprints from the 144-post library to calendar slots."""
    by_type: dict[str, list[dict[str, Any]]] = {pt: [] for pt in POST_CATEGORIES}
    for bp in ANNUAL_LIBRARY_144:
        by_type[bp["post_type"]].append(bp)

    used_ids: set[str] = set()
    assignments: list[dict[str, Any]] = []

    for slot in calendar_slots:
        pt = slot.get("post_type", "product_spotlight")
        pool = by_type.get(pt, ANNUAL_LIBRARY_144)
        chosen = None
        for bp in pool:
            if bp["blueprint_id"] not in used_ids:
                chosen = bp
                break
        if chosen is None:
            # Fallback to any globally unused blueprint before wrapping
            for bp in ANNUAL_LIBRARY_144:
                if bp["blueprint_id"] not in used_ids:
                    chosen = bp
                    break
        if chosen is None:
            chosen = pool[len(assignments) % len(pool)]

        used_ids.add(chosen["blueprint_id"])
        assignments.append(
            {
                "slot_id": slot["slot_id"],
                "blueprint_id": chosen["blueprint_id"],
                "post_type": chosen["post_type"],
                "angle_title": chosen["angle_title"],
                "creative_hook": chosen["creative_hook"],
                "is_festival": bool(slot.get("is_festival", False)),
            }
        )
    return assignments


def compute_combinatorial_capacity(
    custom_assets: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Compute live combinatorial anti-duplication capacity including Admin Bank additions."""
    assets = custom_assets or []
    extra_palettes = sum(1 for a in assets if a.get("asset_type") == "palette")
    extra_layouts = sum(1 for a in assets if a.get("asset_type") == "layout_frame")
    extra_textures = sum(1 for a in assets if a.get("asset_type") == "texture_overlay")
    extra_borders = sum(1 for a in assets if a.get("asset_type") == "border_geometry")

    palettes_count = len(POST_CATEGORIES) * len(PALETTE_MOODS) + extra_palettes  # 80 baseline
    layouts_count = len(UNIVERSAL_LAYOUTS) + extra_layouts  # 10 baseline
    badges_count = len(BADGE_STYLES)  # 30 baseline
    lighting_count = len(LIGHTING_STYLES)  # 16 baseline
    # Baseline 10 scene variations per kit family (10 surfaces/foregrounds/backgrounds)
    family_kits_count = len(FROZEN_SCENE_KITS["footwear_sports"]["surfaces"]) + extra_textures + extra_borders  # 10 baseline

    total = palettes_count * layouts_count * badges_count * lighting_count * family_kits_count
    return {
        "palettes_count": palettes_count,
        "layouts_count": layouts_count,
        "badges_count": badges_count,
        "lighting_count": lighting_count,
        "family_kits_count": family_kits_count,
        "custom_asset_count": len(assets),
        "total_unique_configurations": total,
    }
