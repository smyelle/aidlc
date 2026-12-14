# SimpleTelecom Q4 2026 Digital Buyflow Funnel & Drop-Off Report

**Document ID:** `ST-ANA-2026-Q4-BF03`  
**Play Reference:** `P1-BUYFLOW-001` (Play 1 — SimpleTelecom Internet + Mobile Bundle Auto-Pay Promo)  
**Domain:** `simpletelecom.com` (Residential Fiber Broadband & 5G Mobile Digital Buyflow)  
**Prepared By:** SimpleTelecom Digital Growth & Analytics (Synthetic Reference Dataset)  
**Reporting Window:** Q4 2026 (October 1, 2026 – December 10, 2026)  
**Classification:** 100% Synthetic Reference Data — For AI-DLC Demo & Gemini for business Grounding Only

---

## 1. Executive Summary

During Q4 2026, SimpleTelecom (`simpletelecom.com`) recorded **125,000** residential broadband buyflow sessions across its three fiber tiers (`fiber-300`, `fiber-500`, and `fiber-1000`). While top-of-funnel address qualification and broadband plan selection met quarterly benchmarks, **Step 3 (Payment, Bundle Upsell & Checkout)** exhibited a **38.0% single-step abandonment rate** (`30,400` abandoned carts out of `80,000` Step 3 entries) — making Step 3 the single largest revenue leak in the digital acquisition funnel.

Key Q4 telemetry findings:

- **Step 3 Checkout Drop-Off:** `38.0%` abandonment (vs. industry benchmark of `24.0%–27.0%` and SimpleTelecom target of `<= 28.0%`).
- **Mobile Bundle Attach Rate:** Only **`11.5%`** of completed fiber orders (`5,704` of `49,600` orders) attached the `Unlimited 5G Mobile Line` (`$35.00/mo`) at checkout, despite post-order surveys showing `42%` of new fiber shoppers were actively evaluating mobile carrier consolidation.
- **Auto-Pay Enrollment Rate:** **`42.0%`** of completed orders (`20,832` orders) enrolled in Auto-Pay during checkout, leaving `58.0%` on manual billing — driving higher involuntary churn and elevated billing support volume.
- **Converged Bundle + Auto-Pay Attach Rate:** Just **`6.2%`** (`3,075` orders) combined both the Unlimited 5G Mobile Line and Auto-Pay enrollment.

**Strategic Opportunity:** Introducing a transparent **SimpleTelecom Internet + Mobile Bundle Auto-Pay Promo** (`$10.00/mo` Auto-Pay discount + `$15.00/mo` Bundle Auto-Pay bonus = **`$25.00/mo` total monthly savings for 24 months**) directly inside Buyflow Step 3 — paired with live itemized price calculation and accessible eligibility copy — is projected to reduce Step 3 abandonment by **9.0–10.5 percentage points**, double mobile attach to **`>= 24.0%`**, and lift Auto-Pay enrollment to **`>= 68.0%`**.

---

## 2. Q4 2026 End-to-End Buyflow Funnel Telemetry

All session metrics below represent aggregated, anonymized synthetic traffic for `simpletelecom.com/checkout` (`simpletelecom-buyflow` v1 baseline).

| Funnel Stage | Description | Sessions Entered | Sessions Completed | Dropped Sessions | Step Drop-Off Rate | Cumulative Conversion |
| :--- | :--- | ---: | ---: | ---: | ---: | ---: |
| **Step 1** | Address & Fiber Serviceability Check | 125,000 | 100,000 | 25,000 | 20.0% | 80.00% |
| **Step 2** | Broadband Plan Selection (`fiber-300` / `500` / `1000`) | 100,000 | 80,000 | 20,000 | 20.0% | 64.00% |
| **Step 3** | **Payment, Mobile Bundle Upsell & Checkout** | **80,000** | **49,600** | **30,400** | **38.0%** | **39.68%** |
| **Step 4** | Order Confirmation & Provisioning Handoff | 49,600 | 49,600 | 0 | 0.0% | 39.68% |

