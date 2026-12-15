# Fridge Chef — Engineering Design Doc

**Author:** TBD
**Status:** Draft v0.1
**Last updated:** 2026-12-14
**Reviewers:** TBD

---

## 1. Summary

Fridge Chef is a single-screen, stateless web application that turns a user's typed ingredients and/or an uploaded fridge photo into one balanced, zero-waste recipe and an AI-generated photo of the finished dish. Following the `reference/moodjar-example` pattern, the system consists of a single Python FastAPI backend that serves a vanilla HTML/CSS/JS frontend as static files and proxies calls to the Google Gemini API via the `google-genai` SDK. The key architectural decision is splitting recipe generation (`POST /api/recipe`) and dish image generation (`POST /api/dish-image`) into two sequential client calls so recipe text renders in under 4 seconds while the dish photo fades in progressively—and a failed image call never blocks dinner.

---

## 2. Assumptions

- **Target scale:** <5,000 DAU (~10,000 recipe generations/day) in v1.
- **Latency budget:** Recipe text p95 <4s; dish photo p95 <6s; combined end-to-end p95 <10s.
- **Platform:** Mobile-first responsive web app (no native iOS/Android apps).
- **Cost ceiling:** ≤\$0.05 per full recipe + dish photo generation; ≤\$200/month total AI spend at early v1 traffic.
- **Out of scope:** User accounts, persistence/history, multi-region deployment, and offline mode.

If any of these assumptions change (especially per-request cost ceiling or target scale), revisit sections 4, 8, and 12 before coding.

---

## 3. Goals & non-goals

**Goals (v1):**
- Accept text, an uploaded fridge photo (JPG/PNG/WebP), or both in a single submission and return one grounded, structured recipe in the strict budget-nutritionist voice.
- Generate one matching AI dish photo and render it progressively without blocking or shifting the recipe layout.
- Keep recipe text generation under 4s (p95) and full recipe + image reveal under 10s (p95) at ≤\$0.05 per submission.
- Handle unreadable photos, empty inputs, oversized uploads, and partial failures (recipe succeeds, image fails) gracefully.

**Non-goals (v1):**
- Designed for <5,000 DAU on a single stateless container/VM. Will not scale to 500k DAU without adding rate limiting, CDN caching, and horizontal autoscaling—and that is fine for v1.
- No database, no user accounts, no saved recipe history, and no session state on the server.
- No multi-turn chat, recipe regeneration loops, grocery APIs, or nutrition-database lookups (nutrition callouts are model-estimated).
- No multi-region failover or formal SLA beyond single-instance uptime.

---

## 4. Architecture

```mermaid
flowchart LR
  Browser[Vanilla JS Frontend] -->|1. POST /api/recipe multipart| API[FastAPI Backend]
  API -->|Multimodal JSON prompt| TextModel[(Gemini Flash Model)]
  TextModel -->|Structured Recipe + imagePrompt| API
  API -->|Recipe JSON| Browser
  Browser -->|2. POST /api/dish-image JSON| API
  API -->|Image prompt| ImageModel[(Gemini Image Model)]
  ImageModel -->|Base64 / Data URL| API
  API -->|Dish photo payload| Browser
```

**What's here:**
- **Vanilla HTML/CSS/JS Frontend** — Single-screen "Fridge to Plate" workspace served directly by FastAPI; handles client-side photo compression (`<canvas>`), multipart upload, skeleton loading, and progressive reveal.
- **FastAPI Backend (`backend/main.py`)** — Validates text/photo inputs, calls Gemini for structured recipe JSON and dish image generation, strips/validates responses, and serves the frontend static files at `/`.
- **Prompt & Validation Layer (`backend/prompts.py`, `backend/recipe_service.py`)** — Houses the strict budget-nutritionist system prompt, allowed pantry-staples list, pure input validators, and JSON response sanitizer/parser.
- **Google Gemini API (`google-genai` SDK)** — External multimodal text model for ingredient recognition + recipe JSON, and image generation model for the dish photo.

**What's deliberately NOT here:**
- **No database (SQLite/Postgres/Redis)** — v1 is strictly stateless and single-shot; there is nothing to persist.
- **No object storage (S3/GCS)** — Uploaded fridge photos stay in memory for the duration of one request and are immediately discarded; generated dish images are returned inline as base64 data URLs.
- **No frontend build toolchain (React/Vite/Webpack)** — Matching `reference/moodjar-example`, one screen with ~200 lines of JS does not justify a bundler or `node_modules`.
- **No background job queue (Celery/PubSub)** — Image generation takes 3–6s; a direct HTTP request with a 20s timeout is simpler and sufficient at v1 scale.

