# Live Demo Runbook: 3-Demo AI-DLC Reference Architecture on Google Cloud (Control Tower v3 + Direct Cloud Run IAP)

**Project:** `aidlc-517320` (Region: `us-central1`, Model Inference Location: `global`)  
**Play Anchor:** `P1-BUYFLOW-001` — *SimpleTelecom Internet + Mobile Bundle Auto-Pay Promo* (`simpletelecom.com`, Buyflow Step 3 Checkout)  
**Google Cloud Stack:** **Gemini platform** (**Gemini for business**, universal **Gemini agent**, **Google Antigravity**, **Model Garden in Gemini platform**, **Model Armor**, **Quality Flywheel**, **Identity-Aware Proxy (IAP)**, and **Agentic Data Cloud**: Cloud Run, Cloud Pub/Sub, Firestore, Versioned GCS `Context Steward`, and BigQuery `aidlc_telemetry`)  
**Estimated Live Demo Runtime:** 17–22 minutes (all 5 live proof moments + Q&A — **zero local proxy terminals required**)

---

## 1. Live Deployed Cloud Run & Gemini for business Inventory

Both browser-facing web apps (`control-tower` and `simpletelecom-buyflow`) are protected by **Direct Cloud Run Identity-Aware Proxy (`--iap --no-allow-unauthenticated`)** + in-app cryptographic ES256 `X-Goog-IAP-JWT-Assertion` verification (`infra/04_enable_cloud_run_iap.sh`), authorized via Google SSO in your Google Cloud sandbox. Agent/backend MCP services enforce IAM OIDC (`aidlc-mcp-server`) and Secret Manager Bearer auth (`Gemini agent MCP connector`).

| Surface / Service | Role | Live HTTPS URL | Auth Posture |
| :--- | :--- | :--- | :--- |
| **`control-tower` (v3)** | **Demo 1:** Stage 00 Control Tower (`<=33vh` 4-SVG Fleet Mini-Dashboard + Streaming Workflow Table + 10 Stage Accordions) | `https://control-tower-<PROJECT_NUMBER>.us-central1.run.app` | **Direct Cloud Run IAP (`--iap`)** + Signed ES256 JWT (Google SSO) |
| **`Gemini for business`** | **Demo 2:** Business PM & Commercialize Persona Surface (`Gemini agent`) | `https://enterprise.gemini.google.com/cid/79efe5aa-8c37-46d8-9ae2-70a39ee2b0d9/?hl=en_US` | Enterprise SSO + `simpletelecom-play1-knowledge` + Gemini agent MCP connector (9 tools) |
| **`simpletelecom-buyflow` (v2)** | **Demo 3:** Target SimpleTelecom Buyflow Step 3 Checkout Microservice (`active_release` + `?play_id=` canary routing) | `https://simpletelecom-buyflow-<PROJECT_NUMBER>.us-central1.run.app` | **Direct Cloud Run IAP (`--iap`)** + Signed ES256 JWT (Google SSO) |
| **`aidlc-mcp-server`** | Shared FastMCP Streamable HTTP Server (9 MCP tools + Model Armor + Model Garden + Release Promotion) | `https://aidlc-mcp-server-<PROJECT_NUMBER>.us-central1.run.app` *(MCP: `/mcp`)* | Cloud Run IAM OIDC (`--no-allow-unauthenticated`) |
| **Gemini agent MCP connector** | Agent-Identity Auth-Manager MCP Endpoint for Gemini agent | `https://<AGENT_MCP_SERVICE>-<PROJECT_NUMBER>.us-central1.run.app/mcp` | Secret Manager Bearer token + Agent Registry |

---

## 2. Pre-Demo Checklist (2 Minutes Before Presenting — Zero Local Proxies!)

### 2.1 Open the 3 Browser Tabs & Launch the Isolated Developer Persona App

