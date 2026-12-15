"""Pure validation, tag normalization, prompt-building, parsing, and Gemini helpers."""

import base64
import json
import re
from typing import Optional

from google.genai import types
from pydantic import ValidationError

from models import (
    DishImageResponse,
    GeneratedRecipePayload,
    UnreadableFridgeError,
    ValidatedInput,
)
from prompts import IMAGE_STYLE_PREFIX, RECIPE_SYSTEM_PROMPT

ALLOWED_IMAGE_MIME_TYPES = frozenset({"image/jpeg", "image/png", "image/webp"})
MAX_IMAGE_BYTES = 10 * 1024 * 1024  # 10 MB
MAX_TEXT_CHARS = 1500
MIN_TEXT_CHARS = 2
MAX_TAGS = 6


def validate_fridge_input(
    text: Optional[str] = None,
    image_bytes: Optional[bytes] = None,
    content_type: Optional[str] = None,
) -> ValidatedInput:
    """Validate and normalize text and/or photo inputs for a fridge submission."""
    cleaned_text: Optional[str] = None
    if text is not None:
        stripped = text.strip()
        if stripped:
            cleaned_text = stripped[:MAX_TEXT_CHARS]

    has_image = image_bytes is not None and len(image_bytes) > 0

    if not cleaned_text and not has_image:
        raise ValueError(
            "Tell me what's in your fridge or upload a photo before I can build a meal."
        )

    if cleaned_text and not has_image and len(cleaned_text) < MIN_TEXT_CHARS:
        raise ValueError(
            "Give me at least one real ingredient (or upload a fridge photo)."
        )

    normalized_mime: Optional[str] = None
    if has_image:
        normalized_mime = (content_type or "").split(";")[0].strip().lower()
        if normalized_mime not in ALLOWED_IMAGE_MIME_TYPES:
            raise ValueError("Use a JPG, PNG, or WebP photo under 10 MB.")
        if len(image_bytes) > MAX_IMAGE_BYTES:
            raise ValueError("Photo is too large. Use a JPG, PNG, or WebP under 10 MB.")

    return ValidatedInput(
        text=cleaned_text,
        image_bytes=image_bytes if has_image else None,
        content_type=normalized_mime,
    )


def normalize_tags(raw_tags: list[str], max_tags: int = MAX_TAGS) -> list[str]:
    """Normalize tag words: lowercase, hyphenated, alphanumeric, deduplicated, capped."""
    seen: set[str] = set()
    normalized: list[str] = []
    for raw in raw_tags:
        if not isinstance(raw, str):
            continue
        cleaned = raw.strip().lower()
        cleaned = re.sub(r"[\s_]+", "-", cleaned)
        cleaned = re.sub(r"[^a-z0-9-]", "", cleaned)
        cleaned = re.sub(r"-{2,}", "-", cleaned).strip("-")
        if cleaned and cleaned not in seen:
            seen.add(cleaned)
            normalized.append(cleaned)
            if len(normalized) >= max_tags:
                break
    return normalized


def _strip_code_fences(raw_text: str) -> str:
    """Remove optional surrounding markdown code fences from model output."""
    text = raw_text.strip()
    if text.startswith("```"):
        parts = text.split("\n", 1)
        text = parts[1] if len(parts) > 1 else ""
        if text.endswith("```"):
            text = text[:-3]
        text = text.strip()
    return text


def parse_recipe_response(raw_text: str) -> GeneratedRecipePayload:
    """Parse and validate Gemini's JSON response into a GeneratedRecipePayload."""
    if not raw_text or not raw_text.strip():
        raise ValueError("Empty response from recipe model.")

    cleaned = _strip_code_fences(raw_text)
    try:
        data = json.loads(cleaned)
    except json.JSONDecodeError as exc:
        raise ValueError(f"Invalid JSON from recipe model: {exc}") from exc

    if not isinstance(data, dict):
        raise ValueError("Expected a JSON object from recipe model.")

    if data.get("unreadable") is True:
        reason = data.get("reason")
        if not isinstance(reason, str) or not reason.strip():
            reason = (
                "I can't make out actual food in that photo. "
                "Snap a brighter shot or type 2–3 ingredients above."
            )
        raise UnreadableFridgeError(reason.strip())

    # Accept legacy aliases if the model emits them
    if "instructions" not in data and "steps" in data:
        data["instructions"] = data["steps"]
    if "cookingTime" not in data and "prepTime" in data:
        data["cookingTime"] = data["prepTime"]

    if isinstance(data.get("category"), str):
        data["category"] = data["category"].strip().lower()

    if isinstance(data.get("tags"), list):
        data["tags"] = normalize_tags(data["tags"])

    for list_field in ("fridgeIngredients", "pantryIngredients", "instructions"):
        if isinstance(data.get(list_field), list):
            data[list_field] = [
                item.strip()
                for item in data[list_field]
                if isinstance(item, str) and item.strip()
            ]

    try:
        return GeneratedRecipePayload.model_validate(data)
    except ValidationError as exc:
        raise ValueError(f"Recipe response failed validation: {exc}") from exc


