"""Strict Pydantic v2 data contracts for SureSalez Poster Studio v2."""

from __future__ import annotations

import re
from typing import Any, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

STRICT_CONFIG = ConfigDict(extra="forbid", strict=True)

HEX_COLOR_REGEX = re.compile(r"^#[0-9A-Fa-f]{6}$")
SLUG_REGEX = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
CLIENT_ID_REGEX = re.compile(r"^[A-Za-z0-9-]+$")
WHATSAPP_REGEX = re.compile(r"^\+?[0-9]{10,15}$")

OfferType = Literal["percentage_off", "flat_off", "bogo", "free_gift_combo"]


class TargetMarket(BaseModel):
    model_config = STRICT_CONFIG

    city: str
    locality: str
    state: str
    applied_festival_calendar: str

    @field_validator("city", "locality", "state", "applied_festival_calendar")
    @classmethod
    def _non_empty(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("Field must not be empty")
        return v.strip()


class CatalogItem(BaseModel):
    model_config = STRICT_CONFIG

    name: str
    material: str
    category: str

    @field_validator("name", "material", "category")
    @classmethod
    def _non_empty(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("Field must not be empty")
        return v.strip()


class TargetAudience(BaseModel):
    model_config = STRICT_CONFIG

    demographics: str
    buying_preferences: str

    @field_validator("demographics", "buying_preferences")
    @classmethod
    def _non_empty(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("Field must not be empty")
        return v.strip()


class SeasonalDiscount(BaseModel):
    model_config = STRICT_CONFIG

    season: str
    label: str
    offer_value: str

    @field_validator("season", "label", "offer_value")
    @classmethod
    def _non_empty(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("Field must not be empty")
        return v.strip()


class BrandColors(BaseModel):
    model_config = STRICT_CONFIG

    primary_hex: str
    secondary_hex: str
    accent_hex: str

    @field_validator("primary_hex", "secondary_hex", "accent_hex")
    @classmethod
    def _validate_hex(cls, v: str) -> str:
        if not HEX_COLOR_REGEX.fullmatch(v):
            raise ValueError(f"Invalid hex color {v!r}; expected #RRGGBB")
        return v.upper()


class LogoVaultInfo(BaseModel):
    model_config = STRICT_CONFIG

    dark_path: Optional[str] = None
    light_path: Optional[str] = None
    icon_path: Optional[str] = None
    is_auto_monogram: bool = False


class PosterDisplayPermissions(BaseModel):
    """Per-field privacy controls separating Admin DB records from poster/public display."""

    model_config = STRICT_CONFIG

    show_business_name_on_poster: bool = True
    show_address_on_poster: bool = False
    show_whatsapp_on_poster: bool = True
    show_instagram_on_poster: bool = True
    show_offer_on_poster: bool = True


class ClientDisplayPermissionsUpdate(BaseModel):
    """Admin-only update payload for client contact details & poster display permissions."""

    model_config = STRICT_CONFIG

    business_name: Optional[str] = None
    physical_address: Optional[str] = None
    whatsapp_number: Optional[str] = None
    instagram: Optional[str] = None
    offer_headline: Optional[str] = None
    offer_value: Optional[str] = None
    poster_display_permissions: PosterDisplayPermissions

    @field_validator("whatsapp_number")
    @classmethod
    def _validate_optional_whatsapp(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        normalized = v.replace(" ", "").replace("-", "").strip()
        if not normalized:
            return ""
        if not WHATSAPP_REGEX.fullmatch(normalized):
            raise ValueError(
                f"Invalid whatsapp_number {v!r}; expected 10-15 digits (optional leading +)"
            )
        return normalized


class ClientProfileMeta(BaseModel):
    """Canonical one-time client profile & offer contract."""

    model_config = STRICT_CONFIG

    # Business & Contact Details (address/whatsapp/instagram optional for online-only sellers)
    client_id: str
    business_name: str
    slug: str
    physical_address: str = ""
    whatsapp_number: str = ""
    instagram: str = ""
    operator_location: str
    target_market: TargetMarket

    # Product Catalog & Categorization
    business_category: str
    product_types: list[str]
    catalog_items: list[CatalogItem]

    # Target Audience Profile
    target_audience: TargetAudience

    # Promotional & Offer Rules
    offer_type: OfferType
    offer_headline: str
    offer_value: str
    seasonal_discounts: list[SeasonalDiscount]

    # Brand Assets
    brand_colors: Optional[BrandColors] = None
    logo_vault: Optional[LogoVaultInfo] = None

    # Privacy & Display Permissions (safe defaults keep legacy meta.json compatible)
    poster_display_permissions: PosterDisplayPermissions = Field(
        default_factory=PosterDisplayPermissions
    )

    @field_validator("client_id")
    @classmethod
    def _validate_client_id(cls, v: str) -> str:
        if not CLIENT_ID_REGEX.fullmatch(v):
            raise ValueError(
                f"Invalid client_id {v!r}; only letters, digits, and hyphens allowed"
            )
        return v

    @field_validator("slug")
    @classmethod
    def _validate_slug(cls, v: str) -> str:
        if not SLUG_REGEX.fullmatch(v):
            raise ValueError(
                f"Invalid slug {v!r}; use lowercase alphanumeric words separated by hyphens"
            )
        return v

    @field_validator("whatsapp_number")
    @classmethod
    def _validate_whatsapp(cls, v: str) -> str:
        normalized = v.replace(" ", "").replace("-", "").strip()
        if not normalized:
            return ""
        if not WHATSAPP_REGEX.fullmatch(normalized):
            raise ValueError(
                f"Invalid whatsapp_number {v!r}; expected 10-15 digits (optional leading +)"
            )
        return normalized

    @field_validator("physical_address", "instagram")
    @classmethod
    def _strip_optional(cls, v: str) -> str:
        return v.strip()

    @field_validator(
        "business_name",
        "operator_location",
        "business_category",
        "offer_headline",
        "offer_value",
    )
    @classmethod
    def _non_empty(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("Field must not be empty")
        return v.strip()

    @field_validator("product_types")
    @classmethod
    def _validate_product_types(cls, v: list[str]) -> list[str]:
        if not v:
            raise ValueError("product_types must contain at least one item")
        cleaned = [item.strip() for item in v if item.strip()]
        if not cleaned:
            raise ValueError("product_types must contain non-empty strings")
        return cleaned


# ---------------------------------------------------------------------------
# Sprint 2: Auto Photo Quality Check, 6-Item Prep & Cutout Edge Refinement
# ---------------------------------------------------------------------------

PREP_FIX_KEYS = (
    "enhance_image",
    "remove_blur",
    "upscale",
    "relight",
    "add_glow",
    "remove_background",
)


class PhotoQualityReport(BaseModel):
    """OpenCV/NumPy automated quality assessment for a single client product photo."""

    model_config = STRICT_CONFIG

    filename: str
    width: int = Field(ge=1)
    height: int = Field(ge=1)
    blur_score: float = Field(ge=0.0)
    exposure_mean: float = Field(ge=0.0, le=255.0)
    noise_score: float = Field(ge=0.0)
    is_blurry: bool
    is_dark: bool
    is_noisy: bool
    is_low_res: bool
    recommended_fixes: dict[str, bool]

    @field_validator("recommended_fixes")
    @classmethod
    def _validate_fix_keys(cls, v: dict[str, bool]) -> dict[str, bool]:
        if set(v.keys()) != set(PREP_FIX_KEYS):
            raise ValueError(
                f"recommended_fixes must contain exact keys {list(PREP_FIX_KEYS)}"
            )
        return v


class ImagePrepOptions(BaseModel):
    """Universal 6-item image preparation checkboxes and associated slider controls."""

    model_config = STRICT_CONFIG

    # 6 Universal Checkboxes
    enhance_image: bool = True
    remove_blur: bool = False
    upscale: bool = False
    relight: bool = False
    add_glow: bool = False
    remove_background: bool = True

    # Associated Slider Values
    glow_intensity: int = Field(default=35, ge=0, le=100)
    relight_strength: int = Field(default=40, ge=0, le=100)
    sharpen_strength: int = Field(default=45, ge=0, le=100)
    edge_feather_radius: float = Field(default=1.5, ge=0.0, le=10.0)
    bg_threshold_sensitivity: int = Field(default=45, ge=0, le=100)

    def effective_slider_values(self) -> dict[str, Any]:
        """Return slider values with disabled checkboxes strictly neutralized."""
        return {
            "glow_intensity": self.glow_intensity if self.add_glow else 0,
            "relight_strength": self.relight_strength if self.relight else 0,
            "sharpen_strength": self.sharpen_strength if self.remove_blur else 0,
            "edge_feather_radius": self.edge_feather_radius if self.remove_background else 0.0,
            "bg_threshold_sensitivity": (
                self.bg_threshold_sensitivity if self.remove_background else 0
            ),
        }


class CutoutRefineOptions(BaseModel):
    """Real-time edge refinement controls for transparent RGBA cutouts."""

    model_config = STRICT_CONFIG

    bg_threshold_sensitivity: int = Field(default=45, ge=0, le=100)
    edge_feather_radius: float = Field(default=1.5, ge=0.0, le=10.0)


# ---------------------------------------------------------------------------
# Sprint 3: Multi-City Calendar, 5-Step Wizard & Editable Master Prompt
# ---------------------------------------------------------------------------

PostCategory = Literal[
    "product_spotlight",
    "new_arrival",
    "sale_offer_combo",
    "festival_greeting",
    "event_milestone",
    "customer_love",
    "quick_tip",
    "store_visit_booking",
]

TargetGender = Literal["Female", "Male", "Unisex / All", "Kids"]

TargetAgeBracket = Literal[
    "Kids (0-12)",
    "Teens (13-17)",
    "Young Adults (18-23)",
    "Adults (24-34)",
    "Mature Adults (35-54)",
    "Seniors (55+)",
]

SUB_WIZARD_REQUIRED_KEYS: dict[str, tuple[str, ...]] = {
    "product_spotlight": ("surface_stand_style", "lighting_mood", "framing_view"),
    "new_arrival": ("collection_name", "launch_hook", "stock_tag"),
    "sale_offer_combo": ("discount_amount", "offer_badge_style", "urgency_line"),
    "festival_greeting": ("festival_name", "cultural_mood", "festive_props"),
    "event_milestone": ("milestone_title", "milestone_metric", "celebration_style"),
    "customer_love": ("review_quote", "customer_label", "trust_badge"),
    "quick_tip": ("tip_title", "styling_or_care_tip", "save_share_hook"),
    "store_visit_booking": ("visit_cta", "booking_slot_note", "whatsapp_prompt"),
}


class PreProductionPlan(BaseModel):
    """Validated 5-Step Pre-Production Plan for a single poster calendar slot."""

    model_config = STRICT_CONFIG

    # Step 1: Product & Shots (Strict 1-to-3 Product-Per-Poster Rule)
    product_name: str
    product_type: str
    product_material: str
    selected_shots: list[str] = Field(min_length=1, max_length=3)

    # Step 2: Target Gender
    target_genders: list[TargetGender] = Field(min_length=1)

    # Step 3: Non-Overlapping Age Brackets + Senior Readability
    target_age_brackets: list[TargetAgeBracket] = Field(min_length=1)
    senior_readability_mode: bool = False

    # Step 4: Post Category
    post_type: PostCategory

    # Step 5: Mini Sub-Wizard Parameters
    sub_wizard_params: dict[str, str]

    # Execution & Scheduling Metadata
    automation_mode: Literal["hands_free", "designer_wizard"] = "hands_free"
    target_city: str
    scheduled_date: str
    is_festival_slot: bool = False

    # Visible Editable Master Prompt & Locked Negative Guardrail
    master_prompt: str = ""
    negative_prompt: str = ""

    # Multi-Platform Aspect Ratios
    aspect_ratios: list[str] = Field(
        default_factory=lambda: ["4:5", "9:16", "1:1"]
    )

    @field_validator("product_name", "product_type", "product_material", "target_city", "scheduled_date")
    @classmethod
    def _non_empty_str(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("Field must not be empty")
        return v.strip()

    @field_validator("selected_shots")
    @classmethod
    def _validate_shot_bounds(cls, v: list[str]) -> list[str]:
        cleaned = [s.strip() for s in v if s.strip()]
        if len(cleaned) < 1 or len(cleaned) > 3:
            raise ValueError(
                "Strict 1-to-3 Product-Per-Poster Rule: selected_shots must contain 1 to 3 shots"
            )
        return cleaned

    @model_validator(mode="after")
    def _enforce_senior_mode_and_sub_wizard(self) -> PreProductionPlan:
        # Automatically enable Senior Readability Mode when Seniors (55+) is selected
        if "Seniors (55+)" in self.target_age_brackets:
            self.senior_readability_mode = True

        # Validate required keys for the selected category's mini sub-wizard
        required_keys = SUB_WIZARD_REQUIRED_KEYS[self.post_type]
        missing = [k for k in required_keys if not self.sub_wizard_params.get(k, "").strip()]
        if missing:
            raise ValueError(
                f"Sub-wizard for post_type {self.post_type!r} missing required fields: {missing}"
            )
        return self


class CalendarGenerateRequest(BaseModel):
    model_config = STRICT_CONFIG

    target_city: str
    start_date: str
    plan_duration: Literal["30_days", "12_months"] = "30_days"
    posts_per_month: Literal[8, 12] = 8


class AutofillSlotRequest(BaseModel):
    model_config = STRICT_CONFIG

    slot_id: str


# ---------------------------------------------------------------------------
# Sprint 4: Stage 3 Photography Production Blueprint & Scene Kits
# ---------------------------------------------------------------------------

CameraAngleId = Literal[
    "eye_level_straight_on",
    "slight_high_angle",
    "top_down_flat_lay",
    "hero_low_angle",
    "three_quarter_side_view",
    "close_full_frame_view",
]

CameraFocusMode = Literal["shallow_dof_blur", "sharp_full_focus"]


class PropPlacement(BaseModel):
    """Exact spatial placement rule for a scene prop."""

    model_config = STRICT_CONFIG

    prop_name: str
    depth: Literal["behind", "beside", "overlapping"]
    anchor: Literal["top", "bottom", "left", "right"]
    is_custom_override: bool = False

    @field_validator("prop_name")
    @classmethod
    def _non_empty_prop(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("prop_name must not be empty")
        return v.strip()


class SceneLayersSpec(BaseModel):
    """4-layer scene construction with exact prop placements."""

    model_config = STRICT_CONFIG

    surface: str
    subject_shot: str
    background: str
    foreground: str
    prop_placements: list[PropPlacement] = Field(default_factory=list)

    @field_validator("surface", "subject_shot", "background", "foreground")
    @classmethod
    def _non_empty_layer(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("Scene layer field must not be empty")
        return v.strip()


class PhotographyProductionSpec(BaseModel):
    """Frozen Stage 3 photography setup for a single content calendar slot."""

    model_config = STRICT_CONFIG

    slot_id: int | str
    product_family: str
    environment: Literal["indoor", "outdoor"]
    lighting_style_id: int = Field(ge=1, le=16)
    lighting_style_name: str
    camera_angle: CameraAngleId
    camera_focus: CameraFocusMode = "shallow_dof_blur"

    # Locked unbreakable camera rules
    enforce_100_percent_visibility: Literal[True] = True
    enforce_props_never_cover_product: Literal[True] = True

    scene_layers: SceneLayersSpec
    kit_source: Literal["frozen_kit", "auto_generated_kit", "designer_override"]
    automation_mode: Literal["hands_free", "designer_override"] = "hands_free"
    compiled_photography_prompt: str = ""
    updated_master_prompt: str = ""

    @field_validator("product_family", "lighting_style_name")
    @classmethod
    def _non_empty_field(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("Field must not be empty")
        return v.strip()


# ---------------------------------------------------------------------------
# Sprint 5: Visual Scene Gallery, Live Camera Sliders & Hybrid Shadows
# ---------------------------------------------------------------------------

LensType = Literal[
    "24mm_wide",
    "35mm_editorial",
    "50mm_natural",
    "85mm_portrait",
    "105mm_macro",
]


class CameraSliders(BaseModel):
    """6 virtual camera sliders strictly bounded -100 to +100, plus lens and angle."""

    model_config = STRICT_CONFIG

    zoom: int = Field(default=0, ge=-100, le=100)
    pan_x: int = Field(default=0, ge=-100, le=100)
    pan_y: int = Field(default=0, ge=-100, le=100)
    rotation_tilt: int = Field(default=0, ge=-100, le=100)
    aperture_dof: int = Field(default=25, ge=-100, le=100)
    lighting_direction: int = Field(default=0, ge=-100, le=100)

    lens_type: LensType = "50mm_natural"
    camera_angle: CameraAngleId = "slight_high_angle"


class ShadowConfig(BaseModel):
    """Hybrid Grounding Engine configuration (Programmatic AO vs AI Shadow Upgrade)."""

    model_config = STRICT_CONFIG

    mode: Literal["programmatic_ao", "ai_shadow_upgrade"] = "programmatic_ao"
    grounding_intensity: int = Field(default=70, ge=0, le=100)
    contact_opacity: int = Field(default=75, ge=0, le=100)
    ambient_spread: int = Field(default=60, ge=0, le=100)
    surface_reflection: int = Field(default=25, ge=0, le=100)


class CameraStudioSpec(BaseModel):
    """Full Live Camera Studio spec persisted per calendar slot."""

    model_config = STRICT_CONFIG

    slot_id: int | str
    selected_preset_id: str
    color_mood: str
    background_prompt: str
    foreground_prompt: str
    headline_draft: str
    caption_draft: str
    selected_candidate_id: Optional[str] = None
    camera: CameraSliders = Field(default_factory=CameraSliders)
    shadow: ShadowConfig = Field(default_factory=ShadowConfig)
    commit_count: int = Field(default=0, ge=0)

    @field_validator(
        "selected_preset_id",
        "color_mood",
        "background_prompt",
        "foreground_prompt",
        "headline_draft",
        "caption_draft",
    )
    @classmethod
    def _non_empty_text(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("Field must not be empty")
        return v.strip()


class NodeDiceRefreshRequest(BaseModel):
    model_config = STRICT_CONFIG

    slot_id: int | str
    node_type: Literal["headline", "caption", "background"]
    current_value: str
    seed_offset: int = 0


class CandidateGenerateRequest(BaseModel):
    model_config = STRICT_CONFIG

    slot_id: int | str
    preset_id: str
    color_mood: str
    background_prompt: str
    count: int = Field(default=3, ge=2, le=3)


# ---------------------------------------------------------------------------
# Sprint 6: Stage 4 Graphic Design Studio (10 Layouts, 5 Moods, 80 Palettes)
# ---------------------------------------------------------------------------

SCRIPT_FONTS = {
    "Great Vibes",
    "Dancing Script",
    "Satisfy",
    "Pacifico",
    "Allura",
    "Alex Brush",
}

AspectRatioId = Literal["4:5", "9:16", "1:1"]


class ColorLayerControl(BaseModel):
    """Single micro-color layer with optional gradient, direction, and opacity."""

    model_config = STRICT_CONFIG

    hex_color: str
    gradient_hex: Optional[str] = None
    gradient_direction: int = Field(default=180, ge=0, le=360)
    opacity: int = Field(default=100, ge=0, le=100)

    @field_validator("hex_color")
    @classmethod
    def _validate_primary_hex(cls, v: str) -> str:
        if not HEX_COLOR_REGEX.fullmatch(v):
            raise ValueError(f"Invalid hex color {v!r}; expected #RRGGBB")
        return v.upper()

    @field_validator("gradient_hex")
    @classmethod
    def _validate_grad_hex(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        if not HEX_COLOR_REGEX.fullmatch(v):
            raise ValueError(f"Invalid gradient_hex {v!r}; expected #RRGGBB")
        return v.upper()


class SevenLayerPalette(BaseModel):
    """80-Palette Color Engine contract controlling all 7 micro-color layers."""

    model_config = STRICT_CONFIG

    palette_key: str
    post_type: PostCategory
    mood_id: str
    mood_name: str
    brand_anchor_locked: bool = True
    festival_shift_applied: bool = False

    main_backdrop: ColorLayerControl
    card_surface: ColorLayerControl
    brand_anchor: ColorLayerControl
    offer_highlight: ColorLayerControl
    headline_ink: ColorLayerControl
    body_ink: ColorLayerControl
    border_glow_tint: ColorLayerControl


class FontPairSpec(BaseModel):
    """5-Mood Font System enforcing max 2 fonts & script restrictions."""

    model_config = STRICT_CONFIG

    headline_mood: str
    headline_font: str
    body_font: str
    accent_script_tag: Optional[str] = None
    senior_readability_active: bool = False

    @field_validator("body_font")
    @classmethod
    def _body_never_script(cls, v: str) -> str:
        if v in SCRIPT_FONTS:
            raise ValueError(
                f"Font Safety Rule 1: body_font {v!r} cannot be a calligraphic script font"
            )
        return v

    @field_validator("accent_script_tag")
    @classmethod
    def _accent_short_only(cls, v: Optional[str]) -> Optional[str]:
        if v is None or not v.strip():
            return None
        if "\n" in v or len(v.split()) > 3:
            raise ValueError(
                "Calligraphic script accent tags are restricted to 1-3 words on a single line"
            )
        return v.strip()


class LayerToggles(BaseModel):
    """Granular On/Off toggles for poster overlay layers."""

    model_config = STRICT_CONFIG

    show_headline: bool = True
    show_offer_badge: bool = True
    show_logo: bool = True
    show_whatsapp_footer: bool = True


class LogoBoxSpec(BaseModel):
    """Locked fixed logo sizing (110x110 px on 4:5; ~10% canvas width on 9:16 & 1:1)."""

    model_config = STRICT_CONFIG

    locked_size_px: int = Field(default=110, ge=40, le=260)
    designer_size_override: bool = False
    custom_size_px: Optional[int] = Field(default=None, ge=40, le=260)

    def effective_size_for_4x5(self) -> int:
        if self.designer_size_override and self.custom_size_px is not None:
            return self.custom_size_px
        return 110


class DesignStudioSpec(BaseModel):
    """Complete Stage 4 Graphic Design specification for a poster slot."""

    model_config = STRICT_CONFIG

    slot_id: int | str
    layout_id: str
    aspect_ratios: list[AspectRatioId] = Field(
        default_factory=lambda: ["4:5", "9:16", "1:1"]
    )
    layer_toggles: LayerToggles = Field(default_factory=LayerToggles)
    logo_spec: LogoBoxSpec = Field(default_factory=LogoBoxSpec)
    font_pair: FontPairSpec
    palette: SevenLayerPalette
    headline_text: str
    subtext: str
    offer_badge_text: str
    whatsapp_footer_text: str
    automation_mode: Literal["hands_free", "designer_mode"] = "hands_free"

    @model_validator(mode="after")
    def _validate_script_headline_length(self) -> DesignStudioSpec:
        if self.font_pair.headline_font in SCRIPT_FONTS:
            if "\n" in self.headline_text or len(self.headline_text.split()) > 4:
                raise ValueError(
                    "Calligraphic script headline_font cannot be used for multi-line or long (>4 words) headlines"
                )
        return self


# ---------------------------------------------------------------------------
# Sprint 7: 30-Style Badge Engine, Micro-Controls & Branching History
# ---------------------------------------------------------------------------


class BadgeMicroStyle(BaseModel):
    """Canva-grade micro-level styling controls for badges and shapes."""

    model_config = STRICT_CONFIG

    fill_style: Literal["solid", "two_tone_gradient", "metallic_foil", "frosted_glass"] = "solid"
    primary_fill_hex: str = "#D4AF37"
    secondary_fill_hex: Optional[str] = "#F59E0B"
    stroke_weight_px: int = Field(default=2, ge=0, le=12)
    stroke_hex: str = "#FFFFFF"
    corner_radius_px: int = Field(default=18, ge=0, le=60)
    tilt_angle_deg: float = Field(default=0.0, ge=-45.0, le=45.0)
    scale_factor: float = Field(default=1.0, ge=0.5, le=1.8)
    shadow_strength: int = Field(default=45, ge=0, le=100)
    shadow_dispersion: int = Field(default=10, ge=0, le=40)
    outer_glow_intensity: int = Field(default=0, ge=0, le=100)
    outer_glow_hex: str = "#F59E0B"
    opacity: int = Field(default=95, ge=0, le=100)


class TypographyMicroStyle(BaseModel):
    """Canva-grade micro-level typography controls."""

    model_config = STRICT_CONFIG

    letter_spacing_px: float = Field(default=0.0, ge=-4.0, le=16.0)
    line_height_ratio: float = Field(default=1.2, ge=0.9, le=2.2)
    curved_arc_deg: float = Field(default=0.0, ge=-90.0, le=90.0)
    alignment: Literal["left", "center", "right"] = "center"
    outline_stroke_px: int = Field(default=0, ge=0, le=8)
    outline_stroke_hex: str = "#000000"
    contact_shadow: bool = True
    foil_finish: Literal["none", "gold_foil", "silver_foil"] = "none"
    bg_box_highlight: bool = False
    bg_box_hex: Optional[str] = None


class CanvasLayerObject(BaseModel):
    """Independent selectable & reorderable canvas layer object."""

    model_config = STRICT_CONFIG

    layer_id: str
    layer_type: Literal[
        "headline",
        "subtext",
        "badge",
        "shape",
        "contact_footer",
        "decorative_tag",
        "accent_line",
        "icon",
    ]
    label: str
    visible: bool = True
    z_index: int = Field(default=10, ge=1, le=100)
    x_pct: float = Field(default=50.0, ge=0.0, le=100.0)
    y_pct: float = Field(default=50.0, ge=0.0, le=100.0)
    text_content: Optional[str] = None
    badge_style_id: Optional[str] = None
    badge_micro: Optional[BadgeMicroStyle] = None
    typography_micro: Optional[TypographyMicroStyle] = None


class BadgeStudioSpec(BaseModel):
    """Stage 4 Part 2 specification combining 30-style badge engine, micro-controls & layers."""

    model_config = STRICT_CONFIG

    slot_id: int | str
    automation_mode: Literal["hands_free", "designer_mode"] = "hands_free"
    selected_badge_id: Optional[str] = "scalloped_gold_stamp"
    badge_visible: bool = True
    replaces_layout_default_badge: bool = True
    badge_micro: BadgeMicroStyle = Field(default_factory=BadgeMicroStyle)
    headline_typography: TypographyMicroStyle = Field(default_factory=TypographyMicroStyle)
    subtext_typography: TypographyMicroStyle = Field(default_factory=TypographyMicroStyle)
    layers: list[CanvasLayerObject] = Field(default_factory=list)
    logo_locked: bool = True
    parent_snapshot_id: Optional[str] = None
    branch_name: str = "main"


class HistorySnapshotRecord(BaseModel):
    """Non-destructive branching history snapshot record."""

    model_config = STRICT_CONFIG

    snapshot_id: str
    parent_snapshot_id: Optional[str] = None
    client_id: str
    slot_id: int | str
    label: str
    branch_name: str
    render_path_4x5: str
    spec_json: dict[str, Any]
    created_at: str


# ---------------------------------------------------------------------------
# Sprint 8: 144-Post Annual Library, Admin Bank & Global Uniqueness Gate
# ---------------------------------------------------------------------------

VisualLayerKey = Literal[
    "background_canvas",
    "foreground_elements",
    "color_palette_balance",
    "typographic_grid_layout",
    "directional_lighting",
]


class AdminBankAssetCreate(BaseModel):
    """Expandable Admin Asset Bank submission."""

    model_config = STRICT_CONFIG

    asset_type: Literal["palette", "texture_overlay", "border_geometry", "layout_frame"]
    name: str
    category_tag: str
    config_json: dict[str, Any] = Field(default_factory=dict)

    @field_validator("name", "category_tag")
    @classmethod
    def _non_empty_bank_field(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("Field must not be empty")
        return v.strip()


class LayerSimilarityBreakdown(BaseModel):
    """Per-layer visual similarity scores (0.0 to 100.0%)."""

    model_config = STRICT_CONFIG

    background_canvas: float = Field(ge=0.0, le=100.0)
    foreground_elements: float = Field(ge=0.0, le=100.0)
    color_palette_balance: float = Field(ge=0.0, le=100.0)
    typographic_grid_layout: float = Field(ge=0.0, le=100.0)
    directional_lighting: float = Field(ge=0.0, le=100.0)


class UniquenessScanResult(BaseModel):
    """Traffic-light uniqueness audit result against the Global Visual Vault."""

    model_config = STRICT_CONFIG

    slot_id: int | str
    client_id: str
    overall_similarity_pct: float = Field(ge=0.0, le=100.0)
    zone: Literal["GREEN", "YELLOW", "RED"]
    verdict_label: Literal["Certified Pass", "Similarity Warning", "Auto-Reject"]
    vault_was_empty: bool = False
    matched_client_id: Optional[str] = None
    matched_vault_id: Optional[str] = None
    matched_city: Optional[str] = None
    layer_scores: LayerSimilarityBreakdown
    colliding_layer: Optional[VisualLayerKey] = None
    warning_message: Optional[str] = None
    delivery_blocked: bool = False
    auto_rebuild_attempts: int = Field(default=0, ge=0, le=5)
    human_designer_alert: bool = False


class AutoRebuildRequest(BaseModel):
    """Hands-free rebuild request strictly capped at max 5 attempts."""

    model_config = STRICT_CONFIG

    slot_id: int | str
    max_attempts: int = Field(default=5, ge=1, le=5)


class DesignerLayerSwapRequest(BaseModel):
    """Designer intervention swapping only a single colliding visual layer."""

    model_config = STRICT_CONFIG

    slot_id: int | str
    target_layer: VisualLayerKey
    override_value: Optional[str] = None


# ---------------------------------------------------------------------------
# Sprint 9: Multi-Language Copywriting, UTF-8 ZIP Export & Delivery Routing
# ---------------------------------------------------------------------------

CaptionLanguageTone = Literal["english", "hinglish", "marathi_english"]


class SmartOfferSuggestionsResponse(BaseModel):
    model_config = STRICT_CONFIG

    client_id: str
    category: str
    used_fallback: bool
    offers: list[str]


class CaptionGenerateRequest(BaseModel):
    model_config = STRICT_CONFIG

    slot_id: int | str
    language_tone: CaptionLanguageTone = "english"
    include_emojis: bool = True
    target_city_override: Optional[str] = None


class CaptionGenerateResponse(BaseModel):
    model_config = STRICT_CONFIG

    slot_id: int | str
    resolved_city: str
    language_tone: CaptionLanguageTone
    include_emojis: bool
    hidden_headline_preserved: bool
    preserved_headline_text: Optional[str] = None
    caption_body: str
    whatsapp_cta: str
    hashtags: list[str]
    full_text: str
    copy_engine: str = "deterministic_local"


class ExportPackRequest(BaseModel):
    model_config = STRICT_CONFIG

    slot_ids: Optional[list[int | str]] = None
    include_1x1: bool = True
    approved_captions: dict[str, str] = Field(default_factory=dict)
    delivery_mode: Literal["approval_portal", "direct_auto_publish", "zip_only"] = "approval_portal"


class ExportPackResult(BaseModel):
    model_config = STRICT_CONFIG

    export_id: str
    client_id: str
    zip_path: str
    included_files: list[str]
    utf8_verified: bool
    aspect_counts: dict[str, int]
    delivery_mode: str
    approval_portal_url: Optional[str] = None
    approval_token: Optional[str] = None
    auto_publish_status: Optional[str] = None
    created_at: str


class ClientApprovalAction(BaseModel):
    model_config = STRICT_CONFIG

    decision: Literal["approved", "changes_requested"]
    client_note: Optional[str] = None


# ---------------------------------------------------------------------------
# Sprint 10: RBAC Security, Client Ledger CRM, Vendor Pages & 45s Video
# ---------------------------------------------------------------------------

PlanType = Literal[
    "monthly_900",
    "yearly_9000_96posts",
    "yearly_9000_144posts",
    "directory_only_499",
    "creative_pack_2500",
]

PaymentStatus = Literal["PAID", "PENDING_RENEWAL", "GRACE_PERIOD", "EXPIRED"]
BatchState = Literal["WAITING_FOR_CLIENT_SHOTS", "READY_FOR_SHOOT", "IN_DESIGN", "DISPATCHED"]
WebpageStatus = Literal["PUBLISHED", "DRAFT_EXPIRED"]


class LoginRequest(BaseModel):
    model_config = STRICT_CONFIG

    username: str
    password: str


class PasswordChangeRequest(BaseModel):
    model_config = STRICT_CONFIG

    current_password: str
    new_password: str = Field(min_length=8)


class ClientLedgerCreate(BaseModel):
    model_config = STRICT_CONFIG

    client_id: str
    business_name: str
    slug: str
    locality: str
    target_city: str
    primary_whatsapp: str
    business_category: str
    plan_type: PlanType = "monthly_900"
    cycle_start_date: Optional[str] = None
    quota_total: Optional[int] = None


class ClientLedgerEntry(BaseModel):
    model_config = STRICT_CONFIG

    client_id: str
    business_name: str
    slug: str
    locality: str
    target_city: str
    primary_whatsapp: str
    business_category: str
    plan_type: PlanType
    cycle_start_date: str
    cycle_end_date: str
    payment_status: PaymentStatus
    quota_total: int
    quota_delivered: int
    quota_pending: int
    current_batch_state: BatchState
    last_partial_delivery_at: Optional[str] = None
    grace_period_started_at: Optional[str] = None
    webpage_status: WebpageStatus
    status_badge: Literal["YELLOW", "GREEN", "RED", "GREY"] = "YELLOW"


class PaymentReceiptRequest(BaseModel):
    model_config = STRICT_CONFIG

    client_id: str
    payment_date: Optional[str] = None


class WhatsAppAlertLog(BaseModel):
    model_config = STRICT_CONFIG

    notification_id: str
    client_id: str
    to_whatsapp: str
    template_key: str
    message_en: str
    message_hi: str
    delivery_status: str
    created_at: str


class VendorWebpageSpec(BaseModel):
    model_config = STRICT_CONFIG

    slug: str
    client_id: str
    business_name: str
    locality: str
    target_city: str
    whatsapp_number: str = ""
    instagram: str = ""
    physical_address: str = ""
    business_category: str
    offer_headline: str
    products: list[str] = Field(default_factory=list)
    youtube_embed_url: Optional[str] = None
    primary_hex: str = "#1E3A8A"
    poster_display_permissions: Optional[PosterDisplayPermissions] = None


class StoreVideoProjectCreate(BaseModel):
    model_config = STRICT_CONFIG

    client_id: str
    business_name: str
    locality: str
    offer_text: str
    usp_text: str
