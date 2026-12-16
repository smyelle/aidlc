# Spec-Driven Development (`.sdd/`) & VDG Provenance Guide

This directory holds the SHA-256-pinned **Source Twins** synchronized from **Gemini for business** (**Gemini agent**) via `Context Steward` (`aidlc-mcp-server`).

## Files in `.sdd/source_twins/`

1. **`intent.md`** — Canonical business objective, Step 3 checkout funnel KPIs (`38.0%` baseline drop-off), WCAG 2.1 AA & CSP requirements, and Stage 09 Guardrail Watch thresholds (`>15.0%` conversion drop triggers `P0_HOTFIX`).
2. **`pricing_contract.md`** — Authoritative residential Fiber (`fiber-300`, `fiber-500`, `fiber-1000`) & Unlimited 5G SKU rates, Auto-Pay + Bundle discount stacking formulas, verbatim eligibility copy, and 12-row truth table.
3. **`manifest.json`** — Cryptographic SHA-256 digests (`source_prd_sha256`, `intent_twin_sha256`, `pricing_contract_twin_sha256`) enforced fail-closed by `tests/test_vdg_golden.py`.

## Developer Workflow

- Run `/pull-play-spec` in **Google Antigravity** whenever Product publishes a new or revised Stage `02 Define` PRD in **Gemini for business** so local twins match Cloud Storage byte-for-byte before coding.
- Never edit `testdata/output_golden.json` to make failing tests pass; run `/maker-checker-review` after `pytest -v tests/` succeeds to record an independent zero-context verification verdict in Stage 00 Control Tower.
