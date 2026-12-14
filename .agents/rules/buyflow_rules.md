# SimpleTelecom Buyflow Governance Rules (Google Antigravity)

These repository-native rules govern all **Google Antigravity** agentic development, verification, and release actions touching `services/simpletelecom-buyflow/**`.

## 1. Context Steward Spec-First Mandate & `.sdd/` Source Twins
- Before modifying pricing logic, promo eligibility copy, telemetry emitters, or checkout UI in `services/simpletelecom-buyflow`, ALWAYS pull the canonical Markdown specification from `aidlc-mcp-server` via `get_latest_artifact(play_id="P1-BUYFLOW-001", artifact_type="prd")` and verify SHA-256 pins in `.sdd/source_twins/manifest.json` (`intent.md`, `pricing_contract.md`).
- Verify `integrity_verified == true` and record the returned `artifact_uri`, `gcs_generation`, and `sha256` in PR/review notes. Never retype or paraphrase regulated commercial eligibility copy from memory.
- **VDG Golden Provenance Rule:** Never silently overwrite `services/simpletelecom-buyflow/testdata/output_golden.json` in agent loops. Every change must pass `services/simpletelecom-buyflow/tests/test_vdg_golden.py` against committed goldens unless explicitly approved by a human reviewer.

## 2. Elephant-Goldfish Maker-Checker Separation & Blast-Radius Gates
- Every Buyflow change MUST pass an independent **Elephant-Goldfish** zero-context review (`maker-checker-review` skill auditing strictly against `.sdd/source_twins/`, VDG goldens, and `git diff` without reusing builder chat context) before deploying to Cloud Run or requesting gate approval.
- Respect Tier 1 / Tier 2 / Tier 3 blast-radius gates via `request_gate_approval`:
  - Tier 1 (`LOW`): Auto-passed with audit trail.
  - Tier 2 (`MEDIUM`, e.g., `P1.3`): Async SLA review.
  - Tier 3 (`HIGH`, e.g., `P1.6` split `P1.6_PM` + `P1.6_ARCH`, `P1.9`, `P1.CB`): Synchronous hard pause requiring full sign-off.
- Respect the Verify-to-Build 2-retry circuit breaker: if `GET /api/verify/check` or `pytest` fails 3 times, stop automated retries and escalate via `trigger_backloop_or_p0(play_id="P1-BUYFLOW-001", mode="VERIFY_FAIL", reason=...)`.

## 3. Secure Web Coding & Cloud Run IAM Controls
- Deploy `simpletelecom-buyflow` strictly with `--no-allow-unauthenticated` and least-privilege service account `aidlc-buyflow-sa@aidlc-517320.iam.gserviceaccount.com`.
- Enforce strict HTTP security headers on every response:
  - `Content-Security-Policy: default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; connect-src 'self'; font-src 'self'; frame-ancestors 'none'; base-uri 'self'; form-action 'self'`
  - `X-Frame-Options: DENY`
  - `X-Content-Type-Options: nosniff`
  - `Referrer-Policy: no-referrer`
- **Zero Unsafe DOM APIs:** Never use `innerHTML`, `outerHTML`, `insertAdjacentHTML`, `document.write`, inline `<script>`, inline `<style>`, `on*` event attributes, or inline `style="..."` attributes in HTML or JS. Use external `/static/*.js` and `/static/*.css` with `document.createElement`, `textContent`, `replaceChildren`, and system font stacks only.
- **Zero Hardcoded Secrets & Parameterized SQL:** Use Application Default Credentials (ADC) and environment variables only. All BigQuery `SELECT` queries MUST use `bigquery.QueryJobConfig` with `ScalarQueryParameter`; all `insert_rows_json()` calls MUST inspect returned error lists and raise on failure.
- Mask customer email addresses before writing to BigQuery `details_json` or application logs.

## 4. Compliance, License Headers, Models & Synthetic Data
- **Apache-2.0 License Header:** Every `.py`, `.sh`, `.sql`, `.js`, and `.ts` file MUST begin with the standard `Copyright 2026 Google LLC` Apache-2.0 header.
- **Dec 2026 GA/LTS Models Only:** Route workloads only to approved **Gemini platform** / **Model Garden** models (`gemini-4-carbon`, `gemini-4-neon`, `gemini-4-hydrogen`, `gemini-3.8-flash`, `gemini-3.5-flash-lite`, `gemini-embedding-001`, and `claude-sonnet-5-5` in `region="global"` with graceful fallback to `gemini-4-neon`). Never reference deprecated models.
- **Official Gemini Brand Unification Naming Only:** Use **Gemini platform**, **Gemini for business**, **Gemini agent**, **Google Antigravity**, **Agent Development Kit (ADK)**, **Agentic Data Cloud**, **Agentic Threat Defense**, **Quality Flywheel**, and **Model Armor**.
- **100% Synthetic Data:** Use strictly `SimpleTelecom` (`simpletelecom.com`, `P1-BUYFLOW-001`) synthetic data. Never include real customer names, internal hostnames, or non-synthetic PII.
- **Isolated Test State:** Always run `pytest` with `AIDLC_OFFLINE=true` and an isolated `AIDLC_OFFLINE_DIR="$(mktemp -d)"` so live Google Cloud telemetry and git-tracked files are never mutated during unit tests.
