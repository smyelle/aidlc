# AI-DLC Control Tower, Gemini for business & Buyflow: Web UI & Persona User's Guide
**Subtitle**: Complete Interactive Operator Manual & Button-by-Button Reference Across Governance Stewards, Business Originators, Antigravity Developers, and Customer Checkout
**Classification**: Proprietary + Confidential

> **Document Governance & Customer Sharing Notice (`Proprietary + Confidential`)**: This document is provided by Google Cloud for informational, architectural planning, and evaluation purposes only on an **"AS IS"** basis without warranty of any kind. Accompanying reference code samples are licensed under the **Apache License 2.0** for non-production demonstration purposes. Any sizing, throughput, or cloud cost projections are non-binding engineering estimates. See the **Legal Disclaimers & Engagement Governance** section at the end of this document for full terms.

## 1. Console Overview, Direct Cloud Run IAP Access & Global Shell

### 1.1 Accessing Stage 00 Control Tower & SimpleTelecom Buyflow

The Google Cloud Gemini platform AI-DLC reference suite exposes two interactive browser applications alongside native Gemini for business (`Gemini agent`) and Google Antigravity. Both web applications (`control-tower` and `simpletelecom-buyflow`) deploy to Cloud Run with Direct Identity-Aware Proxy (`--iap --no-allow-unauthenticated`) so operators work directly in a corporate Google Chrome profile with zero local proxy tunnels:

- **Direct Cloud Run IAP Access (Primary Production & Demo Path)**: Open `https://control-tower-<PROJECT_NUMBER>.<REGION>.run.app` and `https://simpletelecom-buyflow-<PROJECT_NUMBER>.<REGION>.run.app` in a Google Chrome profile signed in as an identity granted `roles/iap.httpsResourceAccessor` and `roles/run.invoker`. Unauthenticated requests redirect (`HTTP 302`, `x-goog-iap-generated-response: true`) to Google OAuth Single Sign-On, after which every request carries a cryptographically signed ES256 `X-Goog-IAP-JWT-Assertion` token verified inside the FastAPI middleware.
- **Local Developer Workstation Mode**: Engineers running `uvicorn` on `127.0.0.1` (`IAP_ENFORCE_JWT=false` with `AIDLC_USE_GCLOUD_CLI_AUTH=true` or `AIDLC_OFFLINE=true`) access the identical UI locally without mutating shared Application Default Credentials.

![Figure 1: Four-Persona End-to-End Interactive Journey Across Gemini for business, Control Tower, Antigravity & Buyflow](diagrams/aidlc_four_persona_journey.png)

### 1.2 Global Topbar Badges, 4-Card SVG Fleet Mini-Dashboard & Live SSE Stream

Upon signing in through Cloud Run IAP, Stage 00 Control Tower renders a compact global shell engineered to keep the top header and 4-card SVG Fleet Operations Mini-Dashboard strictly within `33%` of the viewport height (`<= 33vh` at both `1440x900` and `1280x800`), reserving `>= 67%` of screen real estate for the streaming multi-instance workflow governance table.

![Figure 2: Stage 00 Control Tower Global Topbar, 4-Card SVG Mini-Dashboard & 4-Instance Fleet Table](diagrams/ui_01_fleet_overview.png)

Every status badge and global action button in the topbar (`header.topbar`) serves an explicit operational purpose:

