# Google Cloud Gemini platform AI-DLC: Deployment, IAP & Operations Runbook
**Subtitle**: End-to-End Serverless Provisioning, Direct Cloud Run IAP, Gemini for business & Agent Registry, Antigravity Skills & Day-2 Operations
**Classification**: Proprietary + Confidential

> **Document Governance & Customer Sharing Notice (`Proprietary + Confidential`)**: This document is provided by Google Cloud for informational, architectural planning, and evaluation purposes only on an **"AS IS"** basis without warranty of any kind. Hands-on Proof of Concept (PoC) and sandbox prototyping activities are governed by the **Free Evaluation Services** terms (`https://cloud.google.com/terms/service-terms`) and restricted strictly to **isolated, non-production environments** using non-sensitive/non-PII sample datasets. Customer retains **sole access** to any custom AI/ML models, adapters, or embeddings tuned or adapted on Customer data during the evaluation. Accompanying reference code samples are licensed under the **Apache License 2.0** for non-production demonstration purposes. References to Pre-GA/Preview capabilities or product roadmaps are non-binding and subject to change. See the **Legal Disclaimers & Engagement Governance** section at the end of this document for full terms.

## 1. Deployment Topology, Cloud Resource Inventory & Workstation Prerequisites

### 1.1 Provisioned Google Cloud Serverless Resource & IAM Inventory

The AI-DLC reference architecture deploys entirely on managed serverless Google Cloud services using pure `gcloud` CLI scripts (`infra/00_iam_setup.sh` through `infra/04_enable_cloud_run_iap.sh`) with zero virtual machines, zero Kubernetes clusters, and zero long-lived service account JSON key files.

![Figure 1: Google Cloud Serverless AI-DLC Provisioning, IAM Service Accounts & Verifier Topology](diagrams/aidlc_cloud_deployment_topology.png)

| Resource Category | Provisioned Resource Name(s) | Region / Scope | Security & Configuration Posture |
| :--- | :--- | :--- | :--- |
| Cloud Run Web UIs | `control-tower`, `simpletelecom-buyflow` | `us-central1` | Direct Cloud Run IAP (`--iap --no-allow-unauthenticated`), `IAP_ENFORCE_JWT=true` (ES256), `min-instances=1`. |
| Cloud Run MCP Tier | `aidlc-mcp-server`, `aidlc-mcp-agent` | `us-central1` | Core MCP uses Cloud Run IAM OIDC; Gemini agent MCP connector enforces Secret Manager Bearer key + Agent Registry registration. |
| Cloud Run Verifier Job | `aidlc-iap-live-verifier` | `us-central1` | Shares deployed `control-tower` image & `aidlc-tower-sa` to run 5 cryptographic IAP + live backbone checks in-cloud. |
| Runtime Service Accounts | `aidlc-mcp-sa`, `aidlc-tower-sa`, `aidlc-buyflow-sa` | Global IAM | Least-privilege per-service roles across Cloud Storage, Firestore, Pub/Sub, BigQuery, Gemini platform, and Model Armor. |
| State & Artifact Stores | `gs://<PROJECT_ID>-aidlc-artifacts`, Firestore `(default)` | `us-central1` | UBLA + object versioning enabled on Cloud Storage; Firestore Native mode storing `plays`, `gates`, `eval_agents`. |
| Event Bus & Analytics | 4 `aidlc-*-events` topics + `*-tower-pull` subs; `aidlc_telemetry` | `us-central1` | Outbound async HTTPS REST long-polling (`30s` ack deadline); 4 append-only BigQuery tables. |
| AI Safety & Model Tier | Model Armor `aidlc-policy-guard`, Model Garden in Gemini platform | `us-central1` & `global` | Prompt-injection & jailbreak filtering (`MEDIUM_AND_ABOVE`); `global` endpoints for Gemini 4 and Claude Sonnet 5.5. |

### 1.2 Workstation Setup, Split-Identity Auth & .env Configuration Reference

Prepare a macOS, Linux, or Windows WSL2 engineering workstation with Python `3.11+`, Google Cloud SDK (`gcloud >= 500.0.0`), and Google Chrome (optional for local Playwright headless UI runs).

