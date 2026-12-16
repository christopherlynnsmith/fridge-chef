# Fridge Chef — Engineering Design Doc (v2: App Storage)

**Author:** TBD
**Status:** Draft v0.2 (`app-storage`)
**Last updated:** 2026-12-15
**Reviewers:** TBD

---

## 1. Summary

Fridge Chef v2 (`app-storage`) extends the stateless FastAPI + vanilla JS + `google-genai` app with persistent recipe storage in **Google Cloud Firestore** and dish-image storage in **Google Cloud Storage (GCS)**, plus AI-powered auto-categorization (`breakfast`, `lunch`, `dinner`, `snacks`, `desserts`), tag words, and a 4-tab browsing experience (`Home`, `Recipes`, `Categories`, `Word Cloud`). Every generated recipe auto-saves to Firestore immediately upon creation. Recipe deletion is restricted to an unlisted admin console at `/admin-recipe` (username `admin`, password configured via `ADMIN_PASSWORD` in `backend/.env`) authenticated with a stateless HMAC-signed HttpOnly session cookie, supporting search by recipe name, category, or tag words and single or bulk deletion of both Firestore documents and their GCS dish images. Keeping the same single-container Cloud Run architecture—with thin `RecipeRepository` (Firestore) and `ImageStorage` (GCS) adapters—keeps deployment simple and makes offline `pytest` testing fast and deterministic.

---

## 2. Assumptions

- **Target scale:** <5,000 DAU, <10,000 stored recipes in v2.
- **Latency budget:** Recipe generation + Firestore write p95 <4.5s; dish image generation + GCS upload p95 <6.5s; browse/search/category/tag reads p95 <300ms.
- **Platform:** Mobile-first responsive web app deployed on Google Cloud Run (`corded-tensor-164401`, `us-central1`).
- **Cost ceiling:** ≤\$0.05 per full recipe + dish photo generation; Firestore + GCS storage well within GCP free tier / <\$10/month at v2 scale.
- **Out of scope:** User authentication/accounts, recipe editing, ratings/favorites, full-text search engines (Algolia/Elasticsearch), and multi-region replication.

---

## 3. Goals & non-goals

**Goals (v2):**
- Automatically classify every generated recipe into one of 5 categories (`breakfast`, `lunch`, `dinner`, `snacks`, `desserts`) and generate 3–6 normalized lowercase tag words plus a concise description and cooking time.
- Auto-save every generated recipe document to **Google Cloud Firestore** and upload its AI-generated dish photo to **Google Cloud Storage**, recording `imageName` on the recipe document.
- Serve fast APIs for the 4 navigation views: Home (search + recent 6 recipes), Recipes (all recipes), Categories (5 categories with live counts), and Word Cloud (tag frequency map + tag filtering).
- Provide an unlisted `/admin-recipe` admin login (`admin` + `ADMIN_PASSWORD` in `backend/.env`) with search/filtering by recipe name, category, or tag words and single + bulk deletion that removes both Firestore documents and their GCS dish images (removing the old public `/remove/{id}` endpoints and UI link).
- Keep all unit and integration tests 100% offline with mocked Gemini, Firestore, and GCS clients.

**Non-goals (v2):**
- Designed for <10,000 recipes in a single Firestore collection (`recipes`). In-memory filtering for keyword search and tag aggregation is intentional at this scale; we will not introduce Elasticsearch or BigQuery.
- No user accounts, OAuth, or per-user tenancy—all recipes live in one shared library.
- No recipe editing, versioning, or soft-delete/trash recovery.

---

## 4. Architecture

```mermaid
flowchart LR
  Browser[Vanilla JS SPA: Home / Recipes / Categories / Word Cloud] -->|1. POST /api/recipe| API[FastAPI on Cloud Run]
  API -->|Multimodal JSON prompt| TextModel[(Gemini Flash via Vertex AI)]
  TextModel -->|Recipe + category + tags + imagePrompt| API
  API -->|Auto-save recipe doc| FS[(Cloud Firestore: recipes)]
  API -->|Recipe JSON| Browser

  Browser -->|2. POST /api/dish-image with recipeId| API
  API -->|Image prompt| ImageModel[(Gemini Image via Vertex AI)]
  ImageModel -->|JPEG bytes| API
  API -->|Upload recipes/id.jpg| GCS[(Cloud Storage Bucket)]
  API -->|Patch imageName| FS
  API -->|imageName + imageUrl| Browser

  Browser -->|GET /api/recipes, /categories, /tags| API
  Browser -->|GET /api/images/name| API
  API -->|Read blob| GCS
  Admin[Admin UI /admin-recipe] -->|Login + Single/Bulk Delete| API
  API -->|Delete doc + blob| FS
  API -->|Delete blob| GCS
```

