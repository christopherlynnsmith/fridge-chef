# Fridge Chef

**Eat what you paid for. One balanced meal, zero store runs—automatically saved to your kitchen library.**

Fridge Chef is a web app that turns whatever random ingredients are sitting in your fridge—typed into a box, uploaded as a photo of your open fridge, or both—into one practical, nutritionally balanced recipe and an AI-generated photo of the finished dish. Its culinary voice is a strict, no-nonsense budget planner focused on nutrition and zero food waste: every recipe includes a **Budget & Nutrition Audit**, splits ingredients into what came from your fridge versus basic pantry staples, and automatically categorizes (`breakfast`, `lunch`, `dinner`, `snacks`, `desserts`), tags, and saves itself so you can search and browse your growing budget cookbook across four views:

- **Home** — Search saved recipes, generate a new meal from your fridge, and view recently generated recipes.
- **Recipes** — Browse and filter every saved recipe in your library.
- **Categories** — Filter saved meals across the 5 meal categories with live counts.
- **Word Cloud** — Explore an interactive frequency cloud of all AI-generated tag words and click any tag to view matching recipes.

The public app requires no login. Recipe management lives at an unlisted **Admin Console (`/admin-recipe`)**—not linked anywhere in the public UI—where an admin user (`admin` + `ADMIN_PASSWORD` from `backend/.env`) can view all saved recipes with their tag words, search/filter by recipe name, category, or tag words, and permanently delete single or bulk-selected recipes (removing both the Firestore document and its Google Cloud Storage dish photo after a confirmation prompt).

---

## Source of Truth (Design Docs)

The three design docs in the project root are the source of truth for the entire system—anyone joining the project can read them to understand why the app is built the way it is:

- **[product.md](product.md)** — Product spec: target user and moment, I/O contract, magical moment, v2 scope and deliberate cuts, signature voice, `/admin-recipe` management requirements, and success metrics.
- **[ui.md](ui.md)** — UX design doc: 4-tab layout (`Home`, `Recipes`, `Categories`, `Word Cloud`), defining interaction, Recipe Detail Overlay, unlisted `/admin-recipe` login and bulk-delete confirmation UI, visual notes, and accessibility.
- **[engineering.md](engineering.md)** — Engineering design doc: Firestore recipe schema, Cloud Storage image design, HMAC-cookie admin auth, API surface, key trade-offs, risks, cost estimates, and the offline `pytest` testing strategy.

---

## Project Structure

```text
codingjam-fridge-chef/
├── BRIEF.md               # Project brief
├── product.md             # Product Design Doc (source of truth)
├── ui.md                  # UX Design Doc (source of truth)
├── engineering.md         # Engineering Design Doc (source of truth)
├── README.md              # This file
├── Dockerfile             # Google Cloud Run container image
├── .dockerignore          # Excludes local .env, .venv, tests, and docs
├── .github/workflows/
│   └── deploy-cloud-run.yml # GitHub Actions: pytest → Artifact Registry → Cloud Run
├── scripts/
│   ├── infra-setup.sh     # Idempotent gcloud setup & Cloud Run deploy script
│   └── github-cicd-setup.sh # One-time WIF, Artifact Registry & Secret Manager setup
├── backend/
│   ├── main.py            # FastAPI server, public & /api/admin/* routes, static mount
│   ├── admin_auth.py      # Constant-time admin login & HMAC-SHA256 session cookies
│   ├── models.py          # Pydantic recipe schema & API models
│   ├── prompts.py         # Strict budget-nutritionist prompt + categorization/tags
│   ├── recipe_service.py  # Input validation, tag normalization, Gemini helpers
│   ├── storage.py         # Firestore + GCS adapters (with in-memory fallback)
│   ├── pyproject.toml     # Python dependencies (managed by uv)
│   ├── requirements.txt   # Pip-compatible dependency list
│   ├── .env.example       # Environment variable template
│   └── tests/             # Offline pytest unit & integration tests (mocked)
└── frontend/
    ├── index.html         # 4-tab public SPA (Home, Recipes, Categories, Word Cloud)
    ├── style.css          # Warm pantry kitchen-ledger styling (public + admin)
    ├── app.js             # Hash routing, image compression, progressive reveal
    ├── admin.html         # Unlisted /admin-recipe login & management console
    └── admin.js           # Admin search, tag display, single & bulk delete modal
```

---

## Install on a New Machine

### Prerequisites