- **Standard Single-Identity Sandbox Setup**: Authenticate both `gcloud auth login` and `gcloud auth application-default login` to a non-production Google Cloud project with billing enabled.
- **Split-Identity Workstation Support (`AIDLC_USE_GCLOUD_CLI_AUTH=true`)**: When corporate workstation Application Default Credentials (`~/.config/gcloud/application_default_credentials.json`) must remain bound to a separate corporate identity while `gcloud` CLI is authenticated to the target sandbox project, setting `AIDLC_USE_GCLOUD_CLI_AUTH=true` instructs local `uvicorn` and test processes to mint short-lived tokens from `gcloud auth print-access-token` without mutating global ADC files.

```bash
# Copyright 2026 Google LLC
# SPDX-License-Identifier: Apache-2.0

# 1. Authenticate gcloud CLI to your non-production Google Cloud project
gcloud auth login
gcloud config set project <PROJECT_ID>

# 2. Create git-ignored .env from template and initialize isolated Python venv
cp .env.example .env
python3 -m venv .venv
.venv/bin/pip install -r services/aidlc-mcp-server/requirements.txt \
  -r services/control-tower/requirements.txt \
  -r services/simpletelecom-buyflow/requirements.txt
```

| Environment Variable | Example / Default Value | Purpose & Consuming Services |
| :--- | :--- | :--- |
| `PROJECT_ID` | `<PROJECT_ID>` | Target Google Cloud project ID across all three services and `infra/` scripts. |
| `REGION` | `us-central1` | Regional location for Cloud Run, Cloud Storage, Firestore, BigQuery, and Model Armor. |
| `VERTEX_LOCATION` / `CLAUDE_REGION` | `global` | Mandatory `global` inference location for GA Gemini 4 models and `AnthropicVertex` Claude Sonnet 5.5. |
| `ARTIFACT_BUCKET` | `<PROJECT_ID>-aidlc-artifacts` | Versioned Cloud Storage bucket managed by Context Steward (`publish_artifact` / `get_latest_artifact`). |
| `BQ_DATASET` | `aidlc_telemetry` | BigQuery dataset hosting `stage_events`, `gate_decisions`, `eval_scores`, and `dora_metrics`. |
| `MODEL_ARMOR_TEMPLATE` | `aidlc-policy-guard` | Regional Model Armor template ID enforced synchronously prior to every artifact write. |
| `IAP_ENFORCE_JWT` | `true` (Cloud Run) / `false` (local) | Enables fail-closed cryptographic ES256 `X-Goog-IAP-JWT-Assertion` verification in web middleware. |

## 2. Core Platform & Service Deployment (infra/00..03)

### 2.1 Step 0 (infra/00_iam_setup.sh), Step 1 (infra/01_bootstrap_sandbox.sh) & Step 2 (infra/02_bq_schema.sql)

Execute the foundational IAM and serverless data-plane bootstrap scripts sequentially from the repository root. Every script is idempotent and safe to re-run without destroying existing state.

![Figure 2: Five-Phase Serverless Provisioning, IAP Hardening & Live Verification Pipeline](diagrams/aidlc_provisioning_pipeline.png)

```bash
# Copyright 2026 Google LLC
# SPDX-License-Identifier: Apache-2.0

export PROJECT_ID="<PROJECT_ID>"
export REGION="us-central1"

# 1. Provision least-privilege service accounts (aidlc-mcp-sa, aidlc-tower-sa, aidlc-buyflow-sa)
chmod +x infra/00_iam_setup.sh infra/01_bootstrap_sandbox.sh infra/04_enable_cloud_run_iap.sh
./infra/00_iam_setup.sh

# 2. Enable APIs, create versioned GCS bucket, Firestore Native DB, 4 Pub/Sub topics,
#    BigQuery dataset + 4 tables (infra/02_bq_schema.sql), and Model Armor template
./infra/01_bootstrap_sandbox.sh
```

### 2.2 Deploying aidlc-mcp-server, control-tower & simpletelecom-buyflow