- **Active Release Pill (`#play-id-badge`)**: Displays the workflow ID and change ticket currently governing live customer traffic on SimpleTelecom Buyflow (for example, `P1-BUYFLOW-001 - CHG-2026-4100`).
- **Release & Track Badges (`#play-status-badge`, `#play-track-badge`)**: Indicate whether the active release is `LIVE` and display its Right-Sized SDLC Track (`Track: FAST`, `Track: STANDARD`, or `Track: DEEP`).
- **Active Coding Model Pill (`#active-model-badge`)**: Reflects the currently selected Model Garden coding and specification provider (`gemini-4-neon`, `gemini-4-carbon`, or `claude-sonnet-5-5`).
- **IAP Identity Badge (`#iap-identity-badge`)**: Confirms the verified Google Cloud Identity-Aware Proxy principal (for example, `IAP: steward@simpletelecom.com`).
- **SSE Stream Status Badge (`#sse-status-badge`)**: Turns green (`SSE: Live Connected`) when connected to `/api/events` backed by `PubSubPullBridge` (`*-tower-pull` async HTTPS REST long-polling), or switches to `SSE: Offline Channel` when `Offline Fallback` is toggled on.
- **Dismissible Live Telemetry Banner (`#action-banner`)**: Appears immediately below the mini-dashboard whenever an operator action or external Pub/Sub event arrives, pairing a human-readable summary with a one-click `Jump to Stage` button (`#action-banner-jump`) and a `Dismiss` button (`#action-banner-dismiss`).

Directly beneath the topbar, four pure-DOM SVG cards summarize real-time fleet health:

1. **Workflow Pipeline Donut (`#svg-card-pipeline`)**: Breaks down total persistent workflow instances across `Live Release`, `Active`, `Gate Paused`, `Halted`, and `Done / Superseded`.
2. **DORA Velocity & Gate SLA Sparkline (`#svg-card-dora`)**: Plots recent idea-to-live lead times alongside mean `P0 MTTR`, open gate count, and average gate SLA wait seconds.
3. **Eval Sentinel Autonomy Gauge (`#svg-card-autonomy`)**: Displays fleet-wide human agreement percentage and counts of agents in `ACT`, `ASSIST`, and `SHADOW` tiers.
4. **L1-L4 Security & Orders Interactive Card (`#svg-card-security`)**: Summarizes active defense layers (`4/4 Layers`), live Buyflow conversion orders, monthly recurring revenue (`MRR`), and Model Armor block count; clicking this card (or the toolbar `Security & Compliance` button `#open-security-compliance-btn`) opens the **L1–L4 Runtime Security Posture & VDG Contract Provenance** inspector modal (`#security-compliance-modal`), displaying active L1–L4 controls, 15/15 SHA-256 VDG contract provenance, and the Active Identity, Egress & Audit Enforcement Matrix.

![Figure 3: L1-L4 Runtime Security Posture, VDG 15-Vector Contract Provenance & Active Enforcement Matrix Modal](diagrams/ui_03_mvp_readout_modal.png)

### 1.3 Multi-Instance Workflow Fleet Table: Sorting, Column Filters & Seeded Archetypes

Unlike single-play dashboards that overwrite history on each run, Control Tower treats every feature, promotion experiment, and P0 hotfix as a persistent workflow instance in Firestore (`plays/{play_id}`). Operators can sort any column header (`<th aria-sort>`), filter inline by Workflow ID, Title/Ticket, Right-Sized Track, Current Stage (`01 Discover` through `10 Learn`), Governance Status, Origination Surface, or Originator, adjust page size (`10 / 25 / 50`), and clear all filters in one click (`Clear Filters`).

Out of the box (`Seed Fleet` or `Hard Reset`), four canonical SimpleTelecom workflows demonstrate distinct governance outcomes:

| Workflow ID | Track | Current Stage | Governance Status | Demonstration Archetype |
| :--- | :---: | :--- | :--- | :--- |
| `P1-BUYFLOW-001` | `STANDARD` | `02_DEFINE` | `LIVE` / `ACTIVE` | Anchor Play 1 Internet + Mobile Bundle Auto-Pay Promo (-$25.00/mo for 24 months) ready for live walkthrough. |
| `WF-20261204-003` | `FAST` | `10_LEARN` | `COMPLETED` | Historical `P0_HOTFIX` (`CHG-2026-3890`, `11.8m` MTTR) showing Stages `01-04` marked `SKIPPED_P0` with post-hoc audit. |
| `WF-20261129-002` | `DEEP` | `04_ARCHITECT` | `HALTED_GATE` | Proposed $40 uncapped holiday promo halted at Tier 3 split gate `P1.6_ARCH` due to ARPU margin floor breach. |
| `WF-20261118-001` | `FAST` | `10_LEARN` | `RELEASED_SUPERSEDED` | Original Fiber Tier Baseline Checkout v1 (`CHG-2026-3102`) superseded when `P1-BUYFLOW-001` promoted to live. |

