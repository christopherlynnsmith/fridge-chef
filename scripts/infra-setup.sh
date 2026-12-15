#!/usr/bin/env bash
# Fridge Chef — Google Cloud infrastructure setup & Cloud Run deployment script.
# Idempotent: safe to re-run against an existing GCP project.

set -euo pipefail

# --- Configuration (override via environment variables if desired) ---
PROJECT_ID="${PROJECT_ID:-$(gcloud config get-value project 2>/dev/null)}"
REGION="${REGION:-us-central1}"
SERVICE_NAME="${SERVICE_NAME:-fridge-chef}"
FIRESTORE_DB="${FIRESTORE_DB:-fridge-chef}"
FIRESTORE_COLLECTION="${FIRESTORE_COLLECTION:-recipes}"
BUCKET_NAME="${BUCKET_NAME:-fridge-chef-images-${PROJECT_ID}}"
RECIPE_MODEL="${RECIPE_MODEL:-gemini-4-hydrogen}"
IMAGE_MODEL="${IMAGE_MODEL:-gemini-3.1-flash-lite-image}"
ENABLE_DISH_IMAGE="${ENABLE_DISH_IMAGE:-true}"

if [[ -z "${PROJECT_ID}" ]]; then
  echo "ERROR: No GCP project set. Run 'gcloud config set project <PROJECT_ID>' or pass PROJECT_ID=..." >&2
  exit 1
fi

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"

echo "==> Project:      ${PROJECT_ID}"
echo "==> Region:       ${REGION}"
echo "==> Service:      ${SERVICE_NAME}"
echo "==> Firestore DB: ${FIRESTORE_DB} (collection: ${FIRESTORE_COLLECTION})"
echo "==> GCS Bucket:   gs://${BUCKET_NAME}"
echo

# 1. Enable required Google Cloud APIs
echo "==> Enabling required Google Cloud APIs..."
gcloud services enable \
  run.googleapis.com \
  cloudbuild.googleapis.com \
  artifactregistry.googleapis.com \
  aiplatform.googleapis.com \
  firestore.googleapis.com \
  storage.googleapis.com \
  --project="${PROJECT_ID}" \
  --quiet

# 2. Provision Firestore Native-mode database (if not already present)
echo "==> Checking Firestore database '${FIRESTORE_DB}'..."
if gcloud firestore databases describe \
  --database="${FIRESTORE_DB}" \
  --project="${PROJECT_ID}" >/dev/null 2>&1; then
  echo "    Firestore database '${FIRESTORE_DB}' already exists — skipping."
else
  echo "    Creating Firestore Native database '${FIRESTORE_DB}' in ${REGION}..."
  gcloud firestore databases create \
    --database="${FIRESTORE_DB}" \
    --location="${REGION}" \
    --type=firestore-native \
    --project="${PROJECT_ID}" \
    --quiet
fi

# 3. Provision Google Cloud Storage bucket for dish images (if not already present)
echo "==> Checking GCS bucket 'gs://${BUCKET_NAME}'..."
if gcloud storage buckets describe "gs://${BUCKET_NAME}" \
  --project="${PROJECT_ID}" >/dev/null 2>&1; then
  echo "    GCS bucket 'gs://${BUCKET_NAME}' already exists — skipping."
else
  echo "    Creating GCS bucket 'gs://${BUCKET_NAME}' in ${REGION}..."
  gcloud storage buckets create "gs://${BUCKET_NAME}" \
    --location="${REGION}" \
    --uniform-bucket-level-access \
    --project="${PROJECT_ID}" \
    --quiet
fi

# 4. Ensure default Compute/Cloud Run service account has Vertex AI, Firestore, and GCS roles
PROJECT_NUMBER="$(gcloud projects describe "${PROJECT_ID}" --format='value(projectNumber)')"
SERVICE_ACCOUNT="${SERVICE_ACCOUNT:-${PROJECT_NUMBER}-compute@developer.gserviceaccount.com}"

echo "==> Ensuring IAM roles for ${SERVICE_ACCOUNT}..."
for ROLE in \
  roles/aiplatform.user \
  roles/datastore.user \
  roles/storage.objectAdmin; do
  gcloud projects add-iam-policy-binding "${PROJECT_ID}" \
    --member="serviceAccount:${SERVICE_ACCOUNT}" \
    --role="${ROLE}" \
    --quiet >/dev/null
done

# 5. Build and deploy Cloud Run service from source (Dockerfile at repo root)
echo "==> Deploying Cloud Run service '${SERVICE_NAME}'..."
gcloud run deploy "${SERVICE_NAME}" \
  --source "${REPO_ROOT}" \
  --project="${PROJECT_ID}" \
  --region="${REGION}" \
  --service-account="${SERVICE_ACCOUNT}" \
  --allow-unauthenticated \
  --memory=512Mi \
  --timeout=60 \
  --set-env-vars="GOOGLE_CLOUD_PROJECT=${PROJECT_ID},GOOGLE_CLOUD_LOCATION=global,STORAGE_BACKEND=gcp,GCS_BUCKET_NAME=${BUCKET_NAME},FIRESTORE_DATABASE=${FIRESTORE_DB},FIRESTORE_COLLECTION=${FIRESTORE_COLLECTION},RECIPE_MODEL=${RECIPE_MODEL},IMAGE_MODEL=${IMAGE_MODEL},ENABLE_DISH_IMAGE=${ENABLE_DISH_IMAGE}" \
  --quiet

SERVICE_URL="$(gcloud run services describe "${SERVICE_NAME}" --project="${PROJECT_ID}" --region="${REGION}" --format='value(status.url)')"
echo
echo "==> Done! Fridge Chef is live at: ${SERVICE_URL}"