def build_recipe_contents(validated: ValidatedInput) -> list[types.Content]:
    """Construct multimodal Gemini Content parts from validated user inputs."""
    parts: list[types.Part] = []

    if validated.text and validated.image_bytes:
        user_instruction = (
            "Build ONE balanced, zero-waste budget recipe using the ingredients "
            "visible in this fridge photo AND the user's typed list below.\n\n"
            f'User\'s fridge notes:\n"""{validated.text}"""\n\n'
            "Return valid JSON only."
        )
    elif validated.image_bytes:
        user_instruction = (
            "Inspect this fridge photo carefully and build ONE balanced, zero-waste "
            "budget recipe using ONLY clearly visible food items (plus basic pantry staples). "
            'If you cannot clearly identify usable food, return {"unreadable": true, "reason": "..."}.\n\n'
            "Return valid JSON only."
        )
    else:
        user_instruction = (
            "Build ONE balanced, zero-waste budget recipe using ONLY the ingredients "
            "listed below (plus basic pantry staples).\n\n"
            f'What\'s in the fridge:\n"""{validated.text}"""\n\n'
            "Return valid JSON only."
        )

    parts.append(types.Part.from_text(text=f"{RECIPE_SYSTEM_PROMPT}\n\n{user_instruction}"))

    if validated.image_bytes and validated.content_type:
        parts.append(
            types.Part.from_bytes(
                data=validated.image_bytes,
                mime_type=validated.content_type,
            )
        )

    return [types.Content(role="user", parts=parts)]


def format_dish_image_response(
    image_bytes: bytes,
    mime_type: str,
    title: str,
    *,
    image_name: Optional[str] = None,
    image_url: Optional[str] = None,
) -> DishImageResponse:
    """Encode raw image bytes into a data URL and descriptive alt text."""
    if not image_bytes:
        raise ValueError("Empty image payload returned by image model.")
    normalized_mime = (mime_type or "image/jpeg").split(";")[0].strip().lower()
    if not normalized_mime.startswith("image/"):
        normalized_mime = "image/jpeg"
    encoded = base64.b64encode(image_bytes).decode("ascii")
    clean_title = title.strip() or "Home-cooked dish"
    return DishImageResponse(
        imageName=image_name,
        imageUrl=image_url,
        imageDataUrl=f"data:{normalized_mime};base64,{encoded}",
        altText=f"AI-plated preview of {clean_title}",
    )


def generate_recipe(
    client,
    validated: ValidatedInput,
    model: str,
) -> GeneratedRecipePayload:
    """Call Gemini multimodal model and parse the structured recipe response."""
    contents = build_recipe_contents(validated)
    response = client.models.generate_content(
        model=model,
        contents=contents,
        config=types.GenerateContentConfig(
            temperature=0.4,
            response_mime_type="application/json",
        ),
    )
    return parse_recipe_response(response.text or "")


def _extract_image_from_response(response) -> tuple[bytes, str]:
    """Extract raw image bytes and MIME type from a google-genai response."""
    candidates = getattr(response, "candidates", None) or []
    for candidate in candidates:
        content = getattr(candidate, "content", None)
        parts = getattr(content, "parts", None) or []
        for part in parts:
            inline = getattr(part, "inline_data", None)
            if inline is not None and getattr(inline, "data", None):
                raw_data = inline.data
                mime_type = getattr(inline, "mime_type", None) or "image/jpeg"
                if isinstance(raw_data, str):
                    raw_bytes = base64.b64decode(raw_data)
                else:
                    raw_bytes = bytes(raw_data)
                return raw_bytes, mime_type
    raise ValueError("Image model response did not contain image data.")


def generate_dish_image_bytes(
    client,
    image_prompt: str,
    model: str,
) -> tuple[bytes, str]:
    """Call Gemini image model and return raw (image_bytes, mime_type)."""
    full_prompt = f"{IMAGE_STYLE_PREFIX}{image_prompt.strip()}"
    response = client.models.generate_content(
        model=model,
        contents=full_prompt,
        config=types.GenerateContentConfig(
            response_modalities=["IMAGE"],
        ),
    )
    return _extract_image_from_response(response)


def generate_dish_image(
    client,
    image_prompt: str,
    title: str,
    model: str,
) -> DishImageResponse:
    """Call Gemini image model to render the finished dish photo."""
    image_bytes, mime_type = generate_dish_image_bytes(client, image_prompt, model)
    return format_dish_image_response(image_bytes, mime_type, title)
