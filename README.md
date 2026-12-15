# Fridge Chef

**Eat what you paid for. One balanced meal, zero store runs.**

Fridge Chef is a single-screen web app that turns whatever random ingredients are sitting in your fridge—typed into a box, uploaded as a photo of your open fridge, or both—into one practical, nutritionally balanced recipe and an AI-generated photo of the finished dish. Its culinary voice is a strict, no-nonsense budget planner focused on nutrition and zero food waste: you get a clear recipe, a **Budget & Nutrition Audit** explaining how your leftovers were stretched, and ingredients split into what came from your fridge versus basic pantry staples.

---

## Source of Truth (Design Docs)

The three design docs in the project root are the source of truth for the entire system—anyone joining the project can read them to understand why the app works the way it does:

- **[product.md](product.md)** — Product spec: target user and moment, I/O contract, magical moment, v1 scope and deliberate cuts, signature voice, and success metrics.
- **[ui.md](ui.md)** — UX design doc: single-screen layout, defining interaction, empty/loading/error/edge states, kitchen-ledger visual notes, and accessibility.
- **[engineering.md](engineering.md)** — Engineering design doc: architecture, data contracts, API surface, key trade-offs, risks, cost estimates, and the `pytest` testing strategy.

---

## Project Structure

```text
codingjam-fridge-chef/
├── BRIEF.md               # Original week-4 project brief
├── product.md             # Product Design Doc (source of truth)
├── ui.md                  # UX Design Doc (source of truth)
├── engineering.md         # Engineering Design Doc (source of truth)
├── README.md              # This file
├── backend/
│   ├── main.py            # FastAPI server, routes, and static frontend mount
│   ├── models.py          # Pydantic request/response schemas
│   ├── prompts.py         # Strict budget-nutritionist system prompt
│   ├── recipe_service.py  # Validation, multimodal prompt building, Gemini calls
│   ├── pyproject.toml     # Python dependencies (managed by uv)
│   ├── requirements.txt   # Pip-compatible dependency list
│   ├── .env.example       # Environment variable template
│   └── tests/             # Offline pytest unit & integration tests (mocked Gemini)
└── frontend/
    ├── index.html         # Single-screen "Fridge to Plate" UI
    ├── style.css          # Warm pantry kitchen-ledger styling
    └── app.js             # Client-side image compression & progressive reveal
```

---

## Install on a New Machine

### Prerequisites

- **Python 3.11+**
- **[uv](https://docs.astral.sh/uv/)** for Python dependency management:
  - macOS (Homebrew): `brew install uv`
  - macOS / Linux (installer): `curl -LsSf https://astral.sh/uv/install.sh | sh`
  - Windows (PowerShell): `powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"`
- A **Google Gemini API key** (from [Google AI Studio](https://aistudio.google.com/apikey)) or a Google Cloud project configured for Vertex AI.
  - *Note:* Recipe generation works on the Gemini Free Tier, while AI dish photo generation requires a billing-enabled API key or Vertex AI. If image quota is unavailable, the recipe still renders cleanly with a fallback notice.

### Setup Steps

1. Clone the repository and enter the backend directory:
   ```bash
   git clone <repo-url>
   cd codingjam-fridge-chef/backend
   ```

2. Install all runtime and test dependencies with `uv`:
   ```bash
   uv sync
   ```

3. Create your local environment file from the example template:
   ```bash
   cp .env.example .env
   ```

4. Edit `backend/.env` and add your credentials:
   ```dotenv
   GEMINI_API_KEY=your_api_key_here
   RECIPE_MODEL=gemini-4-hydrogen
   IMAGE_MODEL=gemini-3.1-flash-lite-image
   ENABLE_DISH_IMAGE=true
   ```
   *(Never commit `.env`—it is ignored by `.gitignore`.)*

---

## Running the Dev Server

FastAPI serves both the API (`/api/*`) and the vanilla HTML/CSS/JS frontend (`/`) from a single URL—no separate frontend server or Node.js build step is required.

From `codingjam-fridge-chef/backend`:

```bash
uv run uvicorn main:app --reload
```

Then open **http://localhost:8000** in your browser.

---

## Running Tests

The test suite mocks all Gemini API calls so it runs offline, deterministically, and at zero cost. From `codingjam-fridge-chef/backend`:

```bash
uv run pytest -v
```

---

## Deploy to Google Cloud Run

The project root includes a [Dockerfile](Dockerfile) and [.dockerignore](.dockerignore) configured for Google Cloud Run (listens on `0.0.0.0:$PORT`, runs as a non-root user, and never bundles local `.env` secrets).

### Option A: Deploy with Vertex AI (recommended on GCP)

Cloud Run's service account authenticates to Vertex AI automatically (grant it the `roles/aiplatform.user` IAM role):

```bash
cd codingjam-fridge-chef

gcloud run deploy fridge-chef \
  --source . \
  --region us-central1 \
  --allow-unauthenticated \
  --memory 512Mi \
  --timeout 60 \
  --set-env-vars "GOOGLE_CLOUD_PROJECT=$(gcloud config get-value project),GOOGLE_CLOUD_LOCATION=us-central1,RECIPE_MODEL=gemini-4-hydrogen,IMAGE_MODEL=gemini-3.1-flash-lite-image,ENABLE_DISH_IMAGE=true"
```

### Option B: Deploy with a Gemini API Key (via Secret Manager)

1. Store your key in Secret Manager:
   ```bash
   printf '%s' "YOUR_GEMINI_API_KEY" | gcloud secrets create gemini-api-key --data-file=-
   ```
2. Deploy and mount the secret as `GEMINI_API_KEY`:
   ```bash
   cd codingjam-fridge-chef

   gcloud run deploy fridge-chef \
     --source . \
     --region us-central1 \
     --allow-unauthenticated \
     --memory 512Mi \
     --timeout 60 \
     --set-secrets "GEMINI_API_KEY=gemini-api-key:latest" \
     --set-env-vars "RECIPE_MODEL=gemini-4-hydrogen,IMAGE_MODEL=gemini-3.1-flash-lite-image,ENABLE_DISH_IMAGE=true"
   ```

### Test the Container Locally (optional)

```bash
cd codingjam-fridge-chef
docker build -t fridge-chef .
docker run --rm -p 8080:8080 --env-file backend/.env fridge-chef
```

Then open **http://localhost:8080** (and verify `http://localhost:8080/api/health` returns `{"status":"ok"}`).