## 2. Persona 1 (Business / Product Originator): Gemini for business & Upstream Intake

### 2.1 Grounded PRD Synthesis in Native Gemini for business (Gemini agent)

Product Managers and Commercialize leads operate inside **Gemini for business** (`Big or small, bring it` / `Work with Gemini` composer, with left-rail navigation across `New`, `Tasks`, `Scheduled`, `Customize`, `Projects`, and `Recents`). Because all nine AI-DLC Shared Context Steward MCP tools (`aidlc-mcp-agent`), the `simpletelecom-play1-knowledge` Data Store (`knowledge/play1/simpletelecom_q4_funnel_dropoff.md`, `simpletelecom_autopay_commercial_brief.md`, and `simpletelecom_buyflow_a11y_ux_audit.md`), and Cloud Storage MCP are bound directly to the default universal `Gemini agent`, business stakeholders do not need to navigate into a separate custom sub-agent menu:

![Figure 4: Gemini for business Home Screen (Work with Gemini Composer With Pre-Bound 9-Tool MCP) & Gemini agent Task Execution](diagrams/ui_00_gemini_work_composer.png)

When a Product Manager pastes a prompt directly into `Work with Gemini` (keeping `Auto` selected and clicking the `↑` submit arrow):

1. Confirm your authorized Google Cloud account in the bottom-left corner of the left sidebar (`architect@simpletelecom.com`), paste the origination prompt into `Work with Gemini`, and click `↑` to launch a live task under `Tasks` / `Recents`.
2. `Gemini agent` retrieves the three Q4 SimpleTelecom source documents over allowlisted IAP egress (`storage.googleapis.com` and `discoveryengine.googleapis.com`).
3. `Gemini agent` calls `create_workflow_instance` (or targets `P1-BUYFLOW-001`), invokes `publish_artifact` to scan the synthesized Markdown PRD through **Model Armor in Gemini platform** (`aidlc-policy-guard`) and persist a versioned SHA-256-verified contract in Cloud Storage, and calls `request_gate_approval` (`P1.3`, `blast_radius="MEDIUM"`).
4. Without reloading Stage 00 Control Tower, `PubSubPullBridge` receives the `WORKFLOW_CREATED`, `ARTIFACT_PUBLISHED`, and `GATE_REQUESTED` messages and streams the new `WF-YYYYMMDD-NNN` row directly to the top of the governance table.

```bash
# Copyright 2026 Google LLC
# SPDX-License-Identifier: Apache-2.0

# Verify registered MCP tools available via the Gemini agent MCP connector
curl -sS -X POST "https://aidlc-mcp-agent-<PROJECT_NUMBER>.<REGION>.run.app/mcp" \
  -H "Authorization: Bearer $(gcloud secrets versions access latest --secret=aidlc-agent-mcp-token)" \
  -H "Content-Type: application/json" \
  -H "Accept: application/json, text/event-stream" \
  -d '{"jsonrpc":"2.0","id":1,"method":"tools/list","params":{}}'
```

### 2.2 Originating Workflows via + New Workflow Modal & Standard Intake Templates

Business originators and governance stewards can also originate persistent workflows directly inside Stage 00 Control Tower by clicking `+ New Workflow` (`#open-new-workflow-btn`) in the topbar.

![Figure 5: Originate New AI-DLC Workflow Modal Showing Standard Intake Templates & Promo Parameters](diagrams/ui_02_new_workflow_modal.png)

The modal provides three one-click Standard Intake Templates (`Template: Q1 $30 Loyalty Bundle (STANDARD)`, `Template: Disclosure Copy Update (FAST)`, and `Template: $40 Uncapped Offer (DEEP)`) that populate Initiative Title, Originator Name/Role, Origination Surface (`Gemini for business`, `Google Antigravity`, or `Control Tower`), Right-Sized Track, Bundle Promo Discount (`$/mo`), and Promo Term (`Months`). Submitting the form mints a sequential `WF-YYYYMMDD-NNN` instance, dynamically generates a matching Stage `01 Discover` hypothesis, auto-opens the instance row, and exposes a one-click `Synthesize & Publish Stage 02 PRD (+ Open P1.3)` button inside Stage `02 Define`.

