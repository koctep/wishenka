"""Pydantic v2 schemas and DTOs for item preview, creation, and update."""

from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from wishenka.currency import DEFAULT_CURRENCY
from wishenka.items.marketplaces import MarketplaceRegistry, MiraviaRule
from wishenka.items.models import InputType, ItemPriority


def _create_currency_default(data: dict[str, Any]) -> str | None:
    """Retain the legacy default except when a Miravia currency is unknown."""
    link = data.get("link")
    if isinstance(link, str) and isinstance(MarketplaceRegistry.get_rule(link), MiraviaRule):
        return None
    return DEFAULT_CURRENCY


class ItemPreviewDTO(BaseModel):
    """Rich or fallback preview extracted from user input."""

    model_config = ConfigDict(frozen=True)

    input_type: InputType = InputType.PLAIN_TEXT
    url: str | None = None
    title: str | None = None
    description: str | None = None
    image_url: str | None = None
    price: int | float | None = None
    currency: str | None = DEFAULT_CURRENCY
    store_name: str | None = None
    store_icon_url: str | None = None
    is_fallback: bool = False
    fallback_reason: str | None = None


class CreateItemDTO(BaseModel):
    """Payload for creating a wish item with multi-quantity and priority."""

    model_config = ConfigDict(frozen=True)

    title: str = Field(..., min_length=1, max_length=255)
    description: str | None = Field(default=None, max_length=2000)
    link: str | None = Field(default=None, max_length=2048)
    image_url: str | None = Field(default=None, max_length=2048)
    price: int | float | None = Field(default=None, ge=0, le=999_999_999)
    currency: str | None = Field(default_factory=_create_currency_default, max_length=10)
    quantity: int = Field(default=1, ge=1, le=1000)
    priority: ItemPriority = Field(default=ItemPriority.MEDIUM)
    category: str | None = Field(default=None, max_length=50)
    recipient_user_id: int | None = None
    recipient_name: str | None = Field(default=None, max_length=100)

    @model_validator(mode="after")
    def validate_currency_for_price(self) -> "CreateItemDTO":
        """An explicitly absent currency cannot accompany a price."""
        if self.price is not None and not self.currency:
            raise ValueError("Currency is required when price is supplied")
        return self

    @field_validator("title")
    @classmethod
    def validate_title_not_whitespace(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("Title cannot be empty or whitespace only")
        return v


class UpdateItemDTO(BaseModel):
    """Payload for updating wish item attributes with multi-quantity constraints."""

    model_config = ConfigDict(frozen=True)

    title: str | None = Field(default=None, min_length=1, max_length=255)
    description: str | None = Field(default=None, max_length=2000)
    link: str | None = Field(default=None, max_length=2048)
    image_url: str | None = Field(default=None, max_length=2048)
    price: int | float | None = Field(default=None, ge=0, le=999_999_999)
    currency: str | None = Field(default=None, max_length=10)
    quantity: int | None = Field(default=None, ge=1, le=1000)
    priority: ItemPriority | None = None
    category: str | None = Field(default=None, max_length=50)
    recipient_user_id: int | None = None
    recipient_name: str | None = Field(default=None, max_length=100)

    @field_validator("title")
    @classmethod
    def validate_title_not_whitespace(cls, v: str | None) -> str | None:
        if v is not None and not v.strip():
            raise ValueError("Title cannot be empty or whitespace only")
        return v


class ReorderItemsDTO(BaseModel):
    """Payload for updating item display order in a wishlist."""

    model_config = ConfigDict(frozen=True)

    item_ids: list[int] = Field(..., min_length=1)


__all__ = [
    "CreateItemDTO",
    "ItemPreviewDTO",
    "ReorderItemsDTO",
    "UpdateItemDTO",
]
