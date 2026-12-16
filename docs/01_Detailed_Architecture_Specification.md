# Google Cloud Gemini platform AI-DLC: Detailed Architecture Specification
**Subtitle**: 10-Stage Multi-Agent SDLC Topology, Three-Surface Realization, Four-Layer Security & SDD/VDG Engineering Design
**Classification**: Proprietary + Confidential

> **Document Governance & Customer Sharing Notice (`Proprietary + Confidential`)**: This document is provided by Google Cloud for informational, architectural planning, and evaluation purposes only on an **"AS IS"** basis without warranty of any kind. Accompanying reference code samples are licensed under the **Apache License 2.0** for non-production demonstration purposes. Any sizing, throughput, or cloud cost projections are non-binding engineering estimates. See the **Legal Disclaimers & Engagement Governance** section at the end of this document for full terms.

## 1. Executive Architecture Overview & AI-DLC Design Principles

### 1.1 Enterprise Problem Statement: Eliminating Cross-Surface Context Drift & 41-Gate Queue Starvation

Enterprise software engineering organizations adopting generative AI assistants frequently encounter a structural paradox: inner-loop code generation accelerates individual developer throughput by 30% to 50%, yet end-to-end idea-to-production lead time barely moves. Root-cause telemetry across large telecommunications and digital commerce engineering fleets consistently isolates three systemic bottlenecks outside the code editor:

- **Cross-Surface Context Loss**: Product Managers author requirements in document suites, UX leads audit accessibility in separate design trackers, and engineers manually retype or copy-paste partial excerpts into IDE prompts. Every manual handoff introduces specification drift, drops commercial edge cases, and breaks cryptographic traceability between approved business intent and deployed code.
- **One-Size-Fits-All Sequential Governance**: Legacy enterprise release processes apply identical heavyweight review boards (often up to 41 sequential synchronous sign-offs) to low-risk copy updates and high-risk billing changes alike, starving low-blast-radius changes in multi-week ticket queues while failing to inspect AI-generated diffs against canonical specifications.
- **Insufficient Client-Side Guardrails**: Relying solely on local IDE hooks or same-session LLM self-review creates blind spots against indirect prompt injection, unredacted PII in context artifacts, context-window confirmation bias, and silent pricing regressions.

The Google Cloud Gemini platform 10-Stage AI Development Lifecycle (AI-DLC) reference realization solves these bottlenecks by uniting business stakeholders, governance stewards, and software engineers onto a single event-driven Google Cloud backbone with cryptographic artifact provenance, blast-radius-proportionate human gates, empirical agent autonomy graduation (`SHADOW` to `ASSIST` to `ACT`), and four-layer defense-in-depth security.

### 1.2 Three-Surface Realization Model on Google Cloud

Rather than forcing Product Managers into developer IDEs or forcing developers into static ticket queues, the AI-DLC architecture connects three role-native surfaces to one shared Model Context Protocol (`MCP`) and event plane:

- **Surface 1 - Stage 00 Control Tower (`services/control-tower` on Cloud Run)**: A real-time, multi-instance governance and observability console protected by Direct Cloud Run Identity-Aware Proxy (`--iap`). Governance stewards, Product Leads, Staff Architects, and Release Leads monitor persistent workflow instances (`WF-YYYYMMDD-NNN` and `P1-BUYFLOW-001`), inspect SHA-256-verified Markdown artifacts, execute Tier 1/2/3 approvals, graduate agents across `SHADOW`, `ASSIST`, and `ACT` tiers, toggle Model Garden providers, and promote governed releases.
- **Surface 2 - Native Gemini for business & Gemini agent**: Upstream business surface for Stages `01 Discover`, `02 Define`, `03 Design`, and `08 Commercialize`. Product and Commercialize leads work directly in the dark-theme universal Google Gemini home interface (`Big or small, bring it` / `Work with Gemini` composer, with all 9 AI-DLC MCP tools and `simpletelecom-play1-knowledge` pre-bound to the default `Gemini agent`) to synthesize grounded PRDs from Cloud Storage knowledge repositories and publish versioned contracts into Context Steward.
- **Surface 3 - Google Antigravity & Governed Buyflow (`services/simpletelecom-buyflow`)**: Inner-loop engineering surface for Stages `04 Architect`, `05 Build`, `06 Verify`, and `07 Release`. Engineers pull SHA-256-verified contracts into repo-local Spec-Driven Development (`SDD`) Source Twins (`.sdd/source_twins/`), enforce Verification-Driven Generation (`VDG`) against 15 pinned golden pricing vectors (`testdata/output_golden.json`), run isolated zero-context Elephant-Goldfish PR reviews, and deploy the IAP-protected `simpletelecom-buyflow` v2 checkout microservice.

### 1.3 Right-Sized Blast-Radius Tracks & SimpleTelecom Reference Domain

