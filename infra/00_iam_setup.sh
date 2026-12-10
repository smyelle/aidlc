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

export CLOUDSDK_CORE_DISABLE_PROMPTS=1
export PROJECT_ID="${PROJECT_ID:-aidlc-517320}"
export REGION="${REGION:-us-central1}"
export ARTIFACT_BUCKET="${ARTIFACT_BUCKET:-${PROJECT_ID}-aidlc-artifacts}"
export OPERATOR_EMAIL="${OPERATOR_EMAIL:-admin@scottmyelle.altostrat.com}"

PROJECT_NUMBER="$(gcloud projects describe "${PROJECT_ID}" --format='value(projectNumber)')"
PUBSUB_AGENT="service-${PROJECT_NUMBER}@gcp-sa-pubsub.iam.gserviceaccount.com"
COMPUTE_SA="serviceAccount:${PROJECT_NUMBER}-compute@developer.gserviceaccount.com"
DISCOVERY_AGENT="serviceAccount:service-${PROJECT_NUMBER}@gcp-sa-discoveryengine.iam.gserviceaccount.com"

MCP_SA="serviceAccount:aidlc-mcp-sa@${PROJECT_ID}.iam.gserviceaccount.com"
TOWER_SA="serviceAccount:aidlc-tower-sa@${PROJECT_ID}.iam.gserviceaccount.com"
BUYFLOW_SA="serviceAccount:aidlc-buyflow-sa@${PROJECT_ID}.iam.gserviceaccount.com"
PUSH_SA_EMAIL="aidlc-pubsub-push-sa@${PROJECT_ID}.iam.gserviceaccount.com"
PUSH_SA="serviceAccount:${PUSH_SA_EMAIL}"

create_sa() {
  local sa_id="$1"
  local display_name="$2"
  local email="${sa_id}@${PROJECT_ID}.iam.gserviceaccount.com"
  if ! gcloud iam service-accounts describe "${email}" --project="${PROJECT_ID}" >/dev/null 2>&1; then
    gcloud iam service-accounts create "${sa_id}" \
      --project="${PROJECT_ID}" \
      --display-name="${display_name}"
    sleep 2
  fi
}

grant_project_role() {
  local member="$1"
  local role="$2"
  gcloud projects add-iam-policy-binding "${PROJECT_ID}" \
    --member="${member}" \
    --role="${role}" \
    --condition=None \
    --quiet >/dev/null
}

service_exists() {
  local svc="$1"
  gcloud run services describe "${svc}" \
    --region="${REGION}" \
    --project="${PROJECT_ID}" >/dev/null 2>&1
}

grant_run_invoker() {
  local svc="$1"
  local member="$2"
  gcloud run services add-iam-policy-binding "${svc}" \
    --region="${REGION}" \
    --project="${PROJECT_ID}" \
    --member="${member}" \
    --role="roles/run.invoker" \
    --quiet >/dev/null
}

bind_run_invokers() {
  echo "==> Checking Cloud Run services for post-deploy roles/run.invoker bindings..."

  if service_exists "aidlc-mcp-server"; then
    echo "  -> Binding roles/run.invoker on aidlc-mcp-server..."
    grant_run_invoker "aidlc-mcp-server" "${TOWER_SA}"
    grant_run_invoker "aidlc-mcp-server" "${BUYFLOW_SA}"
    grant_run_invoker "aidlc-mcp-server" "user:${OPERATOR_EMAIL}"

    gcloud beta services identity create \
      --service=discoveryengine.googleapis.com \
      --project="${PROJECT_ID}" \
      --quiet </dev/null >/dev/null 2>&1 || true
    if ! gcloud run services add-iam-policy-binding "aidlc-mcp-server" \
      --region="${REGION}" \
      --project="${PROJECT_ID}" \
      --member="${DISCOVERY_AGENT}" \
      --role="roles/run.invoker" \
      --quiet >/dev/null 2>&1; then
      echo "  [warn] Discovery Engine service agent (${DISCOVERY_AGENT}) not yet materialized; skipping non-fatally."
    fi
  else
    echo "  -> Skipping aidlc-mcp-server (not yet deployed)."
  fi

  if service_exists "control-tower"; then
    echo "  -> Binding roles/run.invoker on control-tower..."
    grant_run_invoker "control-tower" "${PUSH_SA}"
    grant_run_invoker "control-tower" "user:${OPERATOR_EMAIL}"
  else
    echo "  -> Skipping control-tower (not yet deployed)."
  fi

  if service_exists "simpletelecom-buyflow"; then
    echo "  -> Binding roles/run.invoker on simpletelecom-buyflow..."
    grant_run_invoker "simpletelecom-buyflow" "${TOWER_SA}"
    grant_run_invoker "simpletelecom-buyflow" "user:${OPERATOR_EMAIL}"
  else
    echo "  -> Skipping simpletelecom-buyflow (not yet deployed)."
  fi
}

