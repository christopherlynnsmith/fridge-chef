"""Fridge Chef v2 — FastAPI backend with Firestore, Cloud Storage, Gemini, and /admin-recipe."""

from datetime import datetime, timezone
import logging
import os
from pathlib import Path
import time
from typing import Optional
import uuid

from dotenv import load_dotenv
from fastapi import Depends, FastAPI, File, Form, HTTPException, Query, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles
from google import genai
from google.genai import types

from admin_auth import (
    ADMIN_COOKIE_NAME,
    DEFAULT_SESSION_TTL_SECONDS,
    create_admin_session_token,
    verify_admin_credentials,
    verify_admin_session_token,
)
from models import (
    AdminAuthResponse,
    AdminLoginRequest,
    BulkDeleteRequest,
    BulkDeleteResponse,
    CategoriesResponse,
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


def _admin_credentials() -> tuple[str, str]:
    username = (os.getenv("ADMIN_USERNAME") or "admin").strip()
    password = os.getenv("ADMIN_PASSWORD") or ""
    return username, password


def _admin_session_secret() -> str:
    return os.getenv("ADMIN_SESSION_SECRET") or (os.getenv("ADMIN_PASSWORD") or "")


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


def require_admin(request: Request) -> str:
    """FastAPI dependency enforcing a valid signed admin session cookie."""
    secret = _admin_session_secret()
    token = request.cookies.get(ADMIN_COOKIE_NAME)
    username = verify_admin_session_token(token, secret)
    if not username:
        raise HTTPException(status_code=401, detail="Admin authentication required.")
    return username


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


@app.post("/api/recipe", response_model=StoredRecipe)
async def create_recipe(
    ingredients_text: Optional[str] = Form(default=None),
    fridge_photo: Optional[UploadFile] = File(default=None),
):
    """Generate one grounded recipe and auto-save to Firestore."""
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

    elapsed_ms = int((time.perf_counter() - start) * 1000)
    logger.info(
        "recipe_saved_id=%s category=%s latency_ms=%d has_photo=%s",
        recipe_id,
        stored.category,
        elapsed_ms,
        bool(validated.image_bytes),
    )
    return stored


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


# --- Public Browse, Search, Categories, Word Cloud & Image Proxy Routes ---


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


# --- Admin Console & Authenticated Admin API (/admin-recipe, /api/admin/*) ---


@app.get("/admin-recipe", include_in_schema=False)
async def admin_recipe_page():
    """Serve the unlisted Admin Console UI."""
    admin_html = Path(__file__).resolve().parent.parent / "frontend" / "admin.html"
    if not admin_html.exists():
        raise HTTPException(status_code=404, detail="Admin UI not found.")
    return FileResponse(admin_html, media_type="text/html")


@app.post("/api/admin/login", response_model=AdminAuthResponse)
async def admin_login(payload: AdminLoginRequest, request: Request, response: Response):
    """Authenticate admin credentials and issue an HttpOnly signed session cookie."""
    expected_user, expected_pass = _admin_credentials()
    if not expected_pass:
        raise HTTPException(
            status_code=503,
            detail="Admin login is not configured (ADMIN_PASSWORD is unset).",
        )
    if not verify_admin_credentials(
        payload.username,
        payload.password,
        expected_username=expected_user,
        expected_password=expected_pass,
    ):
        raise HTTPException(status_code=401, detail="Invalid username or password.")

    token = create_admin_session_token(
        expected_user,
        _admin_session_secret(),
        ttl_seconds=DEFAULT_SESSION_TTL_SECONDS,
    )
    is_https = request.url.scheme == "https" or request.headers.get("x-forwarded-proto") == "https"
    response.set_cookie(
        key=ADMIN_COOKIE_NAME,
        value=token,
        httponly=True,
        samesite="lax",
        secure=is_https,
        max_age=DEFAULT_SESSION_TTL_SECONDS,
        path="/",
    )
    return AdminAuthResponse(authenticated=True, username=expected_user)


@app.post("/api/admin/logout", response_model=AdminAuthResponse)
async def admin_logout(response: Response):
    """Clear the admin session cookie."""
    response.delete_cookie(key=ADMIN_COOKIE_NAME, path="/")
    return AdminAuthResponse(authenticated=False, username=None)


@app.get("/api/admin/me", response_model=AdminAuthResponse)
async def admin_me(username: str = Depends(require_admin)):
    """Check whether the current request has a valid admin session."""
    return AdminAuthResponse(authenticated=True, username=username)


@app.get("/api/admin/recipes", response_model=RecipeListResponse)
async def admin_list_recipes(
    q: Optional[str] = Query(default=None, max_length=120),
    category: Optional[str] = Query(default=None),
    limit: int = Query(default=100, ge=1, le=200),
    _admin: str = Depends(require_admin),
):
    """List/search recipes for the admin console (by name, category, or tag words)."""
    if category is not None and category.strip() and category.strip().lower() not in VALID_CATEGORIES:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid category. Choose one of: {', '.join(VALID_CATEGORIES)}",
        )
    recipes, total = recipe_repo.list_all(
        limit=limit,
        category=category or None,
        query=q,
    )
    return RecipeListResponse(recipes=recipes, total=total)


@app.delete("/api/admin/recipes/{recipe_id}", response_model=DeleteRecipeResponse)
async def admin_delete_recipe(
    recipe_id: str,
    _admin: str = Depends(require_admin),
):
    """Permanently delete one recipe from Firestore and its image from GCS."""
    raw = recipe_repo.get_raw(recipe_id)
    if not raw:
        raise HTTPException(status_code=404, detail="Recipe not found.")
    image_deleted = _delete_recipe_and_image(recipe_id, raw)
    return DeleteRecipeResponse(deleted=True, id=recipe_id, imageDeleted=image_deleted)


@app.post("/api/admin/recipes/bulk-delete", response_model=BulkDeleteResponse)
async def admin_bulk_delete_recipes(
    payload: BulkDeleteRequest,
    _admin: str = Depends(require_admin),
):
    """Permanently delete multiple recipes from Firestore and their images from GCS."""
    deleted_ids: list[str] = []
    not_found_ids: list[str] = []
    images_deleted = 0

    for recipe_id in dict.fromkeys(payload.ids):
        raw = recipe_repo.get_raw(recipe_id)
        if not raw:
            not_found_ids.append(recipe_id)
            continue
        if _delete_recipe_and_image(recipe_id, raw):
            images_deleted += 1
        deleted_ids.append(recipe_id)

    return BulkDeleteResponse(
        deletedIds=deleted_ids,
        imagesDeleted=images_deleted,
        notFoundIds=not_found_ids,
    )


@app.get("/api/health")
async def health():
    """Health check endpoint."""
    return {"status": "ok", "storage": recipe_repo.backend_name}


# Mount frontend static files (must be last)
frontend_path = os.path.join(os.path.dirname(__file__), "..", "frontend")
if os.path.exists(frontend_path):
    app.mount("/", StaticFiles(directory=frontend_path, html=True), name="frontend")