To replace static 41-gate sequential queues with risk-proportionate governance, every persistent workflow instance is assigned a Right-Sized SDLC Track (`FAST`, `STANDARD`, or `DEEP`) at origination or via Stage 00 steward override:

| Track Tier | Blast Radius | Total Gates | Sync Pauses | Target Workload Profile & Gate Composition |
| :--- | :--- | :---: | :---: | :--- |
| `FAST` | `LOW` | 1 | 0 | UI copy refinements, documentation updates, and isolated bugfixes; Tier 1 (`P1.5`) automated policy and lint checks only. |
| `STANDARD` | `MEDIUM` | 4 | 1 | Customer-facing promotional logic such as Play 1 Buyflow v2; combines Tier 1 auto-pass (`P1.5`), Tier 2 async SLA (`P1.3`), and Tier 3 split dual sign-off (`P1.6_PM` + `P1.6_ARCH`). |
| `DEEP` | `HIGH` | 7 | 3 | Core billing, payment processing, and regulated infrastructure; enforces full Architecture, InfoSec, mandatory L4 AVDH exploit simulation, and Executive release gates. |

All domain data, funnel metrics, pricing SKUs, and customer identities in the repository use the synthetic telecommunications brand `SimpleTelecom` (`simpletelecom.com`). Play 1 (`P1-BUYFLOW-001`) addresses a 38.0% Step 3 checkout abandonment rate by introducing a transparent Fiber Internet (`fiber-300` at $49.99/mo, `fiber-500` at $69.99/mo, `fiber-1000` at $89.99/mo) plus Unlimited 5G Mobile ($35.00/mo) and Paperless Auto-Pay bundle promotion saving $25.00/mo ($10.00 Auto-Pay credit plus $15.00 Bundle bonus) for 24 months, while supporting custom per-workflow promo overrides (such as -$30.00/mo for 18 months) governed dynamically through Firestore `runtime_config/active_release`.

## 2. Macro Topology, Component-Level Model Routing & Zero-Trust Control Boundaries

### 2.1 End-to-End Three-Surface & Event Backbone Topology

Every state transition across Gemini for business, Stage 00 Control Tower, Google Antigravity, and SimpleTelecom Buyflow traverses a unified serverless Google Cloud event backbone in `us-central1` (with `global` Gemini platform and Model Garden inference endpoints).

![Figure 1: Google Cloud Gemini platform 10-Stage AI-DLC Three-Surface Architecture](diagrams/aidlc_high_level_architecture.png)

The macro architecture enforces strict separation of concerns across four cooperating tiers:

- **Tier 1 - IAP-Protected Web Consoles & Persona Surfaces**: Human browser traffic to `control-tower` and `simpletelecom-buyflow` terminates at Google-managed Cloud Run Identity-Aware Proxy (`--iap --no-allow-unauthenticated`), while business users interact through Gemini (`Gemini agent`) and engineers work inside Google Antigravity.
- **Tier 2 - Shared Context Steward MCP Tier (`services/aidlc-mcp-server`)**: Stateless FastAPI + FastMCP Streamable HTTP service exposing 9 shared lifecycle tools over `/mcp` and thin OIDC-authenticated REST proxies over `/api/tools/{tool_name}`, publishing real-time domain events onto four Cloud Pub/Sub topics (`aidlc-stage-events`, `aidlc-gate-events`, `aidlc-eval-events`, and `aidlc-incident-events`).
- **Tier 3 - Model Garden in Gemini platform & Model Armor Guardrails**: Pre-storage content inspection via regional Model Armor template `aidlc-policy-guard` combined with component-routed GA/LTS Gemini models in Gemini platform and third-party Model Garden optionality.
- **Tier 4 - Agentic Data Cloud & Telemetry Foundation**: Object-versioned Cloud Storage bucket (`gs://<PROJECT_ID>-aidlc-artifacts`) for immutable Markdown contracts, Firestore Native `(default)` collections (`plays`, `artifacts`, `gates`, `eval_agents`, `runtime_config`) for ACID workflow state, and BigQuery dataset `aidlc_telemetry` for append-only analytical and DORA observability.

### 2.2 Component-Level GA/LTS Model Selection Matrix

In accordance with Google Cloud's GA Stable / Long-Term Supported (LTS) model governance policy, the architecture routes each lifecycle stage and agent role to the right-sized GA model in Gemini platform rather than defaulting every task to a single heavyweight or lightweight tier. All Gemini calls execute against `VERTEX_LOCATION=global`, while third-party Anthropic invocations execute via `AnthropicVertex` in `CLAUDE_REGION=global` with bounded 10-second timeouts and automatic zero-downtime fallback to `gemini-4-neon`.

