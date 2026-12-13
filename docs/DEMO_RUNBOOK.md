# Live Demo Runbook: 3-Demo AI-DLC Reference Architecture on Google Cloud

**Project:** `aidlc-517320` (Project Number: `1076501109559`, Region: `us-central1`, Vertex AI Model Location: `global`)  
**Play Anchor:** `P1-BUYFLOW-001` — *SimpleTelecom Internet + Mobile Bundle Auto-Pay Promo* (`simpletelecom.com`, Buyflow Step 3 Checkout)  
**Google Cloud Stack:** **Gemini Platform** (**Gemini Enterprise** / **Gemini for business**, universal **Gemini Agent**, **Google Antigravity**, **Model Garden**, **Model Armor**, **Quality Flywheel**, and **Agentic Data Cloud**: Cloud Run, Cloud Pub/Sub, Firestore, Versioned GCS `Context Steward`, and BigQuery `aidlc_telemetry`)  
**Estimated Live Demo Runtime:** 17–22 minutes (all 4 live proof moments + 2-minute v2 Security/VDG/Q1 2027 MVP readout beat + Q&A)

---

## 1. Live Deployed Cloud Run Inventory

All three Cloud Run services are deployed with `--no-allow-unauthenticated` (strict IAM authentication; zero public ingress). Interactive browser sessions authenticate over local loopback ports via `gcloud run services proxy`.

| Service | Role / Surface | Deployed IAM-Authenticated Cloud Run URL | Local Demo Proxy URL |
| :--- | :--- | :--- | :--- |
| **`aidlc-mcp-server`** | Shared FastMCP Streamable HTTP Server (9 tools + Model Armor + Model Garden + Release Promotion) | `https://aidlc-mcp-server-1076501109559.us-central1.run.app` *(MCP endpoint: `/mcp`)* | *(Invoked via IAM OIDC by Control Tower, Buyflow & Google Antigravity)* |
| **`aidlc-mcp-sobi`** | Agent-Identity Auth-Manager MCP Endpoint for Gemini Enterprise (Sobi) | `https://aidlc-mcp-sobi-1076501109559.us-central1.run.app` *(fail-closed Secret Manager token auth)* | *(Bound via Agent Registry `aidlc-mcp-sobi-binding`)* |
| **`control-tower`** | **Demo 1:** Stage 00 Control Tower v3 (`<=33vh` SVG Fleet Mini-Dashboard + Streaming Workflow Table + 10 Stage Accordions) | `https://control-tower-66ssbqkdfq-uc.a.run.app` *(deterministic alias: `https://control-tower-1076501109559.us-central1.run.app`)* | `http://127.0.0.1:8081` |
| **`simpletelecom-buyflow`** | **Demo 3:** Target SimpleTelecom Buyflow v2 Checkout Microservice (`active_release` + `?play_id=` canary routing) | `https://simpletelecom-buyflow-1076501109559.us-central1.run.app` | `http://127.0.0.1:8082` |

---

## 2. Pre-Demo Checklist (5 Minutes Before Presenting)

### 2.1 Verify Active `gcloud` Auth & Project

```bash
gcloud config set project aidlc-517320
gcloud auth list --filter=status:ACTIVE --format="value(account)"
```

Expected active account: `admin@scottmyelle.altostrat.com` (with `roles/run.invoker` on all 3 services).

### 2.2 Start IAM-Authenticated Local Browser Proxies (Two Terminals)

Because all 3 Cloud Run services enforce `--no-allow-unauthenticated`, launch `gcloud run services proxy` in two dedicated terminals so Chrome and SSE `EventSource` streams authenticate transparently over loopback:

**Terminal 1 — Stage 00 Control Tower (`http://127.0.0.1:8081`):**
```bash
gcloud run services proxy control-tower \
  --project=aidlc-517320 \
  --region=us-central1 \
  --port=8081
```

**Terminal 2 — SimpleTelecom Buyflow (`http://127.0.0.1:8082`):**
```bash
gcloud run services proxy simpletelecom-buyflow \
  --project=aidlc-517320 \
  --region=us-central1 \
  --port=8082
```

### 2.3 Verify Live Health Checks (HTTP 200)

In Terminal 3, verify both local proxies and the live IAM-authenticated MCP server return HTTP `200`:

```bash
# Control Tower via loopback proxy
curl -sf http://127.0.0.1:8081/health | python3 -m json.tool

# SimpleTelecom Buyflow via loopback proxy (confirm version: "v2", verify_fail_mode: false)
curl -sf http://127.0.0.1:8082/health | python3 -m json.tool

# Shared MCP Server via IAM identity token
ID_TOKEN="$(gcloud auth print-identity-token)"
curl -sf -H "Authorization: Bearer ${ID_TOKEN}" \
  https://aidlc-mcp-server-1076501109559.us-central1.run.app/health | python3 -m json.tool
```

### 2.4 Seed Baseline Fleet vs. Clean-Slate Hard Reset

Control Tower v3 separates non-destructive seeding from clean-slate wipes:
- **`Seed Fleet` (Top Bar — Non-Destructive Default):** Ensures the 4 canonical SimpleTelecom historical/active workflows (`P1-BUYFLOW-001`, `WF-20261204-003` P0 Hotfix, `WF-20261129-002` Halted Tier-3 Margin Breach, `WF-20261118-001` Superseded Baseline v1) and 3 Stage `01 Discover` source docs exist **without** deleting newly created `WF-*` workflow submissions.
- **`Hard Reset` (Confirmation Modal — Clean Slate):** Opens a `<dialog>` requiring `HARD_RESET` confirmation to clear transient custom `WF-*` Firestore docs back to the exact 4-instance baseline (never running BigQuery `DELETE` DML).
- **CLI Equivalent:**
  ```bash
  cd /Users/scottmyelle/dev/aidlc
  PYTHONPATH="services/control-tower" .venv/bin/python infra/03_seed_demo_state.py
  ```

### 2.5 Arrange Browser Windows & Network Resilience Toggle

- **Window 1 (Left):** `http://127.0.0.1:8081` — **Stage 00 Control Tower** (verify top bar displays `P1-BUYFLOW-001`, `ACTIVE`, `gemini-4-neon`, and `SSE: Connected`, with `Offline Demo Fallback` **unchecked**).
- **Window 2 (Right, Tab 1):** **Gemini Enterprise** workspace app (`https://business.gemini.google/home/cid/79efe5aa-8c37-46d8-9ae2-70a39ee2b0d9` — `global-gemini-enterprise`, licensed via `internal_gemini_ent_plus`, grounded on `simpletelecom-play1-knowledge` + `aidlc-mcp-server-collection_mcp_data`).
- **Window 3 (Right, Tab 2):** `http://127.0.0.1:8082` — **SimpleTelecom Buyflow v2** checkout UI.
- **Window 4 (Optional IDE):** **Google Antigravity** workspace open to `/Users/scottmyelle/dev/aidlc`.
- **Conference Wi-Fi Fallback (`UJ-6`):** If conference Wi-Fi drops mid-demo, toggle the discreet **`Offline Demo Fallback`** switch in the Control Tower top bar. All UI controls and SSE updates immediately switch to isolated per-session local offline state without crashing or mutating live GCP data; toggle it back off once connectivity returns.

---

## 3. Proof Moment 1 — UJ-1 & UJ-5: Zero-Retype Cross-Surface Handoff (Gemini Enterprise -> Google Antigravity -> Buyflow -> Control Tower)

**Executive Narrative:** *"Business stakeholders in Gemini Enterprise and engineers in Google Antigravity never copy-paste specs across chat windows. Every artifact flows through one governed MCP server, gets scanned by Model Armor, lands as cryptographically hashed Markdown in GCS Context Steward, and drives real-time visibility in Stage 00 Control Tower."*

### Step 1.1 — Business Surface (Demo 2: Gemini Enterprise -> Persistent `WF-YYYYMMDD-NNN` Instance)
1. In **Gemini Enterprise** (`https://business.gemini.google/home/cid/79efe5aa-8c37-46d8-9ae2-70a39ee2b0d9`), paste **Live Demo Prompt 1** from `docs/GEMINI_ENTERPRISE_SETUP.md` §6.2 to:
   - Call `create_workflow_instance(title="SimpleTelecom Q1 Internet + Mobile Auto-Pay Promo", originator_name="Maya Chen", track="STANDARD", promo_discount_usd=25.0, promo_term_months=24)` -> mints a brand-new `WF-YYYYMMDD-NNN` row and automatically seeds the 3 Stage `01 Discover` telemetry docs onto that workflow.
   - Read the 3 Stage `01 Discover` source docs via `get_latest_artifact`, synthesize the grounded PRD, call `publish_artifact(..., stage="02_DEFINE", artifact_type="prd")`, and call `request_gate_approval(..., gate_code="P1.3", blast_radius="MEDIUM")`.
