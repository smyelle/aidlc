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
export PROJECT_NUMBER="${PROJECT_NUMBER:-1076501109559}"
export REGION="${REGION:-us-central1}"
export IAP_AUTHORIZED_USER="${IAP_AUTHORIZED_USER:-admin@scottmyelle.altostrat.com}"

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"

echo "==> [1/7] Enabling IAP & Pub/Sub APIs and ensuring IAP service agent in ${PROJECT_ID}..."
gcloud services enable iap.googleapis.com pubsub.googleapis.com run.googleapis.com \
  --project="${PROJECT_ID}" --quiet

ACCESS_TOKEN="$(gcloud auth print-access-token --quiet)"
curl -sS -X POST \
  -H "Authorization: Bearer ${ACCESS_TOKEN}" \
  -H "Content-Type: application/json" \
  "https://serviceusage.googleapis.com/v1beta1/projects/${PROJECT_NUMBER}/services/iap.googleapis.com:generateServiceIdentity" >/dev/null 2>&1 || true

IAP_SA="service-${PROJECT_NUMBER}@gcp-sa-iap.iam.gserviceaccount.com"
TOWER_SA="aidlc-tower-sa@${PROJECT_ID}.iam.gserviceaccount.com"
BUYFLOW_SA="aidlc-buyflow-sa@${PROJECT_ID}.iam.gserviceaccount.com"

echo "==> [2/7] Configuring Pub/Sub pull subscriptions for IAP-protected Control Tower..."
gcloud projects add-iam-policy-binding "${PROJECT_ID}" \
  --member="serviceAccount:${TOWER_SA}" \
  --role="roles/pubsub.editor" \
  --condition=None \
  --quiet >/dev/null

for TOPIC in aidlc-stage-events aidlc-gate-events aidlc-eval-events aidlc-incident-events; do
  PULL_SUB="${TOPIC}-tower-pull"
  if ! gcloud pubsub subscriptions describe "${PULL_SUB}" --project="${PROJECT_ID}" >/dev/null 2>&1; then
    gcloud pubsub subscriptions create "${PULL_SUB}" \
      --project="${PROJECT_ID}" \
      --topic="${TOPIC}" \
      --ack-deadline=30 \
      --message-retention-duration=10m \
      --quiet
  fi

  # Remove legacy inbound HTTP push subscription so Pub/Sub does not retry against IAP 302 redirects
  LEGACY_PUSH_SUB="${TOPIC}-push"
  if gcloud pubsub subscriptions describe "${LEGACY_PUSH_SUB}" --project="${PROJECT_ID}" >/dev/null 2>&1; then
    gcloud pubsub subscriptions delete "${LEGACY_PUSH_SUB}" --project="${PROJECT_ID}" --quiet
  fi
done

TOWER_AUD="/projects/${PROJECT_NUMBER}/locations/${REGION}/services/control-tower"
BUYFLOW_AUD="/projects/${PROJECT_NUMBER}/locations/${REGION}/services/simpletelecom-buyflow"

echo "==> [3/7] Deploying control-tower with Direct Cloud Run IAP (--iap --no-allow-unauthenticated)..."
gcloud run deploy control-tower \
  --source="${REPO_ROOT}/services/control-tower" \
  --project="${PROJECT_ID}" \
  --region="${REGION}" \
  --service-account="${TOWER_SA}" \
  --no-allow-unauthenticated \
  --iap \
  --min-instances=1 \
  --max-instances=1 \
  --no-cpu-throttling \
  --update-env-vars="IAP_ENFORCE_JWT=true,IAP_EXPECTED_AUDIENCE=${TOWER_AUD},PUBSUB_PULL_ENABLED=true,PUBSUB_SUBSCRIPTION_SUFFIX=tower-pull" \
  --quiet