**What's here:**
- **Vanilla HTML/CSS/JS Frontend (`frontend/`)** — Hash-routed 4-tab SPA (`#home`, `#recipes`, `#categories`, `#word-cloud`) with a shared Recipe Detail Overlay, still served directly by FastAPI with zero build step.
- **FastAPI Backend (`backend/main.py`, `backend/admin_auth.py`)** — Orchestrates generation, auto-save, browse/search/category/tag endpoints, GCS image proxying, and stateless HMAC-cookie admin authentication + single/bulk deletion under `/admin-recipe` and `/api/admin/*`.
- **Storage Layer (`backend/storage.py`)** — Clean `RecipeRepository` (`FirestoreRecipeRepository` + `InMemoryRecipeRepository` for tests/local fallback) and `ImageStorage` (`GCSImageStorage` + `InMemoryImageStorage`).
- **Google Cloud Firestore (`recipes` collection)** — Stores structured recipe documents with category, tags, ingredients, instructions, cooking time, `imageName`, `deleteToken`, and `createdAt`.
- **Google Cloud Storage (GCS Bucket)** — Stores generated dish photos as `recipes/{recipe_id}.jpg` under uniform bucket-level access (no public bucket ACLs required).

**What's deliberately NOT here:**
- **No public GCS bucket ACLs** — Streaming images through `GET /api/images/{image_name}` with `Cache-Control` headers avoids IAM/public-bucket org policy issues on GCP sandbox projects.
- **No external search service** — At <10k recipes, filtering Firestore results in Python (or querying by `category` / `array_contains` on `tags`) is sub-200ms and costs \$0.
- **No external auth provider or session database** — Single-admin login (`admin` + `ADMIN_PASSWORD`) uses a stateless HMAC-SHA256 signed HttpOnly cookie, requiring zero database tables or OAuth setup and scaling cleanly across Cloud Run instances.

---

## 5. Key components

### Storage Adapters (`backend/storage.py`)
- **Responsibility:** Persist, query, and delete recipe documents (Firestore) and dish-image blobs (GCS), with an in-memory implementation for tests and offline local runs.
- **Tech choice:** `google-cloud-firestore` and `google-cloud-storage` Python SDKs, selected via `STORAGE_BACKEND=gcp|memory` (auto-defaults to `gcp` when `GCS_BUCKET_NAME` is set, else `memory`).
- **Why this choice:** Uses Application Default Credentials automatically on Cloud Run (zero service-account JSON keys), and the repository interface keeps tests 100% offline.
- **Interface:**
  - `RecipeRepository`: `save(recipe)`, `get(recipe_id)`, `list_all(limit, category, tag, query)`, `update_image(recipe_id, image_name)`, `delete(recipe_id)`, `get_category_counts()`, `get_tag_counts()`
  - `ImageStorage`: `upload(image_name, data, content_type) -> str`, `download(image_name) -> tuple[bytes, str] | None`, `delete(image_name) -> bool`

### Recipe & Classification Service (`backend/recipe_service.py`, `backend/prompts.py`)
- **Responsibility:** Validate fridge input, prompt Gemini to generate a grounded recipe with auto-assigned `category`, `tags`, `description`, `cookingTime`, `auditNote`, `fridgeIngredients`, `pantryIngredients`, `instructions`, and `imagePrompt`, and normalize tags/category.
- **Tech choice:** Pure Python + Pydantic v2 + `google-genai`.
- **Why this choice:** Extends the tested v1 pure-function layer with deterministic tag normalization (`normalize_tags`) and category validation (`VALID_CATEGORIES`).
- **Interface:** `validate_fridge_input(...)`, `normalize_tags(raw_tags)`, `parse_recipe_response(raw_text)`, `generate_recipe(client, validated, model)`, `generate_dish_image(client, image_prompt, title, model)`.