Deploy the core IAM-authenticated Context Steward MCP server first so its canonical `*.run.app` URL can be passed into `control-tower`, then deploy `simpletelecom-buyflow` and `control-tower`:

```bash
# Copyright 2026 Google LLC
# SPDX-License-Identifier: Apache-2.0

export PROJECT_ID="<PROJECT_ID>"
export REGION="us-central1"

# 1. Deploy core IAM-authenticated Context Steward MCP Server (no public allUsers)
gcloud run deploy aidlc-mcp-server \
  --source=services/aidlc-mcp-server \
  --project="${PROJECT_ID}" \
  --region="${REGION}" \
  --service-account="aidlc-mcp-sa@${PROJECT_ID}.iam.gserviceaccount.com" \
  --no-allow-unauthenticated \
  --set-env-vars="PROJECT_ID=${PROJECT_ID},REGION=${REGION},VERTEX_LOCATION=global,CLAUDE_REGION=global,ARTIFACT_BUCKET=${PROJECT_ID}-aidlc-artifacts,BQ_DATASET=aidlc_telemetry,MODEL_ARMOR_TEMPLATE=aidlc-policy-guard"

# 2. Grant Control Tower runtime SA permission to invoke aidlc-mcp-server via OIDC
gcloud run services add-iam-policy-binding aidlc-mcp-server \
  --project="${PROJECT_ID}" \
  --region="${REGION}" \
  --member="serviceAccount:aidlc-tower-sa@${PROJECT_ID}.iam.gserviceaccount.com" \
  --role="roles/run.invoker"
```

### 2.3 Seeding Deterministic Multi-Instance Fleet State (infra/03_seed_demo_state.py)

Once the storage and BigQuery resources are active, seed the three upstream SimpleTelecom Q4 discovery documents (`knowledge/play1/*.md`) and the four canonical workflow archetypes (`P1-BUYFLOW-001`, `WF-20261204-003`, `WF-20261129-002`, and `WF-20261118-001`):

```bash
# Copyright 2026 Google LLC
# SPDX-License-Identifier: Apache-2.0

PYTHONPATH=services/control-tower .venv/bin/python infra/03_seed_demo_state.py
```

## 3. Direct Cloud Run Identity-Aware Proxy (--iap) & Outbound Pub/Sub Pull Hardening

### 3.1 Executing infra/04_enable_cloud_run_iap.sh

Script `infra/04_enable_cloud_run_iap.sh` automates all seven steps required to secure both `control-tower` and `simpletelecom-buyflow` behind Direct Cloud Run Identity-Aware Proxy while transitioning live event streaming onto outbound Pub/Sub pull subscriptions:

1. Enables `iap.googleapis.com` and provisions the Google-managed IAP Service Agent (`service-<PROJECT_NUMBER>@gcp-sa-iap.iam.gserviceaccount.com`).
2. Grants `roles/pubsub.editor` to `aidlc-tower-sa`, creates the four `*-tower-pull` subscriptions (`30s` ack deadline, `10m` retention), and deletes any legacy inbound `*-push` subscriptions.
3. Deploys `control-tower` and `simpletelecom-buyflow` with `--iap --no-allow-unauthenticated --min-instances=1 --max-instances=1` and `IAP_ENFORCE_JWT=true`.
4. Binds `roles/run.invoker` to the IAP Service Agent and authorized operator identity, and binds `roles/iap.httpsResourceAccessor` (`--resource-type=cloud-run`) exclusively to `user:<IAP_AUTHORIZED_USER>`.
5. Asserts external unauthenticated `curl -I` probes return `x-goog-iap-generated-response: true` (`HTTP 302`).
6. Deploys and executes the in-cloud Cloud Run Job `aidlc-iap-live-verifier` (`python -m control_tower.iap_selftest`).

```bash
# Copyright 2026 Google LLC
# SPDX-License-Identifier: Apache-2.0

export PROJECT_ID="<PROJECT_ID>"
export PROJECT_NUMBER="$(gcloud projects describe "${PROJECT_ID}" --format='value(projectNumber)')"
export REGION="us-central1"
export IAP_AUTHORIZED_USER="<AUTHORIZED_USER>@<DOMAIN>"

./infra/04_enable_cloud_run_iap.sh
```

