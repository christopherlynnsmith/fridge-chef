"""Pydantic models, recipe schema, and domain exceptions for Fridge Chef v2."""

from dataclasses import dataclass
from typing import Literal, Optional

from pydantic import BaseModel, Field

RecipeCategory = Literal["breakfast", "lunch", "dinner", "snacks", "desserts"]

VALID_CATEGORIES: tuple[RecipeCategory, ...] = (
    "breakfast",
    "lunch",
    "dinner",
    "snacks",
    "desserts",
)

CATEGORY_LABELS: dict[str, str] = {
    "breakfast": "Breakfast",
    "lunch": "Lunch",
    "dinner": "Dinner",
    "snacks": "Snacks",
    "desserts": "Desserts",
}


class UnreadableFridgeError(ValueError):
    """Raised when the model cannot identify usable food in the user's input."""


@dataclass(frozen=True)
class ValidatedInput:
    """Normalized and validated fridge submission."""

    text: Optional[str] = None
    image_bytes: Optional[bytes] = None
    content_type: Optional[str] = None


class RecipeIngredients(BaseModel):
    """Ingredients split between fridge items and assumed pantry basics."""

    fridge: list[str] = Field(..., min_length=1)
    pantry: list[str] = Field(default_factory=list)


class GeneratedRecipePayload(BaseModel):
    """Structured recipe output parsed directly from Gemini."""

    title: str = Field(..., min_length=2, max_length=120)
    description: str = Field(..., min_length=10, max_length=300)
    category: RecipeCategory
    tags: list[str] = Field(..., min_length=1, max_length=8)
    fridgeIngredients: list[str] = Field(..., min_length=1)
    pantryIngredients: list[str] = Field(default_factory=list)
    instructions: list[str] = Field(..., min_length=1)
    cookingTime: str = Field(..., min_length=2, max_length=40)
    servings: int = Field(..., ge=1, le=12)
    auditNote: str = Field(..., min_length=10, max_length=400)
    imagePrompt: str = Field(..., min_length=10, max_length=400)


class StoredRecipe(BaseModel):
    """Public and admin recipe representation."""

    id: str
    title: str
    description: str
    category: RecipeCategory
    tags: list[str]
    ingredients: RecipeIngredients
    instructions: list[str]
    cookingTime: str
    servings: int
    auditNote: str
    imageName: Optional[str] = None
    imageUrl: Optional[str] = None
    imagePrompt: str
    createdAt: str


class AdminLoginRequest(BaseModel):
    """Request body for POST /api/admin/login."""

    username: str
    password: str


class AdminAuthResponse(BaseModel):
    """Response body for admin auth status endpoints."""

    authenticated: bool
    username: Optional[str] = None


class BulkDeleteRequest(BaseModel):
    """Request body for POST /api/admin/recipes/bulk-delete."""

    ids: list[str] = Field(..., min_length=1, max_length=100)


class BulkDeleteResponse(BaseModel):
    """Response body for POST /api/admin/recipes/bulk-delete."""

    deletedIds: list[str]
    imagesDeleted: int
    notFoundIds: list[str]


class DishImageRequest(BaseModel):
    """Request body for POST /api/dish-image."""

    recipeId: Optional[str] = None
    imagePrompt: str = Field(..., min_length=5, max_length=400)
    title: str = Field(..., min_length=2, max_length=120)


class DishImageResponse(BaseModel):
    """Response body for POST /api/dish-image."""

    imageName: Optional[str] = None
    imageUrl: Optional[str] = None
    imageDataUrl: str
    altText: str


class RecipeListResponse(BaseModel):
    """Response body for GET /api/recipes."""

    recipes: list[StoredRecipe]
    total: int


class CategorySummary(BaseModel):
    """Single category entry with recipe count."""

    name: RecipeCategory
    label: str
    count: int


class CategoriesResponse(BaseModel):
    """Response body for GET /api/categories."""

    categories: list[CategorySummary]


class TagCount(BaseModel):
    """Single tag word frequency entry for the Word Cloud."""

    tag: str
    count: int


class TagsResponse(BaseModel):
    """Response body for GET /api/tags."""

    tags: list[TagCount]


class DeleteRecipeResponse(BaseModel):
    """Response body for DELETE /api/recipes/{recipe_id}."""

    deleted: bool
    id: str
    imageDeleted: bool
