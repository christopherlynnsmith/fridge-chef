"""Fridge Chef v2 — FastAPI backend with Firestore, Cloud Storage, and Gemini."""

from datetime import datetime, timezone
import hmac
import html
import logging
import os
from pathlib import Path
import secrets
import time
from typing import Optional
import uuid

from dotenv import load_dotenv
from fastapi import FastAPI, File, Form, HTTPException, Query, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, Response
from fastapi.staticfiles import StaticFiles
from google import genai
from google.genai import types

from models import (
    CategoriesResponse,
    CreateRecipeResponse,
    DeleteRecipeResponse,
    DishImageRequest,
    DishImageResponse,
    RecipeListResponse,
    StoredRecipe,
    TagsResponse,
    UnreadableFridgeError,
    VALID_CATEGORIES,
)
from recipe_service import (
    format_dish_image_response,
    generate_dish_image_bytes,
    generate_recipe,
    validate_fridge_input,
)
from storage import create_storage_backends, image_name_to_url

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
RECIPE_MODEL = os.getenv("RECIPE_MODEL", "gemini-4-hydrogen")
IMAGE_MODEL = os.getenv("IMAGE_MODEL", "gemini-3.1-flash-lite-image")

# --- Storage backends (Firestore + GCS in GCP, InMemory fallback for local/tests) ---
recipe_repo, image_storage = create_storage_backends()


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
        location=os.getenv("GOOGLE_CLOUD_LOCATION", "global"),
        http_options=http_options,
    )


def _mime_to_extension(mime_type: str) -> str:
    clean = (mime_type or "image/jpeg").split(";")[0].strip().lower()
    if clean == "image/png":
        return "png"
    if clean == "image/webp":
        return "webp"
    return "jpg"


def _validate_image_path(image_name: str) -> str:
    clean = image_name.lstrip("/")
    if not clean.startswith("recipes/") or ".." in clean or "\\" in clean:
        raise HTTPException(status_code=400, detail="Invalid image path.")
    return clean


def _verify_delete_token(recipe_id: str, token: str) -> dict:
    raw = recipe_repo.get_raw(recipe_id)
    if not raw:
        raise HTTPException(status_code=404, detail="Recipe not found.")
    expected = raw.get("deleteToken") or ""
    if not token or not expected or not hmac.compare_digest(token, expected):
        raise HTTPException(status_code=403, detail="Invalid or missing removal token.")
    return raw


def _delete_recipe_and_image(recipe_id: str, raw_doc: dict) -> bool:
    image_deleted = False
    image_name = raw_doc.get("imageName")
    if image_name:
        try:
            image_deleted = image_storage.delete(image_name)
        except Exception as exc:
            logger.exception("image_delete_failed image=%s: %s", image_name, exc)
    recipe_repo.delete(recipe_id)
    logger.info("recipe_deleted_id=%s image_deleted=%s", recipe_id, image_deleted)
    return image_deleted


# --- Generation & Auto-Save Routes ---


@app.post("/api/recipe", response_model=CreateRecipeResponse)
async def create_recipe(
    request: Request,
    ingredients_text: Optional[str] = Form(default=None),
    fridge_photo: Optional[UploadFile] = File(default=None),
):
    """Generate one grounded recipe, auto-save to Firestore, and return with removeUrl."""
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
            generated = generate_recipe(client, validated, model=RECIPE_MODEL)
        except TimeoutError:
            logger.warning("recipe_connect_timeout_retry")
            client = _create_client()
            generated = generate_recipe(client, validated, model=RECIPE_MODEL)
    except UnreadableFridgeError as exc:
        logger.info("unreadable_fridge_422 latency_ms=%d", int((time.perf_counter() - start) * 1000))
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except Exception as exc:
        logger.exception("recipe_generation_failed: %s", exc)
        raise HTTPException(
            status_code=502,
            detail="Kitchen hiccup—couldn't build your recipe. Your ingredients are still right there; try again.",
        ) from exc

    recipe_id = uuid.uuid4().hex
    delete_token = secrets.token_urlsafe(24)
    created_at = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")

    doc = {
        "id": recipe_id,
        "title": generated.title,
        "description": generated.description,
        "category": generated.category,
        "tags": generated.tags,
        "ingredients": {
            "fridge": generated.fridgeIngredients,
            "pantry": generated.pantryIngredients,
        },
        "instructions": generated.instructions,
        "cookingTime": generated.cookingTime,
        "servings": generated.servings,
        "auditNote": generated.auditNote,
        "imageName": None,
        "imagePrompt": generated.imagePrompt,
        "deleteToken": delete_token,
        "createdAt": created_at,
    }

    try:
        stored = recipe_repo.save(doc)
    except Exception as exc:
        logger.exception("recipe_save_failed: %s", exc)
        raise HTTPException(
            status_code=502,
            detail="Recipe was created, but saving to storage failed. Please try again.",
        ) from exc

    base_url = str(request.base_url).rstrip("/")
    remove_url = f"{base_url}/remove/{recipe_id}?token={delete_token}"

    elapsed_ms = int((time.perf_counter() - start) * 1000)
    logger.info(
        "recipe_saved_id=%s category=%s latency_ms=%d has_photo=%s",
        recipe_id,
        stored.category,
        elapsed_ms,
        bool(validated.image_bytes),
    )
    return CreateRecipeResponse(**stored.model_dump(), removeUrl=remove_url)


