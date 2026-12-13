---
name: maker-checker-review
description: >
  Run an independent Elephant-Goldfish zero-context Maker-Checker PR Review and
  Security Reviewer pass on services/simpletelecom-buyflow before Cloud Run
  deployment or Gate approval. Audits strictly against pinned .sdd/source_twins/,
  VDG testdata/output_golden.json fixtures, and git diff—never reusing the
  builder's conversation context. Trigger on: reviewing Buyflow changes prior to
  v2 deployment, running /maker-checker-review, validating PR/Security readiness
  before approve_gate or request_gate_approval. Do NOT trigger for: pulling specs
  (use pull-play-spec) or P0 outage triage (use p0-hotfix-fasttrack).
---

# Maker-Checker Review (Elephant-Goldfish Zero-Context PR & Security Gate)

Enforce strict **Elephant-Goldfish Maker-Checker separation** (4-Layer Secured Agentic SDLC **Layer 2**) in **Google Antigravity** (Stage `06 Verify` / `07 Release`) before promoting `simpletelecom-buyflow` to Cloud Run or advancing Stage 00 Control Tower gates.

## Elephant-Goldfish Separation Protocol (Mandatory)
- **Elephant (Builder Agent):** Holds full exploratory history, intermediate debugging notes, and implementation context. The Elephant is **prohibited from self-approving** its own PR or regenerating VDG golden fixtures without human sign-off.
- **Goldfish (Zero-Context Reviewer Pass):** MUST execute in a **fresh, isolated subagent or clean review session** with **zero prior builder chat history** and zero builder self-reported summaries.
- **Exclusive Goldfish Inputs (Only 3 Allowed Sources):**
  1. Pinned Markdown **Source Twins**: `.sdd/source_twins/intent.md`, `.sdd/source_twins/pricing_contract.md`, and `.sdd/source_twins/manifest.json` (verify SHA-256 pins first).
  2. Committed **VDG Golden Fixtures**: `services/simpletelecom-buyflow/testdata/input_golden.json` and `output_golden.json` (plus `tests/test_vdg_golden.py`).
  3. Raw repository diff (`git diff main...HEAD` or staged diff) and live test execution output.

## Recommended GA/LTS Model Routing
- **Goldfish PR Review / Architectural Audit:** **Gemini 4 Neon** (`gemini-4-neon`, `location="global"`) or **Claude Sonnet 5.5** (`claude-sonnet-5-5`, `region="global"`, automatic fallback to `gemini-4-neon`)
- **Fast Verification & Golden Harness Checks:** **Gemini 4 Hydrogen** (`gemini-4-hydrogen`, `location="global"`)

## Zero-Context Independent Verification Checklist

1. **VDG Golden Provenance Rule & Deterministic Offline Test Suite**
   ```bash
   cd /Users/scottmyelle/dev/aidlc && \
   PYTHONPATH="services/simpletelecom-buyflow" \
   AIDLC_OFFLINE=true AIDLC_OFFLINE_DIR="$(mktemp -d)" \
     .venv/bin/pytest --import-mode=importlib -v services/simpletelecom-buyflow/tests
   ```
   - Confirm **`test_vdg_golden.py` passes 100%**:
     - `.sdd/source_twins/manifest.json` SHA-256 pins match on-disk `intent.md` and `pricing_contract.md`.
     - `testdata/output_golden.json` provenance header matches on-disk Source Twins + `input_golden.json` SHA-256 and carries explicit human approval metadata.
     - All 15 fixed golden cases (12 `v2` + 3 `v1`) match `calculate_quote()` and HTTP `POST /api/quote` field-for-field with zero drift.
     - **Reject immediately** if the diff modifies `testdata/output_golden.json` without an explicit human approval reference in the PR notes / Gate decision (`P1.3` / `P1.6`).
   - Confirm full unit & adversarial suite (`test_buyflow.py`, `test_buyflow_adversarial.py`) passes 100%, including BigQuery `stage_events` contract alignment and toggleable verify-failure (`GET /api/verify/check`).

2. **Security Reviewer Pass (4-Layer Secured Agentic SDLC Audit)**
   - **L1 Local Harness (Step 0 Guardrails):** Confirm `tests/test_compliance.py` passes (`PLAN.md` and `.env` untracked, zero hardcoded secrets/NDA terms, 100% Apache-2.0 headers). Remember local hooks are guardrails, not a security sandbox.
   - **L2 Web, DOM & CSP Audit:** Confirm ZERO `innerHTML`, `outerHTML`, `insertAdjacentHTML`, `document.write`, inline `<script>`, `<style>`, `on*=` attributes, or `style=` attributes in `buyflow/static/*`, plus strict `Content-Security-Policy`, `X-Frame-Options: DENY`, `X-Content-Type-Options: nosniff`, and `Referrer-Policy: no-referrer`.
   - **L3 Runtime, Data & IAM Defense:** Confirm customer emails are masked before BigQuery `details_json`, BigQuery `SELECT` queries use `ScalarQueryParameter`, Cloud Run deploys with `--no-allow-unauthenticated` and `aidlc-buyflow-sa@aidlc-517320.iam.gserviceaccount.com`, and **Model Armor** (`aidlc-policy-guard`) gates all artifact publications.
   - **L4 Pre-Prod Red Teaming (AVDH):** Flag whether the change requires **AVDH** (Agentic Vulnerability Discovery Harness) autonomous exploit simulation prior to Stage `07 Release` (mandatory for `DEEP` track, `P0_HOTFIX`, or post-circuit-breaker releases).

3. **Compliance & Official Naming Audit**
   - 100% `Copyright 2026 Google LLC` Apache-2.0 license headers on `.py`, `.sh`, `.sql`, `.js`, and `.ts` files.
   - Zero deprecated models, zero legacy/banned product names, and 100% synthetic `SimpleTelecom` (`simpletelecom.com`) data.

4. **Record Structured Goldfish Verdict & Stage 06 Config Handoff**
   - **On PASS:**
     1. Call `update_stage_config(play_id=<target_play_id>, stage="06_VERIFY", actor_name="Goldfish PR Reviewer", actor_role="Security & PR Reviewer", actor_surface="ANTIGRAVITY", config_updates={"vdg_golden_cases_passed": "15/15", "goldfish_review_status": "PASSED", "reviewer_session_id": "goldfish-zero-ctx"}, status_override="COMPLETED")`.
     2. Publish the structured zero-context verdict (`PASS`, test count, `.sdd/source_twins/manifest.json` SHA-256 pins, VDG golden status, L1-L4 audit summary) via `publish_artifact(play_id=<target_play_id>, stage="06_VERIFY", artifact_type="review_verdict", ...)` before Stage `07 Release` promotion (`CHG-YYYY-NNNN`).
   - **On FAIL:** Do NOT deploy. Route back to `05 Build` via `trigger_backloop_or_p0(play_id=<target_play_id>, mode="VERIFY_FAIL", reason=<exact defect with file:line and Source Twin / Golden citation>)` (capped at 2 retries before tripping the `P1.CB` circuit breaker).