| SDLC Component / Agent Role | GA/LTS Display Name | Gemini platform Model ID | Routing Rationale & Latency Profile |
| :--- | :--- | :--- | :--- |
| Stage 00 Orchestrator (`Play Conductor`, `Architecture Review`) | Gemini 4 Carbon | `gemini-4-carbon` | Deep long-horizon multi-step agentic orchestration and cross-stage architectural verification across a 1M unified context window. |
| Coding, Spec Synthesis & Zero-Context Audit (`Spec Writer`, `Implementation`, `PR Review`) | Gemini 4 Neon | `gemini-4-neon` | High-performance analytical reasoning, grounded PRD synthesis, and clean-room diff verification with lower latency than heavy frontier tiers. |
| Fast Agentic Tool Execution (`Offer Modeler`, `Test Automation`) | Gemini 4 Hydrogen | `gemini-4-hydrogen` | Rapid multi-tool execution, golden test orchestration, and strong instruction following for inner-loop tasks. |
| Multimodal UX & Batch Evaluation (`Funnel Analyst`, `UX & A11y Designer`, `Eval Sentinel`) | Gemini 3.8 Flash | `gemini-3.8-flash` | High-throughput batch rubric scoring, accessibility inspection, and cost-efficient streaming Shadow Eval runs. |
| Low-Latency Gate & Alert Triage (`Release Coordinator`, `Guardrail Watch`) | Gemini 3.5 Flash-Lite | `gemini-3.5-flash-lite` | Sub-second classification, gate tier routing, and high-QPS Stage 09 telemetry threshold evaluation. |
| Semantic Context Indexing (`Context Steward`) | Gemini Embedding | `gemini-embedding-001` | High-accuracy semantic vector indexing for upstream knowledge retrieval and artifact similarity checks. |
| Multi-Model Garden Secondary Toggle (`Coding / Spec Toggle`) | Anthropic's Claude Sonnet 5.5 | `claude-sonnet-5-5` | Enterprise multi-model optionality under identical Google Cloud IAM, Model Armor, and BigQuery audit controls (`global` endpoint with `gemini-4-neon` fallback). |

```python
# Copyright 2026 Google LLC
# SPDX-License-Identifier: Apache-2.0

WORKLOAD_MODELS: dict[str, str] = {
    "orchestrator": "gemini-4-carbon",
    "coding": "gemini-4-neon",
    "fast_agent": "gemini-4-hydrogen",
    "eval_batch": "gemini-3.8-flash",
    "router": "gemini-3.5-flash-lite",
    "embedding": "gemini-embedding-001",
    "secondary": "claude-sonnet-5-5",
}
CLAUDE_FALLBACK_MODEL_ID = "gemini-4-neon"
```

### 2.3 Identity, Edge Authentication & Network Boundaries

Every Cloud Run endpoint in the architecture rejects anonymous internet traffic (`--no-allow-unauthenticated`). Because browser sessions, server-to-server microservices, and managed Gemini agent runtimes authenticate through distinct protocol standards, the security architecture isolates ingress across three tailored trust boundaries:

![Figure 2: Google Cloud Zero-Trust Direct Cloud Run IAP, IAM OIDC & Gemini agent Egress Topology](diagrams/aidlc_iap_security_topology.png)

- **Boundary A - Direct Cloud Run IAP + ES256 JWT Verification (`control-tower` & `simpletelecom-buyflow`)**: Both interactive web applications deploy with `--iap --no-allow-unauthenticated`. Unauthenticated browser requests receive an `HTTP 302` redirect (`x-goog-iap-generated-response: true`) to Google OAuth SSO, where IAM verifies `roles/iap.httpsResourceAccessor` on the Cloud Run resource and `roles/run.invoker` for the Google-managed IAP Service Agent (`service-<PROJECT_NUMBER>@gcp-sa-iap.iam.gserviceaccount.com`). Inside the container, `iap_auth.py` enforces cryptographic defense-in-depth (`IAP_ENFORCE_JWT=true`) by validating the `X-Goog-IAP-JWT-Assertion` ES256 signature against Google's public keys (`https://www.gstatic.com/iap/verify/public_key`), asserting `iss == "https://cloud.google.com/iap"` and exact audience `/projects/<PROJECT_NUMBER>/locations/<REGION>/services/<service-name>`, and failing closed with `HTTP 401` if missing, expired, or forged.
- **Boundary B - Cloud Run IAM OIDC Service Mesh (`aidlc-mcp-server`)**: The core MCP server deploys without `--iap` so non-browser callers (`control-tower` running as `aidlc-tower-sa` and Google Antigravity developer CLI sessions) invoke it directly using Google-signed OIDC identity tokens verified at the Cloud Run IAM ingress gate (`HTTP 403` when unauthenticated).
- **Boundary C - Gemini agent Egress CEL & Constant-Time Bearer Auth (Gemini agent MCP connector)**: Managed Gemini agent runtimes execute under org-scoped SPIFFE workload principals (`principalSet://agents.global.org-<ORG_ID>.system.id.goog/...`) governed by an outbound IAP Egress Access Policy (`agent-egress-policy`) containing 7 explicit CEL allow rules. Outbound calls to the dedicated Gemini agent MCP connector (`aidlc-mcp-agent`) present a Secret Manager-backed Bearer credential (`aidlc-agent-mcp-token`) validated in `aidlc_mcp/app.py` via constant-time `hmac.compare_digest` (`HTTP 401` on mismatch) before routing to the exact same Python tool handlers and shared Firestore/GCS/BigQuery state.