---

## 5. Key components

### Frontend Workspace (`frontend/index.html`, `frontend/style.css`, `frontend/app.js`)
- **Responsibility:** Render the single-screen composer and recipe card, compress uploaded fridge photos client-side before upload, and orchestrate the two-step progressive reveal (`recipe` then `dish-image`).
- **Tech choice:** Vanilla HTML5, CSS3, and ES6 JavaScript (no framework), served via FastAPI `StaticFiles`.
- **Why this choice:** Matches `reference/moodjar-example`, eliminates build/deploy complexity, and loads near-instantly on mobile kitchen Wi-Fi.
- **Interface:** Consumes `POST /api/recipe` (`FormData`) and `POST /api/dish-image` (`application/json`); exposes client helpers `compressImage(file, maxDim, quality)` and `renderRecipe(recipe)` internally.

### FastAPI Server (`backend/main.py`)
- **Responsibility:** Expose HTTP endpoints, enforce request limits and CORS, wire up the Gemini client, map exceptions to user-facing HTTP errors, and mount static frontend assets.
- **Tech choice:** Python 3.11+, FastAPI, Uvicorn, `python-multipart`, `python-dotenv`.
- **Why this choice:** Directly mirrors `reference/moodjar-example`; fast async I/O, built-in Pydantic validation, and zero friction to run locally with `uv`.
- **Interface:** `POST /api/recipe`, `POST /api/dish-image`, `GET /api/health`, plus static mount at `/`.

### Recipe & Validation Service (`backend/recipe_service.py`)
- **Responsibility:** Validate text/image inputs, construct multimodal Gemini content parts, parse and validate the structured JSON recipe response, and build dish-image requests.
- **Tech choice:** Pure Python functions + Pydantic v2 models + `google-genai` SDK.
- **Why this choice:** Isolating pure validation and parsing logic from FastAPI routes makes unit testing fast and deterministic without spinning up HTTP or hitting live AI endpoints.
- **Interface:**
  - `validate_fridge_input(text: str | None, image_bytes: bytes | None, content_type: str | None) -> ValidatedInput`
  - `parse_recipe_response(raw_text: str) -> RecipeResponse`
  - `build_recipe_contents(validated: ValidatedInput) -> list[types.Content]`
  - `generate_recipe(client, validated: ValidatedInput) -> RecipeResponse`
  - `generate_dish_image(client, image_prompt: str) -> DishImageResponse`

### Prompt Configuration (`backend/prompts.py`)
- **Responsibility:** Define the strict, nutrition-focused budget planner system prompt, assumed pantry staples, unreadable-image detection rules, and JSON output schema instructions.
- **Tech choice:** Plain Python module of string constants and schema helpers.
- **Why this choice:** Keeps prompt iteration clean, diffable in Git, and decoupled from route plumbing (same pattern as `reference/moodjar-example/backend/prompts.py`).
- **Interface:** `RECIPE_SYSTEM_PROMPT`, `PANTRY_STAPLES`, `IMAGE_STYLE_PREFIX`.

---

## 6. Data model

No database tables exist in v1. All data structures are transient request/response contracts.

```python
# backend/models.py
from pydantic import BaseModel, Field

class RecipeResponse(BaseModel):
    title: str = Field(..., min_length=2, max_length=120)
    prepTime: str = Field(..., examples=["20 min"])
    servings: int = Field(..., ge=1, le=12)
    auditNote: str = Field(..., min_length=10, max_length=400)
    fridgeIngredients: list[str] = Field(..., min_length=1)
    pantryIngredients: list[str] = Field(default_factory=list)
    steps: list[str] = Field(..., min_length=1)
    imagePrompt: str = Field(..., min_length=10, max_length=400)

class DishImageRequest(BaseModel):
    imagePrompt: str = Field(..., min_length=5, max_length=400)
    title: str = Field(..., min_length=2, max_length=120)

class DishImageResponse(BaseModel):
    imageDataUrl: str  # "data:image/jpeg;base64,..."
    altText: str
```

```typescript
// Frontend JSON shape (matches Pydantic models above)
type RecipeResponse = {
  title: string;
  prepTime: string;
  servings: number;
  auditNote: string;
  fridgeIngredients: string[];
  pantryIngredients: string[];
  steps: string[];
  imagePrompt: string;
};

type DishImageResponse = {
  imageDataUrl: string;
  altText: string;
};
```