@app.post("/api/dish-image", response_model=DishImageResponse)
async def create_dish_image(request: DishImageRequest):
    """Generate an AI dish photo, persist to GCS, and attach imageName to the recipe."""
    if not _dish_image_enabled():
        raise HTTPException(
            status_code=503,
            detail="Dish photo generation is currently disabled.",
        )

    start = time.perf_counter()
    try:
        client = _create_client()
        raw_bytes, mime_type = generate_dish_image_bytes(
            client,
            image_prompt=request.imagePrompt,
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

    image_name: Optional[str] = None
    image_url: Optional[str] = None
    if request.recipeId:
        ext = _mime_to_extension(mime_type)
        candidate_name = f"recipes/{request.recipeId}.{ext}"
        try:
            image_storage.upload(candidate_name, raw_bytes, content_type=mime_type)
            recipe_repo.update_image(request.recipeId, candidate_name)
            image_name = candidate_name
            image_url = image_name_to_url(candidate_name)
        except Exception as exc:
            logger.exception("image_upload_failed recipe_id=%s: %s", request.recipeId, exc)

    elapsed_ms = int((time.perf_counter() - start) * 1000)
    logger.info("image_latency_ms=%d image_name=%s", elapsed_ms, image_name)
    return format_dish_image_response(
        raw_bytes,
        mime_type,
        request.title,
        image_name=image_name,
        image_url=image_url,
    )


# --- Browse, Search, Categories, Word Cloud & Image Proxy Routes ---


@app.get("/api/recipes", response_model=RecipeListResponse)
async def list_recipes(
    q: Optional[str] = Query(default=None, max_length=120),
    category: Optional[str] = Query(default=None),
    tag: Optional[str] = Query(default=None, max_length=60),
    limit: int = Query(default=50, ge=1, le=100),
):
    """List saved recipes with optional search, category, and tag filtering."""
    if category is not None and category.strip().lower() not in VALID_CATEGORIES:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid category. Choose one of: {', '.join(VALID_CATEGORIES)}",
        )
    recipes, total = recipe_repo.list_all(
        limit=limit,
        category=category,
        tag=tag,
        query=q,
    )
    return RecipeListResponse(recipes=recipes, total=total)


@app.get("/api/recipes/{recipe_id}", response_model=StoredRecipe)
async def get_recipe(recipe_id: str):
    """Fetch a single saved recipe by ID."""
    recipe = recipe_repo.get(recipe_id)
    if not recipe:
        raise HTTPException(status_code=404, detail="Recipe not found.")
    return recipe


@app.get("/api/categories", response_model=CategoriesResponse)
async def list_categories():
    """Return all 5 recipe categories with live counts."""
    return CategoriesResponse(categories=recipe_repo.get_category_counts())


@app.get("/api/tags", response_model=TagsResponse)
async def list_tags(limit: int = Query(default=60, ge=1, le=120)):
    """Return tag word frequencies for the Word Cloud."""
    return TagsResponse(tags=recipe_repo.get_tag_counts(limit=limit))


@app.get("/api/images/{image_name:path}")
async def get_dish_image(image_name: str):
    """Stream a stored dish photo from Cloud Storage."""
    clean_name = _validate_image_path(image_name)
    blob = image_storage.download(clean_name)
    if blob is None:
        raise HTTPException(status_code=404, detail="Image not found.")
    data, content_type = blob
    return Response(
        content=data,
        media_type=content_type,
        headers={"Cache-Control": "public, max-age=86400"},
    )


# --- Tokenized Removal URL Routes (No Login Required) ---


@app.delete("/api/recipes/{recipe_id}", response_model=DeleteRecipeResponse)
async def delete_recipe_api(
    recipe_id: str,
    token: str = Query(..., min_length=1),
):
    """Delete a recipe and its GCS image using its generated removal token."""
    raw = _verify_delete_token(recipe_id, token)
    image_deleted = _delete_recipe_and_image(recipe_id, raw)
    return DeleteRecipeResponse(deleted=True, id=recipe_id, imageDeleted=image_deleted)