if [[ "${1:-}" == "--bind-invokers" ]]; then
  bind_run_invokers
  echo "==> Cloud Run invoker bindings complete for ${PROJECT_ID}."
  exit 0
fi

echo "==> Creating least-privilege service accounts in ${PROJECT_ID}..."
create_sa "aidlc-mcp-sa" "AI-DLC Shared MCP Server Runtime SA"
create_sa "aidlc-tower-sa" "AI-DLC Stage 00 Control Tower Runtime SA"
create_sa "aidlc-buyflow-sa" "SimpleTelecom Buyflow Runtime SA"
create_sa "aidlc-pubsub-push-sa" "AI-DLC Pub/Sub OIDC Push Invoker SA"

echo "==> Granting Cloud Build Gen2 builder roles to default Compute SA (${PROJECT_NUMBER}-compute)..."
for ROLE in \
  roles/cloudbuild.builds.builder \
  roles/artifactregistry.writer \
  roles/logging.logWriter \
  roles/storage.objectAdmin; do
  grant_project_role "${COMPUTE_SA}" "${ROLE}"
done

echo "==> Granting least-privilege IAM roles to aidlc-mcp-sa..."
for ROLE in \
  roles/datastore.user \
  roles/pubsub.publisher \
  roles/bigquery.dataEditor \
  roles/bigquery.jobUser \
  roles/aiplatform.user \
  roles/modelarmor.user; do
  grant_project_role "${MCP_SA}" "${ROLE}"
done
gcloud storage buckets add-iam-policy-binding "gs://${ARTIFACT_BUCKET}" \
  --member="${MCP_SA}" \
  --role="roles/storage.objectAdmin" \
  --quiet >/dev/null

echo "==> Granting least-privilege IAM roles to aidlc-tower-sa..."
for ROLE in \
  roles/datastore.user \
  roles/pubsub.publisher \
  roles/bigquery.dataEditor \
  roles/bigquery.jobUser \
  roles/aiplatform.user \
  roles/modelarmor.user; do
  grant_project_role "${TOWER_SA}" "${ROLE}"
done
gcloud storage buckets add-iam-policy-binding "gs://${ARTIFACT_BUCKET}" \
  --member="${TOWER_SA}" \
  --role="roles/storage.objectAdmin" \
  --quiet >/dev/null

echo "==> Granting least-privilege IAM roles to aidlc-buyflow-sa..."
for ROLE in \
  roles/datastore.user \
  roles/pubsub.publisher \
  roles/bigquery.dataEditor \
  roles/bigquery.jobUser; do
  grant_project_role "${BUYFLOW_SA}" "${ROLE}"
done

echo "==> Ensuring Pub/Sub service agent can mint OIDC tokens for aidlc-pubsub-push-sa..."
gcloud iam service-accounts add-iam-policy-binding "${PUSH_SA_EMAIL}" \
  --project="${PROJECT_ID}" \
  --member="serviceAccount:${PUBSUB_AGENT}" \
  --role="roles/iam.serviceAccountTokenCreator" \
  --quiet >/dev/null

bind_run_invokers

echo "==> Verifying service accounts..."
gcloud iam service-accounts list --project="${PROJECT_ID}" --format="table(email,displayName)"
echo "==> IAM setup complete for ${PROJECT_ID}."
