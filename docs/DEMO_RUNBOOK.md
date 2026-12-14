# Live Demo Runbook: 3-Demo AI-DLC Reference Architecture on Google Cloud (Control Tower v3 + Direct Cloud Run IAP)

**Project:** `aidlc-517320` (Project Number: `1076501109559`, Region: `us-central1`, Vertex AI Model Location: `global`)  
**Play Anchor:** `P1-BUYFLOW-001` — *SimpleTelecom Internet + Mobile Bundle Auto-Pay Promo* (`simpletelecom.com`, Buyflow Step 3 Checkout)  
**Google Cloud Stack:** **Gemini Platform** (**Gemini Enterprise** / **Gemini for business**, universal **Gemini Agent**, **Google Antigravity**, **Model Garden**, **Model Armor**, **Quality Flywheel**, **Identity-Aware Proxy (IAP)**, and **Agentic Data Cloud**: Cloud Run, Cloud Pub/Sub, Firestore, Versioned GCS `Context Steward`, and BigQuery `aidlc_telemetry`)  
**Estimated Live Demo Runtime:** 17–22 minutes (all 5 live proof moments + Q&A — **zero local proxy terminals required**)

---

## 1. Live Deployed Cloud Run & Gemini Enterprise Inventory

Both browser-facing web apps (`control-tower` and `simpletelecom-buyflow`) are protected by **Direct Cloud Run Identity-Aware Proxy (`--iap --no-allow-unauthenticated`)** + in-app cryptographic ES256 `X-Goog-IAP-JWT-Assertion` verification (`infra/04_enable_cloud_run_iap.sh`), authorized for `admin@scottmyelle.altostrat.com` via Google SSO. Agent/backend MCP services enforce IAM OIDC (`aidlc-mcp-server`) and Secret-gated Bearer auth (`aidlc-mcp-sobi`).

| Surface / Service | Role | Live HTTPS URL | Auth Posture |
| :--- | :--- | :--- | :--- |
| **`control-tower` (v3)** | **Demo 1:** Stage 00 Control Tower (`<=33vh` 4-SVG Fleet Mini-Dashboard + Streaming Workflow Table + 10 Stage Accordions) | `https://control-tower-1076501109559.us-central1.run.app` | **Direct Cloud Run IAP (`--iap`)** + Signed ES256 JWT (`admin@scottmyelle.altostrat.com`) |
| **` Gemini Enterprise` (Sobi)** | **Demo 2:** Business PM & Commercialize Persona Surface (`global-gemini-enterprise`) | `https://enterprise.gemini.google.com/cid/79efe5aa-8c37-46d8-9ae2-70a39ee2b0d9/?hl=en_US` | Enterprise SSO + `simpletelecom-play1-knowledge` + `aidlc-mcp-sobi` (9 tools) |
| **`simpletelecom-buyflow` (v2)** | **Demo 3:** Target SimpleTelecom Buyflow Step 3 Checkout Microservice (`active_release` + `?play_id=` canary routing) | `https://simpletelecom-buyflow-1076501109559.us-central1.run.app` | **Direct Cloud Run IAP (`--iap`)** + Signed ES256 JWT (`admin@scottmyelle.altostrat.com`) |
| **`aidlc-mcp-server`** | Shared FastMCP Streamable HTTP Server (9 MCP tools + Model Armor + Model Garden + Release Promotion) | `https://aidlc-mcp-server-1076501109559.us-central1.run.app` *(MCP: `/mcp`)* | Cloud Run IAM OIDC (`--no-allow-unauthenticated`) |
| **`aidlc-mcp-sobi`** | Agent-Identity Auth-Manager MCP Endpoint for Gemini Enterprise | `https://aidlc-mcp-sobi-1076501109559.us-central1.run.app/mcp` | Secret Manager Bearer token (`aidlc-sobi-mcp-token`) |

---