@app.get("/remove/{recipe_id}", response_class=HTMLResponse)
async def remove_recipe_confirm_page(
    recipe_id: str,
    token: str = Query(default=""),
):
    """Safe 1-click confirmation page for the generated removal URL (does not delete on GET)."""
    raw = _verify_delete_token(recipe_id, token)
    safe_title = html.escape(raw.get("title") or "Untitled Recipe")
    safe_id = html.escape(recipe_id)
    safe_token = html.escape(token)
    img_html = ""
    if raw.get("imageName"):
        img_url = html.escape(image_name_to_url(raw["imageName"]) or "")
        img_html = f'<img src="{img_url}" alt="{safe_title}" style="width:100%;max-height:240px;object-fit:cover;border-radius:8px;margin-bottom:16px;">'

    page_html = f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>Remove Recipe — Fridge Chef</title>
  <style>
    body {{ font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif; background: #faf8f3; color: #1f2421; margin: 0; padding: 40px 20px; }}
    .card {{ max-width: 480px; margin: 0 auto; background: #fff; border: 1.5px solid #ddd6c7; border-radius: 12px; padding: 24px; }}
    .eyebrow {{ font-family: ui-monospace, monospace; font-size: 12px; letter-spacing: .08em; color: #8f2d1e; margin: 0 0 8px; }}
    h1 {{ font-size: 22px; margin: 0 0 12px; }}
    p {{ color: #4e5650; line-height: 1.5; margin: 0 0 18px; }}
    .actions {{ display: flex; gap: 12px; align-items: center; }}
    button {{ min-height: 44px; padding: 0 18px; background: #8f2d1e; color: #fff; border: none; border-radius: 8px; font-weight: 600; cursor: pointer; font-size: 15px; }}
    a {{ color: #2e5e3e; text-decoration: none; font-weight: 500; }}
  </style>
</head>
<body>
  <main class="card">
    <p class="eyebrow">FRIDGE CHEF · REMOVE RECIPE</p>
    <h1>{safe_title}</h1>
    {img_html}
    <p>This will permanently delete the saved recipe from Firestore and remove its dish photo from Cloud Storage.</p>
    <form method="POST" action="/remove/{safe_id}" class="actions">
      <input type="hidden" name="token" value="{safe_token}">
      <button type="submit">Permanently delete recipe &amp; image</button>
      <a href="/">Cancel</a>
    </form>
  </main>
</body>
</html>"""
    return HTMLResponse(content=page_html)


@app.post("/remove/{recipe_id}", response_class=HTMLResponse)
async def remove_recipe_execute(
    recipe_id: str,
    token: str = Form(default=""),
):
    """Execute permanent removal of both recipe doc and GCS image."""
    raw = _verify_delete_token(recipe_id, token)
    safe_title = html.escape(raw.get("title") or "Recipe")
    _delete_recipe_and_image(recipe_id, raw)
    page_html = f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>Recipe Deleted — Fridge Chef</title>
  <style>
    body {{ font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif; background: #faf8f3; color: #1f2421; margin: 0; padding: 40px 20px; }}
    .card {{ max-width: 480px; margin: 0 auto; background: #fff; border: 1.5px solid #ddd6c7; border-radius: 12px; padding: 24px; }}
    .eyebrow {{ font-family: ui-monospace, monospace; font-size: 12px; letter-spacing: .08em; color: #2e5e3e; margin: 0 0 8px; }}
    h1 {{ font-size: 22px; margin: 0 0 12px; }}
    p {{ color: #4e5650; line-height: 1.5; margin: 0 0 18px; }}
    a {{ display: inline-flex; align-items: center; min-height: 44px; padding: 0 18px; background: #2e5e3e; color: #fff; border-radius: 8px; text-decoration: none; font-weight: 600; }}
  </style>
</head>
<body>
  <main class="card">
    <p class="eyebrow">FRIDGE CHEF · REMOVED</p>
    <h1>Recipe and dish photo deleted.</h1>
    <p><strong>{safe_title}</strong> and its stored dish image have been permanently removed.</p>
    <a href="/">Return to Fridge Chef</a>
  </main>
</body>
</html>"""
    return HTMLResponse(content=page_html)


@app.get("/api/health")
async def health():
    """Health check endpoint."""
    return {"status": "ok", "storage": recipe_repo.backend_name}


# Mount frontend static files (must be last)
frontend_path = os.path.join(os.path.dirname(__file__), "..", "frontend")
if os.path.exists(frontend_path):
    app.mount("/", StaticFiles(directory=frontend_path, html=True), name="frontend")