2. **Live Visual Proof (Control Tower v3 — `http://127.0.0.1:8081`):**
   - Without refreshing the page, the new `WF-YYYYMMDD-NNN` workflow row streams directly into **Row #1 (newest-first)** of the full-width Workflow Instances Table, and the top `<= 33vh` SVG Pipeline Donut increments live.
   - Click the `WF-...` row to expand its **10-Stage Status Tile Strip** and **10 individual Stage Accordions (`01 Discover` -> `10 Learn`)**; open **`02 Define`** to inspect the live rendered Markdown PRD, GCS URI, and 64-char SHA-256 hash alongside `P1.3` gate controls.
   - Promote the workflow in Stage **`07 Release`** with a valid `CHG-2026-4410` ticket once Tier 3 dual sign-off (`P1.6_PM` + `P1.6_ARCH` in Stage `04 Architect`) is approved, then click **`Open Buyflow for this Instance`** (`/?play_id=WF-...`) and watch customer checkout orders stream live into Stage **`09 Operate`** of that exact workflow row!

*(CLI Backup if Demo 2 Console setup is skipped during a shorter talk track: invoke `publish_artifact` via IAM-authenticated `curl` against `https://aidlc-mcp-server-1076501109559.us-central1.run.app/api/tools/publish_artifact` to trigger the exact same live GCS + BigQuery + Pub/Sub -> Control Tower SSE cascade.)*

### Step 1.2 — Developer Surface (Demo 3: Google Antigravity — `.sdd/` Source Twins, Elephant-Goldfish & VDG)
1. In **Google Antigravity** (open on `/Users/scottmyelle/dev/aidlc`), run the repo-native skill `/pull-play-spec`.
2. Point out that Antigravity calls `get_latest_artifact(play_id="P1-BUYFLOW-001", artifact_type="prd")` on the **exact same `aidlc-mcp-server`**, recomputes SHA-256 (`integrity_verified: true`), and pins the bounded Markdown **Source Twins** under `.sdd/source_twins/` (`intent.md`, `pricing_contract.md`, `manifest.json`) so commercial rules never rot in ephemeral chat context.
3. Highlight **Elephant-Goldfish** maker-checker separation in `.agents/rules/buyflow_rules.md` and `.agents/skills/maker-checker-review/SKILL.md`: the **Goldfish** reviewer runs in a zero-context session auditing strictly against `.sdd/source_twins/`, `testdata/output_golden.json`, and `git diff` — never relying on the builder's own conversation history.

### Step 1.3 — Live Target App Checkout & Telemetry (`UJ-5`)
1. Switch to **SimpleTelecom Buyflow v2** (`http://127.0.0.1:8082`).
2. Select **`Fiber 500 Mbps` (`$69.99/mo`)**, check **`Add Unlimited 5G Mobile Line (+$35.00/mo)`**, and check **`Enroll in Auto-Pay`**.
3. **Live Visual Proof:**
   - The real-time `POST /api/quote` summary updates immediately:
     - Subtotal: `$104.99/mo`
     - Auto-Pay Discount: `-$10.00/mo`
     - Bundle Auto-Pay Bonus: `-$15.00/mo`
     - Total Savings: **`-$25.00/mo`**
     - Estimated Monthly Total: **`$79.99/mo`**
   - Exact legal eligibility copy appears: *"Eligible for SimpleTelecom Internet + Mobile Bundle Auto-Pay Promo: Save $25.00/mo ($10 Auto-Pay + $15 Bundle bonus) for 24 months with active broadband + Unlimited 5G Mobile line enrolled in Auto-Pay."*