### 3.2 Cryptographic ES256 X-Goog-IAP-JWT-Assertion Enforcement & In-Cloud Verifier

Relying solely on unverified `X-Goog-Authenticated-User-Email` strings is insufficient if a container were ever misconfigured to accept non-IAP ingress. Both `services/control-tower/control_tower/iap_auth.py` and `services/simpletelecom-buyflow/buyflow/iap_auth.py` include `google-auth[cryptography]` to verify ECDSA P-256 (`ES256`) public keys from `https://www.gstatic.com/iap/verify/public_key` on every request when `IAP_ENFORCE_JWT=true`:

```python
# Copyright 2026 Google LLC
# SPDX-License-Identifier: Apache-2.0

IAP_ISSUER = "https://cloud.google.com/iap"
IAP_CERTS_URL = "https://www.gstatic.com/iap/verify/public_key"

def verify_iap_jwt(token: str, expected_audience: str) -> dict[str, object]:
    claims = id_token.verify_token(
        token,
        requests.Request(),
        audience=expected_audience,
        certs_url=IAP_CERTS_URL,
    )
    if claims.get("iss") != IAP_ISSUER:
        raise ValueError("Unexpected IAP token issuer")
    return dict(claims)
```

Whenever `control-tower` is redeployed, operators can re-certify all five cryptographic and live-backbone invariants inside Google Cloud in under 60 seconds via `gcloud run jobs execute aidlc-iap-live-verifier --region=us-central1 --wait`.

## 4. Native Gemini for business, Gemini agent Egress Policy & Antigravity Setup

### 4.1 Provisioning Gemini agent, agent-egress-policy & Agent Registry MCP

For Demo 2, managed Gemini for business (`Gemini agent`) executes inside Google-managed containers in Gemini platform governed by an organization-scoped SPIFFE workload identity pool and outbound IAP Egress Access Policy (`agent-egress-policy`).

![Figure 3: Gemini for business & Gemini agent IAP Egress CEL & Secret-Authenticated MCP Sequence](diagrams/aidlc_gemini_agent_egress_sequence.png)

Follow this provisioning sequence (detailed step-by-step in `docs/GEMINI_FOR_BUSINESS_SETUP.md`):

1. **Enable Gemini platform & Discovery Engine APIs**: Enable `agentregistry.googleapis.com`, `agentidentity.googleapis.com`, `serviceextensions.googleapis.com`, `iap.googleapis.com`, and `discoveryengine.googleapis.com`.
2. **Create Capability Config & 7-Rule IAP Egress Policy (`agent-egress-policy`)**: Bind CEL egress rules permitting Gemini agent SPIFFE principals (`principalSet://agents.global.org-<ORG_ID>.system.id.goog/attribute.platformContainer/aiplatform/projects/<PROJECT_NUMBER>`) to reach registered Agent Registry MCP endpoints (`destination.is_registered == true`), `storage.googleapis.com` (for reading `knowledge/play1/*.md`), and Gemini platform project endpoints.
3. **Provision Managed Gemini agent Runtime**: Invoke Discovery Engine project provisioning (`POST https://discoveryengine.googleapis.com/v1alpha/projects/<PROJECT_NUMBER>:provision`) to activate managed Gemini agent bindings and confirm `gcloud beta service-extensions extension-bindings list --location=global` lists the active service extension bindings.
4. **Deploy Gemini agent MCP Connector & Register in Agent Registry**: Store a random 256-bit token in Secret Manager (`aidlc-agent-mcp-token`), deploy `aidlc-mcp-agent` from `services/aidlc-mcp-server` with `--set-secrets=AGENT_MCP_API_KEY=aidlc-agent-mcp-token:latest`, and attach the 9-tool MCP connector (`https://aidlc-mcp-agent-<PROJECT_NUMBER>.<REGION>.run.app/mcp`) to the default universal `Gemini agent` in Agent Studio in Gemini platform so prompts pasted directly into the `Work with Gemini` home composer invoke Context Steward tools without sub-agent switching.

