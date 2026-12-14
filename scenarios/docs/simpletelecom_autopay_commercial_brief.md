# SimpleTelecom Commercial Brief: Internet + Mobile Bundle Auto-Pay Promo

**Document ID:** `ST-COM-2026-P1-001`  
**Play Reference:** `P1-BUYFLOW-001` ("SimpleTelecom Internet + Mobile Bundle Auto-Pay Promo")  
**Domain:** `simpletelecom.com` — Consumer Pricing, Packaging & Offer Modeling  
**Prepared By:** SimpleTelecom Commercial Strategy & Finance (Synthetic Reference Model)  
**Effective Date:** Q4 2026 / Q1 2027 Rollout  
**Classification:** 100% Synthetic Reference Data — For AI-DLC Demo & Gemini for business Grounding Only

---

## 1. Commercial Objective

SimpleTelecom's Q4 2026 funnel diagnostics (`ST-ANA-2026-Q4-BF03`) identified a `38.0%` Step 3 checkout drop-off and low converged attach (`11.5%` mobile attach, `42.0%` Auto-Pay enrollment, `6.2%` combined). Converged broadband + mobile subscribers enrolled in Auto-Pay exhibit **54% lower monthly churn** and **2.1x higher 36-month Lifetime Value (LTV)** than standalone broadband manual-pay subscribers.

This brief defines the exact **SKU pricing, promotional discount mechanics, eligibility rules, unit economics, and financial guardrails** for Play 1 (`P1-BUYFLOW-001`), enabling Product, Architecture, and Engineering teams to implement deterministic quote and checkout logic in `simpletelecom-buyflow` with zero ambiguity.

---

## 2. Canonical Product Catalog & Promotional Structure

### 2.1 Base Monthly Recurring Charges (MRC)

| SKU / Identifier | Customer-Facing Name | Service Tier | Standard Monthly Price |
| :--- | :--- | :--- | ---: |
| `fiber-300` | Fiber 300 Mbps | Symmetrical 300 Mbps Fiber Internet | **`$49.99/mo`** |
| `fiber-500` | Fiber 500 Mbps | Symmetrical 500 Mbps Fiber Internet | **`$69.99/mo`** |
| `fiber-1000` | Fiber 1 Gig | Symmetrical 1,000 Mbps Fiber Internet | **`$89.99/mo`** |
| `mobile_addon` | Unlimited 5G Mobile Line | Single Unlimited 5G Talk, Text & Data Line | **`$35.00/mo`** |

### 2.2 Approved Promotional Discounts (Stacking Rules)

| Promo Key | Offer Component | Monthly Discount | Qualification Condition | Duration |
| :--- | :--- | ---: | :--- | :--- |
| `autopay_discount` | Standard Auto-Pay Discount | **`-$10.00/mo`** | `autopay_enabled = true` on any active residential fiber plan | Ongoing while Auto-Pay remains active |
| `bundle_autopay_promo` | Bundle Auto-Pay Bonus | **`-$15.00/mo`** | `bundle_mobile = true` **AND** `autopay_enabled = true` (stacks with `$10.00/mo` Auto-Pay discount) | **24 consecutive billing cycles** |
| **Combined Total Savings** | **Internet + Mobile Bundle Auto-Pay Promo** | **`-$25.00/mo`** | Active residential fiber plan + `Unlimited 5G Mobile Line` + Auto-Pay enrolled | **24 months (`$600.00` total savings)** |

> **Critical Stacking Guardrail:**
> - Selecting `bundle_mobile = true` **without** Auto-Pay (`autopay_enabled = false`) yields **`$0.00/mo`** promotional discount (full list subtotal).
> - Selecting `autopay_enabled = true` **without** the mobile add-on (`bundle_mobile = false`) yields **`$10.00/mo`** standard Auto-Pay discount only.
> - Selecting **both** `bundle_mobile = true` AND `autopay_enabled = true` unlocks the full **`$25.00/mo`** combined discount (`$10.00` Auto-Pay + `$15.00` Bundle bonus) — effectively reducing the incremental cost of the `Unlimited 5G Mobile Line` from `$35.00/mo` to **`$20.00/mo`** relative to a broadband + Auto-Pay cart (`$10.00/mo` incremental relative to a non-Auto-Pay broadband cart).

### 2.3 Canonical Customer-Facing Eligibility Copy (Mandatory Verbatim)

Whenever a customer qualifies for the bundled Auto-Pay promo (`bundle_mobile = true` AND `autopay_enabled = true`), `simpletelecom-buyflow` Step 3 MUST display the following legal-reviewed eligibility text verbatim:

> *"Eligible for SimpleTelecom Internet + Mobile Bundle Auto-Pay Promo: Save $25.00/mo ($10 Auto-Pay + $15 Bundle bonus) for 24 months with active broadband + Unlimited 5G Mobile line enrolled in Auto-Pay."*

---

## 3. Exact Quote Pricing Matrix (Verification Truth Table)

All calculations in `POST /api/quote` and `POST /api/checkout` MUST match this exact truth table to the cent (standard USD two-decimal rounding):

| Plan ID | `bundle_mobile` | `autopay_enabled` | Base Internet | Mobile Add-On | Subtotal | Auto-Pay Discount | Bundle Bonus | Total Discount | **Monthly Total** | `promo_applied` |
| :--- | :---: | :---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | :---: |
| `fiber-300` | `false` | `false` | `$49.99` | `$0.00` | `$49.99` | `$0.00` | `$0.00` | `$0.00` | **`$49.99`** | `false` |
| `fiber-300` | `false` | `true` | `$49.99` | `$0.00` | `$49.99` | `-$10.00` | `$0.00` | `-$10.00` | **`$39.99`** | `false` |
| `fiber-300` | `true` | `false` | `$49.99` | `$35.00` | `$84.99` | `$0.00` | `$0.00` | `$0.00` | **`$84.99`** | `false` |
| `fiber-300` | `true` | `true` | `$49.99` | `$35.00` | `$84.99` | `-$10.00` | `-$15.00` | `-$25.00` | **`$59.99`** | **`true`** |
| `fiber-500` | `false` | `false` | `$69.99` | `$0.00` | `$69.99` | `$0.00` | `$0.00` | `$0.00` | **`$69.99`** | `false` |
| `fiber-500` | `false` | `true` | `$69.99` | `$0.00` | `$69.99` | `-$10.00` | `$0.00` | `-$10.00` | **`$59.99`** | `false` |
| `fiber-500` | `true` | `false` | `$69.99` | `$35.00` | `$104.99` | `$0.00` | `$0.00` | `$0.00` | **`$104.99`** | `false` |
| `fiber-500` | `true` | `true` | `$69.99` | `$35.00` | `$104.99` | `-$10.00` | `-$15.00` | `-$25.00` | **`$79.99`** | **`true`** |
| `fiber-1000` | `false` | `false` | `$89.99` | `$0.00` | `$89.99` | `$0.00` | `$0.00` | `$0.00` | **`$89.99`** | `false` |
| `fiber-1000` | `false` | `true` | `$89.99` | `$0.00` | `$89.99` | `-$10.00` | `$0.00` | `-$10.00` | **`$79.99`** | `false` |
| `fiber-1000` | `true` | `false` | `$89.99` | `$35.00` | `$124.99` | `$0.00` | `$0.00` | `$0.00` | **`$124.99`** | `false` |
| `fiber-1000` | `true` | `true` | `$89.99` | `$35.00` | `$124.99` | `-$10.00` | `-$15.00` | `-$25.00` | **`$99.99`** | **`true`** |

---

## 4. LTV, Churn & Unit Economics Modeling (Synthetic)

Using SimpleTelecom's modal broadband tier (`fiber-500` at `$69.99/mo`) as the financial anchor, the `$15.00/mo` incremental bundle bonus is more than offset by higher converged ARPU, lower involuntary churn, reduced billing operations cost, and longer customer tenure:

| Economic Metric | Standalone `fiber-500` (Manual Pay) | `fiber-500` + Auto-Pay Only | `fiber-500` + Mobile + Auto-Pay (`P1-BUYFLOW-001`) |
| :--- | ---: | ---: | ---: |
| **Net Monthly Revenue (Months 1–24)** | `$69.99` | `$59.99` | **`$79.99`** |
| **Net Monthly Revenue (Months 25–36)** | `$69.99` | `$59.99` | **`$94.99`** *(post-24m bonus roll-off; `$10` Auto-Pay retained)* |
| **Variable Wholesale / Network Cost / Mo** | `$14.50` | `$14.50` | `$24.50` *(includes `$10.00` MVNO wholesale mobile cost)* |
| **Billing & Bad-Debt Cost / Mo** | `$4.20` | `$0.85` | `$0.85` |
| **Monthly Contribution Margin (Months 1–24)** | `$51.29` | `$44.64` | **`$54.64`** |
| **Monthly Churn Rate** | `2.40%` | `1.75%` | **`1.10%`** |
| **Expected Average Tenure** | `22.0 months` | `29.5 months` | **`44.0 months`** |
| **24-Month Cumulative Gross Margin** | `$878` | `$892` | **`$1,148`** *(+30.7% vs. standalone)* |
| **36-Month Customer LTV (Net of `$210` CAC)** | `$932` | `$1,054` | **`$1,684`** *(+80.7% vs. standalone)* |
| **CAC Payback Period** | `4.1 months` | `4.7 months` | **`3.8 months`** |