### 2.3 Upstream Intake, Global Toolbar & Discreet Presenter Control Reference

To preserve a 100% authentic production governance surface by default, demo maintenance controls (`Seed Fleet`, `Hard Reset`, and `Offline Fallback`) reside inside the discreet Presenter Controls popover (`#presenter-controls-popover`), revealed via `?presenter=1`, `Shift+D`, or the subtle topbar gear icon (`#toggle-presenter-menu-btn`).

| UI Control / Button | Element / Test ID | Backend API Endpoint | Exact Behavior & Operator Outcome |
| :--- | :--- | :--- | :--- |
| `+ New Workflow` | `open-new-workflow-btn` | Opens `#new-workflow-modal` | Launches intake dialog with 3 Standard Intake Templates (`STANDARD`, `FAST`, `DEEP`) and custom promo fields. |
| `Create Workflow Instance` | `submit-new-workflow-btn` | `POST /api/workflows` | Calls `create_workflow_instance`, persists Firestore `plays/{id}`, broadcasts `WORKFLOW_CREATED`, and expands row #1. |
| `Synthesize & Publish PRD` | `synthesize-prd-btn-{id}` | `POST /api/model-armor/test` | Generates a workflow-tailored Markdown PRD, scans via Model Armor, writes versioned GCS + SHA-256, and opens `P1.3`. |
| `Security & Compliance` | `open-security-compliance-btn` | Opens `#security-compliance-modal` | Displays L1–L4 Runtime Security Posture, 15/15 VDG Contract Provenance, and Active Enforcement Matrix. |
| `Seed Fleet` *(Presenter)* | `seed-fleet-btn` | `POST /api/demo/seed` | Non-destructively upserts the 4 canonical SimpleTelecom workflows while preserving all custom `WF-*` rows. |
| `Hard Reset` *(Presenter)* | `open-hard-reset-btn` | `POST /api/demo/hard-reset` | Confirmation-gated (`HARD_RESET`) clean-slate restore removing transient custom `WF-*` docs (`BASELINE_RESTORED`). |
| `Offline Fallback` *(Presenter)* | `offline-toggle` | `X-Aidlc-Offline: true` | Switches only the current browser tab to isolated in-memory state and `SSE: Offline Channel` for Wi-Fi resilience. |

## 3. Persona 2 (Governance Steward & Approver): Gate Queue, Eval Sentinel & Security

### 3.1 Navigating the Expanded 10-Stage Accordion & Artifact Provenance

Clicking any workflow row in the fleet table expands its inline governance workspace (`workflow-detail-{play_id}`). At the top of the expanded workspace sits an interactive 10-tile stage strip (`01 Discover` through `10 Learn`) paired with `Expand All 10 Stages` (`expand-all-stages-{play_id}`) and a pre-release canary link (`Preview Buyflow (?play_id=...)`).

![Figure 6: Expanded Workflow Instance Showing 10-Stage Strip, Stage 01 Discover & Stage 02 Grounded PRD Viewer](diagrams/ui_04_expanded_10_stages.png)

Inside each stage accordion (`stage-accordion-{play_id}-{stage_key}`):

- **Non-Destructive Live SSE Patching**: Every stage exposes typed stakeholder configuration inputs (`STAGE_CONFIG_META`) with a `Save Stage Config` button (`save-cfg-btn-{play_id}-{stage}`). If an external SSE update arrives while an operator is actively typing into an input field, Control Tower tracks dirty field keys (`state.dirtyFields`) and updates surrounding badges without overwriting unsaved keystrokes or collapsing open accordions.
- **Cryptographic Markdown Contract Viewer**: Stages with published Context Steward artifacts render the GCS `gs://` URI, version counter, `PASS` Model Armor badge, 64-character SHA-256 digest, and a clean collapsible Markdown preview (`markdown-viewer-{play_id}_{type}`).