4. Enter synthetic customer details (e.g., `Alex Rivera`, `alex.rivera@simpletelecom.com`) and submit checkout.
5. **Live Visual Proof:**
   - Confirmation card displays the generated `ST-...` Order ID and confirms `CONVERSION_TELEMETRY` emitted.
   - Open `http://127.0.0.1:8082/api/telemetry` (or show the telemetry counter) and glance back at **Control Tower** to see the `CONVERSION_TELEMETRY` (`09_OPERATE`) event arrive live over Pub/Sub -> SSE and persist to BigQuery `aidlc_telemetry.stage_events`.

---

## 4. Proof Moment 2 — UJ-2: Tier 1 / 2 / 3 Blast-Radius Governance Gates

**Executive Narrative:** *"Autonomy scales with blast radius. Low-risk design checks auto-pass with full auditability; medium-risk scope gates use async SLAs; high-risk architecture and commercial blast-radius gates enforce a hard pause requiring split dual sign-off from both Product and Staff Engineering."*

All actions below run live inside **Stage 00 Control Tower** (`http://127.0.0.1:8081`) -> **Tier 1 / 2 / 3 Blast-Radius Gate Queue**:

1. **Tier 1 (`LOW` Blast Radius — `P1.5`):**
   - Point out **`P1.5`** already marked **`AUTO_PASSED`** (`AUTO_GOVERNANCE`, `wait_seconds=0`) with full audit record in BigQuery `aidlc_telemetry.gate_decisions`.
2. **Tier 2 (`MEDIUM` Blast Radius — `P1.3` Async SLA):**
   - Enter an approver name (e.g., `Maya Chen, Product Lead`) and note (`Approved Play 1 $25/mo Bundle Auto-Pay promo scope`).
   - Click **`Approve`** on **`P1.3`**.
   - **Live Visual Proof:** `P1.3` flips immediately to **`APPROVED`** via live SSE, logging a `gate_decisions` row in BigQuery while keeping play execution unblocked.
3. **Tier 3 (`HIGH` Blast Radius — Split Dual Sign-Off `P1.6_PM` + `P1.6_ARCH`):**
   - Point out the header badge **`P1.6 Dual Lock: 0/2 Approved`** in the Gate Queue (immediately after `Reset Demo State`, play status starts at **`ACTIVE`** so upstream Stage `02 Define` flows freely; the play enters **`PAUSED_GATE`** once `P1.6` is newly requested via `request_gate_approval` or when the first partial sign-off is submitted).
   - **First Approval (`P1.6_PM`):** Approve **`P1.6_PM`** as `Maya Chen, PM Lead`.
     - **Live Visual Proof:** Lock badge advances to **`P1.6 Dual Lock: 1/2 Approved — Still Paused`** and play status enters/remains **`PAUSED_GATE`** — a single persona cannot unilaterally bypass a Tier 3 high-blast-radius gate!
   - **Second Approval (`P1.6_ARCH`):** Update Approver Identity to `Devon Patel, Staff Architect` and approve **`P1.6_ARCH`**.
     - **Live Visual Proof:** Lock badge transitions to **`2/2 Released`**, Pub/Sub emits `GATE_PAIR_RELEASED`, and Play status flips live to **`ACTIVE`**.
   - *(Optional Rejection Demonstration: If an audience member asks what happens on rejection, reset or reject a Tier 3 gate with rationale -> play status immediately transitions to **`HALTED_GATE`**, recording rationale in Firestore and BigQuery, and stays `HALTED_GATE` even if a sibling gate is later approved.)*

---

## 5. Proof Moment 3 — UJ-3: Eval Sentinel (`SHADOW -> ASSIST -> ACT`), Model Garden Toggle & Model Armor Defense

**Executive Narrative:** *"Agents earn autonomy strictly through empirical metrics logged to BigQuery — never vibes. Enterprises also keep full multi-model choice across Gemini 4 and Claude Sonnet 5.5, all behind one unified Model Armor Policy Gateway."*