**Notes:**
- **Retention:** Zero server-side persistence. Uploaded fridge photos exist only in RAM during `POST /api/recipe` and are garbage-collected when the request finishes.
- **PII handling:** Fridge photos could accidentally capture personal items or reflections; discarding raw bytes immediately without logging image payloads minimizes privacy exposure.
- **Denormalization:** `imagePrompt` is returned by `POST /api/recipe` and passed back to `POST /api/dish-image` by the client so the backend remains 100% stateless.

---

## 7. API surface

### `POST /api/recipe`

- **Input:** `multipart/form-data`
  - `ingredients_text`: optional `string` (trimmed, max 1,500 chars)
  - `fridge_photo`: optional `UploadFile` (`image/jpeg`, `image/png`, or `image/webp`, max 10 MB; client compresses to ≤1280px JPEG before upload)
  - Rule: At least one of `ingredients_text` (≥2 non-whitespace chars) or `fridge_photo` must be provided.
- **Output:** `200 OK` with `RecipeResponse` JSON.
- **Errors:**
  - `400 Bad Request` — Both text and photo missing, unsupported MIME type, or file >10 MB. Client displays inline validation error without clearing user input.
  - `422 Unprocessable Entity` — Model returns `"unreadable": true` (e.g., blurry/non-food photo with no usable text). Client displays chef-voiced prompt to retake photo or type ingredients.
  - `502 Bad Gateway` / `504 Gateway Timeout` — Upstream Gemini error, malformed JSON after strip, or >15s timeout. Client shows inline retry card preserving inputs.
- **Latency budget:** p95 <4s end-to-end (client compression <200ms, upload <300ms, Gemini Flash multimodal call <3.2s, JSON parse/render <300ms).

### `POST /api/dish-image`

- **Input:** `application/json` matching `DishImageRequest` (`imagePrompt`, `title`).
- **Output:** `200 OK` with `DishImageResponse` (`imageDataUrl`, `altText`).
- **Errors:**
  - `400 Bad Request` — Missing or empty `imagePrompt`.
  - `502 Bad Gateway` / `504 Gateway Timeout` — Image model failure, safety refusal, or >20s timeout. Client silently degrades to the understated "Dish photo unavailable—recipe is ready to cook" strip without affecting the rendered recipe.
- **Latency budget:** p95 <6s end-to-end (runs asynchronously after `POST /api/recipe` returns).

### `GET /api/health`

- **Input:** None.
- **Output:** `200 OK` `{"status": "ok"}`.
- **Errors:** None.
- **Latency budget:** <50ms.

---

## 8. Key trade-offs (with rejected alternatives)

### Decision: Split `POST /api/recipe` and `POST /api/dish-image` vs. single combined endpoint
- **Chose:** Two sequential endpoints (`POST /api/recipe` returns recipe JSON + `imagePrompt`; frontend renders the recipe immediately and fires `POST /api/dish-image`).
- **Considered:** Single `POST /api/generate` endpoint that generates both recipe and image before returning.
- **Considered:** Server-Sent Events (SSE) streaming both recipe chunks and image payload over one connection.
- **Why we picked this:** A single blocking endpoint forces the user to stare at a spinner for 8–10 seconds and couples recipe availability to image generation reliability. Splitting into two simple REST calls delivers progressive reveal (recipe in <4s), guarantees a failed image never blocks dinner, and avoids SSE framing complexity. The trade-off is one extra HTTP round-trip (~50ms) and exposing `imagePrompt` in the client payload.

### Decision: Vanilla HTML/CSS/JS served by FastAPI vs. React/Next.js
- **Chose:** Vanilla HTML, CSS, and ES6 JS served directly by FastAPI (`StaticFiles`), matching `reference/moodjar-example`.
- **Considered:** Vite + React SPA with a separate frontend dev server.
- **Considered:** Next.js full-stack app (TypeScript API routes + React).
- **Why we picked this:** The entire UI is a single screen with one form and one result card. Vanilla JS removes build pipelines, dependency churn, and dual-server CORS headaches while keeping local startup to one command (`uv run uvicorn main:app --reload`). We give up component-level TypeScript checking and React state ergonomics, which is acceptable for <300 lines of frontend code.