### Admin Auth Module (`backend/admin_auth.py`)
- **Responsibility:** Verify `admin` credentials against `ADMIN_PASSWORD` in constant time and issue/verify stateless HMAC-SHA256 signed session tokens with expiry.
- **Tech choice:** Python stdlib (`hmac`, `hashlib`, `base64`, `time`).
- **Why this choice:** Zero external dependencies, immune to timing attacks, and stateless across Cloud Run container restarts/replicas.
- **Interface:** `verify_admin_credentials(username, password) -> bool`, `create_admin_session_token(username, secret, ttl_seconds) -> str`, `verify_admin_session_token(token, secret) -> Optional[str]`.

### FastAPI Routes (`backend/main.py`)
- **Responsibility:** Expose generation + auto-save endpoints, browse/search/category/tag APIs, GCS image streaming, unlisted `/admin-recipe` page, and `/api/admin/*` login/search/delete endpoints.
- **Tech choice:** FastAPI + Uvicorn.
- **Why this choice:** Single-process server already deployed and verified on Cloud Run.
- **Interface:** See Section 7.

### 4-Tab Vanilla JS Frontend & Admin Page (`frontend/index.html`, `frontend/admin.html`, `frontend/admin.js`)
- **Responsibility:** Render `Home`, `Recipes`, `Categories`, and `Word Cloud` views (with zero admin/delete links), plus the unlisted `/admin-recipe` login, search, tag display, and single/bulk delete confirmation UI.
- **Tech choice:** Vanilla HTML5/CSS3/ES6 JS with hash routing for the public app and a dedicated `admin.html`/`admin.js` served at `/admin-recipe`.
- **Why this choice:** Keeps zero-build deployment while isolating admin code completely from the public bundle.
- **Interface:** Public UI consumes `/api/recipe`, `/api/dish-image`, `/api/recipes`, `/api/categories`, `/api/tags`, `/api/images/{image_name}`; Admin UI consumes `/api/admin/login`, `/api/admin/logout`, `/api/admin/me`, `/api/admin/recipes`, `DELETE /api/admin/recipes/{id}`, and `POST /api/admin/recipes/bulk-delete`.

---

## 6. Data model (Recipe Schema)

### Firestore Collection: `recipes` (Document ID = `recipe_id`, UUID4 hex)

```json
{
  "id": "9b1deb4d3b7d4bad9bdd2b0d7b3dcb6d",
  "title": "Crisp Garlic Spinach & Egg Brown Rice Skillet",
  "description": "A fast one-pan skillet turning leftover brown rice, wilting spinach, and eggs into a savory high-protein dinner.",
  "category": "dinner",
  "tags": ["high-protein", "one-pan", "spinach", "eggs", "zero-waste"],
  "ingredients": {
    "fridge": [
      "2 cups fresh spinach, roughly chopped",
      "2 large eggs",
      "1 cup cooked leftover brown rice"
    ],
    "pantry": [
      "2 tsp cooking oil",
      "1/2 tsp garlic powder",
      "1/4 tsp salt",
      "1/4 tsp black pepper"
    ]
  },
  "instructions": [
    "Heat oil in a skillet over medium-high heat and crisp the brown rice with garlic powder for 4 minutes.",
    "Fold in the chopped spinach for 1–2 minutes until wilted.",
    "Push aside, scramble the eggs until just set, toss together, season, and serve."
  ],
  "cookingTime": "12 min",
  "servings": 1,
  "auditNote": "Rescues wilting spinach and leftover rice in one pan for pennies, delivering ~17g protein and whole-grain fiber with zero wasted groceries.",
  "imageName": "recipes/9b1deb4d3b7d4bad9bdd2b0d7b3dcb6d.jpg",
  "imagePrompt": "Overhead editorial food photograph of a cast-iron skillet with crisped brown rice, wilted spinach, and scrambled eggs.",
  "createdAt": "2026-12-15T19:15:00Z"
}
```

### Pydantic Models (`backend/models.py`)