## 2. Pre-Demo Checklist (2 Minutes Before Presenting — Zero Local Proxies!)

### 2.1 Open the 3 Browser Tabs in Your Argolis Admin Chrome Profile (`admin@scottmyelle.altostrat.com`)

1. **Tab 1 — Stage 00 Control Tower v3:** `https://control-tower-1076501109559.us-central1.run.app`
   - Confirm Google IAP SSO signs you in automatically and the top bar shows:
     - `P1-BUYFLOW-001 · CHG-2026-4100` (`LIVE`)
     - `Track: STANDARD`
     - `gemini-4-neon`
     - `IAP: admin@scottmyelle.altostrat.com` (verified ES256 IAP JWT)
     - `SSE: Live Connected`
     - `Offline Fallback` **unchecked**
2. **Tab 2 — Gemini Enterprise (Sobi):** `https://enterprise.gemini.google.com/cid/79efe5aa-8c37-46d8-9ae2-70a39ee2b0d9/?hl=en_US`
3. **Tab 3 — SimpleTelecom Buyflow v2:** `https://simpletelecom-buyflow-1076501109559.us-central1.run.app` (or click **`Open Active Buyflow ↗`** directly inside Control Tower!)
   - Confirm top badges display `Buyflow v2`, `Verify: PASS`, and `Governed Release: P1-BUYFLOW-001 · CHG-2026-4100 · Promo -$25/mo (24m)`.
4. **Optional IDE Window:** **Google Antigravity** open to `/Users/scottmyelle/dev/aidlc`.

### 2.2 Baseline Fleet Seeding vs. Clean-Slate Hard Reset
- **`Seed Fleet` (Top Bar — Safe During Demo):** Non-destructively ensures the 4 canonical SimpleTelecom historical/active workflows (`P1-BUYFLOW-001` LIVE, `WF-20261204-003` completed child P0 hotfix, `WF-20261129-002` `HALTED_GATE` `DEEP` experiment, `WF-20261118-001` superseded v1) exist **without** deleting live `WF-*` submissions.
- **`Hard Reset` (Top Bar — Pre/Post Demo Clean Wipe):** Opens a confirmation modal (`HARD_RESET`) to clear transient custom `WF-*` workflows back to the exact 4-instance baseline.
- **`Offline Fallback` Switch (Top Bar — Conference Wi-Fi Resilience):** Immediately switches the UI session and SSE stream to isolated offline state without crashing or mutating live GCP data.

---

## 3. Proof Moment 1 — UJ-1 & UJ-5: Multi-Instance Origination & Zero-Retype Cross-Surface Handoff

**Executive Narrative:** *"Enterprise AI pilots stall when product managers, security teams, and engineers still copy and paste plans across disconnected tools. On Google Cloud's Gemini Platform, Product originates the business plan once in Gemini Enterprise—screened by Vertex Model Armor and sealed with a tamper-proof digital fingerprint—and it streams straight into Stage 00 Control Tower and Google Antigravity in under a second with zero re-typing. And instead of letting an AI grade its own homework, engineering runs an independent clean-slate AI code review plus 15 human-locked pricing test cases where the AI cannot alter the answer key."*

### Step 1.1 — Persona 1: Business PM Originates a New `WF-*` Workflow (Gemini Enterprise or `+ New Workflow`)
- **Option A — Live from Gemini Enterprise (`https://enterprise.gemini.google.com/cid/79efe5aa-8c37-46d8-9ae2-70a39ee2b0d9/?hl=en_US`):**
  Paste **Live Demo Prompt 1** from `docs/GEMINI_ENTERPRISE_SETUP.md` §6.2 (`create_workflow_instance` for a `$30/mo · 18-month` Q1 Loyalty Fiber + 5G Promo -> `get_latest_artifact` on Stage `01 Discover` docs -> `publish_artifact` PRD to `02_DEFINE` -> `request_gate_approval` on `P1.3`).
