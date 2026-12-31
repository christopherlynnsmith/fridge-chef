# GitHub Actions CI/CD Plan: Artifact Registry → Google Cloud Run

## Goal

Set up an automated and manually triggerable GitHub Actions workflow that tests, builds, tags, pushes the Fridge Chef container image to **Google Artifact Registry**, and deploys the newly built image to **Google Cloud Run** (`fridge-chef` in `us-central1`, project `corded-tensor-164401`).

> [!IMPORTANT]
> **Confirmed Requirements:**
> - **Keyless Authentication Only:** GitHub Actions MUST authenticate to GCP using **Workload Identity Federation (WIF)** via OIDC (`id-token: write`). No long-lived service-account JSON keys will be created or stored in GitHub Secrets.
> - **Secret Manager for Admin Credentials:** `ADMIN_PASSWORD` MUST be stored in **Google Cloud Secret Manager** (`fridge-chef-admin-password`) and mounted into Cloud Run at deployment time (`--set-secrets="ADMIN_PASSWORD=fridge-chef-admin-password:latest"`).

```mermaid
flowchart LR
  Trigger["Push to app-storage\nor Manual workflow_dispatch"] --> Test["Job 1: Test Gate\n(uv sync + pytest)"]
  Test --> Auth["Job 2: Keyless GCP Auth\n(Workload Identity Federation)"]
  Auth --> Build["Docker Build (linux/amd64)\nTag: app-storage-<sha> & latest"]
  Build --> AR["Push to Artifact Registry\nus-central1-docker.pkg.dev/.../fridge-chef"]
  AR --> Deploy["Deploy to Cloud Run\n(immutable SHA tag + Secret Manager)"]
  Deploy --> Verify["Smoke Check\nGET /api/health"]
```

---

## Key Design Decisions

1. **Keyless Authentication via Workload Identity Federation (Required)**
   - Use `google-github-actions/auth@v2` with **Workload Identity Federation (WIF)** (`workload_identity_provider` + `service_account`) and `permissions: { contents: read, id-token: write }`—zero static JSON keys anywhere.
   - Restrict the WIF OIDC provider (`https://token.actions.githubusercontent.com`) with attribute condition `assertion.repository == 'christopherlynnsmith/fridge-chef'` so only this repository can exchange tokens.
   - Use a dedicated least-privilege deployer service account (`github-deployer@corded-tensor-164401.iam.gserviceaccount.com`) with only:
     - `roles/artifactregistry.writer` (push Docker images)
     - `roles/run.admin` (deploy Cloud Run revisions)
     - `roles/iam.serviceAccountUser` (attach the Cloud Run runtime service account)
   - Bind `roles/iam.workloadIdentityUser` on `github-deployer` strictly to `principalSet://iam.googleapis.com/projects/<PROJECT_NUMBER>/locations/global/workloadIdentityPools/github-pool/attribute.repository/christopherlynnsmith/fridge-chef`.

2. **Image Tagging Strategy**
   - Artifact Registry path: `us-central1-docker.pkg.dev/<PROJECT_ID>/fridge-chef/fridge-chef`
   - Every build pushes **two tags** (or three if a custom tag is passed during manual dispatch):
     - **Immutable release tag:** `app-storage-<7-char-sha>` (e.g., `app-storage-5a0f43f`) — used as the exact `--image` target for Cloud Run so every revision traces cleanly to a commit and rollbacks are deterministic.
     - **Floating tag:** `latest` — always points to the most recently built image in Artifact Registry.
     - **Optional manual tag:** `workflow_dispatch` accepts an optional `custom_tag` input (e.g., `v0.2`) that is also applied when provided.