### Decision: Client-side `<canvas>` compression + in-memory multipart upload vs. raw upload or cloud storage
- **Chose:** Resize and compress fridge photos in the browser to ≤1280px JPEG (~200–400 KB) before uploading via `multipart/form-data`, passing bytes directly to Gemini in memory.
- **Considered:** Uploading raw 8–12 MB phone photos directly to FastAPI.
- **Considered:** Presigned S3/GCS upload URLs with server-side fetch.
- **Why we picked this:** Modern phone photos are 8–12 MB, which blows the latency budget on home Wi-Fi and wastes multimodal tokens. Client-side canvas resizing cuts payload size by >95% with zero infrastructure. We give up original-resolution EXIF inspection and assume browsers support `<canvas>` (universal on modern mobile/desktop).

### Decision: Fresh `genai.Client()` per request with env-based model selection
- **Chose:** Instantiate `genai.Client()` per request (auto-detecting `GEMINI_API_KEY` vs. Vertex AI via env vars) and configure models via `RECIPE_MODEL` (default `gemini-3-flash-preview`, matching `reference/moodjar-example`) and `IMAGE_MODEL` (default `gemini-2.5-flash-image` / Imagen via `google-genai`), overridable via `.env`.
- **Considered:** Hardcoding a single model name and global singleton client.
- **Why we picked this:** `reference/moodjar-example` explicitly notes per-request client creation avoids `pyOpenSSL` SSL context reuse errors in async FastAPI, and env-configurable model names let us swap models if pricing or latency shifts without code changes.

---

## 9. Risks & unknowns

- **Hallucinated non-pantry ingredients** — *Likelihood: medium* — Mitigated by strict system prompt rules ("ONLY use ingredients explicitly listed or clearly visible in the photo, plus the allowed pantry staples list"), explicit `fridgeIngredients` vs. `pantryIngredients` schema split, and low temperature (`0.4`).
- **Dark, blurry, or non-food fridge photos** — *Likelihood: high* — Mitigated by instructing the model to return `{"unreadable": true, "reason": "..."}` rather than guessing when no food is identifiable, mapped to HTTP `422` with a clear retry prompt.
- **Dish image generation latency or safety false-positives** — *Likelihood: medium* — Mitigated by decoupling `POST /api/dish-image` so the recipe is already readable, enforcing a 20s timeout, and rendering a clean fallback strip if image generation fails.
- **Malformed JSON from Gemini** — *Likelihood: low* — Mitigated by `response_mime_type="application/json"`, defensive markdown-fence stripping (matching `reference/moodjar-example`), and strict Pydantic validation returning a clean `502` retryable error.
- **Abuse / runaway API bill on public URL** — *Likelihood: medium (if shared publicly)* — Accepted for local/hackathon v1; before any public launch, add simple IP-based rate limiting (e.g., 10 requests/min/IP) at the reverse proxy or FastAPI middleware.

---

## 10. Testing strategy

Tests use `pytest` and live in `backend/tests/`. All tests run offline with mocked `google-genai` clients so CI and local TDD loops stay fast (<2s) and cost \$0.

**Unit tests (must have):**
- `validate_fridge_input()` — Accepts text-only, photo-only, and text+photo; rejects empty/whitespace-only input with no photo; rejects unsupported MIME types (e.g., `application/pdf`, `image/gif`); rejects photos exceeding 10 MB; truncates text safely at 1,500 chars.
- `parse_recipe_response()` — Parses valid JSON into `RecipeResponse`; strips leading/trailing markdown code fences (` ```json ... ``` `) before parsing; raises a typed `UnreadableFridgeError` when payload contains `{"unreadable": true}`; raises `ValueError` when required fields (`title`, `fridgeIngredients`, `steps`, `auditNote`, `imagePrompt`) are missing or empty.
- `build_recipe_contents()` — Builds text-only prompt parts when no photo is provided; attaches `types.Part.from_bytes(...)` with the correct MIME type when a photo is provided; combines both cleanly when text and photo are submitted together.
- `format_dish_image_response()` — Encodes raw image bytes and MIME type into a valid `data:image/...;base64,...` data URL and generates descriptive `altText` from the recipe title.

**Integration tests (one per major flow, via FastAPI `TestClient` with mocked Gemini client):**
- **Text-only recipe flow** — `POST /api/recipe` with `ingredients_text="spinach, 2 eggs, leftover rice"` → returns `200` with valid `RecipeResponse` schema (`title`, `auditNote`, `fridgeIngredients`, `pantryIngredients`, `steps`, `imagePrompt`).
- **Photo + text recipe flow** — `POST /api/recipe` with a minimal valid JPEG byte payload + `ingredients_text` → passes multimodal parts to mocked Gemini client and returns `200` with valid `RecipeResponse`.
- **Unreadable photo flow** — `POST /api/recipe` with photo where mocked Gemini returns `{"unreadable": true}` → returns `422` with user-facing error detail.
- **Dish image flow** — `POST /api/dish-image` with valid `imagePrompt` and `title` → returns `200` with `imageDataUrl` starting with `data:image/` and non-empty `altText`.
- **Health check flow** — `GET /api/health` → returns `200` `{"status": "ok"}`.