- **Option B — 1-Click Preset in Control Tower (`+ New Workflow`):**
  Click **`+ New Workflow`** -> click **`Preset: Q1 $30 Loyalty (STANDARD)`** -> click **`Create Workflow Instance`**, then inside Stage **`02 Define`** click **`Synthesize & Publish Stage 02 PRD (+ Open P1.3)`**.
- **Live Visual Proof (Control Tower Tab 1 — Zero Reload):**
  - Outbound `PubSubPullBridge -> SSE` streams the new `WF-YYYYMMDD-NNN` row straight to **Row #1** of the Workflow Instances Table and updates the top SVG Pipeline Donut.
  - Click **`Open WF-... ↘`** (or **`Jump to 02_DEFINE ↘`**) right inside the green live SSE banner to expand the row, inspect the **10-Stage Status Tile Strip**, and click **`View Markdown Content`** on the `prd` artifact (`sha256:...`).

### Step 1.2 — Persona 3: Developer in Google Antigravity (`.sdd/` Source Twins, Elephant-Goldfish & VDG)
1. In **Google Antigravity** (`/Users/scottmyelle/dev/aidlc`), highlight `/pull-play-spec` (`.agents/skills/pull-play-spec/SKILL.md`):
   - Calls `list_workflow_instances` + `get_latest_artifact` on `aidlc-mcp-server`, verifies SHA-256 integrity, and pins bounded Markdown **Source Twins** under `.sdd/source_twins/` (`intent.md`, `pricing_contract.md`, `manifest.json`).
2. Highlight `/maker-checker-review` (`.agents/skills/maker-checker-review/SKILL.md`):
   - Runs an isolated **Elephant-Goldfish** zero-context reviewer pass strictly against `.sdd/source_twins/`, `testdata/output_golden.json`, and `git diff`.

---

## 4. Proof Moment 2 — UJ-2: Tier 1 / 2 / 3 Blast-Radius Governance Gates & Stage 07 Release Promotion

**Executive Narrative:** *"Instead of forcing every small change through 41 manual approval committees, oversight scales with business risk: routine design checks pass automatically with a full BigQuery audit trail, commercial scope approves in one click, and customer-facing promotions enforce a two-key release lock—staying safely paused until both Product Leadership and Staff Architecture sign off—before promoting live to the SimpleTelecom storefront and streaming real-time customer revenue back to leadership."*

Inside your expanded `WF-...` row in **Control Tower** (`https://control-tower-1076501109559.us-central1.run.app`):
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
1. Click **`Open Active Buyflow ↗`** (opens `https://simpletelecom-buyflow-1076501109559.us-central1.run.app` via IAP SSO).
2. **Live Visual Proof (Dynamic Governed Copy):**
   - Top badge reads `Governed Release: WF-... · CHG-... · Promo -$30/mo (18m)`.
   - Section 2 chip dynamically reads **`Save up to $30/mo`**, add-on descriptions dynamically show the **`$20/mo Bundle bonus`**, and the summary footer dynamically shows **`18-mo promo lock`**!
3. Select **`Fiber 500 Mbps` (`$69.99`)**, toggle **`Add Unlimited 5G Mobile Line`** ON, toggle **`Enroll in Paperless Auto-Pay`** ON -> verify **`$30.00/mo`** savings and **`$74.99`** monthly total.
4. Click **`Prefill: Alex Rivera`** in Step 3 and click **`Complete SimpleTelecom Order`**.
5. Switch back to **Control Tower** (Tab 1, without reloading!):
   - The green live SSE banner announces `Live Buyflow order ST-... recorded on WF-... Stage 09 Operate ($74.99/mo)`.
   - Click **`Jump to 09 Operate ↘`** in the banner -> jumps straight to Stage **`09 Operate`**, showing `ST-...` live in **Live Buyflow Checkout Conversions**!

---

