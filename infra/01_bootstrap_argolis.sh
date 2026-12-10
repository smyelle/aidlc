#!/usr/bin/env bash
# Copyright 2026 Google LLC
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

set -euo pipefail

export PROJECT_ID="${PROJECT_ID:-aidlc-517320}"
export REGION="${REGION:-us-central1}"
export ARTIFACT_BUCKET="${ARTIFACT_BUCKET:-${PROJECT_ID}-aidlc-artifacts}"
export BQ_DATASET="${BQ_DATASET:-aidlc_telemetry}"
export MODEL_ARMOR_TEMPLATE="${MODEL_ARMOR_TEMPLATE:-aidlc-policy-guard}"

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

echo "==> Setting active project to ${PROJECT_ID}"
gcloud config set project "${PROJECT_ID}"

echo "==> Enabling required Google Cloud APIs..."
gcloud services enable \
  run.googleapis.com \
  pubsub.googleapis.com \
  firestore.googleapis.com \
  bigquery.googleapis.com \
  storage.googleapis.com \
  aiplatform.googleapis.com \
  modelarmor.googleapis.com \
  cloudbuild.googleapis.com \
  artifactregistry.googleapis.com \
  discoveryengine.googleapis.com

echo "==> Creating versioned GCS bucket gs://${ARTIFACT_BUCKET} (Context Steward)..."
if ! gcloud storage buckets describe "gs://${ARTIFACT_BUCKET}" >/dev/null 2>&1; then
  gcloud storage buckets create "gs://${ARTIFACT_BUCKET}" \
    --location="${REGION}" \
    --uniform-bucket-level-access
fi
gcloud storage buckets update "gs://${ARTIFACT_BUCKET}" --versioning

echo "==> Ensuring Firestore (Native mode) database exists..."
if ! gcloud firestore databases describe --database="(default)" >/dev/null 2>&1; then
  gcloud firestore databases create \
    --location="${REGION}" \
    --type=firestore-native
fi

echo "==> Creating Cloud Pub/Sub event backbone topics..."
for TOPIC in aidlc-stage-events aidlc-gate-events aidlc-eval-events aidlc-incident-events; do
  if ! gcloud pubsub topics describe "${TOPIC}" >/dev/null 2>&1; then
    gcloud pubsub topics create "${TOPIC}"
  fi
done

echo "==> Creating BigQuery dataset ${BQ_DATASET} and applying DDL..."
if ! bq --location="${REGION}" show "${PROJECT_ID}:${BQ_DATASET}" >/dev/null 2>&1; then
  bq --location="${REGION}" mk -d "${PROJECT_ID}:${BQ_DATASET}"
fi
sed "s/\${PROJECT_ID}/${PROJECT_ID}/g; s/\${BQ_DATASET}/${BQ_DATASET}/g" \
  "${SCRIPT_DIR}/02_bq_schema.sql" | bq query --use_legacy_sql=false

echo "==> Creating Model Armor template ${MODEL_ARMOR_TEMPLATE} in ${REGION}..."
if ! gcloud model-armor templates describe "${MODEL_ARMOR_TEMPLATE}" --location="${REGION}" >/dev/null 2>&1; then
  gcloud model-armor templates create "${MODEL_ARMOR_TEMPLATE}" \
    --location="${REGION}" \
    --pi-and-jailbreak-filter-settings-enforcement=enabled \
    --pi-and-jailbreak-filter-settings-confidence-level=medium-and-above \
    --basic-config-filter-enforcement=enabled \
    || echo "Note: Model Armor template creation requires regional Model Armor enablement; configure manually if needed."
fi

echo ""
echo "==> Phase 0 Micro-Validation:"
gcloud pubsub topics list --format="table(name)"
gcloud storage ls "gs://${ARTIFACT_BUCKET}" >/dev/null && echo "GCS bucket gs://${ARTIFACT_BUCKET} ready (versioning enabled)."
bq ls "${PROJECT_ID}:${BQ_DATASET}"
echo "==> Phase 0 bootstrap complete for ${PROJECT_ID}."