### Step 3.1 — Eval Sentinel Graduation with Streaming Progress Stepper
1. In the **Eval Sentinel (`SHADOW -> ASSIST -> ACT`)** panel on `http://127.0.0.1:8081`:
   - Point out **`Spec Writer`** starts at **`SHADOW` (`18 runs`, `86.2%` agreement, `0` critical policy blocks)** — below the 20-run graduation threshold (`>=20` runs, `>=85.0%` agreement, `0` critical blocks).
   - Select **`Spec Writer`**, **`Batch Runs: 5 runs`**, and click **`Run Shadow Eval Batch`**.
   - **Live Visual Proof:**
     - The **streaming NDJSON progress stepper** and live **elapsed timer (`0.0s`...)** animate step-by-step as **Gemini 3.8 Flash** (`gemini-3.8-flash`) evaluates each trajectory run and writes to BigQuery `aidlc_telemetry.eval_scores`.
     - Upon crossing `20+` runs with `>=85%` agreement and `0` blocks, **`Spec Writer`** automatically promotes **`SHADOW -> ASSIST`** (`promoted_by: EVAL_SENTINEL`) and never skips directly to `ACT`.
2. Demonstrate **`ASSIST -> ACT` Exec/Eng Lead Gate**:
   - Point out **`Offer Modeler`** starts at **`ASSIST` (`48 runs`, `93.75%` no-rework, `0` critical blocks)** — threshold for `ACT` is `>=50` runs, `>=92.0%` no-rework, `0` blocks, **plus named Exec/Eng Lead sign-off**.
   - Leave `Exec / Eng Lead Sign-Off` blank and note that promotion to `ACT` remains blocked without named executive accountability.
   - Enter **`Jordan Rivera, VP Eng`** in **`Exec / Eng Lead Sign-Off (ASSIST -> ACT)`**, select **`Offer Modeler`**, **`Batch Runs: 2 runs`**, and click **`Run Shadow Eval Batch`**.
   - **Live Visual Proof:** `Offer Modeler` reaches `50` runs (`>=92%` no-rework, `0` blocks) and graduates live **`ASSIST -> ACT`** (`promoted_by: Jordan Rivera, VP Eng`).

### Step 3.2 — Model Garden Multi-Model Toggle (Gemini 4 <-> Claude Sonnet 5.5)
1. In the **Model Garden & Model Armor Defense** panel:
   - Show default component routing: **Gemini 4 Carbon** (`gemini-4-carbon`) for Stage 00 orchestration, **Gemini 4 Neon** (`gemini-4-neon`) for coding/specs, **Gemini 4 Hydrogen** (`gemini-4-hydrogen`) for fast tool execution, **Gemini 3.8 Flash** (`gemini-3.8-flash`) for evals, and **Gemini 3.5 Flash-Lite** (`gemini-3.5-flash-lite`) for routing.
   - Click **`Claude Sonnet 5.5 (global)`**.
   - **Live Visual Proof:** `aidlc-mcp-server` probes `claude-sonnet-5-5` in `region="global"`. If Anthropic quota/entitlement is enabled, the active model switches to `claude-sonnet-5-5`; if quota is not yet enabled on the Argolis sandbox, the router gracefully falls back to **`gemini-4-neon`**, displays the **`Fallback Active`** badge with the exact reason, and logs `MODEL_TOGGLED` to Pub/Sub/SSE with zero downtime.
   - Click **`Gemini 4 Neon / Carbon`** to toggle cleanly back to primary Gemini 4 routing.

### Step 3.3 — Model Armor Live Policy Defense (`aidlc-policy-guard`)
1. In the **Model Armor Policy Guard** tester (same panel), point out the pre-loaded synthetic prompt-injection + synthetic PII payload targeting `aidlc-policy-guard`.
2. Click **`Test Model Armor PII/Injection Block`**.
3. **Live Visual Proof:**
   - Live Vertex **Model Armor** (`us-central1/templates/aidlc-policy-guard`) returns `MATCH_FOUND`.
   - `aidlc-mcp-server` **refuses the GCS write**, persists `policy_status = "BLOCKED_MODEL_ARMOR"` in BigQuery `aidlc_telemetry.stage_events` and Firestore `model_armor_blocks`, and publishes `MODEL_ARMOR_BLOCKED`.
   - Within ~1 second, the red block entry with matched filter tags appears live in the **Live Model Armor Block Feed**!
4. Click **`Test Clean PRD Pass`** immediately afterward to show clean `SimpleTelecom` artifacts sail through with `policy_status = "PASS"` and a verified SHA-256.

---

## 6. Proof Moment 4 — UJ-4: Verify -> Build 2-Retry Circuit Breaker & Guardrail Watch P0 Hotfix Fast-Track