### 3.2 Executing Tier 2 (P1.3) & Tier 3 Split Dual-Lock (P1.6_PM + P1.6_ARCH) Gates

Governance gates appear directly inside their owning stage accordions (`P1.3` in `02 Define`, `P1.5` in `03 Design`, and split `P1.6_PM` + `P1.6_ARCH` in `04 Architect`) with one-click role-accurate stakeholder chips (`Maya Chen, Product Lead`, `Devon Patel, Commercialize Lead`, `Elena Vance, Principal Architect`, `Jordan Rivera, VP Eng`) that pre-populate both the approver identity and contextual review notes.

![Figure 7: Stage 02 Define Tier 2 Async SLA Gate Card (P1.3) with Stakeholder Quick-Fill Chips](diagrams/ui_05_tier2_gate_card.png)

For high-blast-radius architectural changes on `STANDARD` and `DEEP` tracks, Stage `04 Architect` enforces a split dual-lock banner (`dual-lock-banner-{play_id}`):

![Figure 8: Stage 04 Architect Tier 3 Split Dual-Lock Banner at 1/2 Approved (Workflow Held in PAUSED_GATE)](diagrams/ui_06_tier3_dual_lock_gate.png)

1. **Initial State (`0/2 Approved`)**: Both `P1.6_PM` and `P1.6_ARCH` await independent sign-off.
2. **First Sign-Off (`1/2 Approved`)**: Clicking `Approve` on `P1.6_PM` records the Product Lead's decision in BigQuery `gate_decisions`, transitions the banner to `1/2 Approved`, and holds the workflow in `PAUSED_GATE` so premature release promotion is blocked.
3. **Second Sign-Off (`2/2 Released`)**: Clicking `Approve` on `P1.6_ARCH` as Staff/Principal Architect completes the dual lock (`2/2 Released`), transitions workflow status back to `ACTIVE`, and unlocks Stage `07 Release`. Clicking `Reject` on either gate immediately halts the workflow (`HALTED_GATE`).

### 3.3 Operating the Fleet Steward Drawer: Model Garden, Model Armor & Eval Sentinel

Clicking `Fleet Controls` (`#open-fleet-drawer-btn`) slides open the right-hand `Fleet Steward Controls & Live Feeds` drawer (`#fleet-controls-drawer`) containing four fleet-wide operational panels:

![Figure 9: Fleet Steward Controls Drawer Showing Model Garden Toggle & Live Model Armor PII/Injection Block](diagrams/ui_09_fleet_controls_drawer_armor.png)

- **Active Play Right-Sized Track Selector (`FAST` \| `STANDARD` \| `DEEP`)**: Dynamically updates gate density and L4 AVDH posture (`ARMED` vs. `MANDATORY_GATE`) on the active play.
- **Model Garden Provider Toggle (`Gemini 4 Neon / Carbon` <-> `Claude Sonnet 5.5 (global)`)**: Switches the active coding/spec model in Firestore `runtime_config/settings` (`POST /api/model-garden/toggle`), running a live health probe with automatic fallback to `gemini-4-neon` if regional third-party quota is unavailable.
- **Model Armor Policy Canary (`aidlc-policy-guard`)**: Lets security stewards run continuous policy verification with `Run DLP & Injection Block Check` or `Run Clean Specification Check` against live regional Model Armor. Blocked payloads never touch Cloud Storage, log `BLOCKED_MODEL_ARMOR` in BigQuery, and appear immediately in the `Live Model Armor Block Feed`.
- **Eval Sentinel Fleet Runner (`SHADOW -> ASSIST -> ACT`)**: Streams run-by-run `application/x-ndjson` rubric evaluations (`gemini-3.8-flash`) with a live progress bar (`#eval-progress-bar`), elapsed timer (`#eval-elapsed-timer`), and per-agent graduation cards enforcing `>= 20` runs / `>= 85.0%` agreement / `0` blocks for `ASSIST` and `>= 50` runs / `>= 92.0%` no-rework + named Exec/Eng Lead sign-off for `ACT`.