### 4.2 Configuring Isolated Google Antigravity Developer Persona Workspace, Plugin & Skills

Running `./scripts/launch_developer_persona.sh` materializes a clean standalone `~/workspaces/simpletelecom-buyflow` microservice repository (including the developer scope-of-work `README.md` and `.sdd/README.md`) and opens an isolated **Google Antigravity** desktop App instance (`--user-data-dir ~/.cache/aidlc-personas/devon-patel/app-user-data` + isolated persona `HOME` preserving Keychain OAuth and `gcloud` OIDC, or `agy` CLI via `--cli`) so presenters never expose personal repositories or chat histories during live briefings. The same `.agents/` customizations load automatically across the Google Antigravity App, `agy` CLI, and Antigravity IDE extensions (VS Code, JetBrains):

- **`AGENTS.md` & `.agents/rules/buyflow_rules.md`**: Enforce Dec 2026 GA/LTS model IDs, Apache-2.0 file headers, strict CSP / zero-`innerHTML` frontend coding, `SimpleTelecom` domain hygiene, and Golden Provenance rules.
- **`.agents/plugins/aidlc-context-steward/` (`plugin.json`, `mcp_config.json`, `scripts/mcp_oidc_bridge.py`)**: Auto-discovered local stdio-to-Streamable-HTTP MCP bridge that attaches a fresh Google Cloud OIDC identity token (`gcloud auth print-identity-token`) on every JSON-RPC call to `aidlc-mcp-server`.
- **`.agents/skills/pull-play-spec/SKILL.md`**: Instructs Antigravity to call `get_latest_artifact` via MCP/OIDC, verify the returned SHA-256 digest, and update `.sdd/source_twins/manifest.json`.
- **`.agents/skills/maker-checker-review/SKILL.md`**: Enforces Elephant-Goldfish zero-context PR review via an isolated `research` subagent inspecting only `git diff`, `.sdd/source_twins/`, and VDG golden outputs.
- **`.agents/skills/p0-hotfix-fasttrack/SKILL.md`**: Automates emergency Stage 09 `P0_HOTFIX` branch execution, 15/15 VDG regression checks, and post-hoc audit logging.

## 5. Day-2 Operations, Pre-Demo Readiness, Troubleshooting & Clean Teardown

### 5.1 Pre-Demo Reset, Warmup & Operational Readiness Checks

Five minutes prior to any live executive walkthrough, run the clean-slate baseline seeder and verify external IAP/IAM status codes across all four Cloud Run endpoints:

```bash
# Copyright 2026 Google LLC
# SPDX-License-Identifier: Apache-2.0

export PROJECT_ID="<PROJECT_ID>"
export PROJECT_NUMBER="$(gcloud projects describe "${PROJECT_ID}" --format='value(projectNumber)')"
export REGION="us-central1"

# 1. Restore clean 4-instance SimpleTelecom baseline (zero BigQuery DELETE DML)
AIDLC_USE_GCLOUD_CLI_AUTH=true PYTHONPATH=services/control-tower .venv/bin/python -c \
  "from control_tower.seed import seed_demo_state; print(seed_demo_state(offline=False, preserve_custom=False)['status'])"

# 2. Confirm expected zero-trust HTTP status codes (302 IAP on UIs, 403 IAM on MCP, 401 Bearer on Agent MCP)
for URL in \
  "https://control-tower-${PROJECT_NUMBER}.${REGION}.run.app/" \
  "https://simpletelecom-buyflow-${PROJECT_NUMBER}.${REGION}.run.app/" \
  "https://aidlc-mcp-server-${PROJECT_NUMBER}.${REGION}.run.app/mcp" \
  "https://aidlc-mcp-agent-${PROJECT_NUMBER}.${REGION}.run.app/mcp"; do
  printf "%-72s -> HTTP %s\n" "${URL}" "$(curl -s -o /dev/null -w '%{http_code}' "${URL}")"
done
```

### 5.2 Operational Troubleshooting Matrix