**Executive Narrative:** *"Autonomous self-healing must never spiral into infinite token loops, and production incidents must never wait behind 4 stages of discovery paperwork."*

### Step 4.1 — Verify -> Build 2-Retry Circuit Breaker (`VERIFY_FAIL`)
1. *(Optional Buyflow Toggle)* Demonstrate the live target microservice verification probe on `http://127.0.0.1:8082`:
   ```bash
   # Enable simulated promo calculation regression on simpletelecom-buyflow
   curl -sf -X POST http://127.0.0.1:8082/api/verify/toggle-failure \
     -H "Content-Type: application/json" \
     -d '{"enabled": true}' | python3 -m json.tool

   # Verify probe returns HTTP 503 VERIFY_FAIL
   curl -i http://127.0.0.1:8082/api/verify/check
   ```
2. In **Stage 00 Control Tower** (`http://127.0.0.1:8081`) -> **Back-Loop Circuit Breaker & Guardrail Watch**:
   - **Click #1 (`Simulate Verify Failure (Retry)`):** Badge moves `Retry 0/2 -> Retry 1/2`; play automatically routes back to Stage **`05 Build`** (`status: ACTIVE`).
   - **Click #2 (`Simulate Verify Failure (Retry)`):** Badge moves `Retry 1/2 -> Retry 2/2`; play routes back to Stage **`05 Build`** one final time.
   - **Click #3 (`Simulate Verify Failure (Retry)`):** **Circuit Breaker Trips!**
     - **Live Visual Proof:** Badge shows **`CIRCUIT BREAKER OPEN`**, Play status switches to **`ESCALATED_HUMAN`**, Stage **`06 Verify`** shows **`BLOCKED`**, and a new Tier 3 human escalation gate (**`P1.CB`**, `ENG_LEAD`) automatically appears in the Gate Queue.
3. Restore `simpletelecom-buyflow` verification health (if toggled in step 1):
   ```bash
   curl -sf -X POST http://127.0.0.1:8082/api/verify/toggle-failure \
     -H "Content-Type: application/json" \
     -d '{"enabled": false}' | python3 -m json.tool
   ```
   Approve **`P1.CB`** in the Control Tower Gate Queue to show human-in-the-loop circuit breaker recovery (`circuit_breaker_open = false`, `Retry 0/2`, `ACTIVE`).

### Step 4.2 — Guardrail Watch P0 Hotfix Fast-Track (`P0_HOTFIX`)
1. Click **`Simulate Guardrail Watch Breach (P0 Hotfix)`** in the Control Tower panel (simulating a `>15%` checkout conversion drop detected in Stage `09 Operate`).
2. **Live Visual Proof:**
   - Stages **`01 Discover`** through **`04 Architect`** are explicitly marked **`SKIPPED_P0`** (or retained if already `COMPLETED`).
   - Play jumps immediately to Stage **`05 Build`** with status **`P0_HOTFIX`** (`p0_fasttrack = true`).
   - Full post-hoc audit telemetry writes to Firestore `incidents`, BigQuery `aidlc_telemetry.dora_metrics` (`deploy_version="p0-hotfix"`, `p0_fasttrack=true`, `mttr_minutes=12.5`), BigQuery `stage_events`, and Pub/Sub `aidlc-incident-events`.
   - Reference `.agents/skills/p0-hotfix-fasttrack/SKILL.md` in **Google Antigravity** for the developer-side hotfix execution and post-hoc compliance review.

---

## 6B. Proof Moment 5 (2-Minute v2 Beat) — 4-Layer Secured Agentic SDLC, VDG Golden Provenance & Q1 2027 MVP Readout

**Executive Narrative:** *"Enterprises don't adopt agentic SDLC on hope—they adopt it with defense-in-depth across 4 security layers, deterministic Verification-Driven Generation (VDG) goldens that never drift silently, and a right-sized 6-to-8 week Q1 2027 MVP tied directly to cycle time, quality, and InfoSec sign-off."*