**Deliberately not tested (and why):**
- **Live Gemini API responses & recipe quality** — Non-deterministic, slow, and costs money; we test our request construction, client invocation, and response parsing, not Google's model weights.
- **Visual layout, CSS styling, and animation timing** — Purely visual; verified manually by a human on desktop and mobile viewports.
- **Browser `<canvas>` image compression & DOM rendering** — No Playwright/Cypress/browser automation in v1; verified manually during QA.
- **Third-party `google-genai` and FastAPI internals** — Tested upstream by their maintainers.

**Stack defaults:**
- Python → `pytest` + `httpx` (for FastAPI `TestClient`), located in `backend/tests/`.

---

## 11. Rollout & monitoring

- **Rollout:** Local verification with real fridge photos (well-lit, dark, cluttered, and text-only) → deploy single container to Cloud Run / Fly.io for internal testing (10–20 testers) → share v1 link.
- **Feature flags:** One environment toggle `ENABLE_DISH_IMAGE=true|false` so dish image generation can be turned off immediately if image API latency spikes or budget runs hot, without breaking recipes.
- **Monitoring (structured stdout logs):**
  - `recipe_latency_ms` (p50 / p95) — alerts if recipe generation exceeds 5s.
  - `image_latency_ms` & `image_error_rate` — alerts if dish image failure rate exceeds 10%.
  - `http_5xx_rate` on `/api/recipe` — alerts on upstream Gemini outages or prompt/JSON parsing regressions.
  - `unreadable_422_rate` — tracks whether fridge photo recognition is failing too often on real user photos.
- **Rollback plan:** Flip `ENABLE_DISH_IMAGE=false` for image-side issues, or redeploy the previous container revision (stateless app = zero migration rollback).

---

## 12. Cost & capacity

- **Per-submission cost (rough estimate):**
  - Multimodal recipe call (Gemini Flash, ~1,200 input tokens including compressed image + ~500 output tokens): ~\$0.001–\$0.003.
  - Dish image generation (1 image per recipe): ~\$0.02–\$0.04.
  - Total per full submission: ~\$0.025–\$0.045 (within the ≤\$0.05 ceiling).
- **Monthly budget at v1 scale (1,000 active users × 4 recipes/month = 4,000 submissions):** ~\$100–\$180/month in Gemini API spend + <\$15/month for a single Cloud Run / Fly.io instance.
- **What breaks at 10× scale (40,000 submissions/month):** Gemini API rate limits (RPM) on image generation and monthly AI spend (~\$1,500/month) hit first—not CPU or RAM. At that point, we would add per-IP rate limiting, request queueing/backoff, and a cheaper/cached image strategy. Do not build any of that now.

---

## 13. Open questions

- [ ] Which exact Gemini image model ID is enabled on our target API key / Vertex AI project (`gemini-2.5-flash-image` vs. `imagen-3.0-generate-002`)? — **Owner: Backend Eng**
- [ ] What is the exact default list of assumed `PANTRY_STAPLES` (currently: salt, black pepper, cooking oil, water, basic dried spices)? — **Owner: PM**
- [ ] Do we need a lightweight IP rate limiter before sharing the deployed URL outside the team? — **Owner: Backend Eng**

---

## 14. Out of scope (will not do)

- **No auth service, login, or session middleware** — v1 is anonymous and stateless; would only add if saved recipe history becomes a v2 requirement.
- **No database or schema migrations** — Zero persistence in v1.
- **No cloud object storage (S3/GCS) or image CDN** — Fridge photos are processed in-memory and discarded; dish photos are returned inline as data URLs.
- **No frontend bundler, TypeScript build step, or SPA router** — Single static HTML/CSS/JS screen served by FastAPI.
- **No browser automation / E2E test suite (Playwright/Cypress)** — Backend `pytest` unit + integration tests cover the contract; UI is verified manually.
- **No streaming token-by-token text rendering** — Structured JSON response from Gemini Flash returns in <4s; waiting for the complete JSON avoids partial-JSON parser hacks.
