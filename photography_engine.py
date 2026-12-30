"""Sprint 4: Photography Automation, Strict Never-Mix Validator, Auto-Kit Generator & Anti-Repeat Engine."""

from __future__ import annotations

import re
from typing import Any, Literal, Optional

from photography_catalog import (
    CAMERA_ANGLE_BY_ID,
    FROZEN_SCENE_KITS,
    LIGHTING_BY_ID,
    LIGHTING_STYLES,
    UNBREAKABLE_CAMERA_RULES,
)
from schemas import (
    CameraAngleId,
    PhotographyProductionSpec,
    PropPlacement,
    SceneLayersSpec,
)
from state_store import StateStore


def _slugify_family_id(text: str) -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9]+", "_", text.strip().lower()).strip("_")
    return cleaned or "custom_product"


def match_family_and_environment(
    product_type: str, product_material: str
) -> tuple[str, Literal["indoor", "outdoor"]]:
    """Map product type + material to a Product Family and realistic indoor/outdoor environment."""
    combined = f"{product_type} {product_material}".lower()

    if any(k in combined for k in ("shoe", "sneaker", "footwear", "runner", "boot", "sports", "sandal", "heel")):
        return "footwear_sports", "outdoor"
    if any(k in combined for k in ("jewel", "gold", "diamond", "necklace", "bangle", "ring", "earring", "silver", "watch", "luxury")):
        return "jewelry_luxury", "indoor"
    if any(k in combined for k in ("saree", "lehenga", "kurta", "apparel", "fashion", "shirt", "dress", "silk", "cotton", "garment")):
        return "fashion_apparel", "indoor"
    if any(k in combined for k in ("furniture", "chair", "sofa", "lamp", "decor", "vase", "cushion", "table", "wood")):
        return "home_decor", "indoor"
    if any(k in combined for k in ("food", "bakery", "cake", "sweet", "mithai", "spice", "coffee", "tea", "snack")):
        return "food_bakery", "indoor"

    # Unfamiliar product family — derive deterministic ID
    family_id = f"auto_{_slugify_family_id(product_type)}"
    env: Literal["indoor", "outdoor"] = (
        "outdoor" if any(w in combined for w in ("garden", "plant", "bike", "tent", "camp", "patio")) else "indoor"
    )
    return family_id, env


def _generate_deterministic_auto_kit(
    family_id: str,
    product_type: str,
    product_material: str,
    default_environment: Literal["indoor", "outdoor"],
) -> dict[str, Any]:
    """Dynamically generate a realistic 10x10x10 operational scene kit for unfamiliar products."""
    mat = product_material.strip() or "natural material"
    ptype = product_type.strip() or "product"

    surfaces = [
        f"Matte sandstone plinth styled for {ptype}",
        f"Clean travertine display slab complementing {mat}",
        f"Warm teakwood boutique shelf",
        f"Minimalist off-white ceramic podium",
        f"Honed light marble presentation base",
        f"Soft cream linen runner",
        f"Brushed matte stone counter",
        f"Natural woven cane mat",
        f"Warm beige micro-cement block",
        f"Smooth dark slate studio tile",
    ]
    foregrounds = [
        f"Subtle botanical leaf edge framing {ptype}",
        "Soft warm ambient light flare",
        "Delicate folded linen corner",
        "Minimalist brass tray rim",
        f"Soft shadow texture evoking {mat}",
        "Natural dried grass stem tip",
        "Subtle morning window reflection",
        "Clean ceramic bowl edge",
        "Warm golden dust bokeh hint",
        "Gentle matte stone bevel edge",
    ]
    backgrounds = [
        "Warm limewash plaster wall",
        "Soft sunlit ivory backdrop",
        "Calm muted sage studio wall",
        "Minimalist arched display niche",
        "Warm natural wood slat panel",
        "Soft beige sandstone courtyard wall",
        "Clean off-white studio sweep",
        "Muted terracotta heritage wall",
        "Sheer linen window glow",
        "Subtle neutral grey textured wall",
    ]

    return {
        "family_id": family_id,
        "family_name": f"Auto Kit — {ptype} ({mat})",
        "default_environment": default_environment,
        "kit_source": "auto_generated_kit",
        "surfaces": surfaces,
        "foregrounds": foregrounds,
        "backgrounds": backgrounds,
    }


def get_or_generate_scene_kit(
    product_type: str,
    product_material: str,
    state_store: Optional[StateStore] = None,
) -> dict[str, Any]:
    """Return a frozen kit if matched, or retrieve/generate & persist an auto 10x10x10 kit."""
    family_id, default_env = match_family_and_environment(product_type, product_material)
    if family_id in FROZEN_SCENE_KITS:
        return FROZEN_SCENE_KITS[family_id]

    if state_store is not None:
        existing = state_store.get_custom_scene_kit(family_id)
        if existing is not None:
            return existing

    kit = _generate_deterministic_auto_kit(family_id, product_type, product_material, default_env)
    if state_store is not None:
        state_store.save_custom_scene_kit(kit)
    return kit