3. **Triggers & Concurrency**
   - **Automatic:** `on.push.branches: [app-storage]` (with `paths-ignore` for pure doc edits like `*.md` so README tweaks don't trigger unnecessary builds).
   - **Manual:** `on.workflow_dispatch` (with optional `custom_tag` input) so you can deploy anytime from the GitHub Actions tab.
   - **Concurrency:** `concurrency: { group: deploy-fridge-chef-${{ github.ref }}, cancel-in-progress: false }` so rapid pushes queue cleanly instead of racing Cloud Run deployments.

4. **Admin Password in Google Cloud Secret Manager (Required)**
   - Store `ADMIN_PASSWORD` in **Google Cloud Secret Manager** as `fridge-chef-admin-password` (never in workflow YAML, GitHub Secrets, or plaintext Cloud Run env vars).
   - Grant the Cloud Run runtime service account `roles/secretmanager.secretAccessor` specifically on `fridge-chef-admin-password` (least privilege).
   - Mount the secret during Cloud Run deployment via `--set-secrets="ADMIN_PASSWORD=fridge-chef-admin-password:latest"` alongside `ADMIN_USERNAME=admin`.

---

## Proposed File Changes

### 1. GitHub Actions Workflow
#### [NEW] `.github/workflows/deploy-cloud-run.yml`
- **Job 1 (`test`):** Checks out code, installs `uv` (`astral-sh/setup-uv`), runs `uv sync` and `uv run pytest -v` in `backend/` (all 42 offline tests must pass before building).
- **Job 2 (`build-and-deploy`, `needs: test`):**
  - Requires `permissions: { contents: read, id-token: write }` for WIF.
  - Authenticates via `google-github-actions/auth@v2` and configures Docker via `gcloud auth configure-docker us-central1-docker.pkg.dev`.
  - Computes `SHORT_SHA` (`${GITHUB_SHA::7}`), builds `linux/amd64` image with Docker Buildx layer caching (`type=gha`), tags with `app-storage-${SHORT_SHA}`, `latest` (and optional `custom_tag`), and pushes to Artifact Registry.
  - Deploys to Cloud Run using `gcloud run deploy --image ...` pointing at the exact `app-storage-${SHORT_SHA}` image, with all Firestore/GCS/Vertex AI env vars and `ADMIN_PASSWORD` mounted from Secret Manager.
  - Runs a post-deploy smoke test against `<SERVICE_URL>/api/health` verifying HTTP 200 and `"storage":"gcp"`.

### 2. One-Time GCP CI/CD Provisioning Script
#### [NEW] `scripts/github-cicd-setup.sh`
An idempotent `gcloud` script that provisions everything GitHub Actions needs in `corded-tensor-164401`:
- Enables `iamcredentials.googleapis.com` and `secretmanager.googleapis.com`.
- Creates Artifact Registry Docker repo `fridge-chef` in `us-central1` (if not present).
- Creates Workload Identity Pool (`github-pool`) and OIDC Provider (`github-provider`) scoped to `christopherlynnsmith/fridge-chef`.
- Creates `github-deployer` service account, grants `artifactregistry.writer`, `run.admin`, and `iam.serviceAccountUser`, and binds WIF `workloadIdentityUser`.
- Creates/updates the `fridge-chef-admin-password` secret in Secret Manager from `ADMIN_PASSWORD` (reading from `backend/.env` or env var) and grants `secretmanager.secretAccessor` to the Cloud Run runtime service account.
- Prints the exact values to paste into GitHub **Settings → Secrets and variables → Actions**:
  - Variables: `GCP_PROJECT_ID`, `GCP_REGION`, `AR_REPOSITORY`, `CLOUD_RUN_SERVICE`, `FIRESTORE_DATABASE`, `GCS_BUCKET_NAME`, `ADMIN_SECRET_NAME`
  - Secrets: `GCP_WIF_PROVIDER`, `GCP_DEPLOY_SA`

### 3. Documentation
#### [MODIFY] `README.md`
- Add a **CI/CD (GitHub Actions → Artifact Registry → Cloud Run)** section documenting the one-time setup (`./scripts/github-cicd-setup.sh`), required GitHub Actions variables/secrets, image tagging convention, automatic `app-storage` triggers, and manual `workflow_dispatch` runs.

---

## Verification Plan

1. **Local validation:** Verify `.github/workflows/deploy-cloud-run.yml` syntax, run `bash -n scripts/github-cicd-setup.sh`, and run `uv run pytest -v` (confirming all 42 tests pass).
2. **One-time GCP + GitHub setup:** Run `./scripts/github-cicd-setup.sh` and add the printed variables/secrets to `christopherlynnsmith/fridge-chef` on GitHub.
3. **Automatic trigger test:** Push the new workflow commit to `app-storage` and verify the GitHub Actions run passes `test` → `build-and-deploy`, pushes both `app-storage-<sha>` and `latest` to Artifact Registry, deploys the new Cloud Run revision, and passes the `/api/health` smoke check.
4. **Manual trigger test:** Run the workflow manually via **GitHub → Actions → Deploy Fridge Chef to Cloud Run → Run workflow** (optionally with a custom tag like `v0.2`) and confirm the new tag appears in Artifact Registry and deploys cleanly.
