#!/usr/bin/env bash
# Fridge Chef — One-time Google Cloud setup for GitHub Actions CI/CD:
#   1. Enables IAM Credentials, Secret Manager, Artifact Registry, and Cloud Run APIs
#   2. Creates the Artifact Registry Docker repository
#   3. Sets up keyless Workload Identity Federation (WIF) scoped to your GitHub repo
#   4. Creates a least-privilege deployer service account for GitHub Actions
#   5. Stores ADMIN_PASSWORD in Secret Manager and grants access to Cloud Run's runtime SA
#
# Idempotent: safe to re-run.

set -euo pipefail

# --- Configuration (override via environment variables if desired) ---
PROJECT_ID="${PROJECT_ID:-$(gcloud config get-value project 2>/dev/null)}"
REGION="${REGION:-us-central1}"
GITHUB_REPO="${GITHUB_REPO:-christopherlynnsmith/fridge-chef}"
AR_REPOSITORY="${AR_REPOSITORY:-fridge-chef}"
CLOUD_RUN_SERVICE="${CLOUD_RUN_SERVICE:-fridge-chef}"
FIRESTORE_DB="${FIRESTORE_DB:-fridge-chef}"
BUCKET_NAME="${BUCKET_NAME:-fridge-chef-images-${PROJECT_ID}}"
WIF_POOL="${WIF_POOL:-github-pool}"
WIF_PROVIDER="${WIF_PROVIDER:-github-provider}"
DEPLOY_SA_NAME="${DEPLOY_SA_NAME:-github-deployer}"
ADMIN_SECRET_NAME="${ADMIN_SECRET_NAME:-fridge-chef-admin-password}"

if [[ -z "${PROJECT_ID}" ]]; then
  echo "ERROR: No GCP project set. Run 'gcloud config set project <PROJECT_ID>' or pass PROJECT_ID=..." >&2
  exit 1
fi

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
ENV_FILE="${REPO_ROOT}/backend/.env"

# Load ADMIN_PASSWORD from env or backend/.env if not passed directly
if [[ -z "${ADMIN_PASSWORD:-}" && -f "${ENV_FILE}" ]]; then
  ADMIN_PASSWORD="$(grep -E '^ADMIN_PASSWORD=' "${ENV_FILE}" | tail -n 1 | cut -d '=' -f 2- || true)"
fi

if [[ -z "${ADMIN_PASSWORD:-}" ]]; then
  echo "ERROR: ADMIN_PASSWORD not found in environment or ${ENV_FILE}." >&2
  exit 1
fi

PROJECT_NUMBER="$(gcloud projects describe "${PROJECT_ID}" --format='value(projectNumber)')"
DEPLOY_SA_EMAIL="${DEPLOY_SA_NAME}@${PROJECT_ID}.iam.gserviceaccount.com"
RUNTIME_SA_EMAIL="${RUNTIME_SA_EMAIL:-${PROJECT_NUMBER}-compute@developer.gserviceaccount.com}"

echo "==> Project:      ${PROJECT_ID} (#${PROJECT_NUMBER})"
echo "==> Region:       ${REGION}"
echo "==> GitHub Repo:  ${GITHUB_REPO}"
echo "==> AR Repo:      ${AR_REPOSITORY}"
echo "==> Deploy SA:    ${DEPLOY_SA_EMAIL}"
echo "==> Runtime SA:   ${RUNTIME_SA_EMAIL}"
echo

# 1. Enable required APIs
echo "==> Enabling required Google Cloud APIs..."
gcloud services enable \
  iamcredentials.googleapis.com \
  secretmanager.googleapis.com \
  artifactregistry.googleapis.com \
  run.googleapis.com \
  --project="${PROJECT_ID}" \
  --quiet

# 2. Create Artifact Registry Docker repository
echo "==> Checking Artifact Registry repo '${AR_REPOSITORY}'..."
if gcloud artifacts repositories describe "${AR_REPOSITORY}" \
  --location="${REGION}" \
  --project="${PROJECT_ID}" >/dev/null 2>&1; then
  echo "    Artifact Registry repo '${AR_REPOSITORY}' already exists — skipping."
else
  gcloud artifacts repositories create "${AR_REPOSITORY}" \
    --repository-format=docker \
    --location="${REGION}" \
    --description="Fridge Chef container images" \
    --project="${PROJECT_ID}" \
    --quiet
fi

# 3. Create Workload Identity Pool & GitHub OIDC Provider
echo "==> Checking Workload Identity Pool '${WIF_POOL}'..."
if gcloud iam workload-identity-pools describe "${WIF_POOL}" \
  --location="global" \
  --project="${PROJECT_ID}" >/dev/null 2>&1; then
  echo "    Workload Identity Pool '${WIF_POOL}' already exists — skipping."
else
  gcloud iam workload-identity-pools create "${WIF_POOL}" \
    --location="global" \
    --display-name="GitHub Actions Pool" \
    --project="${PROJECT_ID}" \
    --quiet
fi

