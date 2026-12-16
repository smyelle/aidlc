# simpletelecom-buyflow — Developer Scope of Work & Inner-Loop Runbook

SimpleTelecom Residential Fiber & Unlimited 5G Checkout Microservice (`Step 3: Configure & Confirm`), governed end-to-end on **Google Cloud's Gemini platform** across **Gemini for business** (**Gemini agent**), **Stage 00 Control Tower**, and **Google Antigravity**.

---

## 1. Service Ownership & Runtime Boundaries

- **Engineering Owner:** SimpleTelecom Digital Commerce Checkout Squad (`Devon Patel, Staff Engineer`)
- **Cloud Run Service:** `simpletelecom-buyflow` (`--iap --no-allow-unauthenticated` + in-container ES256 `X-Goog-IAP-JWT-Assertion` verification)
- **Shared Context, Spec Inbox & Live Watcher:** `.agents/plugins/aidlc-context-steward` (OIDC MCP bridge `aidlc-context-steward_mcp` to `aidlc-mcp-server`, interactive **Buyflow Spec Inbox** MCP App `ui://context-steward/inbox.html` + Auxiliary Pane sidecar `sidecar://aidlc-context-steward/buyflow_inbox/`, and 5-second Stage `02 Define` PRD watcher that automatically opens `Incoming Spec: WF-...` conversations in **Google Antigravity**)

- **Pinned Specification & Golden Contracts:**
  - `.sdd/source_twins/intent.md` — Funnel KPIs, WCAG 2.1 AA acceptance criteria, and Stage 09 Guardrail Watch thresholds
  - `.sdd/source_twins/pricing_contract.md` — Authoritative residential Fiber + 5G SKU catalog, stacking discount math, and 12-row truth table
  - `.sdd/source_twins/manifest.json` — Cryptographic SHA-256 digests linking local Source Twins to the upstream Stage `02 Define` PRD
  - `testdata/input_golden.json` & `testdata/output_golden.json` — 15 human-approved Verification-Driven Generation (VDG) pricing vectors

---

## 2. Developer Scope of Work for Incoming Buyflow Changes (Stages `04` -> `07`)

When Product Management originates a new Buyflow initiative in **Gemini for business** via **Gemini agent** (for example, `WF-YYYYMMDD-NNN` introducing a Q1 `-$30.00/mo`, 18-month Fiber + Unlimited 5G Loyalty Auto-Pay bundle promotion) and seals the Stage `02 Define` PRD through **Model Armor**, execute the four steps below inside **Google Antigravity**:

### Step 1 — Receive or Pull the Sealed Business Specification (`Buyflow Spec Inbox` + `/pull-play-spec`)
When Product seals a new Stage `02 Define` PRD in `Context Steward`, the `aidlc-context-steward/buyflow_inbox` background watcher automatically opens an **`Incoming Spec: WF-YYYYMMDD-NNN`** conversation in **Google Antigravity** (and highlights `NEW INCOMING` inside the **Buyflow Spec Inbox** Auxiliary Pane / MCP App). Invoke `/pull-play-spec` in the Agent pane before editing any code:
1. Resolves the newest active `WF-YYYYMMDD-NNN` workflow (or baseline `P1-BUYFLOW-001`) via `open_buyflow_inbox` / `list_workflow_instances`.
2. Calls `get_latest_artifact(play_id, artifact_type="prd")` and verifies `integrity_verified == true` against the 64-character Cloud Storage SHA-256 digest (failing closed on any byte mismatch).
3. Pins updated bounded contracts in `.sdd/source_twins/` (`intent.md`, `pricing_contract.md`, `manifest.json`) and updates Stage `05 Build` (`IN_PROGRESS`) live in Stage 00 Control Tower.

### Step 2 — Implement or Validate Buyflow Microservice Scope (`buyflow/`)
Review the pulled specification against the three governed subsystem boundaries below:

| Subsystem | Files in Scope | Developer Responsibility & Invariants |
| :--- | :--- | :--- |
| **A. Promotional Quote Engine & Canary Resolution** | `buyflow/pricing.py`, `buyflow/app.py` | Ensure `calculate_quote()` and `GET /api/release-context` honor governed per-workflow overrides (`promo_discount_usd`, `promo_term_months` from Firestore `runtime_config/active_release` or canary `?play_id=<WF_ID>`) while preserving base SKU rates (`fiber-300` `$49.99`, `fiber-500` `$69.99`, `fiber-1000` `$89.99`, `Unlimited 5G Mobile` `+$35.00`, Auto-Pay `-$10.00`). |
| **B. Storefront UX, WCAG 2.1 AA & Web Security** | `buyflow/static/index.html`, `buyflow.js`, `buyflow.css` | Render real-time itemized `POST /api/quote` breakdowns and verbatim `#eligibility-copy`. Maintain WCAG 2.1 AA (`:focus-visible`, `aria-live="polite"`, labeled controls) and strict `Content-Security-Policy: default-src 'self'` (zero `innerHTML`, `outerHTML`, `insertAdjacentHTML`, `document.write`, inline `<script>`/`<style>`, `style=`, or `on*=`). |
| **C. Masked Stage 09 Conversion Telemetry** | `buyflow/telemetry.py`, `buyflow/app.py` | Validate RFC-compliant customer details on `POST /api/checkout`, mask subscriber email (`a***@simpletelecom.com`) before persistence, append `09_OPERATE` rows to BigQuery `aidlc_telemetry.stage_events`, and publish `CONVERSION_TELEMETRY` to Cloud Pub/Sub `aidlc-stage-events`. |

### Step 3 — Verify 15/15 VDG Golden Provenance & Security Suite (`pytest`)
Run the deterministic offline test suite in an isolated temporary state directory so git-tracked files and live telemetry are never mutated:

```bash
PYTHONPATH="." AIDLC_OFFLINE=true AIDLC_OFFLINE_DIR="$(mktemp -d)" \
  pytest -v tests/
```

- **`tests/test_vdg_golden.py`**: Verifies SHA-256 digests on `.sdd/source_twins/` and `testdata/output_golden.json`, then asserts all 15 baseline pricing vectors (`12` `v2` + `3` `v1`) match `calculate_quote()` and `POST /api/quote` penny-for-penny.
- **Golden Provenance Rule:** Coding agents are strictly prohibited from modifying `testdata/output_golden.json` unless a baseline SKU/rate revision carries explicit human sign-off on `P1.3` and `P1.6`.
- **`tests/test_buyflow.py` & `tests/test_buyflow_adversarial.py`**: Verify dynamic workflow promo overrides (e.g., `-$30.00/mo` for `18` months -> `$74.99/mo` on `fiber-500` + `5G` + `Auto-Pay`), PII masking, strict CSP headers, Apache-2.0 headers, and `/api/verify/check` probe behavior.

### Step 4 — Zero-Context Maker-Checker Audit & Release Readiness (`/maker-checker-review`)
Invoke `/maker-checker-review` in **Google Antigravity** prior to Tier 3 sign-off or Stage `07 Release` promotion:
1. Spawns a clean, zero-context reviewer pass (**Gemini 4 Neon**) inspecting *only* `.sdd/source_twins/`, `testdata/output_golden.json`, `git diff`, and `pytest` output (never reusing builder chat history).
2. On `PASS`, updates Stage `06 Verify` (`15/15` VDG vectors, `PASSED`) and publishes a Model Armor-scanned `review_verdict` artifact to `Context Steward`.
3. Once both Product Leadership (`P1.6_PM`) and Staff Architecture (`P1.6_ARCH`) approve the Tier 3 dual lock in Stage 00 Control Tower, Stage `07 Release` promotes the change ticket (`CHG-YYYY-NNNN`) atomically to live traffic (`/?play_id=<WF_ID>` for pre-cutover canary verification).

---

## 3. Emergency Production Incident Fast-Track (`/p0-hotfix-fasttrack`)

If Stage `09 Operate` Guardrail Watch flags a `>15.0%` checkout conversion drop or `GET /api/verify/check` returns `HTTP 503 VERIFY_FAIL`:
1. Run `/p0-hotfix-fasttrack` in **Google Antigravity** to invoke `trigger_backloop_or_p0(mode="P0_HOTFIX", spawn_child_workflow=true)`, marking Stages `01`–`04` `SKIPPED_P0` and routing directly to Stage `05 Build`.
2. Apply the minimal surgical fix in `buyflow/`, run the isolated `pytest -v tests/` suite above (never bypassing CSP, PII masking, or VDG checks), verify `/api/verify/check` returns `200 VERIFY_PASS`, and publish the `p0_postmortem` audit summary to `Context Steward`.