### Funnel Mix by Broadband Plan Tier (Step 3 Entries vs. Completed Orders)

| Plan ID | Plan Name | List Price | Step 3 Entries | Plan Share | Step 3 Drop-Off | Completed Orders | Baseline Mobile Attach | Baseline Auto-Pay Attach |
| :--- | :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `fiber-300` | Fiber 300 Mbps | `$49.99/mo` | 28,000 | 35.0% | 41.0% | 16,520 | 9.2% | 38.5% |
| `fiber-500` | Fiber 500 Mbps | `$69.99/mo` | 36,000 | 45.0% | 37.5% | 22,500 | 12.1% | 43.0% |
| `fiber-1000` | Fiber 1 Gig | `$89.99/mo` | 16,000 | 20.0% | 33.9% | 10,580 | 13.8% | 45.3% |
| **Total / Weighted** | **All Residential Fiber Tiers** | **—** | **80,000** | **100.0%** | **38.0%** | **49,600** | **11.5%** | **42.0%** |

> **Observation:** `fiber-500` accounts for `45.0%` of checkout volume (`36,000` Step 3 sessions), while `fiber-300` experiences the steepest abandonment (`41.0%`), indicating high price sensitivity whenever the `$35.00/mo` mobile add-on appears without an immediate, visible bundle discount.

---

## 3. Root-Cause Attribution for Step 3 Abandonment (`30,400` Lost Carts)

Correlating synthetic clickstream exit events, session-replay drop-off clusters, and exit-intent micro-surveys across the `30,400` abandoned Step 3 sessions reveals five primary friction drivers:

| Friction Driver | Share of Step 3 Drop-Off | Abandoned Sessions | Observed Behavior in `simpletelecom-buyflow` v1 |
| :--- | ---: | ---: | :--- |
| **1. Unclear Final Monthly Price & Promo Eligibility** | 36.0% | 10,944 | Customers toggle Auto-Pay or mobile add-ons without seeing an instant itemized deduction or 24-month promo duration summary before clicking submit. |
| **2. Mobile Add-On Sticker Shock (`+$35.00/mo`)** | 24.0% | 7,296 | The `Unlimited 5G Mobile Line` displays at full `$35.00/mo` list price; shoppers who select it abandon when the cart jumps without a visible `$15.00/mo` bundle savings credit. |
| **3. Low Perceived Value of Auto-Pay Enrollment** | 19.0% | 5,776 | Auto-Pay enrollment is presented as a plain checkbox with buried savings terms; customers do not realize Auto-Pay unlocks `$10.00/mo` standalone savings and `$25.00/mo` total savings when bundled. |
| **4. Mobile Viewport & Accessibility Friction** | 13.0% | 3,952 | On mobile viewports (`58%` of Step 3 traffic), the price summary scrolls below the fold and keyboard/screen-reader users receive no live price-update announcement. |
| **5. Session Timeout & Other Checkout Exits** | 8.0% | 2,432 | External comparison shopping, payment-card retrieval timeouts, and miscellaneous exits. |
| **Total Step 3 Abandonment** | **100.0%** | **30,400** | — |

### Device Segment Breakdown (Step 3)

| Device Segment | Share of Step 3 Traffic | Step 3 Abandonment Rate | Mobile Bundle Attach | Auto-Pay Enrollment |
| :--- | ---: | ---: | ---: | ---: |
| Mobile Web (iOS / Android) | 58.0% | 42.4% | 9.8% | 39.2% |
| Desktop Web | 37.0% | 31.8% | 14.0% | 46.1% |
| Tablet Web | 5.0% | 33.0% | 12.6% | 44.0% |

---

## 4. Target KPIs & Lift Objectives for Play 1 (`P1-BUYFLOW-001`)

To justify engineering investment across **Stage 01 Discover** through **Stage 09 Operate** in the AI-DLC lifecycle, Play 1 sets the following measurable 90-day post-launch targets for `simpletelecom-buyflow` v2:

| KPI | Q4 2026 Baseline (`v1`) | Play 1 Target (`v2`) | Expected Delta | Guardrail Floor (P0 Trigger) |
| :--- | ---: | ---: | ---: | :--- |
| **Step 3 Checkout Drop-Off Rate** | 38.0% | `<= 28.5%` | `-9.5 pp` (`+7,600` orders/qtr) | `> 43.7%` (`>15%` relative conversion drop) |
| **Step 3 Completion Rate** | 62.0% | `>= 71.5%` | `+9.5 pp` | `< 52.7%` |
| **Mobile Bundle Attach Rate** | 11.5% | `>= 24.0%` | `+12.5 pp` (`2.1x`) | `< 10.0%` |
| **Auto-Pay Enrollment Rate** | 42.0% | `>= 68.0%` | `+26.0 pp` | `< 38.0%` |
| **Combined Bundle + Auto-Pay Attach** | 6.2% | `>= 20.0%` | `+13.8 pp` (`3.2x`) | `< 5.0%` |
| **Quote API p95 Latency (`POST /api/quote`)** | 140 ms | `<= 200 ms` | Within SLA | `> 750 ms` for 5 consecutive minutes |

---

## 5. Telemetry & Guardrail Watch Requirements

To close the **Stage 09 Operate -> Stage 10 Learn** loop on Google Cloud's **Agentic Data Cloud**, `simpletelecom-buyflow` v2 MUST emit real-time conversion telemetry on every completed checkout:

1. **Conversion Event Contract (`CONVERSION_TELEMETRY`):**
   - Emitted on `POST /api/checkout` to BigQuery `aidlc_telemetry.stage_events` (`stage="09_OPERATE"`, `agent_name="SimpleTelecom Buyflow"`, `policy_status="PASS"`) and published to Cloud Pub/Sub topic `aidlc-stage-events`.
   - Payload (`details_json`) MUST capture: `order_id`, `plan_id`, `bundle_mobile`, `autopay_enabled`, `promo_applied`, `promo_code`, `base_internet_price`, `mobile_addon_price`, `autopay_discount`, `bundle_promo_discount`, `total_discount`, and `monthly_total`.
   - **Privacy Rule:** Zero customer PII (no payment PAN, SSN, or raw street address) may be emitted into `aidlc_telemetry.stage_events` or Pub/Sub messages.
2. **Real-Time Telemetry Readback:**
   - Expose `GET /api/telemetry` reporting live aggregate order count, mobile bundle attach rate, Auto-Pay enrollment rate, and recent conversion events for operator verification.
3. **Guardrail Watch Automated Incident Response:**
   - If post-release Step 3 conversion drops by **`> 15%`** relative to baseline (or `GET /api/verify/check` reports a promo calculation regression), **Guardrail Watch** triggers a **P0 Hotfix Fast-Track** (`P0_HOTFIX`), bypassing Stages `01_DISCOVER`–`04_ARCHITECT` directly to Stage `05_BUILD` with full post-hoc audit logging in Firestore, BigQuery `dora_metrics`, and Pub/Sub `aidlc-incident-events`.

---

## 6. Recommended Play 1 Scope Boundary

To deliver measurable revenue impact within a single end-to-end AI-DLC loop while containing blast radius:

- **In Scope:** Buyflow Step 3 (`simpletelecom-buyflow`) live quote calculation (`POST /api/quote`), Internet + Mobile Bundle Auto-Pay Promo stacking (`$10.00/mo` Auto-Pay + `$15.00/mo` Bundle bonus = `$25.00/mo` total savings for 24 months), transparent itemized UI breakdown, WCAG 2.1 AA checkout controls, and `CONVERSION_TELEMETRY` instrumentation.
- **Out of Scope (Future Plays):** Multi-line family mobile plans (`>1` mobile line), hardware/device financing, credit-check bureau integration, and billing-system ERP migrations.
