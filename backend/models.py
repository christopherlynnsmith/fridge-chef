"""Pydantic models and domain exceptions for Fridge Chef."""

from dataclasses import dataclass
from typing import Optional

from pydantic import BaseModel, Field


class UnreadableFridgeError(ValueError):
    """Raised when the model cannot identify usable food in the user's input."""


@dataclass(frozen=True)
class ValidatedInput:
    """Normalized and validated fridge submission."""

    text: Optional[str] = None
    image_bytes: Optional[bytes] = None
    content_type: Optional[str] = None


class RecipeResponse(BaseModel):
    """Structured recipe returned by POST /api/recipe."""

    title: str = Field(..., min_length=2, max_length=120)
    prepTime: str = Field(..., min_length=2, max_length=40)
    servings: int = Field(..., ge=1, le=12)
    auditNote: str = Field(..., min_length=10, max_length=400)
    fridgeIngredients: list[str] = Field(..., min_length=1)
    pantryIngredients: list[str] = Field(default_factory=list)
    steps: list[str] = Field(..., min_length=1)
    imagePrompt: str = Field(..., min_length=10, max_length=400)


class DishImageRequest(BaseModel):
    """Request body for POST /api/dish-image."""

    imagePrompt: str = Field(..., min_length=5, max_length=400)
    title: str = Field(..., min_length=2, max_length=120)


class DishImageResponse(BaseModel):
    """Response body for POST /api/dish-image."""

    imageDataUrl: str
    altText: str