```python
from typing import Literal, Optional
from pydantic import BaseModel, Field

RecipeCategory = Literal["breakfast", "lunch", "dinner", "snacks", "desserts"]

class RecipeIngredients(BaseModel):
    fridge: list[str] = Field(..., min_length=1)
    pantry: list[str] = Field(default_factory=list)

class GeneratedRecipePayload(BaseModel):
    """Structured output parsed directly from Gemini."""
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
    username: str
    password: str

class BulkDeleteRequest(BaseModel):
    ids: list[str] = Field(..., min_length=1, max_length=100)

class BulkDeleteResponse(BaseModel):
    deletedIds: list[str]
    imagesDeleted: int
    notFoundIds: list[str]
```

**Notes:**
- **Security:** Recipe documents no longer store `deleteToken`; all deletions require a valid signed admin session cookie (`fridge_chef_admin`).
- **Tag normalization:** All tags are lowercased, trimmed, hyphenated (`"High Protein!"` → `"high-protein"`), deduplicated, and capped at 6 per recipe so the Word Cloud aggregates cleanly without near-duplicate splits.
- **GCS naming:** Dish images are stored at `recipes/{recipe_id}.jpg` (`imageName`), making cleanup on deletion deterministic (`storage.delete(doc["imageName"])`).
- **Firestore indexing:** Default single-field indexes on `createdAt` (descending), `category`, and `tags` (array-contains) cover all queries without requiring custom composite indexes.

---

## 7. API surface

### `POST /api/recipe`
- **Input:** `multipart/form-data` (`ingredients_text` optional, `fridge_photo` optional; at least one required).
- **Output:** `200 OK` with `StoredRecipe` (auto-saved to Firestore, includes `id`, `category`, `tags`, `description`, `cookingTime`).
- **Errors:** `400` invalid input, `422` unreadable photo, `502` upstream Gemini or Firestore failure.
- **Latency budget:** p95 <4.5s.

### `POST /api/dish-image`
- **Input:** `application/json`: `{"recipeId": "...", "imagePrompt": "...", "title": "..."}`.
- **Output:** `200 OK`: `{"imageName": "recipes/<id>.jpg", "imageUrl": "/api/images/recipes/<id>.jpg", "imageDataUrl": "data:image/jpeg;base64,...", "altText": "..."}`. Uploads JPEG to GCS and updates `imageName` on the Firestore document.
- **Errors:** `429` quota exhausted, `502` generation/upload error, `503` disabled. Frontend degrades gracefully while recipe remains saved.
- **Latency budget:** p95 <6.5s.

### `GET /api/recipes`
- **Input:** Query params: `q` (optional search string), `category` (optional enum), `tag` (optional normalized tag), `limit` (default 50, max 100).
- **Output:** `200 OK`: `{"recipes": [StoredRecipe, ...], "total": int}` sorted by `createdAt` descending.
- **Latency budget:** p95 <300ms.

### `GET /api/recipes/{recipe_id}`
- **Input:** Path param `recipe_id`.
- **Output:** `200 OK` with `StoredRecipe`.
- **Errors:** `404` if not found.

### `GET /api/categories`
- **Input:** None.
- **Output:** `200 OK`: `{"categories": [{"name": "breakfast", "label": "Breakfast", "count": 3}, ...]}` — always returns all 5 categories in fixed order (`breakfast`, `lunch`, `dinner`, `snacks`, `desserts`).

### `GET /api/tags`
- **Input:** Optional `limit` (default 60).
- **Output:** `200 OK`: `{"tags": [{"tag": "high-protein", "count": 6}, ...]}` sorted by descending count then alphabetically.

### `GET /api/images/{image_name:path}`
- **Input:** Path param `image_name` (validated to start with `recipes/` and contain no `..`).
- **Output:** `200 OK` raw image bytes with `Content-Type: image/jpeg` and `Cache-Control: public, max-age=86400`.
- **Errors:** `400` invalid path, `404` image not found.

