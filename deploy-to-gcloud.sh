#!/bin/bash
# ============================================================
# TravelBot — Google Cloud Run Deployment (Scaling to 0)
# Memory: 2048MB, CPU: 2vCPU, Min Instances: 0
# Cost: ~$0/month for low traffic (free tier covers most use)
# ============================================================
set -e

# ── CONFIGURE THESE ─────────────────────────────────────────
PROJECT_ID="project-e855457c-f977-45b0-8cc"          # gcloud projects list
REGION="asia-southeast1"                  # Singapore (closest to VN)
SERVICE_NAME="travelbot"
IMAGE_REPO="travelbot"
# ────────────────────────────────────────────────────────────

IMAGE_URL="${REGION}-docker.pkg.dev/${PROJECT_ID}/${IMAGE_REPO}/app:latest"

echo "==> Authenticating..."
gcloud auth configure-docker "${REGION}-docker.pkg.dev" --quiet

echo "==> Enabling required APIs..."
gcloud services enable \
  run.googleapis.com \
  artifactregistry.googleapis.com \
  secretmanager.googleapis.com \
  --project="${PROJECT_ID}" --quiet

echo "==> Setting up IAM permissions for Secret Manager access..."
# Get the default compute service account using project number
PROJECT_NUMBER=$(gcloud projects describe "${PROJECT_ID}" --format="value(projectNumber)")
SERVICE_ACCOUNT="${PROJECT_NUMBER}-compute@developer.gserviceaccount.com"

# Grant Secret Manager Secret Accessor role to the service account
gcloud projects add-iam-policy-binding "${PROJECT_ID}" \
  --member="serviceAccount:${SERVICE_ACCOUNT}" \
  --role="roles/secretmanager.secretAccessor" \
  --condition=None \
  --quiet

echo "  Granted Secret Manager Secret Accessor role to ${SERVICE_ACCOUNT}"

echo "==> Creating Artifact Registry repository (skip if exists)..."
gcloud artifacts repositories create "${IMAGE_REPO}" \
  --repository-format=docker \
  --location="${REGION}" \
  --project="${PROJECT_ID}" 2>/dev/null || true

echo "==> Building and pushing Docker image..."
gcloud builds submit \
  --tag "${IMAGE_URL}" \
  --project="${PROJECT_ID}" \
  .

echo "==> Storing secrets in Secret Manager..."
# Only creates the secret if it doesn't already exist
store_secret() {
  local name=$1
  local value=$2
  if ! gcloud secrets describe "${name}" --project="${PROJECT_ID}" &>/dev/null; then
    echo -n "${value}" | gcloud secrets create "${name}" \
      --data-file=- \
      --project="${PROJECT_ID}"
    echo "  Created secret: ${name}"
  else
    echo "  Secret already exists (skipping): ${name}"
  fi
}

# Read from local .env and store each key
if [ -f .env ]; then
  source .env
  [ -n "$OPENAI_API_KEY" ]       && store_secret "OPENAI_API_KEY"       "$OPENAI_API_KEY"
  [ -n "$AMADEUS_API_KEY" ]      && store_secret "AMADEUS_API_KEY"      "$AMADEUS_API_KEY"
  [ -n "$AMADEUS_API_SECRET" ]   && store_secret "AMADEUS_API_SECRET"   "$AMADEUS_API_SECRET"
  [ -n "$RAPIDAPI_KEY" ]         && store_secret "RAPIDAPI_KEY"         "$RAPIDAPI_KEY"
  [ -n "$OPENWEATHER_API_KEY" ]  && store_secret "OPENWEATHER_API_KEY"  "$OPENWEATHER_API_KEY"
  [ -n "$EXCHANGERATE_API_KEY" ] && store_secret "EXCHANGERATE_API_KEY" "$EXCHANGERATE_API_KEY"
else
  echo "WARNING: .env not found. Secrets not stored. Set them manually."
fi

echo "==> Deploying to Cloud Run (scale-to-zero for minimal cost)..."
gcloud run deploy "${SERVICE_NAME}" \
  --image "${IMAGE_URL}" \
  --region "${REGION}" \
  --project "${PROJECT_ID}" \
  --platform managed \
  --allow-unauthenticated \
  --port 8000 \
  --memory 2048Mi \
  --cpu 2 \
  --min-instances 0 \
  --max-instances 10 \
  --concurrency 80 \
  --timeout 3600 \
  --set-env-vars "OPENAI_MODEL_NAME=gpt-4o-mini,ENVIRONMENT=production,LOG_LEVEL=INFO,CHROMA_DB_PATH=/tmp/chroma_db" \
  --set-secrets "OPENAI_API_KEY=OPENAI_API_KEY:latest,AMADEUS_API_KEY=AMADEUS_API_KEY:latest,AMADEUS_API_SECRET=AMADEUS_API_SECRET:latest,RAPIDAPI_KEY=RAPIDAPI_KEY:latest,OPENWEATHER_API_KEY=OPENWEATHER_API_KEY:latest,EXCHANGERATE_API_KEY=EXCHANGERATE_API_KEY:latest"

echo ""
echo "==> Done! Your app is live at:"
gcloud run services describe "${SERVICE_NAME}" \
  --region "${REGION}" \
  --project "${PROJECT_ID}" \
  --format="value(status.url)"

echo ""
echo "NOTE: Configuration:"
echo "  • Memory: 2048MB (2GB) with 2 CPU cores"
echo "  • Scaling: Min 0 instances (scales to zero), Max 10 instances"
echo "  • Timeout: 3600s (1 hour) for long LLM requests"
echo "  • ChromaDB data (/tmp/chroma_db) is ephemeral on Cloud Run"
echo "  • Conversation history resets on scale-to-zero. For persistence,"
echo "    see: https://cloud.google.com/run/docs/tutorials/network-filesystems-fuse"
echo ""
echo "⚡ Performance: Frontend loads in <100ms, services initialize in background"