![Figure 10: Streaming Shadow Eval Batch Progress Stepper & Agent Autonomy Graduation Cards](diagrams/ui_10_eval_sentinel_stepper.png)

### 3.4 Governance, Evaluation & Security Control Reference

| UI Control / Button | Element / Test ID | Backend API Endpoint | Exact Behavior & Enforcement Rule |
| :--- | :--- | :--- | :--- |
| `Approve` / `Reject` Gate | `gate-approve-{id}-{code}` | `POST /api/gates/decide` | Persists `APPROVED`/`REJECTED` to Firestore + BQ; enforces 2/2 split lock on `P1.6` and halts on rejection. |
| `FAST` / `STANDARD` / `DEEP` | `track-btn-{TRACK}` | `POST /api/play/track` | Updates workflow blast-radius track and recalculates L4 AVDH requirement (`ARMED` vs. `MANDATORY_GATE`). |
| `Gemini 4` / `Claude 5.5` | `toggle-gemini-btn` / `claude` | `POST /api/model-garden/toggle` | Probes target provider in `global`; falls back cleanly to `gemini-4-neon` if 3P quota errors occur. |
| `Run DLP & Injection Block Check` | `test-model-armor-block-btn` | `POST /api/model-armor/test` | Calls `publish_artifact` with canary PI/DLP text; refuses GCS write and appends to block feed. |
| `Run Shadow Eval Batch` | `run-eval-batch-btn` | `POST /api/evals/run-batch` | Streams NDJSON rubric runs (`2`, `3`, or `5` runs), updates `eval_scores`, and auto-graduates `SHADOW -> ASSIST`. |
| `Promote to ACT` | `promote-agent-{key}` | `POST /api/evals/promote` | Non-mutating eligibility check requiring `>= 50` runs, `>= 92%` no-rework, `0` blocks, and `exec_approver`. |

## 4. Persona 3 (Antigravity Developer & Release Lead): SDD/VDG, Release & Incidents

### 4.1 Isolated Developer Persona Workspace, SDD Source Twins, VDG Goldens & Zero-Context PR Review

Running `./scripts/launch_developer_persona.sh` (or `./scripts/launch_developer_persona.sh --reset` prior to a clean walkthrough) materializes a standalone `~/workspaces/simpletelecom-buyflow` microservice workspace (with `README.md`, `.sdd/README.md`, `.sdd/source_twins/`, and `testdata/output_golden.json`) and opens an isolated **Google Antigravity** desktop App instance (`--user-data-dir ~/.cache/aidlc-personas/devon-patel/app-user-data` + isolated persona `HOME`, or `agy` CLI via `--cli`) with zero personal project or chat leakage. On launch, the script pre-registers the `simpletelecom-buyflow` project, seeds the baseline **`P1-BUYFLOW-001 · Buyflow Workspace & Spec Inbox`** conversation, exposes the interactive **Buyflow Spec Inbox** MCP App (`ui://context-steward/inbox.html`) and Auxiliary Pane (`sidecar://aidlc-context-steward/buyflow_inbox/`), and starts the `aidlc-context-steward/buyflow_inbox` background watcher—which polls `aidlc-mcp-server` over IAM OIDC every 5 seconds and **automatically opens an `Incoming Spec: WF-YYYYMMDD-NNN` conversation** whenever Product seals a new Stage `02 Define` PRD in `Gemini for business`. The same repo-native `.agents/` skills and MCP plugin work across the Antigravity App, `agy` CLI, and Antigravity IDE extensions (VS Code, JetBrains). Inside Google Antigravity, developers execute three workspace skills under `.agents/skills/` that synchronize directly with Stage 00 Control Tower:

1. **`pull-play-spec`**: Invokes `get_latest_artifact` to pull the SHA-256-verified Markdown PRD from Context Steward without manual copy-paste and pins bounded contracts under `.sdd/source_twins/intent.md` and `.sdd/source_twins/pricing_contract.md` (`manifest.json`).
2. **`maker-checker-review` (L2 Elephant-Goldfish Audit)**: Launches an isolated zero-context review pass inspecting only `git diff`, `.sdd/source_twins/`, `buyflow_rules.md`, and `pytest` output against the 15 human-approved VDG pricing vectors (`tests/test_vdg_golden.py`).
3. **Stage 06 Verify & SRE GameDay Drills**: Inside Stage `06 Verify` of Control Tower, operators inspect the pinned VDG golden count (`15/15`), L2 Goldfish review verdict (`PASSED`), and can expand `SRE & Chaos GameDay Drills` to run `Run Verify Failure Drill` (`verify-fail-btn-{play_id}`), demonstrating retries `#1` and `#2` looping back to `05 Build` before retry `#3` trips the circuit breaker (`ESCALATED_HUMAN`).

![Figure 11: Stage 06 Verify Panel Showing 15/15 VDG Golden Vectors, L2 Goldfish Review & Retry Circuit Breaker](diagrams/ui_07_stage06_verify_and_incidents.png)

### 4.2 Stage 07 Governed Release Promotion & Stage 09 P0 Fast-Track

Once upstream gates (`P1.3` and split `P1.6_PM` + `P1.6_ARCH`) are approved and Stage `06 Verify` is clean, the Release Lead opens Stage `07 Release` (`stage-acc-body-{play_id}-07_RELEASE`):

![Figure 12: Stage 07 Release Console Showing Gate Readiness Checklist, Auto-Fill CHG & Active Buyflow Promotion](diagrams/ui_08_stage07_release_console.png)

- **Gate Readiness Checklist & `Auto-Fill CHG`**: Displays real-time pass/pending pills for `P1.3`, `P1.6_PM`, `P1.6_ARCH`, and Circuit Breaker status. Clicking `Auto-Fill CHG` (`autofill-chg-btn-{play_id}`) generates a valid `CHG-YYYY-NNNN` ticket synchronized between the stage config and release input.
- **`Promote to Active Buyflow` (`promote-release-btn-{play_id}`)**: Calls `POST /api/workflows/{play_id}/release`, atomically updating Firestore `runtime_config/active_release` so live traffic on `simpletelecom-buyflow` immediately serves the promoted workflow's discount and term length (while marking the previously live workflow `RELEASED_SUPERSEDED`).
- **Stage 09 `Run Guardrail P0 Fast-Track Drill` (`trigger-p0-btn-{play_id}`)**: Housed inside the collapsible `SRE & Chaos GameDay Drills` disclosure in Stage `09 Operate` (with an optional `Spawn linked child WF-* hotfix row` checkbox), bypassing Stages `01-04` (`SKIPPED_P0`) directly to `05 Build` (`p0_fasttrack=True`) and logging DORA MTTR metrics.

## 5. Persona 4 (Customer & QA Operator): SimpleTelecom Retail Storefront & Presenter QA Drawer

### 5.1 Authentic Retail Storefront, Plan Selection & Dynamic Promo Quotes

Opening `Open Active Buyflow` from Control Tower (or navigating directly to `https://simpletelecom-buyflow-<PROJECT_NUMBER>.<REGION>.run.app` via Cloud Run IAP) launches the customer-facing SimpleTelecom Step 3 retail checkout experience.

![Figure 13: SimpleTelecom Buyflow Retail Checkout Showing Consumer Trust Badges, Dynamic Promo Breakdown & Plan Inclusions](diagrams/ui_11_buyflow_governed_checkout.png)

By default, the page presents a 100% consumer-authentic telecommunications checkout (`Symmetrical Fiber`, `No Annual Contract`, `30-Day Money-Back Guarantee`, and `Included With Every SimpleTelecom Plan`), while every pricing label adapts dynamically to whichever workflow is currently promoted in `runtime_config/active_release` (or previewed via `?play_id=<WF_ID>`):