### Admin Routes (`/admin-recipe` and `/api/admin/*`)
- **`GET /admin-recipe`** — Serves the unlisted `frontend/admin.html` console (never linked in the public UI).
- **`POST /api/admin/login`** — Input `{"username": "admin", "password": "..."}`. Verifies against `ADMIN_USERNAME` (default `"admin"`) and `ADMIN_PASSWORD` (`backend/.env`). Sets `HttpOnly`, `SameSite=Lax` signed cookie `fridge_chef_admin` (12h TTL) and returns `200 OK {"authenticated": true, "username": "admin"}`. Returns `401` on bad credentials or `503` if `ADMIN_PASSWORD` is unset.
- **`POST /api/admin/logout`** — Clears `fridge_chef_admin` cookie and returns `200 OK {"authenticated": false}`.
- **`GET /api/admin/me`** — Returns `200 OK {"authenticated": true, "username": "admin"}` if cookie is valid, else `401`.
- **`GET /api/admin/recipes`** — Requires valid admin cookie (`401` otherwise). Query params: `q` (matches recipe name, category, or tag words), `category` (optional), `limit` (default 100). Returns `RecipeListResponse`.
- **`DELETE /api/admin/recipes/{recipe_id}`** — Requires valid admin cookie (`401` otherwise). Deletes `imageName` from GCS (if present) and deletes the Firestore document. Returns `200 OK {"deleted": true, "id": ..., "imageDeleted": bool}` or `404`.
- **`POST /api/admin/recipes/bulk-delete`** — Requires valid admin cookie (`401` otherwise). Input `{"ids": [...]}`. Deletes each recipe's GCS image and Firestore document, returning `200 OK BulkDeleteResponse`.
- *(Removed: `GET /remove/{id}`, `POST /remove/{id}`, and `DELETE /api/recipes/{id}` are completely removed.)*

### `GET /api/health`
- **Output:** `200 OK` `{"status": "ok", "storage": "gcp" | "memory"}`.

---

## 8. Key trade-offs (with rejected alternatives)

### Decision: Proxy GCS images via `GET /api/images/{image_name}` vs. public GCS bucket URLs
- **Chose:** Keep the GCS bucket private (uniform bucket-level access) and stream dish images through FastAPI with `Cache-Control: public, max-age=86400`.
- **Considered:** Making the GCS bucket `allUsers:objectViewer` and storing public `https://storage.googleapis.com/...` URLs.
- **Considered:** Generating time-limited V4 signed URLs on every list request.
- **Why we picked this:** Many GCP sandbox/org projects enforce `iam.allowedPolicyMemberDomains` or `publicAccessPrevention`, which blocks public buckets, and signed URLs require service-account signing permissions (`iam.serviceAccounts.signBlob`). Streaming through `/api/images/...` works out of the box with standard `roles/storage.objectAdmin`, requires zero extra IAM setup, and keeps images cacheable in the browser. Trade-off: image bytes pass through Cloud Run (negligible at <5k DAU for ~100 KB JPEGs).

### Decision: Stateless HMAC-signed HttpOnly admin cookie at `/admin-recipe` vs. per-recipe removal URLs or OAuth
- **Chose:** Unlisted `/admin-recipe` login (`admin` + `ADMIN_PASSWORD` in `backend/.env`) issuing a stateless HMAC-SHA256 signed HttpOnly cookie (`fridge_chef_admin`, 12h TTL) protecting `/api/admin/*` single and bulk delete endpoints.
- **Considered:** Keeping per-recipe tokenized `/remove/{id}?token=...` links exposed in the UI.
- **Considered:** Adding Firebase Auth / Google OAuth for admin login.
- **Why we picked this:** Exposing removal links in the public UI is easy to lose and does not support browsing/searching/bulk-deleting old recipes. A stateless HMAC-signed cookie works across Cloud Run instances with zero session DB, zero third-party auth dependencies, and keeps admin credentials strictly in `backend/.env` / Cloud Run env vars.

### Decision: Auto-save recipe on `POST /api/recipe`, then patch `imageName` on `POST /api/dish-image`
- **Chose:** Persist the Firestore document immediately when the recipe is generated, and update `imageName` once the asynchronous dish photo finishes uploading to GCS.
- **Considered:** Waiting until both recipe and image finish before saving anything.
- **Why we picked this:** Preserves v1's fast progressive reveal (<4.5s) and guarantees that even if image generation fails or times out, the user's generated recipe is still safely saved in Firestore.