- **Python 3.11+**
- **[uv](https://docs.astral.sh/uv/)** for Python dependency management:
  - macOS (Homebrew): `brew install uv`
  - macOS / Linux (installer): `curl -LsSf https://astral.sh/uv/install.sh | sh`
  - Windows (PowerShell): `powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"`
- A **Google Gemini API key** (from [Google AI Studio](https://aistudio.google.com/apikey)) or a Google Cloud project configured for Vertex AI, Firestore, and Cloud Storage.
  - *Note:* Recipe generation works on the Gemini Free Tier, while AI dish photo generation requires a billing-enabled API key or Vertex AI. If image quota is unavailable, the recipe still saves and renders cleanly with a fallback notice.

### Setup Steps

1. Clone the repository and enter the backend directory:
   ```bash
   git clone https://github.com/christopherlynnsmith/fridge-chef.git
   cd fridge-chef/backend
   ```

2. Install all runtime and test dependencies with `uv`:
   ```bash
   uv sync
   ```

3. Create your local environment file from the example template:
   ```bash
   cp .env.example .env
   ```

4. Edit `backend/.env` and add your credentials (including a strong generated password for the `/admin-recipe` console):
   ```dotenv
   GEMINI_API_KEY=your_api_key_here
   RECIPE_MODEL=gemini-4-hydrogen
   IMAGE_MODEL=gemini-3.1-flash-lite-image
   ENABLE_DISH_IMAGE=true
   ADMIN_USERNAME=admin
   ADMIN_PASSWORD=your_strong_generated_password
   # Optional: set GCS_BUCKET_NAME + GOOGLE_CLOUD_PROJECT to use Firestore & GCS locally
   # Otherwise defaults to in-memory storage for quick local dev.
   ```
   *(Never commit `.env`—it is ignored by `.gitignore`.)*

---

## Running the Dev Server

FastAPI serves both the API (`/api/*`, `/admin-recipe`) and the vanilla HTML/CSS/JS frontend (`/`) from a single URL—no separate frontend server or Node.js build step is required.

From `backend/`:

```bash
uv run uvicorn main:app --reload
```

Then open:
- **Public app:** http://localhost:8000
- **Admin console (unlisted):** http://localhost:8000/admin-recipe *(sign in with `admin` and `ADMIN_PASSWORD` from `backend/.env`)*

---

## Running Tests

The test suite mocks Gemini, Firestore, and Cloud Storage so all 42 tests run offline, deterministically, and at zero cost. From `backend/`:

```bash
uv run pytest -v
```

---

## Deploy to Google Cloud Run (with Firestore & Cloud Storage)

Run the idempotent setup and deploy script from the project root:

```bash
./scripts/infra-setup.sh
```

This enables the required GCP APIs, creates the `fridge-chef` Firestore Native-mode database and `gs://fridge-chef-images-<project>` Cloud Storage bucket in `us-central1`, grants the Cloud Run service account the needed IAM roles (`roles/aiplatform.user`, `roles/datastore.user`, `roles/storage.objectAdmin`), and deploys the container to Cloud Run.

### Firestore Collection & Cloud Storage Details

- **Firestore Database:** `fridge-chef` (Native mode, configurable via `FIRESTORE_DATABASE`)
- **Firestore Collection:** `recipes` (configurable via `FIRESTORE_COLLECTION`), keyed by UUID `id`
- **Document fields:** `id`, `title`, `description`, `category` (`breakfast` | `lunch` | `dinner` | `snacks` | `desserts`), `tags`, `ingredients` (`fridge` + `pantry`), `instructions`, `cookingTime`, `servings`, `auditNote`, `imageName`, `imagePrompt`, `createdAt`
- **When and how the `recipes` collection is created:** Cloud Firestore is schemaless—there is no separate create-collection step in `gcloud` or `scripts/infra-setup.sh`. The `recipes` collection is created **automatically on the first recipe generation**, when `POST /api/recipe` calls `FirestoreRecipeRepository.save()` (`backend/storage.py`) and writes the first document via `collection.document(id).set(doc)`. Likewise, Firestore automatically hides an empty collection in the Cloud Console if all recipe documents are deleted, and recreates it on the next generated recipe.
- **Cloud Storage Bucket:** `gs://fridge-chef-images-<project>` (uniform bucket-level access). Generated dish photos are uploaded as `recipes/<recipe_id>.jpg` (`imageName` stored on the Firestore document) and streamed through `GET /api/images/recipes/<recipe_id>.jpg`. Deleting one or more recipes from `/admin-recipe` deletes both the Firestore document(s) and their GCS dish image(s).

---

## CI/CD: GitHub Actions → Artifact Registry → Cloud Run

[.github/workflows/deploy-cloud-run.yml](.github/workflows/deploy-cloud-run.yml) automates testing, container builds, Artifact Registry tagging, and Cloud Run deployment using **keyless Workload Identity Federation (WIF)** and **Secret Manager** for `ADMIN_PASSWORD`.

### Triggers
- **Automatic:** Every push to `app-storage` (ignoring `*.md` and `scripts/**`).
- **Manual:** **GitHub → Actions → Deploy Fridge Chef to Cloud Run → Run workflow** (supports an optional `custom_tag` input such as `v0.2`).

### Image Tagging
Each build pushes a `linux/amd64` image to `us-central1-docker.pkg.dev/<PROJECT_ID>/fridge-chef/fridge-chef` with:
- `<branch>-<short-sha>` (immutable tag deployed to Cloud Run, e.g., `app-storage-5a0f43f`)
- `latest` (floating tag)
- `<custom_tag>` (optional, when supplied via manual dispatch)

### One-Time Setup
1. Provision Artifact Registry, Workload Identity Federation, the `github-deployer` service account, and the `fridge-chef-admin-password` secret in Secret Manager:
   ```bash
   ./scripts/github-cicd-setup.sh
   ```
2. Copy the printed **Repository Secrets** (`GCP_WIF_PROVIDER`, `GCP_DEPLOY_SA`) and **Repository Variables** (`GCP_PROJECT_ID`, `GCP_REGION`, `AR_REPOSITORY`, `CLOUD_RUN_SERVICE`, `FIRESTORE_DATABASE`, `GCS_BUCKET_NAME`, `ADMIN_SECRET_NAME`) into GitHub under **Settings → Secrets and variables → Actions**.
