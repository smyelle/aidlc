# AI-DLC Reference Architecture: Play 1 Three-Demo Realization on Google Cloud

> **Engagement & Applicability Notice**: This repository contains non-production Google Cloud Customer Engineering reference architecture and Apache-2.0 sample code provided "AS IS" without warranty or SLA (`NOT OFFICIALLY SUPPORTED GOOGLE PRODUCTS`). References to Preview capabilities are governed by the Google Cloud Pre-GA Offerings Terms, and all FinOps / TCO figures represent illustrative, non-binding budgetary estimates. See [Disclaimers & License](#disclaimers--license) for full terms.

Reference implementation demonstrating an end-to-end **10-Stage, Multi-Agent AI Development Lifecycle (AI-DLC)** on **Google Cloud's Gemini platform** (*One universal agent, every surface, open platform*) across three connected live surfaces backed by a single real-time **Agentic Data Cloud**, **Four-Layer Secured Agentic SDLC**, and **Spec-Driven / Verification-Driven Generation (SDD + VDG)** backbone:

1. **Demo 1 (Stage 00 Control Tower on Cloud Run + Direct IAP)**: Real-time multi-instance fleet governance console (`--iap --no-allow-unauthenticated` + cryptographic ES256 `X-Goog-IAP-JWT-Assertion` verification) mirroring a 10-stage SDLC Agent Graph across persistent `WF-YYYYMMDD-NNN` workflow instances with Right-Sized Blast-Radius Tracks (`FAST`, `STANDARD`, `DEEP`), Tier 1/2/3 split human gates (`P1.6_PM` + `P1.6_ARCH`), `SHADOW -> ASSIST -> ACT` **Eval Sentinel** graduation (**Quality Flywheel** + BigQuery), **Four-Layer Security** (`L1` Step 0 Harness, `L2` Elephant-Goldfish PR Review, `L3` **CodeMender** + **Model Armor** + IAM MCP + IAP, `L4` **AVDH** Pre-Prod Red Teaming) with a dedicated **Security & Compliance** posture inspector (`L1–L4 Runtime Security Posture & VDG Contract Provenance`), multi-model **Model Garden in Gemini platform** routing (**Gemini 4 Carbon / Neon / Hydrogen**, **Gemini 3.8 Flash**, **Gemini 3.5 Flash-Lite**, and **Anthropic's Claude Sonnet 5.5**), Verify-to-Build 2-retry circuit breakers, Stage 09 `P0_HOTFIX` fast-tracking, and discreet Presenter Controls (`?presenter=1` / `Shift+D`).
2. **Demo 2 (Business Stakeholder Surface via Gemini for business)**: Upstream Product, Design, and Commercialize workflows (`01 Discover`, `02 Define`, `03 Design`, `08 Commercialize`) using **Gemini agent** (IAP Egress CEL + **Agent Registry**) connected to **Shared Enterprise Context** (`aidlc-mcp-server` + **Gemini agent MCP connector**) to synthesize grounded PRDs from Cloud Storage knowledge repositories, publish SHA-256-verified Markdown contracts into `Context Steward`, and stream live events into Stage 00 Control Tower via outbound Pub/Sub pull.
3. **Demo 3 (Developer & Customer Surface via Google Antigravity + SimpleTelecom Buyflow)**: Inner-loop `04 Architect`, `05 Build`, `06 Verify`, and `07 Release` execution on the IAP-protected `simpletelecom-buyflow` retail checkout microservice using an isolated **Google Antigravity** Developer Persona App or `agy` CLI session (`./scripts/launch_developer_persona.sh` -> `~/workspaces/simpletelecom-buyflow` pre-seeded with `P1-BUYFLOW-001 · Buyflow Workspace & Spec Inbox`, the live **Buyflow Spec Inbox** MCP App `ui://context-steward/inbox.html` + Auxiliary Pane sidecar `sidecar://aidlc-context-steward/buyflow_inbox/`, and an event-driven 5s watcher that auto-spawns `Incoming Spec: WF-...` conversations when Product seals a Stage 02 PRD), repo-native `.sdd/source_twins/` SHA-256 contracts (`pull-play-spec`), zero-context Elephant-Goldfish `maker-checker-review`, 15 human-approved VDG pricing vectors (`testdata/output_golden.json`), governed Firestore `active_release` routing, and live Stage 09 conversion telemetry (with QA/release diagnostics tucked inside a discreet `?presenter=1` / `Shift+D` drawer).

---

## 1. Architecture, 4-Layer Security & Component-Level Model Selection

```mermaid
flowchart TD
    GE["Surface 2: Gemini for business / Gemini agent (Stages 01-03 & 08)"]
    CT["Surface 1: Stage 00 Control Tower on Cloud Run IAP (Multi-Instance Fleet & Gates)"]
    AG["Surface 3: Google Antigravity & SimpleTelecom Buyflow v2 on Cloud Run IAP"]
    MCP["Shared Context Steward MCP Server (9 FastMCP Tools, IAM OIDC & Agent Connector Auth)"]
    MA["Model Armor (aidlc-policy-guard) + Model Garden in Gemini platform (Gemini 4 & Claude 5.5)"]
    BUS["Cloud Pub/Sub (4 Event Topics + Outbound Async HTTPS REST Pull -> Deduplicated SSE)"]
    DATA["Agentic Data Cloud (Versioned GCS SHA-256 Contracts + Firestore Native + BigQuery 4 Tables)"]

    GE --> MCP
    CT <--> MCP
    AG <--> MCP
    CT -->|"Stage 07 Active Release"| AG
    MCP <--> MA
    MCP --> BUS
    BUS --> DATA
    BUS -.->|"PubSubPullBridge"| CT
    AG -.->|"09_OPERATE Conversions"| DATA
```

### Component-Level Model Selection (GA/LTS)

| Component / Agent Role | GA/LTS Model | Gemini platform Model ID | Rationale |
| :--- | :--- | :--- | :--- |
| Stage 00 Orchestrator (`Play Conductor`, `Architecture Review`) | **Gemini 4 Carbon** | `gemini-4-carbon` | Long-horizon multi-step agentic orchestration and complex verification across a 1M context window |
| Coding, Spec Synthesis & Zero-Context Audit (`Implementation`, `Spec Writer`, `PR Review`) | **Gemini 4 Neon** | `gemini-4-neon` | High-performance coding, grounded PRD synthesis, and clean-room PR diff reasoning |
| Fast Agentic Tool Execution (`Offer Modeler`, `Test Automation`) | **Gemini 4 Hydrogen** | `gemini-4-hydrogen` | Rapid everyday tool-use execution and strong instruction following |
| Multimodal & Batch Evaluation (`Eval Sentinel`, `Funnel Analyst`, `UX & A11y Designer`) | **Gemini 3.8 Flash** | `gemini-3.8-flash` | High-speed multimodal review and cost-efficient streaming Shadow Eval rubric scoring |
| Low-Latency Routing (`Release Coordinator`, `Guardrail Watch`) | **Gemini 3.5 Flash-Lite** | `gemini-3.5-flash-lite` | Ultra-low-latency classification and high-QPS Stage 09 telemetry triage |
| Semantic Context Indexing (`Context Steward`) | **Gemini Embedding** | `gemini-embedding-001` | High-accuracy semantic indexing for upstream knowledge retrieval and artifact grounding |
| Multi-Model Secondary Toggle (`Model Garden`) | **Anthropic's Claude Sonnet 5.5** | `claude-sonnet-5-5` | Enterprise multi-model optionality in `global` (with automatic `gemini-4-neon` fallback) under unified IAM and Model Armor |

### Product Documentation (PDFs)

Publication-grade PDF exports of the complete Google Cloud Gemini platform AI-DLC documentation suite (compiled via Google Docs with **Dendrite** Google Cloud architecture diagrams, **Mermaid** sequence/state/flow diagrams, and 2x Retina Web UI screenshots) are bundled in [`product-documentation/`](product-documentation/), alongside their companion Markdown sources in [`docs/`](docs/) and editable diagram DSLs in [`docs/diagrams/`](docs/diagrams/):

- [01_AI_DLC_Detailed_Architecture_Specification.pdf](product-documentation/01_AI_DLC_Detailed_Architecture_Specification.pdf) ([Markdown](docs/01_Detailed_Architecture_Specification.md)) - 10-stage multi-agent SDLC topology, three-surface realization, Direct Cloud Run IAP + ES256 JWT & Gemini agent egress security, outbound `PubSubPullBridge` SSE architecture, 9-tool FastMCP contract, 4-Layer Secured Agentic SDLC, and SDD/VDG schemas.
- [02_AI_DLC_Web_UI_and_Persona_Users_Guide.pdf](product-documentation/02_AI_DLC_Web_UI_and_Persona_Users_Guide.pdf) ([Markdown](docs/02_Web_UI_and_Persona_Users_Guide.md)) - Complete interactive operator manual and button-by-button reference across Business Originators (`Gemini for business` `Work with Gemini` composer), Governance Stewards (`Stage 00 Control Tower`), Developers (`Google Antigravity`), and Customer Checkout (`SimpleTelecom Buyflow v2`) with 13 live 2x Retina UI screenshots.
- [03_AI_DLC_Deployment_and_Operations_Guide.pdf](product-documentation/03_AI_DLC_Deployment_and_Operations_Guide.pdf) ([Markdown](docs/03_Deployment_and_Operations_Guide.md)) - End-to-end serverless `gcloud` provisioning (`infra/00..04`), Direct Cloud Run `--iap` hardening, in-cloud `aidlc-iap-live-verifier` job, native Gemini for business + Agent Registry setup, Antigravity workspace skills, troubleshooting matrix, and clean teardown runbook.
- [04_AI_DLC_Platform_Value_and_SDLC_Comparison.pdf](product-documentation/04_AI_DLC_Platform_Value_and_SDLC_Comparison.pdf) ([Markdown](docs/04_Platform_Value_and_SDLC_Comparison.md)) - Head-to-head 10-stage comparison against stitched 3rd-party SDLC toolchains, Right-Sized Track gate collapse (`1/4/7` vs. `41` sequential gates), L1-L4 defense-in-depth differentiators, SDD/VDG Golden Provenance economics, multi-squad TCO analysis, and 6-to-8 week Q1 2027 MVP rollout roadmap.
- [05_AI_DLC_4_Persona_Executive_Demo_1080p.mp4](product-documentation/05_AI_DLC_4_Persona_Executive_Demo_1080p.mp4) ([WebVTT Captions](product-documentation/05_AI_DLC_4_Persona_Executive_Demo_1080p.vtt) · [SRT Captions](product-documentation/05_AI_DLC_4_Persona_Executive_Demo_1080p.srt) · [Generator](scripts/generate_demo_video.py)) - **8m 16s 4-Persona Executive Walkthrough Video** narrated in plain-English executive language with Google Cloud `Chirp3-HD`, demonstrating `Gemini for business` -> `Stage 00 Control Tower` -> `Google Antigravity` -> `SimpleTelecom Buyflow v2` with 50/50 live split-screens, Four-Layer AI Safety, `15/15` human-locked pricing checks, and the 4-column architecture swimlane.
- [06_AI_DLC_Executive_Teaser_1080p.mp4](product-documentation/06_AI_DLC_Executive_Teaser_1080p.mp4) ([WebVTT Captions](product-documentation/06_AI_DLC_Executive_Teaser_1080p.vtt) · [SRT Captions](product-documentation/06_AI_DLC_Executive_Teaser_1080p.srt)) - **2m 15s Pre-Meeting Executive Teaser Trailer** (`<15 MB`) designed to share ahead of executive briefings—covering the 41-gate problem hook, all 3 live persona split-screen handoffs, independent AI code audit & locked pricing checks, and the 6-to-8 week production pilot path.
- Companion Live Presenter & Setup Runbooks: [`docs/DEMO_RUNBOOK.md`](docs/DEMO_RUNBOOK.md) (step-by-step live demo script) and [`docs/GEMINI_FOR_BUSINESS_SETUP.md`](docs/GEMINI_FOR_BUSINESS_SETUP.md) (detailed Gemini for business & Agent Registry setup).

---

## 2. Quick Start (Google Cloud Sandbox)

```bash
# Copyright 2026 Google LLC
# SPDX-License-Identifier: Apache-2.0

# 1. Configure local environment and Python virtual environment
cp .env.example .env
python3 -m venv .venv
.venv/bin/pip install -r services/aidlc-mcp-server/requirements.txt \
  -r services/control-tower/requirements.txt \
  -r services/simpletelecom-buyflow/requirements.txt

# 2. Provision IAM, GCS Context Steward, Firestore, Pub/Sub, BigQuery & Model Armor
chmod +x infra/00_iam_setup.sh infra/01_bootstrap_sandbox.sh infra/04_enable_cloud_run_iap.sh
./infra/00_iam_setup.sh
./infra/01_bootstrap_sandbox.sh

# 3. Seed 4 canonical SimpleTelecom workflow instances & enable Direct Cloud Run IAP (--iap)
PYTHONPATH=services/control-tower .venv/bin/python infra/03_seed_demo_state.py
./infra/04_enable_cloud_run_iap.sh

# 4. Run offline unit, VDG 15-vector golden, persona authenticity, and zero-leak / PDF compliance suites
PYTHONPATH=services/aidlc-mcp-server:services/control-tower:services/simpletelecom-buyflow \
  AIDLC_OFFLINE=true AIDLC_OFFLINE_DIR="$(mktemp -d)" .venv/bin/pytest -v \
  services/aidlc-mcp-server/tests \
  services/control-tower/tests \
  services/simpletelecom-buyflow/tests \
  tests/test_compliance.py \
  tests/test_persona_authenticity.py

# 5. (Optional) Launch the isolated Developer Persona (Devon Patel) Google Antigravity App (pre-seeded with Spec Inbox & Live Watcher; pass --reset for clean demo wipe or --cli for agy TUI)
./scripts/launch_developer_persona.sh --reset
```

---

## Disclaimers & License

1. **Not an Officially Supported Google Product (`T1`)**: THIS REPOSITORY AND ALL ACCOMPANYING CODE AND DOCUMENTATION ARE NOT OFFICIALLY SUPPORTED GOOGLE PRODUCTS AND ARE NOT INTENDED FOR DIRECT PRODUCTION USE. Copyright 2026 Google LLC. Licensed under the Apache License, Version 2.0 (see [`LICENSE`](LICENSE)). Provided "AS IS" without warranty, SLA, or ongoing support commitment.
2. **Sandbox & Evaluation Governance (`T2`)**: Deployments are intended strictly for isolated non-production evaluation environments using synthetic data (`SimpleTelecom` / `simpletelecom.com`, zero live PII/PHI/PCI) and least-privilege IAM roles governed by the Google Cloud Service Specific Terms ("Free Evaluation Services" at `https://cloud.google.com/terms/service-terms`).
3. **Pre-GA / Preview Offerings (`T5`)**: References to Preview or Beta features (such as managed Gemini agent egress policy bindings and Agent Registry CLI commands) are governed by the Google Cloud Pre-GA Offerings Terms (`https://cloud.google.com/terms/service-terms`) and may change without notice.
4. **Non-Binding Cost & Capacity Estimates (`T6`)**: All FinOps, squad TCO, and cycle-time figures represent illustrative, non-binding budgetary estimates based on published rates and stated assumptions; actual billing varies with workload usage and commercial terms.
