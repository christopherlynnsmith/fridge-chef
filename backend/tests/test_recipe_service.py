"""Unit tests for pure validation, prompt-building, and parsing functions."""

import base64
import json

import pytest

from models import UnreadableFridgeError
from recipe_service import (
    MAX_IMAGE_BYTES,
    MAX_TEXT_CHARS,
    build_recipe_contents,
    format_dish_image_response,
    parse_recipe_response,
    validate_fridge_input,
)
from tests.conftest import MINIMAL_JPEG_BYTES, SAMPLE_RECIPE_DICT


# --- validate_fridge_input ---


def test_validate_accepts_text_only():
    result = validate_fridge_input(text="  spinach, 2 eggs, rice  ")
    assert result.text == "spinach, 2 eggs, rice"
    assert result.image_bytes is None
    assert result.content_type is None


def test_validate_accepts_photo_only():
    result = validate_fridge_input(
        text="",
        image_bytes=MINIMAL_JPEG_BYTES,
        content_type="image/jpeg",
    )
    assert result.text is None
    assert result.image_bytes == MINIMAL_JPEG_BYTES
    assert result.content_type == "image/jpeg"


def test_validate_accepts_text_and_photo():
    result = validate_fridge_input(
        text="leftover rice",
        image_bytes=MINIMAL_JPEG_BYTES,
        content_type="image/webp",
    )
    assert result.text == "leftover rice"
    assert result.image_bytes == MINIMAL_JPEG_BYTES
    assert result.content_type == "image/webp"


def test_validate_rejects_empty_text_without_photo():
    with pytest.raises(ValueError, match="fridge"):
        validate_fridge_input(text="   ", image_bytes=None, content_type=None)


@pytest.mark.parametrize("bad_mime", ["application/pdf", "image/gif", "text/plain"])
def test_validate_rejects_unsupported_mime_types(bad_mime):
    with pytest.raises(ValueError, match="JPG, PNG, or WebP"):
        validate_fridge_input(
            image_bytes=MINIMAL_JPEG_BYTES,
            content_type=bad_mime,
        )


def test_validate_rejects_oversized_photo():
    oversized = b"x" * (MAX_IMAGE_BYTES + 1)
    with pytest.raises(ValueError, match="10 MB"):
        validate_fridge_input(image_bytes=oversized, content_type="image/jpeg")


def test_validate_truncates_long_text_safely():
    long_text = "spinach " * 400  # > 1500 chars
    result = validate_fridge_input(text=long_text)
    assert result.text is not None
    assert len(result.text) == MAX_TEXT_CHARS


# --- parse_recipe_response ---


def test_parse_valid_json_into_recipe_response():
    raw = json.dumps(SAMPLE_RECIPE_DICT)
    recipe = parse_recipe_response(raw)
    assert recipe.title == SAMPLE_RECIPE_DICT["title"]
    assert recipe.servings == 2
    assert len(recipe.fridgeIngredients) == 3
    assert len(recipe.steps) == 3


def test_parse_strips_markdown_code_fences():
    raw = f"```json\n{json.dumps(SAMPLE_RECIPE_DICT)}\n```"
    recipe = parse_recipe_response(raw)
    assert recipe.title == SAMPLE_RECIPE_DICT["title"]


def test_parse_raises_unreadable_fridge_error():
    raw = json.dumps({"unreadable": True, "reason": "Too dark to identify food."})
    with pytest.raises(UnreadableFridgeError, match="Too dark"):
        parse_recipe_response(raw)


@pytest.mark.parametrize(
    "missing_field",
    ["title", "fridgeIngredients", "steps", "auditNote", "imagePrompt"],
)
def test_parse_raises_value_error_when_required_field_missing(missing_field):
    payload = dict(SAMPLE_RECIPE_DICT)
    del payload[missing_field]
    with pytest.raises(ValueError):
        parse_recipe_response(json.dumps(payload))


def test_parse_raises_value_error_when_required_list_empty():
    payload = dict(SAMPLE_RECIPE_DICT, fridgeIngredients=[])
    with pytest.raises(ValueError):
        parse_recipe_response(json.dumps(payload))


# --- build_recipe_contents ---


def test_build_recipe_contents_text_only():
    validated = validate_fridge_input(text="spinach, eggs")
    contents = build_recipe_contents(validated)
    assert len(contents) == 1
    parts = contents[0].parts
    assert len(parts) == 1
    assert "spinach, eggs" in parts[0].text
    assert parts[0].inline_data is None


def test_build_recipe_contents_photo_only():
    validated = validate_fridge_input(
        image_bytes=MINIMAL_JPEG_BYTES,
        content_type="image/jpeg",
    )
    contents = build_recipe_contents(validated)
    parts = contents[0].parts
    assert len(parts) == 2
    assert parts[1].inline_data is not None
    assert parts[1].inline_data.mime_type == "image/jpeg"
    assert parts[1].inline_data.data == MINIMAL_JPEG_BYTES


def test_build_recipe_contents_text_and_photo():
    validated = validate_fridge_input(
        text="also leftover rice",
        image_bytes=MINIMAL_JPEG_BYTES,
        content_type="image/png",
    )
    contents = build_recipe_contents(validated)
    parts = contents[0].parts
    assert len(parts) == 2
    assert "also leftover rice" in parts[0].text
    assert parts[1].inline_data is not None
    assert parts[1].inline_data.mime_type == "image/png"


# --- format_dish_image_response ---


def test_format_dish_image_response_encodes_data_url_and_alt_text():
    raw_bytes = b"\x89PNG\r\n\x1a\nfake-image"
    result = format_dish_image_response(
        image_bytes=raw_bytes,
        mime_type="image/png",
        title="Tofu & Spinach Skillet",
    )
    expected_b64 = base64.b64encode(raw_bytes).decode("ascii")
    assert result.imageDataUrl == f"data:image/png;base64,{expected_b64}"
    assert "Tofu & Spinach Skillet" in result.altText