## 5. Proof Moment 3 — UJ-3: Eval Sentinel (`SHADOW -> ASSIST -> ACT`), Model Garden & Model Armor Defense

**Executive Narrative:** *"You are never locked into a single AI model or forced to trust AI blindly. Teams match oversight to impact across Fast, Standard, and Deep tracks, switch seamlessly between Gemini 4 and Claude Sonnet 5.5 in Model Garden, block sensitive customer SSNs and prompt attacks before storage via Vertex Model Armor, and graduate agents from Shadow mode to Assist to supervised autonomy only as they prove real accuracy in BigQuery."*

Click **`Fleet Controls`** in the Control Tower top bar to open the slide-over Fleet Steward drawer:
1. **Right-Sized Track Selector (`FAST` / `STANDARD` / `DEEP`):**
   - Click `FAST` (`0 sync pauses`), `DEEP` (`3 sync pauses` + mandatory `L4 AVDH` gate), and back to `STANDARD` (`1 sync pause` vs 41 legacy gates).
2. **Model Garden Multi-Model Toggle:**
   - Click **`Claude Sonnet 5.5 (global)`** -> probes `claude-sonnet-5-5` in `global` (displaying graceful fallback to `gemini-4-neon` if sandbox quota is disabled, zero downtime), then click **`Gemini 4 Neon / Carbon`**.
3. **Model Armor Live Policy Guard (`aidlc-policy-guard`):**
   - Click **`Test Model Armor PII/Injection Block`** -> live Vertex Model Armor blocks the SSN + prompt-injection payload, refuses the GCS write, increments L3 block count, and appends a red `BLOCKED` entry in **Live Model Armor Block Feed**.
   - Click **`Test Clean PRD Pass`** -> passes with verified SHA-256.
4. **Eval Sentinel Graduation (`SHADOW -> ASSIST -> ACT`):**
   - Select **`Spec Writer`** (`18` runs in `SHADOW`), `5 runs`, click **`Run Shadow Eval Batch`** -> watch the live NDJSON progress stepper + elapsed timer as **Gemini 3.8 Flash** scores runs into BigQuery `eval_scores` and promotes `Spec Writer` **`SHADOW -> ASSIST`** (`>=20` runs, `>=85%` agreement, `0` blocks).
   - Select **`Offer Modeler`** (`48` runs in `ASSIST`), `2 runs`, enter **`Jordan Rivera, VP Eng`** in `Exec / Eng Lead Sign-Off (ACT)`, and click **`Run Shadow Eval Batch`** -> graduates **`ASSIST -> ACT`** (`>=50` runs, `>=92%` no-rework, named exec sign-off).

---

## 6. Proof Moment 4 — UJ-4: Verify -> Build 2-Retry Circuit Breaker & Guardrail Watch P0 Hotfix

**Executive Narrative:** *"Two built-in safety nets protect both cloud spend and customer revenue: if automated tests fail during build, a two-try safety shutoff stops runaway AI repair loops and escalates cleanly to engineering leadership; and if checkout conversion ever drops in production, automated guardrails launch a linked emergency hotfix straight into build for 12.5-minute recovery with mandatory security re-verification."*