### 2.4 Outbound PubSubPullBridge & Deduplicated SSE Fan-Out

Enabling Direct Cloud Run IAP (`--iap`) on `control-tower` protects every path on the `*.run.app` domain behind Google's OAuth front door, which intentionally blocks legacy inbound HTTP Pub/Sub push webhooks (`302` redirect). To preserve sub-second real-time UI streaming without weakening edge security or introducing gRPC C-extension thread stalls, `control-tower` runs an outbound pure-async HTTPS REST long-polling bridge (`control_tower/pubsub_pull.py`):

![Figure 3: Cross-Surface Context Handoff & Outbound Pub/Sub Pull to SSE Sequence](diagrams/aidlc_pubsub_sse_sequence.png)

- **Dedicated Pull Subscriptions**: Four regional subscriptions (`aidlc-stage-events-tower-pull`, `aidlc-gate-events-tower-pull`, `aidlc-eval-events-tower-pull`, and `aidlc-incident-events-tower-pull`) buffer backbone events with a 30-second ack deadline and 10-minute message retention. Local developer and integration test processes dynamically provision isolated `ephem-*` subscriptions so test runs never steal messages from the Cloud Run instance.
- **Pure-Async HTTPS REST Long-Polling**: During FastAPI lifespan startup, `PubSubPullBridge` spawns four background `asyncio` tasks calling `POST https://pubsub.googleapis.com/v1/projects/<PROJECT_ID>/subscriptions/<SUB>:pull` (`maxMessages=20`, `returnImmediately=false`) followed immediately by `:acknowledge`.
- **Bounded `event_id` Deduplication (`SSEBroadcaster`)**: Actions initiated directly inside Control Tower broadcast locally for instant `<50ms` UI responsiveness and also publish to Pub/Sub via `aidlc-mcp-server`. `SSEBroadcaster` maintains a per-channel `deque(maxlen=500)` of seen `event_id` values alongside a 200-event replay ring buffer (`Last-Event-ID` / `since_seq` cursor support), guaranteeing exactly-once UI toast and DOM updates across both in-process actions and external Gemini agent or Buyflow events.

## 3. Shared Enterprise Context (aidlc-mcp-server) & 10-Stage Lifecycle Engine

### 3.1 Repository & Microservice Decomposition

The repository is structured into three independently deployable Cloud Run microservices, repo-nativeSpec-Driven Development contracts, Antigravity agent skills, and reproducible `gcloud` provisioning scripts:

| Repository Path | Runtime Role | Primary Modules & Responsibilities |
| :--- | :--- | :--- |
| `services/aidlc-mcp-server/` | Context Steward & Lifecycle Engine | `app.py` (FastMCP `/mcp` + REST `/api/tools/*`), `tools.py` (9 shared tools), `model_armor.py` (`sanitizeUserPrompt`), `model_router.py` (GA/LTS + Claude fallback), `storage.py` (GCS, Firestore, Pub/Sub, BigQuery). |
| `services/control-tower/` | Stage 00 Governance Console | `app.py` (FastAPI BFF, NDJSON eval streamer, SSE `/api/events`), `iap_auth.py` (ES256 JWT verifier), `pubsub_pull.py` (async REST pull), `seed.py` (idempotent 4-workflow baseline), `static/` (strict-CSP SVG + table UI). |
| `services/simpletelecom-buyflow/` | Demo 3 Checkout Microservice | `app.py` (governed release resolver, `/api/quote`, `/api/checkout`, `/api/telemetry`, `/api/verify/*`), `pricing.py` (deterministic SKU & promo math), `iap_auth.py`, `testdata/` (15 VDG golden vectors). |
| `.sdd/source_twins/`, `.agents/` & `scripts/` | SDD Provenance, MCP Plugin & Persona Launcher | `manifest.json`, `intent.md`, `pricing_contract.md` (SHA-256 pinned contracts); `buyflow_rules.md`; skills `pull-play-spec`, `maker-checker-review`, and `p0-hotfix-fasttrack`; `aidlc-context-steward` OIDC MCP bridge plugin; `launch_developer_persona.sh` isolated IDE launcher. |
| `infra/` & `scenarios/` | Serverless Provisioning & Grounding Docs | `00_iam_setup.sh`, `01_bootstrap_sandbox.sh`, `02_bq_schema.sql`, `03_seed_demo_state.py`, `04_enable_cloud_run_iap.sh`, plus 3 SimpleTelecom Q4 product, commercial, and accessibility grounding documents. |