### Decision: In-Python keyword filtering & tag counting over Firestore documents vs. dedicated search/aggregation collections
- **Chose:** Read recent/all recipes from Firestore (capped at 500 in v2) and compute substring search across title/description/ingredients/tags and Word Cloud counts in Python.
- **Considered:** Maintaining a separate Firestore `tag_counts` counter collection with distributed transactions and a third-party search index (Algolia).
- **Why we picked this:** Eliminates counter-drift bugs on recipe deletion and avoids external services/billing. At <1,000 recipes, reading and aggregating in Python takes <150ms. We accept that >5,000 recipes will eventually require pagination + a dedicated tag-count doc or search index.

---

## 9. Risks & unknowns

- **Orphaned GCS image if Firestore delete fails (or vice versa)** — *Likelihood: low* — Mitigated by deleting the GCS blob first (ignoring 404 if already gone) and then deleting the Firestore document, logging any partial failure clearly.
- **Tag proliferation / messy casing in Word Cloud** — *Likelihood: medium* — Mitigated by strict prompt instructions (3–6 concise tags) plus deterministic `normalize_tags()` (lowercase, hyphenated, alphanumeric, deduplicated).
- **Invalid category returned by Gemini** — *Likelihood: low* — Mitigated by strict enum constraint in prompt + Pydantic validation with lowercase normalization (`"Dinner"` → `"dinner"`).
- **Cloud Run service account missing Firestore or GCS IAM roles** — *Likelihood: medium* — Mitigated by explicitly verifying/granting `roles/datastore.user` and `roles/storage.objectAdmin` on the Cloud Run service account during deployment.
- **Unauthenticated spam filling Firestore/GCS** — *Likelihood: medium (if URL is public)* — Accepted for v2 hackathon/personal scope; add per-IP rate limiting before broad public promotion.

---

## 10. Testing strategy

Tests use `pytest` and live in `backend/tests/`. All tests run 100% offline with `FakeGeminiClient`, `InMemoryRecipeRepository`, and `InMemoryImageStorage` — zero GCP credentials, zero network, \$0 cost.

**Unit tests (must have):**
- `validate_fridge_input()` — Accepts text-only, photo-only, and text+photo; rejects empty input, unsupported MIME types, and >10 MB files; truncates text at 1,500 chars.
- `normalize_tags()` — Lowercases, trims, replaces spaces/underscores with hyphens, strips punctuation, deduplicates preserving order, and caps at 6 tags.
- `parse_recipe_response()` — Parses valid JSON (including `category`, `description`, `tags`, `cookingTime`, `instructions`, `fridgeIngredients`, `pantryIngredients`, `auditNote`, `imagePrompt`); strips markdown code fences; normalizes category casing (`"Dinner"` → `"dinner"`); rejects invalid categories outside the 5 allowed values; raises `UnreadableFridgeError` on `{"unreadable": true}`; raises `ValueError` on missing required fields.
- `build_recipe_contents()` — Constructs text-only, photo-only, and multimodal parts accurately.
- `InMemoryRecipeRepository` — `save()`, `get()`, `update_image()`, `delete()`, `list_all()` filtering by `category`, `tag`, and keyword `query` (matching title, description, ingredients, and tags), `get_category_counts()` (always returning all 5 categories including 0-count ones), and `get_tag_counts()` (accurate descending frequencies).
- `admin_auth` (`verify_admin_credentials()`, `create_admin_session_token()`, `verify_admin_session_token()`) — Accepts matching `admin` + `ADMIN_PASSWORD`; rejects wrong username/password or empty configured password; verifies valid signed tokens; rejects tampered signatures and expired tokens.

**Integration tests (one per major flow, via FastAPI `TestClient` with mocked Gemini + in-memory Firestore/GCS):**
- **Generate & auto-save recipe flow** — `POST /api/recipe` → returns `200` with `id`, `category`, `tags` (and no `removeUrl`/`deleteToken`), and immediately persists the recipe so `GET /api/recipes` returns it.
- **Dish image generation & GCS persistence flow** — `POST /api/dish-image` with `recipeId` → uploads JPEG to `ImageStorage`, updates `imageName` on the saved recipe, and `GET /api/images/{imageName}` serves back the exact JPEG bytes.
- **Browse & search flow** — `GET /api/recipes?q=...`, `GET /api/recipes?category=dinner`, `GET /api/recipes?tag=high-protein`, `GET /api/categories`, and `GET /api/tags` all return accurate filtered results and counts.
- **Admin auth & search/delete flow** — Unauthenticated calls to `/api/admin/recipes`, `DELETE /api/admin/recipes/{id}`, and `POST /api/admin/recipes/bulk-delete` return `401`; `POST /api/admin/login` with wrong password returns `401`; valid login sets session cookie; `GET /api/admin/recipes?q=...` searches by name, category, and tag words; `DELETE /api/admin/recipes/{id}` deletes BOTH the Firestore record and GCS image (`404` afterward); `POST /api/admin/recipes/bulk-delete` deletes multiple recipes + images and reports `notFoundIds`; `POST /api/admin/logout` invalidates access; old `/remove/{id}` route returns `404`.
- **Unreadable photo & health flows** — `POST /api/recipe` with unreadable model response → `422` (nothing saved); `GET /api/health` → `200`.

