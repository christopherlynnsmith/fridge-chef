"""Fridge Chef — FastAPI backend and Gemini multimodal integration."""

import logging
import os
import time
from pathlib import Path
from typing import Optional

from dotenv import load_dotenv
from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from google import genai
from google.genai import types

from models import (
    DishImageRequest,
    DishImageResponse,
    RecipeResponse,
    UnreadableFridgeError,
)
from recipe_service import (
    generate_dish_image,
    generate_recipe,
    validate_fridge_input,
)

load_dotenv(Path(__file__).resolve().parent / ".env")

logger = logging.getLogger("fridge_chef")
logging.basicConfig(level=logging.INFO)

app = FastAPI(title="Fridge Chef")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# --- Gemini client & model configuration ---
# Creates a fresh client per request to avoid pyOpenSSL SSL context reuse errors.

RECIPE_MODEL = os.getenv("RECIPE_MODEL", "gemini-4-hydrogen")
IMAGE_MODEL = os.getenv("IMAGE_MODEL", "gemini-3.1-flash-lite-image")


def _dish_image_enabled() -> bool:
    return os.getenv("ENABLE_DISH_IMAGE", "true").strip().lower() != "false"


def _create_client():
    """Create a fresh Gemini client for each request with a 30s HTTP timeout."""
    http_options = types.HttpOptions(timeout=30_000)
    api_key = os.getenv("GEMINI_API_KEY")
    if api_key:
        return genai.Client(api_key=api_key, http_options=http_options)
    return genai.Client(
        vertexai=True,
        project=os.getenv("GOOGLE_CLOUD_PROJECT"),
        location=os.getenv("GOOGLE_CLOUD_LOCATION", "us-central1"),
        http_options=http_options,
    )


# --- Routes ---


@app.post("/api/recipe", response_model=RecipeResponse)
async def create_recipe(
    ingredients_text: Optional[str] = Form(default=None),
    fridge_photo: Optional[UploadFile] = File(default=None),
):
    """Accept fridge text and/or a fridge photo and return one structured recipe."""
    start = time.perf_counter()

    image_bytes: Optional[bytes] = None
    content_type: Optional[str] = None
    if fridge_photo is not None:
        image_bytes = await fridge_photo.read()
        content_type = fridge_photo.content_type

    try:
        validated = validate_fridge_input(
            text=ingredients_text,
            image_bytes=image_bytes,
            content_type=content_type,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    try:
        try:
            client = _create_client()
            recipe = generate_recipe(client, validated, model=RECIPE_MODEL)
        except TimeoutError:
            logger.warning("recipe_connect_timeout_retry")
            client = _create_client()
            recipe = generate_recipe(client, validated, model=RECIPE_MODEL)
    except UnreadableFridgeError as exc:
        logger.info("unreadable_fridge_422 latency_ms=%d", int((time.perf_counter() - start) * 1000))
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except Exception as exc:
        logger.exception("recipe_generation_failed: %s", exc)
        raise HTTPException(
            status_code=502,
            detail="Kitchen hiccup—couldn't build your recipe. Your ingredients are still right there; try again.",
        ) from exc

    elapsed_ms = int((time.perf_counter() - start) * 1000)
    logger.info("recipe_latency_ms=%d has_photo=%s", elapsed_ms, bool(validated.image_bytes))
    return recipe


@app.post("/api/dish-image", response_model=DishImageResponse)
async def create_dish_image(request: DishImageRequest):
    """Generate an AI dish photo for the returned recipe."""
    if not _dish_image_enabled():
        raise HTTPException(
            status_code=503,
            detail="Dish photo generation is currently disabled.",
        )

    start = time.perf_counter()
    try:
        client = _create_client()
        result = generate_dish_image(
            client,
            image_prompt=request.imagePrompt,
            title=request.title,
            model=IMAGE_MODEL,
        )
    except Exception as exc:
        logger.exception("dish_image_failed: %s", exc)
        err_text = str(exc)
        if "429" in err_text or "RESOURCE_EXHAUSTED" in err_text:
            raise HTTPException(
                status_code=429,
                detail="Dish photo unavailable (Gemini API key has no image-generation quota on Free Tier)—recipe is ready to cook.",
            ) from exc
        raise HTTPException(
            status_code=502,
            detail="Dish photo unavailable—recipe is ready to cook.",
        ) from exc

    elapsed_ms = int((time.perf_counter() - start) * 1000)
    logger.info("image_latency_ms=%d", elapsed_ms)
    return result


@app.get("/api/health")
async def health():
    """Health check endpoint."""
    return {"status": "ok"}


# Mount frontend static files (must be last)
frontend_path = os.path.join(os.path.dirname(__file__), "..", "frontend")
if os.path.exists(frontend_path):
    app.mount("/", StaticFiles(directory=frontend_path, html=True), name="frontend")
