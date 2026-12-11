# Source Twin: Play 1 Business Intent (`P1-BUYFLOW-001`)

- **Play ID:** `P1-BUYFLOW-001`
- **Twin Role:** Bounded Intent Contract (VDG Artifact 1 of 5)
- **Canonical Upstream Source:** `gs://aidlc-517320-aidlc-artifacts/plays/P1-BUYFLOW-001/02-define/prd.md`
- **Target Microservice:** `services/simpletelecom-buyflow` (Buyflow Step 3 Checkout)
- **Synthetic Data Scope:** 100% synthetic `SimpleTelecom` (`simpletelecom.com`) — zero customer NDA data.

## 1. Problem Statement
SimpleTelecom's Q4 2026 checkout funnel exhibits a **38.0% cart drop-off at Buyflow Step 3**, with **11.5% Unlimited 5G Mobile attach** and **42.0% Auto-Pay enrollment**. Customers abandon checkout when bundle savings and recurring bill totals are unclear prior to submission.

## 2. Bounded Business Objective
Introduce the **SimpleTelecom Internet + Mobile Bundle Auto-Pay Promo** (`v2`) in Buyflow Step 3 so shoppers who combine any Fiber broadband plan with an **Unlimited 5G Mobile Line** (`$35.00/mo`) and enroll in **Auto-Pay** see an immediate, itemized **$25.00/mo total discount** (`$10.00/mo` Auto-Pay + `$15.00/mo` Bundle bonus) for **24 months** before clicking submit.

## 3. Measurable KPIs & Guardrail Watch Thresholds
| Metric | Q4 2026 Baseline | 90-Day Target | Stage 09 Guardrail Watch |
| :--- | :--- | :--- | :--- |
| Step 3 Checkout Drop-Off | `38.0%` | `<= 29.0%` | Auto-trigger `P0_HOTFIX` if conversion drops `>15%` |
| Unlimited 5G Mobile Attach | `11.5%` | `>= 18.0%` | Logged via `CONVERSION_TELEMETRY` (`09_OPERATE`) |
| Auto-Pay Enrollment | `42.0%` | `>= 60.0%` | Logged via `CONVERSION_TELEMETRY` (`09_OPERATE`) |

## 4. Non-Negotiable Acceptance & Governance Invariants
1. **Zero-Retype Provenance:** Every Buyflow change must trace to this pinned `.sdd/source_twins/` contract and verified GCS `sha256` from `/pull-play-spec`.
2. **Elephant-Goldfish Review:** Independent zero-context review pass (`maker-checker-review`) audits `git diff` strictly against `.sdd/source_twins/` and VDG golden outputs before deployment.
3. **Golden Provenance Rule:** `services/simpletelecom-buyflow/tests/test_vdg_golden.py` must pass 100% against committed `testdata/input_golden.json` and `testdata/output_golden.json`; silent golden regeneration without human sign-off is prohibited.
4. **4-Layer Security Posture:** Strict CSP, zero `innerHTML`/inline handlers, masked customer emails in BigQuery `stage_events`, and `--no-allow-unauthenticated` Cloud Run IAM enforcement.