| Symptom Observed | Root Cause | Deterministic Remediation |
| :--- | :--- | :--- |
| Browser shows `403 You don't have access` after IAP Google sign-in | Active Chrome profile lacks `roles/iap.httpsResourceAccessor` or `roles/run.invoker` on the Cloud Run service. | Re-run `infra/04_enable_cloud_run_iap.sh` with `IAP_AUTHORIZED_USER=<YOUR_EMAIL>` or switch Chrome to the authorized profile. |
| Browser shows `401 Invalid or missing IAP JWT assertion` inside JSON | `IAP_EXPECTED_AUDIENCE` env var on Cloud Run does not match `/projects/<PROJECT_NUMBER>/locations/<REGION>/services/<svc>`. | Verify numeric `PROJECT_NUMBER` and redeploy via Step 3/4 of `infra/04_enable_cloud_run_iap.sh`. |
| Gemini agent reports `403 Egress request is not authorized` reading GCS or MCP | `agent-egress-policy` binding missing Rule 1 (`is_registered == true`) or Rule 3 (`storage.googleapis.com`). | Update `agent-egress-policy` rules per `docs/GEMINI_FOR_BUSINESS_SETUP.md` and wait 2 minutes for IAM policy propagation. |
| Control Tower `SSE: Connecting` does not turn green (`SSE: Live Connected`) | `aidlc-tower-sa` lacks `roles/pubsub.editor` or `*-tower-pull` subscriptions were deleted. | Re-run Step 2 of `infra/04_enable_cloud_run_iap.sh` to recreate all four `*-tower-pull` subscriptions. |
| Model Garden toggle to `Claude Sonnet 5.5` shows `Fallback Active` badge | Sandbox project lacks Anthropic Model Garden agreement or `global` quota for `claude-sonnet-5-5`. | Expected graceful resilience behavior: `model_router.py` automatically serves `gemini-4-neon` with zero request failures. |

### 5.3 Clean Reverse-Dependency Teardown Runbook

To decommission sandbox resources cleanly without leaving orphaned Cloud Run containers, subscriptions, or storage buckets:

```bash
# Copyright 2026 Google LLC
# SPDX-License-Identifier: Apache-2.0

export PROJECT_ID="<PROJECT_ID>"
export REGION="us-central1"

# 1. Delete Cloud Run verifier job and all 4 Cloud Run services
gcloud run jobs delete aidlc-iap-live-verifier --project="${PROJECT_ID}" --region="${REGION}" --quiet || true
for SVC in control-tower simpletelecom-buyflow aidlc-mcp-agent aidlc-mcp-server; do
  gcloud run services delete "${SVC}" --project="${PROJECT_ID}" --region="${REGION}" --quiet || true
done

# 2. Delete Pub/Sub pull subscriptions and event topics
for TOPIC in aidlc-stage-events aidlc-gate-events aidlc-eval-events aidlc-incident-events; do
  gcloud pubsub subscriptions delete "${TOPIC}-tower-pull" --project="${PROJECT_ID}" --quiet || true
  gcloud pubsub topics delete "${TOPIC}" --project="${PROJECT_ID}" --quiet || true
done

# 3. Remove Model Armor template, Secret Manager token, BigQuery dataset, and GCS bucket
gcloud model-armor templates delete aidlc-policy-guard --location="${REGION}" --project="${PROJECT_ID}" --quiet || true
gcloud secrets delete aidlc-agent-mcp-token --project="${PROJECT_ID}" --quiet || true
bq rm -r -f -d "${PROJECT_ID}:aidlc_telemetry" || true
gcloud storage rm -r "gs://${PROJECT_ID}-aidlc-artifacts" || true
```

## Legal Disclaimers & Engagement Governance

The following governance terms, intellectual property notices, and operational boundaries apply to the materials, architectures, and activities described in this document:

### 1. Advisory Scope & Reference Architecture Notice
- **Informational & Evaluation Use Only ("AS IS")**: This document and any accompanying architectural designs, configurations, or reference artifacts are provided by Google Cloud Customer Engineering for **informational, architectural planning, and evaluation purposes only**. All materials are provided **"AS IS"** without warranty or representation of any kind, express or implied, including without limitation any implied warranties of merchantability, fitness for a particular purpose, or non-infringement.
- **Customer Validation & Shared Responsibility**: Security and regulatory compliance on Google Cloud operate under a **Shared Responsibility Model**. Customer remains solely responsible for reviewing, testing, securing, auditing, and validating all architectures, IAM policies, network controls, and configurations prior to deployment in any staging or production environment. Nothing in this document constitutes legal, regulatory, or compliance audit advice.