def validate_kit_never_mix(
    kit: dict[str, Any],
    scene_layers: SceneLayersSpec,
    automation_mode: Literal["hands_free", "designer_override"],
) -> None:
    """Enforce Strict Never-Mix rules in hands_free mode; allow flagged custom props in override mode."""
    if automation_mode == "designer_override":
        return

    allowed_surfaces = {s.lower() for s in kit["surfaces"]}
    allowed_foregrounds = {f.lower() for f in kit["foregrounds"]}
    allowed_backgrounds = {b.lower() for b in kit["backgrounds"]}
    all_allowed_props = allowed_surfaces | allowed_foregrounds | allowed_backgrounds

    errors: list[str] = []
    if scene_layers.surface.lower() not in allowed_surfaces:
        errors.append(
            f"Surface {scene_layers.surface!r} does not belong to kit {kit['family_id']!r}"
        )
    if scene_layers.foreground.lower() not in allowed_foregrounds:
        errors.append(
            f"Foreground {scene_layers.foreground!r} does not belong to kit {kit['family_id']!r}"
        )
    if scene_layers.background.lower() not in allowed_backgrounds:
        errors.append(
            f"Background {scene_layers.background!r} does not belong to kit {kit['family_id']!r}"
        )

    for prop in scene_layers.prop_placements:
        if prop.is_custom_override:
            errors.append(
                f"Custom override prop {prop.prop_name!r} is not allowed in hands_free mode"
            )
        elif prop.prop_name.lower() not in all_allowed_props:
            errors.append(
                f"Never-Mix violation: prop {prop.prop_name!r} does not belong to kit {kit['family_id']!r}"
            )

    if errors:
        raise ValueError(" | ".join(errors))


def suggest_camera_angle(product_type: str, family_id: str) -> CameraAngleId:
    pt = product_type.lower()
    if any(w in pt for w in ("bottle", "jar", "oil", "box", "pack")):
        return "eye_level_straight_on"
    if any(w in pt for w in ("saree", "necklace", "gift", "flat")):
        return "top_down_flat_lay"
    if family_id == "footwear_sports":
        return "hero_low_angle"
    if family_id == "jewelry_luxury":
        return "slight_high_angle"
    if family_id == "home_decor":
        return "three_quarter_side_view"
    return "close_full_frame_view"


def get_compatible_lighting_styles(
    family_id: str,
    environment: Optional[Literal["indoor", "outdoor"]] = None,
) -> list[dict[str, Any]]:
    """Return lighting styles compatible with the product family and optional environment."""
    candidates: list[dict[str, Any]] = []
    for style in LIGHTING_STYLES:
        if environment is not None and style["environment"] != environment:
            continue
        # Auto-generated kits support all styles cleanly
        if family_id in FROZEN_SCENE_KITS and family_id not in style["compatible_families"]:
            continue
        candidates.append(style)
    if not candidates:
        candidates = [
            s for s in LIGHTING_STYLES if environment is None or s["environment"] == environment
        ] or list(LIGHTING_STYLES)
    return candidates


def _pick_least_used(items: list[Any], used_list: list[Any]) -> Any:
    counts = {item: 0 for item in items}
    for u in used_list:
        if u in counts:
            counts[u] += 1
    min_count = min(counts.values())
    for item in items:
        if counts[item] == min_count:
            return item
    return items[0]


def select_next_lighting_and_kit_items(
    *,
    client_id: str,
    family_id: str,
    kit: dict[str, Any],
    state_store: StateStore,
    preferred_environment: Optional[Literal["indoor", "outdoor"]] = None,
) -> dict[str, Any]:
    """Monthly anti-repeat rotation across compatible lighting styles and all 10 kit items."""
    history = state_store.get_rotation_history(client_id, family_id=family_id)
    compatible = get_compatible_lighting_styles(family_id, environment=preferred_environment)
    compat_ids = [s["id"] for s in compatible]

    used_lights = [h["lighting_style_id"] for h in history]
    used_surfaces = [h["surface"] for h in history]
    used_foregrounds = [h["foreground"] for h in history]
    used_backgrounds = [h["background"] for h in history]

    next_light_id = _pick_least_used(compat_ids, used_lights)
    next_surface = _pick_least_used(kit["surfaces"], used_surfaces)
    next_foreground = _pick_least_used(kit["foregrounds"], used_foregrounds)
    next_background = _pick_least_used(kit["backgrounds"], used_backgrounds)

    style = LIGHTING_BY_ID[next_light_id]
    return {
        "lighting_style_id": style["id"],
        "lighting_style_name": style["name"],
        "environment": style["environment"],
        "surface": next_surface,
        "foreground": next_foreground,
        "background": next_background,
    }