- **Interactive Fiber Tier & Add-On Toggles**: Customers choose between `Fiber 300 Mbps` ($49.99/mo), `Fiber 500 Mbps` ($69.99/mo), and `Fiber 1 Gig` ($89.99/mo), toggle `Add Unlimited 5G Mobile Line` (+$35.00/mo) and `Enroll in Paperless Auto-Pay`, and see live itemized recalculations (`POST /api/quote`) across `Monthly Subtotal`, `Auto-Pay Discount` (-$10.00), `Internet + Mobile Bundle Bonus` (-$15.00 baseline or -$20.00 on a -$30 promo), `Estimated Monthly Total`, and verbatim promo eligibility copy (`#eligibility-copy`).
- **Discreet Release & QA Diagnostics Drawer (`#buyflow-presenter-drawer`)**: Appending `?presenter=1`, pressing `Shift+D`, or clicking the discreet footer `Release & QA` button (`#toggle-buyflow-presenter-btn`) opens a slide-over QA drawer containing `#governed-release-badge` (`WF-... · CHG-...`), `#verify-health-badge`, `#toggle-verify-fail-btn` (`Trigger Verify Probe Failure`), 1-click customer prefill chips, and live Stage 09 conversion counters.

### 5.2 Customer Checkout, Order Confirmation & Stage 09 Conversion Telemetry

To complete an end-to-end order while exercising real backend validation and BigQuery/Pub/Sub persistence:

1. Enter a customer name and email (or open the `Release & QA` drawer via `Shift+D` / `?presenter=1` and click `Prefill: Alex Rivera` `#prefill-alex-btn` or `Prefill: Priya Nair` `#prefill-priya-btn`).
2. Click `Complete SimpleTelecom Order` (`#submit-checkout-btn`). The service validates inputs, masks PII (`a***@simpletelecom.com`), generates order ID `ST-<HEX>`, writes a `09_OPERATE` conversion row to BigQuery `aidlc_telemetry.stage_events`, and publishes `CONVERSION_TELEMETRY` onto `aidlc-stage-events`.
3. Stage `09 Operate` inside Stage 00 Control Tower (and the optional Buyflow `Release & QA` conversion counters) updates automatically without refreshing the browser.

![Figure 14: SimpleTelecom Buyflow Order Confirmation Receipt & Optional Release & QA Diagnostics Drawer](diagrams/ui_12_buyflow_order_confirmed_and_telemetry.png)

### 5.3 SimpleTelecom Buyflow Control & QA Reference

| Buyflow UI Control | Element / Test ID | Backend API Endpoint | Exact Behavior & Operator Purpose |
| :--- | :--- | :--- | :--- |
| Fiber Tier Radio Cards | `plan-card-fiber-300/500/1000` | `POST /api/quote` | Selects base symmetrical Fiber tier ($49.99, $69.99, or $89.99/mo) and updates itemized quote summary. |
| `Add Unlimited 5G Mobile` | `bundle-mobile-card` | `POST /api/quote` | Adds +$35.00/mo 5G line; unlocks Bundle bonus when paired with Paperless Auto-Pay. |
| `Enroll in Paperless Auto-Pay` | `autopay-card` | `POST /api/quote` | Applies -$10.00/mo Auto-Pay credit plus governed Bundle bonus and updates `#eligibility-banner`. |
| `Complete SimpleTelecom Order` | `submit-checkout-btn` | `POST /api/checkout` | Masks email, confirms order `ST-*`, writes BigQuery `09_OPERATE` telemetry, and publishes Pub/Sub event. |
| `Release & QA` *(Presenter)* | `toggle-buyflow-presenter-btn` | Client drawer (`?presenter=1` / `Shift+D`) | Opens slide-over QA drawer with governed release badge, prefill chips, verify probe toggle, and conversion metrics. |
| `Prefill: Alex Rivera / Priya` *(QA)* | `prefill-alex-btn` / `priya` | Client DOM prefill | Populates customer name and `@simpletelecom.com` email inside the `Release & QA` drawer. |
| `Trigger Verify Probe Failure` *(QA)* | `toggle-verify-fail-btn` | `POST /api/verify/toggle-failure` | Flips `/api/verify/check` between `200 VERIFY_PASS` and `503 VERIFY_FAIL` for Verify-to-Build back-loop drills. |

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