### Step 5.1 — Show the 4-Layer Security Posture Strip & Right-Sized Track Selector (`http://127.0.0.1:8081`)
1. Point to the **4-Layer Secured Agentic SDLC Posture** strip across the top of Stage 00 Control Tower:
   - **L1 Local Harness (Step 0):** Secret scan, `.gitignore` (`PLAN.md`/`.env`), pre-commit guardrails (*explicitly framed as guardrails, not a security sandbox*).
   - **L2 Agentic PR Review (Elephant-Goldfish):** Zero-context security & architecture audit against pinned `.sdd/source_twins/` + `git diff` + VDG Golden Provenance.
   - **L3 CI/CD & Runtime Defense:** **CodeMender** auto-remediation readiness + live **Model Armor** block counter (`aidlc-policy-guard`) + **IAM-Auth MCP** (`--no-allow-unauthenticated`).
   - **L4 Pre-Prod Red Teaming (AVDH):** **AVDH** (Agentic Vulnerability Discovery Harness) autonomous exploit simulation prior to Stage `07 Release` (automatically flips to **`RETEST_REQUIRED`** on P0 hotfix or circuit-breaker escalation, and **`MANDATORY_GATE`** on the `DEEP` track).
2. Click the **Right-Sized Track Selector** (`FAST` -> `DEEP` -> `STANDARD`) next to the 10-stage graph:
   - **`FAST` (`LOW`):** 1 automated Tier 1 gate, `0 sync pauses` (UI copy, docs, isolated bugfixes).
   - **`STANDARD` (`MEDIUM`):** 4 gates, `1 sync pause` (`P1.6` dual sign-off — Play 1 Buyflow features, replacing 41 legacy synchronous gates).
   - **`DEEP` (`HIGH`):** 7 gates, `3 sync pauses` + mandatory **L4 AVDH** red-team gate (core billing / regulated changes).

### Step 5.2 — Live VDG Golden Provenance Check (`tests/test_vdg_golden.py`)
Run the deterministic **VDG 5-Artifact Grounding** check in Terminal 3 (`intent.md`, `pricing_contract.md`, `input_golden.json`, `output_golden.json`, `test_vdg_golden.py`):

```bash
cd /Users/scottmyelle/dev/aidlc && \
PYTHONPATH="services/simpletelecom-buyflow" \
AIDLC_OFFLINE=true AIDLC_OFFLINE_DIR="$(mktemp -d)" \
  .venv/bin/pytest -v services/simpletelecom-buyflow/tests/test_vdg_golden.py
```

**Live Visual Proof:**
- Cryptographically confirms `.sdd/source_twins/manifest.json` SHA-256 hashes match on-disk `intent.md` and `pricing_contract.md`.
- Confirms `testdata/output_golden.json` provenance headers match exact pinned hashes with explicit human approval metadata (**Golden Provenance Rule** — agents cannot silently regenerate goldens to hide regressions).
- Verifies all 15 fixed pricing combinations (12 `v2` + 3 `v1`) match both `calculate_quote()` and HTTP `POST /api/quote` field-for-field.

### Step 5.3 — 6-to-8 Week Q1 2027 MVP Readout (Closeout Talking Points)
Close the demo by anchoring the concrete **Q1 2027 MVP** rollout plan (6–8 weeks, scoped to 1 high-value customer journey like Buyflow Step 3):
- **Weeks 1–2 (Foundation & InfoSec Sign-Off):** Enable **L1 Step 0** harness, IAM-authenticated **Agent Registry / MCP**, **Model Armor** policy template, and `aidlc_telemetry` BigQuery baseline (`SHADOW` mode).
- **Weeks 3–4 (2-Loop SDD + VDG Pilot):** Pin `.sdd/source_twins/` + VDG goldens for the target service, run **Elephant-Goldfish** zero-context PR reviews, and graduate `Spec Writer` / `Offer Modeler` from `SHADOW -> ASSIST` via empirical Eval Sentinel runs (`>=20` runs, `>=85%` agreement, `0` critical policy blocks).
- **Weeks 5–6 (Right-Sized Tracks & L3/L4 Hardening):** Enable `FAST` / `STANDARD` / `DEEP` tracks, wire **CodeMender** + **AVDH** pre-prod red teaming, and prove **Stage 09 Guardrail Watch** (`P0_HOTFIX` fast-track).
- **Weeks 7–8 (Executive Readout):** Present BigQuery-verified **idea-to-live-test cycle time** reduction, VDG golden regression catch rate, DORA metrics (`dora_metrics`), and formal **InfoSec L1–L4 sign-off** to authorize broader `ACT`-tier rollout.