echo "==> [4/7] Deploying simpletelecom-buyflow with Direct Cloud Run IAP (--iap --no-allow-unauthenticated)..."
gcloud run deploy simpletelecom-buyflow \
  --source="${REPO_ROOT}/services/simpletelecom-buyflow" \
  --project="${PROJECT_ID}" \
  --region="${REGION}" \
  --service-account="${BUYFLOW_SA}" \
  --no-allow-unauthenticated \
  --iap \
  --min-instances=1 \
  --max-instances=1 \
  --update-env-vars="IAP_ENFORCE_JWT=true,IAP_EXPECTED_AUDIENCE=${BUYFLOW_AUD}" \
  --quiet

echo "==> [5/7] Binding least-privilege Cloud Run Invoker & IAP Web Resource Accessor policies..."
for SVC in control-tower simpletelecom-buyflow; do
  gcloud run services add-iam-policy-binding "${SVC}" \
    --project="${PROJECT_ID}" \
    --region="${REGION}" \
    --member="serviceAccount:${IAP_SA}" \
    --role="roles/run.invoker" \
    --quiet >/dev/null

  gcloud run services add-iam-policy-binding "${SVC}" \
    --project="${PROJECT_ID}" \
    --region="${REGION}" \
    --member="user:${IAP_AUTHORIZED_USER}" \
    --role="roles/run.invoker" \
    --quiet >/dev/null

  gcloud iap web add-iam-policy-binding \
    --project="${PROJECT_ID}" \
    --resource-type=cloud-run \
    --service="${SVC}" \
    --region="${REGION}" \
    --member="user:${IAP_AUTHORIZED_USER}" \
    --role="roles/iap.httpsResourceAccessor" \
    --condition=None \
    --quiet >/dev/null
done

echo "==> [6/7] Verifying external Cloud Run IAP zero-public-access gate..."
for URL in \
  "https://control-tower-${PROJECT_NUMBER}.${REGION}.run.app/" \
  "https://simpletelecom-buyflow-${PROJECT_NUMBER}.${REGION}.run.app/"; do
  HDRS="$(curl -sSI "${URL}")"
  STATUS_LINE="$(printf '%s\n' "${HDRS}" | head -n 1 | tr -d '\r')"
  IAP_GEN="$(printf '%s\n' "${HDRS}" | grep -i '^x-goog-iap-generated-response:' | tr -d '\r' || true)"
  echo "  ${URL} -> ${STATUS_LINE} | ${IAP_GEN}"
  if ! printf '%s' "${IAP_GEN}" | grep -qi "true"; then
    echo "ERROR: Expected x-goog-iap-generated-response: true on ${URL}" >&2
    exit 1
  fi
done

echo "==> [7/7] Executing in-cloud container E2E verifier job (aidlc-iap-live-verifier)..."
DEPLOYED_TOWER_IMAGE="$(gcloud run services describe control-tower --project="${PROJECT_ID}" --region="${REGION}" --format='value(spec.template.spec.containers[0].image)')"
gcloud run jobs deploy aidlc-iap-live-verifier \
  --image="${DEPLOYED_TOWER_IMAGE}" \
  --project="${PROJECT_ID}" \
  --region="${REGION}" \
  --service-account="${TOWER_SA}" \
  --cpu=2 \
  --memory=2Gi \
  --task-timeout=300s \
  --max-retries=0 \
  --set-env-vars="PROJECT_ID=${PROJECT_ID},REGION=${REGION},VERTEX_LOCATION=global,CLAUDE_REGION=global,ARTIFACT_BUCKET=${PROJECT_ID}-aidlc-artifacts,BQ_DATASET=aidlc_telemetry,MODEL_ARMOR_TEMPLATE=aidlc-policy-guard,MCP_SERVER_URL=https://aidlc-mcp-server-${PROJECT_NUMBER}.${REGION}.run.app,BUYFLOW_URL=https://simpletelecom-buyflow-${PROJECT_NUMBER}.${REGION}.run.app,AIDLC_OFFLINE=false,IAP_ENFORCE_JWT=true,IAP_EXPECTED_AUDIENCE=${TOWER_AUD}" \
  --command="python" \
  --args="-m,control_tower.iap_selftest" \
  --execute-now \
  --wait \
  --quiet

echo "==> Cloud Run Direct IAP enabled and verified end-to-end on control-tower and simpletelecom-buyflow."