1. **Tab 1 — Stage 00 Control Tower v3:** `https://control-tower-<PROJECT_NUMBER>.us-central1.run.app`
   - Confirm Google IAP SSO signs you in automatically and the clean production top bar shows:
     - `P1-BUYFLOW-001 · CHG-2026-4100` (`LIVE`)
     - `Track: STANDARD`
     - `gemini-4-neon`
     - `IAP: <authorized-operator>` (verified ES256 IAP JWT)
     - `SSE: Live Connected`
     - Action buttons: `+ New Workflow`, `Open Active Buyflow ↗`, `Security & Compliance`, `Fleet Controls`, and the discreet `⚙` Presenter Controls trigger (`?presenter=1` or `Shift+D`).
2. **Tab 2 — Gemini for business:** `https://enterprise.gemini.google.com/cid/79efe5aa-8c37-46d8-9ae2-70a39ee2b0d9/?hl=en_US`
   - Open in your dedicated Google Cloud sandbox Chrome profile (`admin@...`, separate from your corporate/personal Chrome profile so `Recents` shows only SimpleTelecom conversations) or collapse the left rail before screen-sharing. Confirm the **Gemini for business** home screen (`Big or small, bring it` / `Work with Gemini`) displays your authorized sandbox account in the bottom-left corner. All 9 AI-DLC MCP tools and `simpletelecom-play1-knowledge` are pre-bound directly to the default `Work with Gemini` composer—no sub-agent selection is needed.
3. **Tab 3 — SimpleTelecom Buyflow:** `https://simpletelecom-buyflow-<PROJECT_NUMBER>.us-central1.run.app` (or click **`Open Active Buyflow ↗`** directly inside Control Tower!)
   - Confirm the customer-facing retail storefront loads cleanly with consumer trust badges (`Symmetrical Fiber`, `No Annual Contract`, `30-Day Money-Back Guarantee`) and the `Included With Every SimpleTelecom Plan` card. Append `?presenter=1` (or press `Shift+D` / click the discreet footer **`Release & QA`** button) whenever you want to inspect the slide-over **Release & QA Diagnostics** drawer (`Buyflow v2`, `Verify: PASS`, `Governed Release: P1-BUYFLOW-001 · CHG-2026-4100 · Promo -$25/mo (24m)`, 1-click customer prefill chips, and live Stage 09 conversion counters).
4. **Persona 3 Window — Isolated Developer Workspace (`Devon Patel` in Google Antigravity):**
   - Run `./scripts/launch_developer_persona.sh --reset` from the repository root before the demo (or `./scripts/launch_developer_persona.sh` to resume, or `--cli` for the terminal `agy` TUI). This materializes a standalone `~/workspaces/simpletelecom-buyflow` microservice repository and launches an isolated **Google Antigravity** desktop App instance (`--user-data-dir ~/.cache/aidlc-personas/devon-patel/app-user-data` + isolated persona `HOME` preserving Keychain OAuth and `gcloud` OIDC) with **three live capabilities pre-wired** so Antigravity never opens to a sterile empty screen:
     1. **Pre-Seeded Project & Baseline Readiness Brief:** Pre-registers the `simpletelecom-buyflow` project and seeds **`P1-BUYFLOW-001 · Buyflow Workspace & Spec Inbox`** summarizing `README.md`, `.sdd/source_twins/`, and the `15/15` VDG pricing scenarios (`testdata/output_golden.json`).
     2. **Interactive `Buyflow Spec Inbox` (Auxiliary Pane + MCP App):** Click the **`[Buyflow Spec Inbox]`** pill in chat (or open **`Buyflow Spec Inbox`** from the Auxiliary Pane `+` menu or Global Sidebar via `ui://context-steward/inbox.html`) to view live Cloud Run workflows, verified SHA-256 digests, and local `.sdd/source_twins/` pin status.
     3. **Event-Driven Stage 02 PRD Arrival Watcher (`aidlc-context-steward/buyflow_inbox` Sidecar):** Polls `aidlc-mcp-server` over IAM OIDC every 5 seconds and **automatically spawns a brand-new `Incoming Spec: WF-YYYYMMDD-NNN` conversation** inside Devon's Antigravity App the moment Maya seals a Stage `02 Define` PRD in `Gemini for business`! *(Note for engineering Q&A: the same `.agents/` skills and `aidlc-context-steward` OIDC MCP plugin work across the Google Antigravity App, `agy` CLI, and Antigravity IDE extensions in VS Code and JetBrains.)*

