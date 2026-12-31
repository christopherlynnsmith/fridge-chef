"""Shared pytest path setup, sample payloads, and fake Gemini client stubs."""

import os
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

# Always run offline tests with in-memory storage regardless of host env vars
os.environ["STORAGE_BACKEND"] = "memory"

# Ensure backend modules are importable
BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

import main  # noqa: E402
from storage import InMemoryImageStorage, InMemoryRecipeRepository  # noqa: E402


SAMPLE_RECIPE_DICT = {
    "title": "Crisp Spinach & Egg Skillet over Leftover Rice",
    "description": "A fast one-pan skillet turning wilting spinach, eggs, and leftover brown rice into a savory dinner.",
    "category": "dinner",
    "tags": ["high-protein", "one-pan", "spinach", "eggs", "zero-waste"],
    "cookingTime": "15 min",
    "servings": 2,
    "auditNote": (
        "Zero groceries wasted—eggs supply ~14g protein while rescuing your wilting "
        "spinach and leftover rice for pennies per serving."
    ),
    "fridgeIngredients": [
        "2 cups fresh spinach, chopped",
        "2 large eggs",
        "1 cup cooked leftover rice",
    ],
    "pantryIngredients": [
        "1 tbsp cooking oil",
        "1/2 tsp salt",
        "1/4 tsp black pepper",
    ],
    "instructions": [
        "Heat oil in a skillet over medium-high heat and crisp the leftover rice for 3 minutes.",
        "Fold in the spinach until just wilted.",
        "Push rice aside, scramble the eggs in the pan, season with salt and pepper, and toss together.",
    ],
    "imagePrompt": (
        "Overhead editorial food photo of a crisp spinach and scrambled egg rice skillet "
        "in a cast-iron pan on a matte kitchen counter."
    ),
}

# Minimal valid JPEG header + EOI marker bytes
MINIMAL_JPEG_BYTES = b"\xff\xd8\xff\xe0\x00\x10JFIF\x00\x01\x01\x00\x00\x01\x00\x01\x00\x00\xff\xd9"


class FakeModels:
    """Stub for client.models that records calls and returns deterministic responses."""

    def __init__(self, *, text_response: str = "", image_bytes: bytes | None = None, mime_type: str = "image/jpeg"):
        self.text_response = text_response
        self.image_bytes = image_bytes
        self.mime_type = mime_type
        self.calls: list[dict] = []

    def generate_content(self, *, model, contents, config=None):
        self.calls.append({"model": model, "contents": contents, "config": config})
        if self.image_bytes is not None:
            inline_data = SimpleNamespace(data=self.image_bytes, mime_type=self.mime_type)
            part = SimpleNamespace(inline_data=inline_data)
            candidate = SimpleNamespace(content=SimpleNamespace(parts=[part]))
            return SimpleNamespace(candidates=[candidate], text="")
        return SimpleNamespace(text=self.text_response, candidates=[])


class FakeGeminiClient:
    """Stub for google.genai.Client."""

    def __init__(self, *, text_response: str = "", image_bytes: bytes | None = None, mime_type: str = "image/jpeg"):
        self.models = FakeModels(
            text_response=text_response,
            image_bytes=image_bytes,
            mime_type=mime_type,
        )


@pytest.fixture()
def fresh_storage(monkeypatch):
    """Provide isolated in-memory Firestore + GCS fakes for each API test."""
    repo = InMemoryRecipeRepository()
    images = InMemoryImageStorage()
    monkeypatch.setattr(main, "recipe_repo", repo)
    monkeypatch.setattr(main, "image_storage", images)
    return repo, images
