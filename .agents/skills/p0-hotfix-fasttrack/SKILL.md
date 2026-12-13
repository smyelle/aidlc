---
name: p0-hotfix-fasttrack
description: >
  Execute the Guardrail Watch P0 Hotfix Fast-Track workflow for SimpleTelecom
  Buyflow incidents: invoke trigger_backloop_or_p0(mode="P0_HOTFIX"), bypass
  Stages 01-04 directly to 05 Build with post-hoc audit, diagnose verify-check
  regressions, verify the fix with isolated pytest, and restore healthy Cloud Run
  serving. Trigger on: Guardrail Watch conversion drop alerts, HTTP 503 from
  /api/verify/check, running /p0-hotfix-fasttrack, or emergency production
  remediation. Do NOT trigger for: standard Play 1 feature changes (use
  pull-play-spec and maker-checker-review).
---

# Guardrail Watch P0 Hotfix Fast-Track

Use this **Google Antigravity** skill when **Guardrail Watch** (`09 Operate`) detects a critical checkout conversion drop or `GET /api/verify/check` returns HTTP `503 VERIFY_FAIL`.

## Workflow

1. **Declare P0 Fast-Track via `aidlc-mcp-server`**
   - Call MCP tool `trigger_backloop_or_p0` (set `spawn_child_workflow: true` when you want to mint a linked child `WF-YYYYMMDD-NNN` hotfix workflow row preserving the parent release row):
     ```json
     {
       "play_id": "P1-BUYFLOW-001",
       "mode": "P0_HOTFIX",
       "reason": "Guardrail Watch: SimpleTelecom Buyflow verify-check HTTP 503 regression",
       "spawn_child_workflow": true
     }
     ```
   - Confirm response returns `"status": "P0_FASTTRACK_ACTIVE"`, `"target_stage": "05_BUILD"`, `"p0_fasttrack": true`, and `"bypassed_stages": ["01_DISCOVER", "02_DEFINE", "03_DESIGN", "04_ARCHITECT"]`.
   - This automatically records post-hoc audit entries in Firestore (`incidents`), BigQuery (`dora_metrics` with `p0_fasttrack=true`, `stage_events`), and Pub/Sub (`aidlc-incident-events`), updating the **Stage 00 Control Tower** live via SSE.

2. **Triage & Reproduce Safely**
   - Inspect `GET /api/verify/status` and `GET /api/verify/check` on `simpletelecom-buyflow` (via IAM identity token or `gcloud run services proxy`).
   - Check if `BUYFLOW_FORCE_VERIFY_FAIL=true` or runtime toggle `verify_fail_mode` is active, or if a pricing/telemetry regression broke checkout.
   - Use **Gemini 4 Hydrogen** (`gemini-4-hydrogen`) for rapid root-cause triage and **Gemini 4 Neon** (`gemini-4-neon`) for surgical code remediation.

3. **Apply Surgical Fix & Verify Locally**
   - Apply the minimal remediation to `services/simpletelecom-buyflow/buyflow/`.
   - Run the full Buyflow test suite in isolated offline mode:
     ```bash
     cd /Users/scottmyelle/dev/aidlc && \
     PYTHONPATH="services/simpletelecom-buyflow" \
     AIDLC_OFFLINE=true AIDLC_OFFLINE_DIR="$(mktemp -d)" \
       .venv/bin/pytest --import-mode=importlib -v services/simpletelecom-buyflow/tests
     ```
   - Never skip security checks (strict CSP, zero `innerHTML`, Apache-2.0 headers, parameterized BigQuery SQL) during a P0 hotfix.

4. **Redeploy & Confirm Recovery**
   - Redeploy `simpletelecom-buyflow` to Cloud Run (`--no-allow-unauthenticated`, `BUYFLOW_FORCE_VERIFY_FAIL=false`, `BUYFLOW_VERSION=v2`) or reset runtime failure toggle via `POST /api/verify/toggle-failure {"enabled": false}`.
   - Verify `GET /api/verify/check` returns HTTP `200 {"status": "VERIFY_PASS"}` and `GET /health` reports `"verify_fail_mode": false`.

5. **Post-Hoc Audit Artifact**
   - Publish a concise incident post-hoc audit summary via `publish_artifact(play_id="P1-BUYFLOW-001", stage="09_OPERATE", artifact_type="p0_postmortem", ...)` so **Model Armor** validates the report and **Context Steward** archives it in GCS.