**Deliberately not tested (and why):**
- **Live Gemini, live Firestore, and live GCS network calls** — Non-deterministic, requires credentials, and incurs cost; verified via smoke tests after Cloud Run deployment.
- **Visual CSS styling, Word Cloud layout aesthetics, and browser `<canvas>` compression** — Verified manually in desktop and mobile browsers (no Playwright/Cypress in v2).
- **Google Cloud SDK internals** — Tested upstream.

**Stack defaults:**
- Python → `pytest` + `httpx` in `backend/tests/`.

---

## 11. Rollout & monitoring

- **Rollout:** Implement & pass offline `pytest` suite → provision Firestore database (Native mode) and GCS bucket (`fridge-chef-images-corded-tensor-164401`) → deploy `app-storage` revision to Cloud Run → run live smoke tests (generate, browse all 4 tabs, test removal URL).
- **Feature flags:**
  - `ENABLE_DISH_IMAGE=true|false` — disables AI dish image generation if needed.
  - `STORAGE_BACKEND=gcp|memory` — allows running locally without GCP credentials.
- **Monitoring (structured stdout logs in Cloud Logging):**
  - `recipe_latency_ms` & `recipe_saved_id`
  - `image_latency_ms` & `image_upload_failed`
  - `recipe_deleted_id` (tracks removal URL usage)
  - `http_5xx_rate` across `/api/*`
- **Rollback plan:** Redeploy the previous Cloud Run revision (`fridge-chef-00002-ls4`)—stateless v1 ignores Firestore/GCS completely.

---

## 12. Cost & capacity

- **Per-submission AI cost:** ~\$0.025–\$0.045 (Gemini Flash + Gemini Image on Vertex AI).
- **Storage cost (at 1,000 saved recipes, ~150 KB JPEG each = ~150 MB total):**
  - Cloud Firestore: <10 MB storage, <50k reads/day → **\$0/month** (well inside GCP Free Tier: 1 GiB storage, 50k reads/day, 20k writes/day).
  - Cloud Storage: ~150 MB standard storage → **<\$0.05/month**.
- **What breaks at 10× scale (>10,000 recipes):** In-Python full-collection scan for search and tag counts slows down and increases Firestore read billing. Fix later: cursor pagination + a materialized `tag_counts` document + dedicated search index. Do not build now.

---

## 13. Open questions

- [ ] What GCS bucket name should we create in `corded-tensor-164401` (proposed: `fridge-chef-images-corded-tensor-164401` in `us-central1`)? — **Owner: Backend Eng**
- [ ] Is a Firestore Native-mode `(default)` database already provisioned in `corded-tensor-164401`, or should we create it during deployment? — **Owner: Backend Eng**

---

## 14. Out of scope (will not do)

- **No public user accounts or OAuth** — public library stays anonymous; only the unlisted `/admin-recipe` console uses single-admin password auth (`ADMIN_PASSWORD`).
- **No recipe edit/update APIs** — recipes are immutable once generated (except attaching `imageName` after dish-image upload) and can only be deleted by the admin in `/admin-recipe`.
- **No ratings, comments, or favorites tables** — out of scope for v2.
- **No third-party search engine (Algolia/Typesense/Elasticsearch)** — simple in-memory filtering over Firestore docs is sufficient for v2 scale.
- **No frontend build pipeline (React/Vite/Webpack)** — vanilla HTML/CSS/JS SPA served by FastAPI.