### 3.2 Nine-Tool FastMCP Streamable HTTP & REST Contract

All three surfaces mutate and query workflow state through nine deterministic tools registered on `FastMCP("aidlc-mcp-server", stateless_http=True, json_response=True)`:

| MCP Tool Name | Primary Caller Surface(s) | Key Inputs | Persistence & Event Side Effects |
| :--- | :--- | :--- | :--- |
| `create_workflow_instance` | Gemini for business, Control Tower | `title`, `originator_name`, `track`, `promo_discount_usd`, `promo_term_months` | Mints sequential `WF-YYYYMMDD-NNN`, seeds 10 stage configs (including dynamic Stage 01 hypothesis), writes Firestore `plays/{id}`, emits `WORKFLOW_CREATED`. |
| `list_workflow_instances` | All 3 Surfaces | `status_filter`, `limit` | Queries Firestore `plays` ordered newest-first (`created_at DESC`) with active release correlation. |
| `publish_artifact` | Gemini, Antigravity, Control Tower | `play_id`, `stage`, `artifact_type`, `markdown_content`, `author_role` | Runs synchronous Model Armor inspection; on `PASS`, writes versioned GCS object (`gs://.../plays/{id}/{stage}/{type}.md`), computes SHA-256, updates Firestore `artifacts` + `plays`, logs BigQuery `stage_events`. |
| `get_latest_artifact` | Google Antigravity, Control Tower | `play_id`, `artifact_type` | Reads canonical Markdown from GCS generation metadata, recomputes SHA-256 against Firestore `artifacts/{play_id}_{type}`, fails closed on digest mismatch. |
| `request_gate_approval` | Gemini, Antigravity, Control Tower | `play_id`, `gate_code`, `blast_radius`, `summary`, `owner_role` | Routes `LOW` to Tier 1 `AUTO_PASSED`, `MEDIUM` to Tier 2 async queue (`P1.3`), and `HIGH` (`P1.6`) into split dual gates (`P1.6_PM` + `P1.6_ARCH`) pausing the workflow (`PAUSED_GATE`). |
| `approve_gate` | Control Tower | `play_id`, `gate_code`, `approver_name`, `decision`, `notes` | Records `APPROVED` or `REJECTED` in Firestore `gates` and BigQuery `gate_decisions`; enforces 2-of-2 distinct role release on `P1.6_PM` + `P1.6_ARCH` and halts play (`HALTED_GATE`) on any rejection. |
| `evaluate_and_promote_agent` | Control Tower, Evaluation CLI | `agent_name`, `shadow_score`, `human_baseline_match`, `rework_required`, `exec_approver` | Appends BigQuery `eval_scores` row, updates rolling metrics in Firestore `eval_agents`, and evaluates strict one-tier-at-a-time promotion (`SHADOW` to `ASSIST` to `ACT`). |
| `trigger_backloop_or_p0` | Control Tower, Antigravity | `play_id`, `mode` (`VERIFY_FAIL` \| `P0_HOTFIX`), `reason`, `spawn_child_workflow` | Enforces 2-retry Verify-to-Build cap (opening circuit breaker `P1.CB` on retry #3) or executes `P0_HOTFIX` Stage 01-04 bypass (`SKIPPED_P0`, `p0_fasttrack=True`) with BigQuery `dora_metrics` logging. |
| `update_stage_config` | Control Tower, Antigravity | `play_id`, `stage`, `actor_name`, `config_updates`, `status_override` | Validates typed per-stage configuration keys against `STAGE_CONFIG_DEFAULTS`, merges into Firestore `plays/{id}.stages.{stage}`, and emits `STAGE_CONFIG_UPDATED`. |

In addition to the nine MCP tools, `POST /api/workflows/release` (`promote_workflow_release`) validates change ticket syntax (`^CHG-\d{4}-\d{3,8}$`), confirms required upstream gates (`P1.3` and split `P1.6` on `STANDARD`/`DEEP` tracks) are `APPROVED` without open circuit breakers, updates `runtime_config/active_release`, marks any prior live workflow as `RELEASED_SUPERSEDED`, and writes a DORA lead-time record.

### 3.3 Blast-Radius Governance Gates & Split Dual-Lock State Machine

Governance gates scale friction strictly by blast radius rather than stage count. When `request_gate_approval` is invoked for `gate_code="P1.6"` with `blast_radius="HIGH"`, the lifecycle engine automatically materializes two linked gate records (`P1.6_PM` owned by `PRODUCT_LEAD` and `P1.6_ARCH` owned by `STAFF_ARCHITECT`) and transitions the workflow into `PAUSED_GATE`.

![Figure 4: Tier 1/2/3 Governance Gate & Eval Sentinel Autonomy State Machine](diagrams/aidlc_gate_and_eval_states.png)

- **Single Sign-Off Retention (`1/2 Approved`)**: Approving `P1.6_PM` alone records the decision and timestamp in `gate_decisions`, updates the UI banner to `1/2 Approved`, and keeps `play_status == "PAUSED_GATE"` so Stage 07 Release promotion remains locked.
- **Dual Sign-Off Release (`2/2 Released`)**: Once `P1.6_ARCH` is independently approved (enforcing distinct approver identity and role accountability), `gate_released` flips to `True`, `play_status` returns to `ACTIVE`, and `GATE_PAIR_RELEASED` streams to all connected SSE clients.
- **Immediate Halt on Rejection**: A `REJECTED` decision on either half of a split gate or on Tier 2 `P1.3` transitions the workflow to `HALTED_GATE` (exemplified in the seeded historical workflow `WF-20261129-002`, where a proposed $40 uncapped promo was halted at `P1.6_ARCH` due to ARPU margin floor breach).

### 3.4 Verify-to-Build 2-Retry Circuit Breaker & Stage 09 P0 Fast-Track

Autonomous coding loops without bounded retry budgets risk infinite token consumption or oscillating regressions, while production conversion drops cannot wait behind upstream discovery queues. Stage 00 pairs a deterministic inner-loop circuit breaker with an auditable Stage 09 emergency fast-track:

![Figure 5: Verify-to-Build 2-Retry Circuit Breaker & Stage 09 P0 Hotfix Flow](diagrams/aidlc_circuit_breaker_p0_flow.png)

- **Verify-to-Build 2-Retry Cap (`VERIFY_FAIL`)**: Retries `#1` and `#2` increment `retry_count` on the workflow document, set `06_VERIFY` to `BLOCKED` and `05_BUILD` back to `IN_PROGRESS`, and emit `VERIFY_RETRY` on `aidlc-incident-events`. On failure `#3` (`retry_count > 2`), `circuit_breaker_open` flips to `True`, workflow status transitions to `ESCALATED_HUMAN`, human escalation gate `P1.CB` (`P1.8`) opens, and L4 AVDH posture switches to `RETEST_REQUIRED`.
- **Guardrail Watch `P0_HOTFIX` Bypass**: When Stage `09 Operate` detects a checkout conversion drop exceeding the configured `15.0%` threshold, `trigger_backloop_or_p0(mode="P0_HOTFIX")` marks Stages `01_DISCOVER` through `04_ARCHITECT` as `SKIPPED_P0`, jumps `current_stage` directly to `05_BUILD` with `p0_fasttrack=True`, optionally spawns a linked child hotfix workflow (`parent_play_id`), records post-hoc MTTR telemetry in `aidlc_telemetry.dora_metrics`, and flags L4 AVDH for mandatory post-hoc exploit re-simulation.

## 4. Four-Layer Secured Agentic SDLC, SDD Source Twins, VDG Goldens & Eval Sentinel

### 4.1 Four-Layer Defense-in-Depth Security Architecture

Local developer hooks (`.gitignore`, pre-commit linters, and IDE rules) improve engineering hygiene, but because an agent or compromised dependency running with user permissions could bypass local scripts, local hooks alone never constitute a security boundary. The architecture enforces four independent, server-verified defense layers surfaced continuously in the Stage 00 Control Tower posture strip:

![Figure 6: Four-Layer Secured Agentic SDLC & SDD/VDG Provenance Architecture](diagrams/aidlc_four_layer_security.png)

- **Layer 1 (`L1` Local Step 0 Harness)**: Enforces `.gitignore` isolation (`PLAN.md`, `.env`, credentials), Apache-2.0 copyright headers, zero customer NDA strings, zero hardcoded secrets (`tests/test_compliance.py`), and cryptographic SHA-256 pinning of upstream specifications into `.sdd/source_twins/manifest.json`.
- **Layer 2 (`L2` Elephant-Goldfish Agentic PR Review)**: Eliminates maker-checker confirmation bias. The "Elephant" builder agent implements code with full workspace history, whereas the "Goldfish" reviewer (`maker-checker-review` skill) executes in a fresh, zero-context session inspecting only `git diff`, `.sdd/source_twins/`, `buyflow_rules.md`, and VDG golden outputs.
- **Layer 3 (`L3` CI/CD & Runtime Defense)**: Combines **CodeMender** automated vulnerability remediation in CI with synchronous **Model Armor** (`aidlc-policy-guard`) prompt-injection and PII inspection before any artifact touches Cloud Storage, IAM-authenticated MCP (`--no-allow-unauthenticated`), and Direct Cloud Run IAP (`--iap` + ES256 JWT). When Model Armor detects an injection or PII payload, `publish_artifact` refuses the GCS write, returns `BLOCKED_MODEL_ARMOR`, increments the live L3 block counter, and writes an immutable audit event to BigQuery.
- **Layer 4 (`L4` Pre-Prod Red Teaming via AVDH)**: Integrates the **Agentic Vulnerability Discovery Harness (AVDH)** to run autonomous exploit simulations against candidate builds prior to Stage `07 Release` (`ARMED` on `FAST`/`STANDARD`, `MANDATORY_GATE` on `DEEP`, and `RETEST_REQUIRED` after any `P0_HOTFIX` or circuit-breaker trip).

### 4.2 Spec-Driven Development (SDD) & VDG Golden Provenance Rule

To guarantee that deployed checkout calculations never drift from approved commercial terms, `services/simpletelecom-buyflow` implements five-artifact Verification-Driven Generation (`VDG`) grounding:

1. **`.sdd/source_twins/intent.md`**: Bounded Markdown twin of business KPIs, WCAG 2.1 AA requirements, and conversion telemetry contracts pinned by SHA-256 in `.sdd/source_twins/manifest.json`.
2. **`.sdd/source_twins/pricing_contract.md`**: Canonical SKU prices (`$49.99`, `$69.99`, `$89.99`, `+$35.00` Mobile) and discount formulas (`-$10.00` Auto-Pay, `-$15.00` default Bundle bonus, dynamic `promo_discount_usd` override).
3. **`testdata/input_golden.json`**: 15 exhaustive input combinations covering all three Fiber tiers across `{mobile: false/true} x {autopay: false/true}` plus dynamic governed promo overrides.
4. **`testdata/output_golden.json`**: Human-approved expected monthly subtotals, itemized discounts, net totals, and verbatim eligibility banners.
5. **`tests/test_vdg_golden.py`**: Deterministic pytest gate enforcing the **Golden Provenance Rule**: tests must assert runtime `calculate_quote()` outputs against committed human-approved `output_golden.json` vectors (including an explicit SHA-256 integrity check on the golden file itself) rather than self-generated assertions.

### 4.3 Eval Sentinel Autonomy Graduation (SHADOW -> ASSIST -> ACT)

Agent roles (`Spec Writer`, `Offer Modeler`, `Implementation`, `Test Automation`, and `PR Review`) earn runtime autonomy empirically through `check_promotion_eligibility()` in `control_tower/constants.py`:

| Current Tier | Target Tier | Minimum Eval Runs | Minimum Quality Threshold | Policy & Governance Sign-Off Requirement |
| :--- | :--- | :---: | :--- | :--- |
| `SHADOW` | `ASSIST` | `>= 20` runs | `>= 85.0%` human agreement | Exactly `0` critical Model Armor / policy blocks (`critical_policy_blocks == 0`). |
| `ASSIST` | `ACT` | `>= 50` runs | `>= 92.0%` zero-rework rate | Exactly `0` critical policy blocks AND a non-empty named Executive / Engineering Lead sign-off (`exec_approver`). |

Promotions advance strictly one tier at a time (`SHADOW` cannot skip directly to `ACT`), reject `NaN`/`Infinity`/out-of-range inputs fail-closed, and stream live run-by-run `application/x-ndjson` progress updates (`step`, `elapsed_ms`, `run_score`, `rationale`) to the Control Tower progress stepper.

## 5. Data Architecture, Storage Schemas & Hardened Web Security

### 5.1 Operational & Analytical Schemas (Cloud Storage, Firestore & BigQuery)

Operational state and immutable analytical telemetry are partitioned across Cloud Storage, Firestore Native, and BigQuery (`infra/02_bq_schema.sql`):

- **Cloud Storage (`gs://<PROJECT_ID>-aidlc-artifacts`)**: Object versioning enabled with Uniform Bucket-Level Access (`UBLA`). Upstream discovery documents reside under `knowledge/play1/*.md`; versioned stage contracts reside under `plays/{play_id}/{stage_slug}/{artifact_type}.md` tracked by generation ID and SHA-256 hex digest.
- **Firestore Native `(default)`**: Stores `plays/{play_id}` (10-stage status/config map, `track`, `retry_count`, `circuit_breaker_open`, `p0_fasttrack`), `artifacts/{play_id}_{type}`, `gates/{play_id}_{gate_code}`, `eval_agents/{agent_key}`, `model_armor_blocks/{event_id}`, and `runtime_config/{settings,active_release}`.
- **BigQuery Dataset `aidlc_telemetry`**: Contains four append-only analytical tables (`stage_events`, `gate_decisions`, `eval_scores`, and `dora_metrics`). Demo resets (`seed_demo_state`) restore Firestore baseline documents without ever executing destructive BigQuery `DELETE` or `TRUNCATE` DML.

```sql
-- Copyright 2026 Google LLC
-- SPDX-License-Identifier: Apache-2.0

CREATE TABLE IF NOT EXISTS `<PROJECT_ID>.aidlc_telemetry.stage_events` (
  event_id STRING NOT NULL,
  event_ts TIMESTAMP NOT NULL,
  play_id STRING NOT NULL,
  stage STRING NOT NULL,
  agent_name STRING,
  actor_surface STRING,
  model_id STRING,
  artifact_uri STRING,
  artifact_sha256 STRING,
  policy_status STRING,
  latency_ms INT64,
  details_json STRING
);
```

### 5.2 Hardened Cloud Run BFF Security Controls & Governed Release Resolution

Both FastAPI web applications (`control-tower` and `simpletelecom-buyflow`) enforce strict browser and API security invariants verified continuously by `tests/test_compliance.py` and `aidlc-iap-live-verifier`:

- **Strict Self-Only Content-Security-Policy**: Every HTTP response (including `401` and `404` error responses) emits `Content-Security-Policy: default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; connect-src 'self'; font-src 'self'; frame-ancestors 'none'; base-uri 'self'; form-action 'self'`, alongside `X-Frame-Options: DENY`, `X-Content-Type-Options: nosniff`, `Referrer-Policy: no-referrer`, and `Cache-Control: no-store` on `/api/*`.
- **Zero Unsafe DOM or Inline Assets**: Static HTML, JavaScript, and CSS files contain zero `innerHTML`, `outerHTML`, `insertAdjacentHTML`, or `document.write` calls, zero inline `<script>` or `<style>` blocks, zero `style=` or `on*=` attributes, and zero external CDN or font dependencies. All four Control Tower mini-dashboard charts render via pure `document.createElementNS("http://www.w3.org/2000/svg", ...)` DOM nodes.
- **PII Masking & Governed Release Context Resolution**: `simpletelecom-buyflow` validates customer emails against strict RFC label rules, masks customer emails (`a***@simpletelecom.com`) prior to BigQuery/Pub/Sub emission, and dynamically resolves active promo terms (`promo_discount_usd`, `promo_term_months`, `change_ticket_id`) with a 5-second thread-safe TTL cache from Firestore `runtime_config/active_release` (or `?play_id=<WF_ID>` for pre-release canary preview).

## Legal Disclaimers & Engagement Governance

The following governance terms, intellectual property notices, and operational boundaries apply to the materials, architectures, and activities described in this document:

### 1. Advisory Scope & Reference Architecture Notice
- **Informational & Evaluation Use Only ("AS IS")**: This document and any accompanying architectural designs, configurations, or reference artifacts are provided by Google Cloud Customer Engineering for **informational, architectural planning, and evaluation purposes only**. All materials are provided **"AS IS"** without warranty or representation of any kind, express or implied, including without limitation any implied warranties of merchantability, fitness for a particular purpose, or non-infringement.
- **Customer Validation & Shared Responsibility**: Security and regulatory compliance on Google Cloud operate under a **Shared Responsibility Model**. Customer remains solely responsible for reviewing, testing, securing, auditing, and validating all architectures, IAM policies, network controls, and configurations prior to deployment in any staging or production environment. Nothing in this document constitutes legal, regulatory, or compliance audit advice.

### 2. Reference Code Samples, Licensing & Support Disclaimer
- **Ownership & Apache 2.0 License**: Unless explicitly noted otherwise, all reference code, scripts, queries, and infrastructure-as-code templates created by Google Cloud Customer Engineering are owned by **Google LLC** (`Copyright 2026 Google LLC`) and licensed under the **Apache License, Version 2.0** (`https://www.apache.org/licenses/LICENSE-2.0`).
- **Non-Production & No Support / No Warranty**: All code samples are experimental reference prototypes intended solely for non-production demonstration and evaluation. They are not official Google Cloud products, are not covered by Google Cloud Support or any Service Level Agreement (SLA), and are delivered **"AS IS"** without maintenance or bug-fix obligations.
- **Customer Security Review & Secret Hygiene**: Customer must perform its own independent security, dependency, and vulnerability review before executing any sample code and must supply its own credentials, encryption keys, and project identifiers via secure secret management.

### 3. Indicative Sizing, Throughput & Cloud Cost Estimates
- **Non-Binding Engineering Estimates**: Any infrastructure sizing, token consumption models, latency/throughput projections, return-on-investment (ROI) calculations, or Google Cloud spend estimates presented in this document are **non-binding, indicative engineering estimates** based on stated assumptions and public list pricing at the time of authoring.
- **Actual Consumption & Commercial Terms**: Actual cloud billing and performance will vary based on live workload traffic patterns, payload distributions, regional deployment selections, customer configuration, and executed commercial order forms.
