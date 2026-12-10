---
name: maker-checker-review
description: >
  Run an independent Maker-Checker PR Review and Security Reviewer pass on
  services/simpletelecom-buyflow before Cloud Run deployment or Gate approval.
  Verifies pricing math, BigQuery schema contracts, strict CSP/XSS defenses,
  Apache-2.0 headers, Dec 2026 GA/LTS model compliance, and offline pytest
  pass rate. Trigger on: reviewing Buyflow changes prior to v2 deployment,
  running /maker-checker-review, validating PR/Security readiness before
  approve_gate or request_gate_approval. Do NOT trigger for: pulling specs
  (use pull-play-spec) or P0 outage triage (use p0-hotfix-fasttrack).
---

# Maker-Checker Review (Independent PR & Security Gate)

Enforce strict Maker-Checker separation in **Google Antigravity** (Stage `06 Verify` / `07 Release`) before promoting `simpletelecom-buyflow` to Cloud Run or advancing Stage 00 Control Tower gates.

## Recommended GA/LTS Model Routing
- **PR Review / Architectural Check:** **Gemini 4 Neon** (`gemini-4-neon`, `location="global"`) or **Claude Sonnet 5.5** (`claude-sonnet-5-5`, `region="global"`, automatic fallback to `gemini-4-neon`)
- **Fast Verification Checks:** **Gemini 4 Hydrogen** (`gemini-4-hydrogen`, `location="global"`)

## Independent Verification Checklist

1. **Deterministic Unit & Contract Test Suite (Isolated Offline State)**
   ```bash
   cd /Users/scottmyelle/dev/aidlc && \
   PYTHONPATH="services/simpletelecom-buyflow" \
   AIDLC_OFFLINE=true AIDLC_OFFLINE_DIR="$(mktemp -d)" \
     .venv/bin/pytest --import-mode=importlib -v services/simpletelecom-buyflow/tests
   ```
   - Confirm 100% pass rate covering:
     - Broadband-only, Auto-Pay-only (`-$10/mo`), Bundle-only (`$0`), and Bundle + Auto-Pay (`-$25/mo`, `AUTOPAY_BUNDLE_25`) across `fiber-300`, `fiber-500`, and `fiber-1000`.
     - `BUYFLOW_VERSION=v1` vs `v2` behavior and exact verbatim eligibility copy.
     - BigQuery `stage_events` schema alignment with `infra/02_bq_schema.sql` and `insert_rows_json()` error handling.
     - Toggleable verify-failure endpoint (`GET /api/verify/check` returning `200 VERIFY_PASS` vs `503 VERIFY_FAIL`).

2. **Security Reviewer Pass (Web, IAM & Data)**
   - **DOM & CSP Audit:** Confirm ZERO `innerHTML`, `outerHTML`, `insertAdjacentHTML`, `document.write`, inline `<script>`, `<style>`, `on*=` attributes, or `style=` attributes in `buyflow/static/*`.
   - **HTTP Headers:** Confirm `Content-Security-Policy`, `X-Frame-Options: DENY`, `X-Content-Type-Options: nosniff`, and `Referrer-Policy: no-referrer` on all routes.
   - **Data & SQL:** Confirm customer emails are masked before BigQuery `details_json` emission, BigQuery `SELECT` queries use `ScalarQueryParameter`, and zero secrets/API keys exist in source code.
   - **Cloud Run IAM:** Confirm deployment uses `--no-allow-unauthenticated` and `aidlc-buyflow-sa@aidlc-517320.iam.gserviceaccount.com`.

3. **Compliance & Naming Audit**
   - 100% `Copyright 2026 Google LLC` Apache-2.0 license headers on `.py` and `.js` files.
   - Zero deprecated models, zero non-official product names, and 100% synthetic `SimpleTelecom` data.

4. **Record Verdict & Gate Handoff**
   - **On PASS:** Record structured review verdict (`PASS`, test count, spec SHA-256) and proceed to `publish_artifact(play_id="P1-BUYFLOW-001", stage="06_VERIFY", artifact_type="review_verdict", ...)` or Cloud Run `BUYFLOW_VERSION=v2` deployment.
   - **On FAIL:** Do NOT deploy. Route back to `05 Build` via `trigger_backloop_or_p0(play_id="P1-BUYFLOW-001", mode="VERIFY_FAIL", reason=<concise defect summary>)` (capped at 2 retries before tripping the `P1.CB` circuit breaker).