echo "==> Checking Workload Identity Provider '${WIF_PROVIDER}'..."
if gcloud iam workload-identity-pools providers describe "${WIF_PROVIDER}" \
  --location="global" \
  --workload-identity-pool="${WIF_POOL}" \
  --project="${PROJECT_ID}" >/dev/null 2>&1; then
  echo "    Workload Identity Provider '${WIF_PROVIDER}' already exists — skipping."
else
  gcloud iam workload-identity-pools providers create-oidc "${WIF_PROVIDER}" \
    --location="global" \
    --workload-identity-pool="${WIF_POOL}" \
    --display-name="GitHub OIDC Provider" \
    --issuer-uri="https://token.actions.githubusercontent.com" \
    --attribute-mapping="google.subject=assertion.sub,attribute.actor=assertion.actor,attribute.repository=assertion.repository,attribute.ref=assertion.ref" \
    --attribute-condition="assertion.repository == '${GITHUB_REPO}'" \
    --project="${PROJECT_ID}" \
    --quiet
fi

# 4. Create dedicated least-privilege GitHub deployer Service Account
echo "==> Checking deployer service account '${DEPLOY_SA_EMAIL}'..."
if gcloud iam service-accounts describe "${DEPLOY_SA_EMAIL}" \
  --project="${PROJECT_ID}" >/dev/null 2>&1; then
  echo "    Service account '${DEPLOY_SA_EMAIL}' already exists — skipping."
else
  gcloud iam service-accounts create "${DEPLOY_SA_NAME}" \
    --display-name="GitHub Actions Fridge Chef Deployer" \
    --project="${PROJECT_ID}" \
    --quiet
fi

echo "==> Granting least-privilege roles to ${DEPLOY_SA_EMAIL}..."
for ROLE in \
  roles/artifactregistry.writer \
  roles/run.admin \
  roles/iam.serviceAccountUser; do
  gcloud projects add-iam-policy-binding "${PROJECT_ID}" \
    --member="serviceAccount:${DEPLOY_SA_EMAIL}" \
    --role="${ROLE}" \
    --quiet >/dev/null
done

echo "==> Binding Workload Identity Federation to ${GITHUB_REPO}..."
gcloud iam service-accounts add-iam-policy-binding "${DEPLOY_SA_EMAIL}" \
  --project="${PROJECT_ID}" \
  --role="roles/iam.workloadIdentityUser" \
  --member="principalSet://iam.googleapis.com/projects/${PROJECT_NUMBER}/locations/global/workloadIdentityPools/${WIF_POOL}/attribute.repository/${GITHUB_REPO}" \
  --quiet >/dev/null

# 5. Store ADMIN_PASSWORD in Secret Manager & grant Cloud Run runtime SA access
echo "==> Storing ADMIN_PASSWORD in Secret Manager ('${ADMIN_SECRET_NAME}')..."
if ! gcloud secrets describe "${ADMIN_SECRET_NAME}" \
  --project="${PROJECT_ID}" >/dev/null 2>&1; then
  gcloud secrets create "${ADMIN_SECRET_NAME}" \
    --replication-policy="automatic" \
    --project="${PROJECT_ID}" \
    --quiet
fi
printf '%s' "${ADMIN_PASSWORD}" | gcloud secrets versions add "${ADMIN_SECRET_NAME}" \
  --data-file=- \
  --project="${PROJECT_ID}" \
  --quiet >/dev/null

echo "==> Granting Secret Manager accessor role to Cloud Run runtime SA (${RUNTIME_SA_EMAIL})..."
gcloud secrets add-iam-policy-binding "${ADMIN_SECRET_NAME}" \
  --project="${PROJECT_ID}" \
  --member="serviceAccount:${RUNTIME_SA_EMAIL}" \
  --role="roles/secretmanager.secretAccessor" \
  --quiet >/dev/null

WIF_PROVIDER_FULL="projects/${PROJECT_NUMBER}/locations/global/workloadIdentityPools/${WIF_POOL}/providers/${WIF_PROVIDER}"

echo
echo "=================================================================="
echo "GitHub Actions setup complete! Add these to your GitHub repository"
echo "(Settings -> Secrets and variables -> Actions):"
echo "=================================================================="
echo
echo "--- Repository SECRETS ---"
echo "GCP_WIF_PROVIDER  = ${WIF_PROVIDER_FULL}"
echo "GCP_DEPLOY_SA     = ${DEPLOY_SA_EMAIL}"
echo
echo "--- Repository VARIABLES ---"
echo "GCP_PROJECT_ID    = ${PROJECT_ID}"
echo "GCP_REGION        = ${REGION}"
echo "AR_REPOSITORY     = ${AR_REPOSITORY}"
echo "CLOUD_RUN_SERVICE = ${CLOUD_RUN_SERVICE}"
echo "FIRESTORE_DATABASE= ${FIRESTORE_DB}"
echo "GCS_BUCKET_NAME   = ${BUCKET_NAME}"
echo "ADMIN_SECRET_NAME = ${ADMIN_SECRET_NAME}"
echo "=================================================================="
