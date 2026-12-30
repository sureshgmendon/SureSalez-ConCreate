"""Strict Pydantic v2 data contracts for SureSalez Poster Studio v2."""

from __future__ import annotations

import re
from typing import Any, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator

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


class ClientProfileMeta(BaseModel):
    """Canonical one-time client profile & offer contract."""

    model_config = STRICT_CONFIG

    # Business & Contact Details
    client_id: str
    business_name: str
    slug: str
    physical_address: str
    whatsapp_number: str
    instagram: str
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
        normalized = v.replace(" ", "").replace("-", "")
        if not WHATSAPP_REGEX.fullmatch(normalized):
            raise ValueError(
                f"Invalid whatsapp_number {v!r}; expected 10-15 digits (optional leading +)"
            )
        return normalized

    @field_validator(
        "business_name",
        "physical_address",
        "instagram",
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
