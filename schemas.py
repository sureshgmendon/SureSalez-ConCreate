"""Strict Pydantic v2 data contracts for SureSalez Poster Studio v2."""

from __future__ import annotations

import re
from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, field_validator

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