1. **Verify -> Build 2-Retry Circuit Breaker (`Stage 06 Verify`):**
   - In **SimpleTelecom Buyflow** (Tab 3), click **`Simulate Verify Fail`** in the top header -> badge turns red (**`Verify: FAIL`**, `/api/verify/check` returns `503 VERIFY_FAIL`).
   - In **Control Tower** (Tab 1) -> expand your workflow -> open **`06 Verify`**:
     - Click **`Simulate Verify Failure`** (#1 -> routes back to `05 Build`, `Retry 1/2`).
     - Click **`Simulate Verify Failure`** (#2 -> routes back to `05 Build`, `Retry 2/2`).
     - Click **`Simulate Verify Failure`** (#3 -> **Circuit Breaker Trips!** Workflow becomes `ESCALATED_HUMAN`, `06 Verify` marks `BLOCKED`, and Tier 3 gate **`P1.CB`** opens pre-filled for **`Jordan Rivera (VP Eng)`**).
   - In Buyflow (Tab 3), click **`Restore Verify PASS`** -> badge returns green (**`Verify: PASS`**), then in Control Tower approve **`P1.CB`** to recover cleanly!
2. **Guardrail Watch P0 Hotfix Fast-Track (`Stage 09 Operate`):**
   - Open **`09 Operate`**, check **`Spawn linked child WF-* hotfix row (preserve current row)`**, and click **`Simulate Guardrail Watch Breach (P0 Hotfix)`**.
   - **Live Visual Proof:** Mints a linked child `WF-*` hotfix workflow (`Parent: WF-...`), marks Stages `01`–`04` **`SKIPPED_P0`**, jumps straight to **`05 Build`** (`P0_HOTFIX`), flips L4 AVDH to **`RETEST_REQUIRED`**, and logs `p0_fasttrack=true` (`mttr_minutes=12.5`) to BigQuery `dora_metrics`.

---

## 7. Proof Moment 5 (2-Minute Executive Closeout) — 4-Layer Security, VDG Goldens & Q1 2027 MVP Readout

**Executive Narrative:** *"Adopting this does not require boiling the ocean. Organizations stand up a measurable production pilot in 6 to 8 weeks on a single high-impact customer journey—connecting all four team surfaces, four independent safety layers, human-locked pricing checks, and BigQuery quality tracking on serverless Google Cloud."*

1. Click **`L1–L4, VDG & Q1 MVP`** in the Control Tower toolbar (or click **Mini-Dashboard Card #4 `L1–L4 Security & Orders`**) to open the executive readout modal:
   - **Section 1 — Live 4-Layer Secured Agentic SDLC Posture (L1–L4):** Walk through **L1 Step 0 Harness** (guardrails, not a sandbox), **L2 Elephant-Goldfish Zero-Context PR Review**, **L3 CodeMender + Model Armor + IAM MCP + Direct Cloud Run IAP (`--iap` + ES256 JWT)**, and **L4 AVDH Pre-Prod Red Teaming**.
   - **Section 2 — VDG 5-Artifact Grounding & Golden Provenance Rule:** Show `15 / 15` pricing vectors pinned across `.sdd/source_twins/{intent.md,pricing_contract.md}` and `testdata/{input_golden.json,output_golden.json}`.
   - **Section 3 — 6-to-8 Week Q1 2027 Enterprise MVP Path:** Walk through **Weeks 1–2** (Foundation & InfoSec), **Weeks 3–4** (2-Loop SDD + VDG Pilot), **Weeks 5–6** (Right-Sized Tracks & CodeMender/AVDH), and **Weeks 7–8** (BigQuery Cycle-Time & DORA Executive Readout).
2. *(Optional Terminal Proof — VDG Golden Provenance & BigQuery Row Counts)*:
   ```bash
   cd /Users/scottmyelle/dev/aidlc && \
   PYTHONPATH="services/simpletelecom-buyflow" AIDLC_OFFLINE=true AIDLC_OFFLINE_DIR="$(mktemp -d)" \
     .venv/bin/pytest -v services/simpletelecom-buyflow/tests/test_vdg_golden.py
   ```

---

## 8. Post-Demo Cleanup (10 Seconds)

1. In **SimpleTelecom Buyflow** (`https://simpletelecom-buyflow-1076501109559.us-central1.run.app`), ensure the top badge reads **`Verify: PASS`** (click `Restore Verify PASS` if red).
2. In **Stage 00 Control Tower** (`https://control-tower-1076501109559.us-central1.run.app`), click **`Hard Reset`** -> type `HARD_RESET` -> click **`Execute Hard Reset`** to restore the pristine 4-instance SimpleTelecom baseline fleet.