---

## 7. Optional BigQuery Live Audit Queries (Executive Proof)

Run in Terminal 3 at any point to prove every demo click wrote real structured rows to `aidlc-517320:aidlc_telemetry`:

```bash
bq query --project_id=aidlc-517320 --use_legacy_sql=false '
SELECT "stage_events" AS tbl, COUNT(*) AS rows FROM `aidlc-517320.aidlc_telemetry.stage_events`
UNION ALL
SELECT "gate_decisions", COUNT(*) FROM `aidlc-517320.aidlc_telemetry.gate_decisions`
UNION ALL
SELECT "eval_scores", COUNT(*) FROM `aidlc-517320.aidlc_telemetry.eval_scores`
UNION ALL
SELECT "dora_metrics", COUNT(*) FROM `aidlc-517320.aidlc_telemetry.dora_metrics`;'
```

---

## 8. Post-Demo Cleanup

1. **Reset Demo State** so the environment is clean for the next session:
   - Click **`Reset Demo State`** in Control Tower (`http://127.0.0.1:8081`), OR run:
     ```bash
     cd /Users/scottmyelle/dev/aidlc
     PYTHONPATH="services/control-tower" .venv/bin/python infra/03_seed_demo_state.py
     ```
2. **Ensure Buyflow verify-failure toggle is OFF:**
   ```bash
   curl -sf -X POST http://127.0.0.1:8082/api/verify/toggle-failure \
     -H "Content-Type: application/json" \
     -d '{"enabled": false}' >/dev/null
   ```
3. **Terminate local `gcloud run services proxy` processes:**
   - Press `Ctrl+C` in Terminals 1 and 2, or verify no lingering proxy listeners remain on ports `8081`/`8082`:
     ```bash
     lsof -iTCP:8081,8082 -sTCP:LISTEN || echo "Ports 8081 and 8082 are clean."
     ```

---

## 9. Provisioned Gemini Enterprise / Gemini Agent (Sobi) Reference (Demo 2)

All Demo 2 backend resources are provisioned and verified live in `aidlc-517320` (`global`):

1. **Licensed Gemini Enterprise App:** `global-gemini-enterprise` (`PROVISION_INTENT_SOBI` complete, `experienceState: LEGACY_AND_SOBI`, 6 active Service Extension bindings, `admin@scottmyelle.altostrat.com` assigned to `internal_gemini_ent_plus`). Open at `https://business.gemini.google/home/cid/79efe5aa-8c37-46d8-9ae2-70a39ee2b0d9`.
2. **Play 1 Knowledge Grounding (`3/3` docs indexed & verified):** `simpletelecom-play1-knowledge` indexed from `gs://aidlc-517320-aidlc-artifacts/knowledge/play1/`.
3. **Agent Registry & Sobi Auth Manager MCP Gateway (`ACTIVE`, 6/6 tools verified `200 OK`):**
   - Primary IAM-authenticated `aidlc-mcp-server` (`--no-allow-unauthenticated`) serves Control Tower, Buyflow, and Google Antigravity.
   - Dedicated Sobi MCP endpoint `aidlc-mcp-sobi` (`https://aidlc-mcp-sobi-1076501109559.us-central1.run.app/mcp`) enforces fail-closed `401` Secret Manager token auth (`aidlc-sobi-mcp-token`) wired to **Agent Identity Auth Manager** (`aidlc-mcp-sobi-auth`, scoped to Sobi's SPIFFE `--workload-ids`) and **Agent Registry Binding** (`aidlc-mcp-sobi-binding`).
   - `Reset Demo State` (`control_tower/seed.py`) automatically seeds all 3 Stage `01 Discover` source docs (`q4_funnel_dropoff`, `autopay_commercial_brief`, `buyflow_a11y_ux_audit`) into Context Steward so Gemini Enterprise can fetch them directly via `get_latest_artifact` with zero file uploads.
4. **Live Verification Suite:** Run `.venv/bin/pytest -v tests/integration/test_gemini_enterprise_live.py` to verify Sobi bindings, RAG grounding, Agent Registry MCP registration, and IAM enforcement end-to-end.