def compile_photography_prompt(
    stage2_master_prompt: str,
    spec: PhotographyProductionSpec,
) -> tuple[str, str]:
    """Fuse Stage 2 Master Prompt + Stage 3 Photography Spec + Unbreakable Rules."""
    light = LIGHTING_BY_ID.get(spec.lighting_style_id, {})
    light_desc = light.get("description", spec.lighting_style_name)
    angle_info = CAMERA_ANGLE_BY_ID.get(spec.camera_angle, {"name": spec.camera_angle})
    focus_label = (
        "Soft blurred background (shallow depth of field) keeping entire product tack-sharp"
        if spec.camera_focus == "shallow_dof_blur"
        else "Sharp full focus from foreground to background"
    )

    props_desc = (
        "; ".join(
            f"{p.prop_name} ({p.depth}, anchored {p.anchor}"
            f"{', custom override' if p.is_custom_override else ''})"
            for p in spec.scene_layers.prop_placements
        )
        if spec.scene_layers.prop_placements
        else f"{spec.scene_layers.foreground} (beside, anchored bottom)"
    )

    photo_block = (
        f"STAGE 3 PHOTOGRAPHY DIRECTION [{spec.product_family} | {spec.environment.upper()}]: "
        f"Lighting: {spec.lighting_style_name} (#{spec.lighting_style_id}) — {light_desc} "
        f"Camera Angle: {angle_info['name']}. Focus: {focus_label}. "
        f"4 Scene Layers — Surface: {spec.scene_layers.surface}; "
        f"Subject Shot: {spec.scene_layers.subject_shot}; "
        f"Background: {spec.scene_layers.background}; "
        f"Foreground: {spec.scene_layers.foreground}. "
        f"Prop Placements: {props_desc}. "
        f"UNBREAKABLE CAMERA RULES: {UNBREAKABLE_CAMERA_RULES[0]} {UNBREAKABLE_CAMERA_RULES[1]}"
    )

    if stage2_master_prompt.strip():
        updated = f"{stage2_master_prompt.strip()} {photo_block}"
    else:
        updated = photo_block
    return photo_block, updated


def autofill_photography_spec(
    *,
    client_id: str,
    slot_id: int | str,
    product_type: str,
    product_material: str,
    subject_shot: str,
    stage2_master_prompt: str,
    state_store: StateStore,
) -> PhotographyProductionSpec:
    """Hands-Free Stage 3 auto-selection with anti-repeat rotation and Strict Never-Mix compliance."""
    family_id, default_env = match_family_and_environment(product_type, product_material)
    kit = get_or_generate_scene_kit(product_type, product_material, state_store=state_store)
    choice = select_next_lighting_and_kit_items(
        client_id=client_id,
        family_id=kit["family_id"],
        kit=kit,
        state_store=state_store,
        preferred_environment=default_env,
    )
    angle = suggest_camera_angle(product_type, kit["family_id"])

    scene_layers = SceneLayersSpec(
        surface=choice["surface"],
        subject_shot=subject_shot,
        background=choice["background"],
        foreground=choice["foreground"],
        prop_placements=[
            PropPlacement(
                prop_name=choice["foreground"],
                depth="beside",
                anchor="bottom",
                is_custom_override=False,
            )
        ],
    )

    validate_kit_never_mix(kit, scene_layers, "hands_free")

    spec = PhotographyProductionSpec(
        slot_id=slot_id,
        product_family=kit["family_id"],
        environment=choice["environment"],
        lighting_style_id=choice["lighting_style_id"],
        lighting_style_name=choice["lighting_style_name"],
        camera_angle=angle,
        camera_focus="shallow_dof_blur",
        scene_layers=scene_layers,
        kit_source=kit["kit_source"],
        automation_mode="hands_free",
    )
    photo_prompt, updated_master = compile_photography_prompt(stage2_master_prompt, spec)
    spec.compiled_photography_prompt = photo_prompt
    spec.updated_master_prompt = updated_master

    state_store.upsert_photography_spec(
        client_id=client_id,
        slot_id=slot_id,
        spec=spec.model_dump(),
    )
    state_store.record_rotation_usage(
        client_id=client_id,
        family_id=kit["family_id"],
        lighting_style_id=spec.lighting_style_id,
        surface=scene_layers.surface,
        foreground=scene_layers.foreground,
        background=scene_layers.background,
    )
    return spec