### 2.2 Discreet Presenter Controls (`?presenter=1`, `Shift+D`, or `⚙` Gear Button)
To keep Stage 00 Control Tower 100% faithful to a production governance console during customer walkthroughs, demo reset and Wi-Fi resilience controls live inside the discreet **Presenter Controls** popover (opened via `?presenter=1`, `Shift+D`, or the subtle `⚙` icon on the far right of the top bar):
- **`Seed Fleet` (Safe During Demo):** Non-destructively ensures the 4 canonical SimpleTelecom historical/active workflows (`P1-BUYFLOW-001` LIVE, `WF-20261204-003` completed child P0 hotfix, `WF-20261129-002` `HALTED_GATE` `DEEP` experiment, `WF-20261118-001` superseded v1) exist **without** deleting live `WF-*` submissions.
- **`Hard Reset` (Pre/Post Demo Clean Wipe):** Opens a confirmation modal (`HARD_RESET`) to clear transient custom `WF-*` workflows back to the exact 4-instance baseline (logging `BASELINE_RESTORED` without executing destructive BigQuery `DELETE` DML).
- **`Offline Fallback` Switch (Conference Wi-Fi Resilience):** Immediately switches the UI session and SSE stream to isolated offline state without crashing or mutating live Google Cloud data.

---

## 3. Proof Moment 1 — UJ-1 & UJ-5: Multi-Instance Origination & Zero-Retype Cross-Surface Handoff

**Executive Narrative:** *"Enterprise AI pilots stall when product managers, security teams, and engineers still copy and paste plans across disconnected tools. On Google Cloud's Gemini platform, Product originates the business plan once in Gemini for business—screened by Model Armor and sealed with a tamper-proof digital fingerprint—and it streams straight into Stage 00 Control Tower and Google Antigravity in under a second with zero re-typing. And instead of letting an AI grade its own homework, engineering runs an independent clean-slate AI code review plus 15 human-locked pricing test cases where the AI cannot alter the answer key."*