### Quarterly Commercial Impact Projection (at Target Attach Rates)

Assuming `80,000` quarterly Step 3 checkout sessions, reducing abandonment from `38.0%` to `28.5%` generates **`+7,600` incremental quarterly orders** (`57,200` total completed orders/qtr). Achieving `20.0%` converged Bundle + Auto-Pay attach (`11,440` converged orders/qtr vs. `3,075` baseline) yields:

- **Incremental Annualized Recurring Revenue (ARR):** `+$14.6M` (synthetic projection across 4 quarters)
- **Annual Billing & Support Cost Avoidance:** `+$1.8M` from Auto-Pay shift (`42.0% -> 68.0%`)
- **Net 24-Month Promo Investment:** `$4.1M` in incremental `$15/mo` bundle bonuses, delivering a **`3.1x` 36-month margin ROI**

---

## 5. Eligibility Rules, Edge Cases & Commercial Guardrails

### 5.1 Eligibility & Qualification Criteria
1. **New Residential Orders Only (Play 1 Scope):** Available to new residential `fiber-300`, `fiber-500`, and `fiber-1000` orders completed via `simpletelecom.com` Buyflow Step 3.
2. **Simultaneous Activation Requirement:** Both the residential fiber plan and the `Unlimited 5G Mobile Line` (`$35.00/mo`) must be selected in the same checkout session with Auto-Pay enabled.
3. **24-Month Promotional Window:** The `$15.00/mo` Bundle Auto-Pay bonus applies for 24 consecutive billing cycles; the `$10.00/mo` standard Auto-Pay discount continues for as long as Auto-Pay remains active.
4. **Roll-Off & Disqualification:** If the customer disables Auto-Pay or disconnects either the broadband or mobile line prior to Month 24, the `$15.00/mo` Bundle bonus ceases on the next billing cycle (no early termination penalty).

### 5.2 Non-Negotiable Commercial & Technical Guardrails
- **Maximum Discount Cap:** No single-line residential checkout quote may exceed `$25.00/mo` total monthly discount under `P1-BUYFLOW-001`. Quotes MUST NEVER produce a negative total or stack duplicate promo codes.
- **Server-Side Source of Truth:** All final pricing calculations MUST execute server-side in `simpletelecom-buyflow` (`POST /api/quote` and `POST /api/checkout`); client-submitted price overrides are ignored.
- **Deterministic Promo Code:** Applied promo responses MUST return a standardized promo code identifier (e.g., `BUNDLE_AUTOPAY_25` when both bundle and Auto-Pay are active, `AUTOPAY_10` when Auto-Pay only, or `NONE` otherwise) for downstream billing reconciliation and BigQuery telemetry.

---

## 6. AI-DLC Governance & Blast-Radius Gate Mapping

Because Play 1 modifies customer-facing checkout pricing and promotional liability, commercial sign-off is enforced through **Stage 00 Control Tower** blast-radius gates:

| Gate Code | Stage | Blast Radius | Tier | Required Approver(s) | Commercial Verification Criteria |
| :--- | :--- | :---: | :---: | :--- | :--- |
| **`P1.3`** | `02_DEFINE` | `MEDIUM` | Tier 2 (Async SLA) | `PRODUCT_LEAD` | PRD matches exact `$49.99/$69.99/$89.99` + `$35.00` pricing, `$25.00/mo` cap, and 24-month eligibility copy. |
| **`P1.5`** | `03_DESIGN` | `LOW` | Tier 1 (Auto-Pass Audited) | `AUTO_GOVERNANCE` | UX/A11y checklist verified against `ST-UX-2026-Q4-A11Y`. |
| **`P1.6_PM`** + **`P1.6_ARCH`** | `04_ARCHITECT` | `HIGH` | Tier 3 (Hard Pause — Split Dual Sign-Off) | `PM_LEAD` **AND** `STAFF_ARCHITECT` | Dual confirmation of server-side quote authority, telemetry schema (`stage_events`), and Guardrail Watch rollback thresholds before production rollout. |
| **`P1.9`** | `07_RELEASE` | `HIGH` | Tier 3 (Release Sign-Off) | `RELEASE_LEAD` | Maker-checker verification (`pytest` + independent PR/Security review) passed with 0 critical **Model Armor** or security findings. |
