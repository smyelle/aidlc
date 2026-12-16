---
name: pull-play-spec
description: >
  Pull the canonical Play 1 Markdown specification from the shared aidlc-mcp-server
  Context Steward via get_latest_artifact, verify SHA-256 integrity, and summarize
  exact pricing, promo copy, and telemetry acceptance criteria for SimpleTelecom
  Buyflow development. Trigger on: starting a Buyflow feature task, running
  /pull-play-spec, syncing the latest Play 1 PRD from Gemini for business, or
  verifying artifact SHA-256 integrity before coding. Do NOT trigger for:
  independent security reviews (use maker-checker-review) or live P0 production
  outages (use p0-hotfix-fasttrack).
---

# Pull Play Spec (`Context Steward` Zero-Retype Handoff)

Use this **Google Antigravity** skill at Stage `04 Architect` / `05 Build` to pull the canonical Markdown specification published by **Gemini for business** / **Gemini agent** without retyping requirements.

## Workflow

1. **Resolve Target Workflow Instance & Artifact**
   - Inspect the live **Buyflow Spec Inbox** ([Buyflow Spec Inbox](sidecar://aidlc-context-steward/buyflow_inbox/) or MCP tool `open_buyflow_inbox`) or call `list_workflow_instances(limit=10)` on `aidlc-context-steward` (`aidlc-mcp-server`) to inspect newest-first persistent workflow rows (`WF-YYYYMMDD-NNN` or baseline `P1-BUYFLOW-001`) if the operator has not named a specific `play_id` (or if running inside an auto-opened `Incoming Spec: WF-...` conversation).
   - Default `play_id`: newest active `WF-*` instance or `P1-BUYFLOW-001`
   - Default `artifact_type`: `prd` (also supports `architecture`, `ux_audit`, `release_notes`)
   - Endpoint: IAM-authenticated `aidlc-mcp-server` (`${MCP_SERVER_URL}`), called via MCP tool `get_latest_artifact` on server `aidlc-context-steward_mcp` (or OIDC-authenticated `POST ${MCP_SERVER_URL}/api/tools/get_latest_artifact`).

2. **Invoke `get_latest_artifact`**
   ```json
   {
     "play_id": "P1-BUYFLOW-001",
     "artifact_type": "prd"
   }
   ```
   - Verify the response returns `"status": "OK"` and `"integrity_verified": true`.
   - If `"status": "NOT_FOUND"`, stop and instruct the Product persona in **Gemini** to publish the Play 1 PRD via `publish_artifact`.
   - If `"integrity_verified": false`, halt immediately and report a Context Steward SHA-256 mismatch.

3. **Pin SHA-256 Source Twins under `.sdd/source_twins/` & Extract Acceptance Criteria**
   - Capture `artifact_uri`, `gcs_generation`, `sha256`, `version`, and `author_role`.
   - Pin the bounded Markdown **Source Twins** so commercial rules never rot in ephemeral chat context:
     - `.sdd/source_twins/intent.md` (Play 1 business objective, funnel KPIs, Guardrail Watch thresholds)
     - `.sdd/source_twins/pricing_contract.md` (exact SKU catalog, stacking discounts, verbatim eligibility copy, 12-row truth table)
     - `.sdd/source_twins/manifest.json` (exact `source_prd_sha256` plus SHA-256 digests of `intent.md` and `pricing_contract.md`)
   - Extract verbatim requirements for `simpletelecom-buyflow` (`buyflow/`):
     - Broadband tiers: `fiber-300` (`$49.99/mo`), `fiber-500` (`$69.99/mo`), `fiber-1000` (`$89.99/mo`)
     - Mobile add-on: `Unlimited 5G Mobile Line` (`$35.00/mo`)
     - Auto-Pay discount: `-$10.00/mo`
     - Internet + Mobile Bundle Auto-Pay Promo (`v2` baseline `P1-BUYFLOW-001`): additional `-$15.00/mo` (`$25.00/mo` total savings for `24` months, `promo_code="AUTOPAY_BUNDLE_25"`); custom promoted `WF-*` workflows dynamically override `promo_discount_usd` and `promo_term_months` via `GET /api/release-context` without mutating VDG baseline goldens.
     - Verbatim baseline eligibility copy: *"Eligible for SimpleTelecom Internet + Mobile Bundle Auto-Pay Promo: Save $25.00/mo ($10 Auto-Pay + $15 Bundle bonus) for 24 months with active broadband + Unlimited 5G Mobile line enrolled in Auto-Pay."*
     - Telemetry target: `CONVERSION_TELEMETRY` to BigQuery `aidlc_telemetry.stage_events` (`stage="09_OPERATE"`) and Pub/Sub `aidlc-stage-events`.

4. **Publish Stage Alignment & VDG Hand-Off (Live Control Tower v3 Stream)**
   - Call `update_stage_config(play_id=<resolved_play_id>, stage="05_BUILD", actor_name="Implementation Agent", actor_role="Staff Developer", actor_surface="ANTIGRAVITY", config_updates={"target_service": "simpletelecom-buyflow", "target_version": "v2", "source_twins_sha256": "<manifest_sha256>"}, status_override="IN_PROGRESS")` so Stage `05 Build` streams live inside the open workflow row in Control Tower v3 without page reload.
   - Reference the exact `sha256`, `.sdd/source_twins/manifest.json` pins, and `testdata/output_golden.json` (VDG Golden Provenance Rule) before handing off to an isolated **Elephant-Goldfish** `maker-checker-review` pass.

## Guardrails
- Never mutate `buyflow/` before confirming `integrity_verified: true`.
- Never include unredacted subscriber PII, payment card numbers, or credentials; accept only Model Armor-verified specifications from `Context Steward`.
- Run local verification strictly with `AIDLC_OFFLINE=true AIDLC_OFFLINE_DIR="$(mktemp -d)"`.