### 2. Reference Code Samples, Licensing & Support Disclaimer
- **Ownership & Apache 2.0 License**: Unless explicitly noted otherwise, all reference code, scripts, queries, and infrastructure-as-code templates created by Google Cloud Customer Engineering are owned by **Google LLC** (`Copyright 2026 Google LLC`) and licensed under the **Apache License, Version 2.0** (`https://www.apache.org/licenses/LICENSE-2.0`).
- **Non-Production & No Support / No Warranty**: All code samples are experimental reference prototypes intended solely for non-production demonstration and evaluation. They are not official Google Cloud products, are not covered by Google Cloud Support or any Service Level Agreement (SLA), and are delivered **"AS IS"** without maintenance or bug-fix obligations.
- **Customer Security Review & Secret Hygiene**: Customer must perform its own independent security, dependency, and vulnerability review before executing any sample code and must supply its own credentials, encryption keys, and project identifiers via secure secret management.

### 3. Proof of Concept (PoC), Hands-On Keyboard & Environment Boundary
- **Governing Terms (Free Evaluation Services)**: Pre-sales Proof of Concept (PoC), pilot, and hands-on keyboard assistance performed by Google Cloud Customer Engineering are governed by the **Free Evaluation Services** provisions of Customer's Google Cloud Agreement (`https://cloud.google.com/terms/service-terms`). Pre-sales evaluation activities do not transfer intellectual property rights.
- **Strict Non-Production Isolation**: All hands-on prototyping and testing must occur strictly within an **isolated, non-production sandbox environment**. Google Cloud Customer Engineering personnel are not permitted to access, modify, or operate live production systems.
- **Zero PII / PHI / Regulated Data Mandate**: Customer agrees not to provision, upload, or expose Customer Personal Data (PII), Protected Health Information (PHI), payment card data (PCI), or regulated telecommunications/financial data to Google Cloud pre-sales personnel during evaluation activities. Only synthetic, public, or fully de-identified/anonymized sample datasets may be used.
- **Least-Privilege Access & Decommissioning**: Any temporary sandbox credentials granted to Google Cloud personnel must follow least-privilege IAM principles (excluding project/organization `Owner` or `Admin` roles) and must be revoked immediately upon completion of the time-boxed evaluation.

### 4. AI / ML PoC Model & Evaluation Artefact Sole Access
- **Exclusive Customer Access to Adapted Models**: To the extent any Proof of Concept or evaluation activity involves training, fine-tuning, adapting, or grounding an AI/ML model, adapter, or embedding index using Customer data or prompts within Customer's Google Cloud environment, **Customer shall have sole and exclusive access** to the resulting adapted model, weights, embeddings, and evaluation artefacts.
- **Zero Retention or Reuse by Google Pre-Sales**: Google Cloud Customer Engineering personnel will not export, retain a copy of, or reuse any AI model, adapter, prompt dataset, or evaluation artefact trained or tuned on Customer data after the conclusion of the PoC.

### 5. Pre-GA Offerings & Forward-Looking Product Roadmap Safe Harbor
- **Pre-GA / Preview Offerings**: Portions of this document may reference Google Cloud products, APIs, models, or features currently in **Preview (Pre-GA)**, Alpha, or Beta. Pre-GA offerings are governed by the Pre-GA Offerings terms of the Google Cloud Service Specific Terms (`https://cloud.google.com/terms/service-terms`), are not covered by production SLAs, and may be modified or discontinued at any time.
- **Forward-Looking Roadmap Statements**: Any discussion of future product directions, unreleased capabilities, or target timelines is intended for informational planning only, remains subject to change at Google's sole discretion, and does not constitute a binding commitment to deliver any specific material, code, or functionality. Purchasing and architecture decisions should be based on currently generally available (GA) services.