### Step 1.1 — Persona 1: Business PM Originates a New `WF-*` Workflow (Gemini for business or `+ New Workflow`)
- **Option A — Live Conversational Origination in Gemini (`https://enterprise.gemini.google.com/cid/79efe5aa-8c37-46d8-9ae2-70a39ee2b0d9/?hl=en_US`):**
  Click directly into the **`Work with Gemini`** composer box on the `Big or small, bring it` home screen, paste the plain-English business prompt below (zero tool names or JSON keys needed—the MCP server's conversational playbook guides `Gemini agent` through `create_workflow_instance` -> `get_latest_artifact` x3 -> `publish_artifact` -> `request_gate_approval` automatically), keep **`Auto`** selected, and click **`↑`**:
  ```text
  Hi, I'm Maya Chen, SimpleTelecom Product Manager. Let's launch a new Standard-track Buyflow workflow for a Q1 $30/month Fiber + 5G Auto-Pay loyalty promo locked for 18 months—pull our Q4 Buyflow research, draft and publish the PRD, and send it to Control Tower for commercial review.
  ```
  *(Or for interactive guided intake, simply type `"Help me kick off a new SimpleTelecom Buyflow promo workflow."` — Gemini knows `title` and `originator_name` are required while `STANDARD` track and `-$25/mo · 24m` are defaults, and will ask for your name and desired offer terms!)*
- **Option B — 1-Click Intake Template in Control Tower (`+ New Workflow`):**
  Click **`+ New Workflow`** -> click **`Template: Q1 $30 Loyalty Bundle (STANDARD)`** -> click **`Create Workflow Instance`**, then inside Stage **`02 Define`** click **`Synthesize & Publish Stage 02 PRD (+ Open P1.3)`**.
- **Live Visual Proof (Control Tower Tab 1 — Zero Reload):**
  - Outbound `PubSubPullBridge -> SSE` streams the new `WF-YYYYMMDD-NNN` row straight to **Row #1** of the Workflow Instances Table and updates the top SVG Pipeline Donut.
  - Click **`Open WF-... ↘`** (or **`Jump to 02_DEFINE ↘`**) right inside the green live SSE banner to expand the row, inspect the **10-Stage Status Tile Strip**, and click **`View Markdown Content`** on the `prd` artifact (`sha256:...`).

### Step 1.2 — Persona 3: Developer in Isolated Google Antigravity Workspace (Auto-Spawned `Incoming Spec`, Spec Inbox, `.sdd/` Source Twins & VDG)
1. Switch to Devon Patel's isolated **Google Antigravity** desktop App window (launched earlier via `./scripts/launch_developer_persona.sh --reset`):
   - **Live Visual Proof (Zero-Touch Developer Notification):** Within ~5 seconds of Maya publishing the Stage `02 Define` PRD in Step 1.1, the `aidlc-context-steward/buyflow_inbox` sidecar automatically spawned a brand-new conversation in the left rail—**`Incoming Spec: WF-YYYYMMDD-NNN · -$30/mo (Maya Chen)`**—already pre-populated with the verified 64-character Stage 02 PRD SHA-256 digest (`Model Armor: PASSED`), the promo delta (`-$30/mo` for `18` months vs. baseline `P1-BUYFLOW-001`), and the clickable **`[Buyflow Spec Inbox]`** Auxiliary Pane pill!
   - Click **`[Buyflow Spec Inbox]`** (or `+` -> **`Buyflow Spec Inbox`**) to show the live **Buyflow Spec Inbox** Auxiliary Pane / MCP App displaying **`NEW INCOMING`** on `WF-YYYYMMDD-NNN` alongside **`PINNED LOCALLY`** on `P1-BUYFLOW-001`.
2. Run `/pull-play-spec` (`.agents/skills/pull-play-spec/SKILL.md`) right inside the **`Incoming Spec: WF-...`** conversation (or click **`Pull & Pin Spec ->`** in the Spec Inbox pane):
   - Calls `get_latest_artifact` on `aidlc-mcp-server`, verifies SHA-256 integrity, pins bounded Markdown **Source Twins** under `.sdd/source_twins/` (`intent.md`, `pricing_contract.md`, `manifest.json`), and streams Stage `05 Build` (`IN_PROGRESS`) live into Control Tower.
3. Highlight `/maker-checker-review` (`.agents/skills/maker-checker-review/SKILL.md` — or click **`Clean-Slate Review`** in the Spec Inbox pane):
   - Runs an isolated **Elephant-Goldfish** zero-context reviewer pass strictly against `.sdd/source_twins/`, `testdata/output_golden.json`, and `git diff`.

---

## 4. Proof Moment 2 — UJ-2: Tier 1 / 2 / 3 Blast-Radius Governance Gates & Stage 07 Release Promotion

**Executive Narrative:** *"Instead of forcing every small change through 41 manual approval committees, oversight scales with business risk: routine design checks pass automatically with a full BigQuery audit trail, commercial scope approves in one click, and customer-facing promotions enforce a two-key release lock—staying safely paused until both Product Leadership and Staff Architecture sign off—before promoting live to the SimpleTelecom storefront and streaming real-time customer revenue back to leadership."*

Inside your expanded `WF-...` row in **Control Tower** (`https://control-tower-<PROJECT_NUMBER>.us-central1.run.app`):
1. **Stage `02 Define` — Tier 2 Async SLA Gate (`P1.3`):**
   - Point out pre-filled role-accurate approver `Maya Chen (Product Lead)` and click **`Approve P1.3`** -> flips live to **`APPROVED`** and logs to BigQuery `aidlc_telemetry.gate_decisions`.
2. **Stage `03 Design` — Tier 1 Auto-Pass (`P1.5`):**
   - Point out Tier 1 (`LOW` blast radius) auto-passes (`AUTO_PASSED`, `wait_seconds=0`) with full audit trail.
3. **Stage `04 Architect` — Tier 3 Split Dual Lock (`P1.6_PM` + `P1.6_ARCH`):**
   - Point out the **`P1.6 Dual Lock: 0/2 Approved`** banner at the top of Stage `04` Gate Controls (and Stage `07` showing `Awaiting Tier 3 Sign-Off: P1.6_PM, P1.6_ARCH`).
   - Click **`Approve P1.6_PM`** (`Maya Chen (Product Lead)`) -> banner updates to **`P1.6 Dual Lock: 1/2 Approved — Still Paused`** and workflow status enters **`PAUSED_GATE`** (single-persona approval cannot release Tier 3!).
   - Click **`Approve P1.6_ARCH`** (`Devon Patel (Staff Architect)`) -> banner flips to **`P1.6 Dual Lock: 2/2 Released`** and workflow status returns to **`ACTIVE`**!
4. **Stage `07 Release` — Governed Release Promotion (`CHG-YYYY-NNNN`):**
   - Open Stage **`07 Release`**: confirm **`Release Pre-Flight: All Tier 3 Gates Cleared`**, click **`Auto-Fill CHG`** (or keep `CHG-2026-4410`), and click **`Promote to Active Buyflow Release`**.
   - **Live Visual Proof:** Top bar badge updates to `WF-... · CHG-...` (`LIVE`), and previous release transitions cleanly to `RELEASED_SUPERSEDED`.

### Step 2.5 — Persona 4: Customer Checkout in IAP-Protected Buyflow -> Live Stage `09 Operate` Conversion (`UJ-5`)
1. Click **`Open Active Buyflow ↗`** (opens `https://simpletelecom-buyflow-<PROJECT_NUMBER>.us-central1.run.app` via IAP SSO).
2. **Live Visual Proof (Authentic Retail Storefront + Dynamic Governed Copy):**
   - Notice the clean consumer storefront (`Symmetrical Fiber`, `No Annual Contract`, `30-Day Money-Back Guarantee`, and `Included With Every SimpleTelecom Plan`). Section 2 chip dynamically reads **`Save up to $30/mo`**, add-on descriptions dynamically show the **`$20/mo Bundle bonus`**, and the summary footer dynamically shows **`18-mo promo lock`**!
   - *(Optional Presenter Inspection)*: Press `Shift+D` (or click **`Release & QA`** in the footer / append `?presenter=1`) to reveal the slide-over **Release & QA Diagnostics** drawer showing `Governed Release: WF-... · CHG-... · Promo -$30/mo (18m)`.
3. Select **`Fiber 500 Mbps` (`$69.99`)**, toggle **`Add Unlimited 5G Mobile Line`** ON, toggle **`Enroll in Paperless Auto-Pay`** ON -> verify **`$30.00/mo`** savings and **`$74.99`** monthly total.
4. Enter customer details (or open **`Release & QA`** via `Shift+D` and click **`Prefill: Alex Rivera`**) and click **`Complete SimpleTelecom Order`**.
5. Switch back to **Control Tower** (Tab 1, without reloading!):
   - The green live SSE banner announces `Live Buyflow order ST-... recorded on WF-... Stage 09 Operate ($74.99/mo)`.
   - Click **`Jump to 09 Operate ↘`** in the banner -> jumps straight to Stage **`09 Operate`**, showing `ST-...` live in **Live Buyflow Checkout Conversions**!

---

## 5. Proof Moment 3 — UJ-3: Eval Sentinel (`SHADOW -> ASSIST -> ACT`), Model Garden & Model Armor Defense

**Executive Narrative:** *"You are never locked into a single AI model or forced to trust AI blindly. Teams match oversight to impact across Fast, Standard, and Deep tracks, switch seamlessly between Gemini 4 and Claude Sonnet 5.5 in Model Garden in Gemini platform, block sensitive customer SSNs and prompt attacks before storage via Model Armor, and graduate agents from Shadow mode to Assist to supervised autonomy only as they prove real accuracy in BigQuery."*

Click **`Fleet Controls`** in the Control Tower top bar to open the slide-over Fleet Steward drawer:
1. **Right-Sized Track Selector (`FAST` / `STANDARD` / `DEEP`):**
   - Click `FAST` (`0 sync pauses`), `DEEP` (`3 sync pauses` + mandatory `L4 AVDH` gate), and back to `STANDARD` (`1 sync pause` vs 41 legacy gates).
2. **Model Garden Multi-Model Toggle:**
   - Click **`Claude Sonnet 5.5 (global)`** -> probes `claude-sonnet-5-5` in `global` (displaying graceful fallback to `gemini-4-neon` if sandbox quota is disabled, zero downtime), then click **`Gemini 4 Neon / Carbon`**.
3. **Model Armor Policy Canary (`aidlc-policy-guard`):**
   - Click **`Run DLP & Injection Block Check`** -> live Model Armor blocks the SSN + prompt-injection payload, refuses the GCS write, increments L3 block count, and appends a red `BLOCKED` entry in **Live Model Armor Block Feed**.
   - Click **`Run Clean Specification Check`** -> passes with verified SHA-256.
4. **Eval Sentinel Graduation (`SHADOW -> ASSIST -> ACT`):**
   - Select **`Spec Writer`** (`18` runs in `SHADOW`), `5 runs`, click **`Run Shadow Eval Batch`** -> watch the live NDJSON progress stepper + elapsed timer as **Gemini 3.8 Flash** scores runs into BigQuery `eval_scores` and promotes `Spec Writer` **`SHADOW -> ASSIST`** (`>=20` runs, `>=85%` agreement, `0` blocks).
   - Select **`Offer Modeler`** (`48` runs in `ASSIST`), `2 runs`, enter **`Jordan Rivera, VP Eng`** in `Exec / Eng Lead Sign-Off (ACT)`, and click **`Run Shadow Eval Batch`** -> graduates **`ASSIST -> ACT`** (`>=50` runs, `>=92%` no-rework, named exec sign-off).

---

## 6. Proof Moment 4 — UJ-4: Verify -> Build 2-Retry Circuit Breaker & Guardrail Watch P0 Hotfix

**Executive Narrative:** *"Two built-in safety nets protect both cloud spend and customer revenue: if automated tests fail during build, a two-try safety shutoff stops runaway AI repair loops and escalates cleanly to engineering leadership; and if checkout conversion ever drops in production, automated guardrails launch a linked emergency hotfix straight into build for 12.5-minute recovery with mandatory security re-verification."*

1. **Verify -> Build 2-Retry Circuit Breaker (`Stage 06 Verify`):**
   - In **SimpleTelecom Buyflow** (Tab 3), open **`Release & QA`** (`?presenter=1`, `Shift+D`, or footer button) and click **`Trigger Verify Probe Failure`** -> badge turns red (**`Verify: FAIL`**, `/api/verify/check` returns `503 VERIFY_FAIL`).
   - In **Control Tower** (Tab 1) -> expand your workflow -> open **`06 Verify`** -> expand **`SRE & Chaos GameDay Drills`**:
     - Click **`Run Verify Failure Drill`** (#1 -> routes back to `05 Build`, `Retry 1/2`).
     - Click **`Run Verify Failure Drill`** (#2 -> routes back to `05 Build`, `Retry 2/2`).
     - Click **`Run Verify Failure Drill`** (#3 -> **Circuit Breaker Trips!** Workflow becomes `ESCALATED_HUMAN`, `06 Verify` marks `BLOCKED`, and Tier 3 gate **`P1.CB`** opens pre-filled for **`Jordan Rivera (VP Eng)`**).
   - In Buyflow (Tab 3 `Release & QA` drawer), click **`Restore Verify PASS`** -> badge returns green (**`Verify: PASS`**), then in Control Tower approve **`P1.CB`** to recover cleanly!
2. **Guardrail Watch P0 Hotfix Fast-Track (`Stage 09 Operate`):**
   - Open **`09 Operate`** -> expand **`SRE & Chaos GameDay Drills`**, check **`Spawn linked child WF-* hotfix row (preserve current row)`**, and click **`Run Guardrail P0 Fast-Track Drill`**.
   - **Live Visual Proof:** Mints a linked child `WF-*` hotfix workflow (`Parent: WF-...`), marks Stages `01`–`04` **`SKIPPED_P0`**, jumps straight to **`05 Build`** (`P0_HOTFIX`), flips L4 AVDH to **`RETEST_REQUIRED`**, and logs `p0_fasttrack=true` (`mttr_minutes=12.5`) to BigQuery `dora_metrics`.

---

## 7. Proof Moment 5 (2-Minute Executive Closeout) — L1–L4 Runtime Security Posture, VDG Provenance & Rollout Path

**Executive Narrative:** *"Adopting this does not require boiling the ocean. Organizations stand up a measurable production pilot in 6 to 8 weeks on a single high-impact customer journey—connecting all four team surfaces, four independent safety layers, human-locked pricing checks, and BigQuery quality tracking on serverless Google Cloud."*

1. Click **`Security & Compliance`** in the Control Tower toolbar (or click **Mini-Dashboard Card #4 `L1–L4 Security & Orders`**) to open the production **L1–L4 Runtime Security Posture & VDG Contract Provenance** inspector:
   - **Section 1 — Live 4-Layer Secured Agentic SDLC Posture (L1–L4):** Walk through **L1 Step 0 Harness** (guardrails, not a sandbox), **L2 Elephant-Goldfish Zero-Context PR Review**, **L3 CodeMender + Model Armor + IAM MCP + Direct Cloud Run IAP (`--iap` + ES256 JWT)**, and **L4 AVDH Pre-Prod Red Teaming**.
   - **Section 2 — VDG 5-Artifact Grounding & Golden Provenance Rule:** Show `15 / 15` pricing vectors pinned across `.sdd/source_twins/{intent.md,pricing_contract.md}` and `testdata/{input_golden.json,output_golden.json}`.
   - **Section 3 — Active Identity, Egress & Audit Enforcement Matrix:** Highlight verified Cloud Run IAP ES256 JWT enforcement, SPIFFE Agent Identity + 7 CEL IAP egress rules, synchronous Model Armor `aidlc-policy-guard`, and immutable BigQuery `aidlc_telemetry` audit logging. *(Pair verbally with Slide 16 / `docs/04_Platform_Value_and_SDLC_Comparison.md` §5 for the 6-to-8 week enterprise rollout roadmap.)*
2. *(Optional Terminal Proof — VDG Golden Provenance inside Standalone Developer Workspace)*:
   ```bash
   PYTHONPATH="." AIDLC_OFFLINE=true AIDLC_OFFLINE_DIR="$(mktemp -d)" \
     pytest -v tests/test_vdg_golden.py
   ```

---

## 8. Post-Demo Cleanup (10 Seconds)

1. In **SimpleTelecom Buyflow** (`https://simpletelecom-buyflow-<PROJECT_NUMBER>.us-central1.run.app`), open **`Release & QA`** (`?presenter=1` or `Shift+D`) and ensure the status badge reads **`Verify: PASS`** (click `Restore Verify PASS` if red).
2. In **Stage 00 Control Tower** (`https://control-tower-<PROJECT_NUMBER>.us-central1.run.app`), click the discreet **`⚙`** Presenter Controls icon (`?presenter=1` or `Shift+D`) -> **`Hard Reset`** -> type `HARD_RESET` -> click **`Execute Hard Reset`** to restore the pristine 4-instance SimpleTelecom baseline fleet.
3. Reset the isolated **Google Antigravity** Developer Persona window back to its clean `P1-BUYFLOW-001` baseline conversation:
   ```bash
   ./scripts/launch_developer_persona.sh --reset
   ```
