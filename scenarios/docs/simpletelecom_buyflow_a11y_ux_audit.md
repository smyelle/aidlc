# SimpleTelecom Buyflow Step 3: CRO & WCAG 2.1 AA Accessibility Audit

**Document ID:** `ST-UX-2026-Q4-A11Y`  
**Play Reference:** `P1-BUYFLOW-001` (Play 1 — SimpleTelecom Internet + Mobile Bundle Auto-Pay Promo)  
**Target Surface:** `simpletelecom.com` Checkout Microservice (`services/simpletelecom-buyflow`, Step 3 Payment & Bundle Checkout)  
**Prepared By:** SimpleTelecom UX Research, CRO & Accessibility Guild (Synthetic Audit Report)  
**Audit Date:** December 2026  
**Classification:** 100% Synthetic Reference Data — For AI-DLC Demo & Gemini for business Grounding Only

---

## 1. Audit Scope & Executive Summary

Following the Q4 2026 funnel report (`ST-ANA-2026-Q4-BF03`) highlighting a **38.0% abandonment rate at Buyflow Step 3**, the UX Research & Accessibility Guild conducted a combined Conversion Rate Optimization (CRO) heuristic evaluation and **WCAG 2.1 Level AA** technical audit of `simpletelecom-buyflow` v1 across desktop Chrome/Safari, mobile iOS/Android viewports, keyboard-only navigation, and screen readers (VoiceOver and NVDA).

### Overall Readiness Scorecard (`simpletelecom-buyflow` v1 Baseline)

| Audit Dimension | Baseline Score (`v1`) | Target Score (`v2`) | Key Gap Identified |
| :--- | :---: | :---: | :--- |
| **Pricing & Promo Transparency (CRO)** | `52 / 100` | `>= 95 / 100` | Discounts are not itemized live; `$25.00/mo` Bundle + Auto-Pay savings are invisible prior to submission. |
| **Eligibility & Trust Copy Clarity** | `58 / 100` | `>= 95 / 100` | Promotional duration (`24 months`) and qualifying conditions are buried or omitted near controls. |
| **WCAG 2.1 AA Contrast & Visual Hierarchy** | `74 / 100` | `100 / 100` | Muted promo badges fail `4.5:1` contrast; discount callouts rely on color alone without text/icon labels. |
| **Keyboard Navigation & Screen-Reader Live Regions** | `61 / 100` | `100 / 100` | Missing visible `:focus-visible` rings; dynamic price changes are silent to assistive technology (`aria-live` absent). |
| **Secure Frontend & Conversion Telemetry** | `70 / 100` | `100 / 100` | Requires strict CSP (zero inline scripts/styles, zero `innerHTML`) and verified `CONVERSION_TELEMETRY` emission on checkout. |

---

## 2. Prioritized Findings & Concrete Remediation Requirements

### P0-1: Transparent Real-Time Itemized Price Breakdown (CRO Critical)

- **Observed Defect (`v1`):** Shoppers toggling the `Unlimited 5G Mobile Line` (`$35.00/mo`) or Auto-Pay checkbox only see a single undifferentiated subtotal or static list price. `36.0%` of Step 3 drop-offs cite pricing confusion and `24.0%` cite mobile add-on sticker shock.
- **Required Fix (`v2`):**
  1. Trigger a deterministic server-backed `POST /api/quote` call immediately on initial render and on every plan, mobile bundle, or Auto-Pay state change.
  2. Render a persistent, clearly structured **Monthly Price Breakdown** summary card visible alongside the checkout form (sticky on desktop, compact summary visible above primary CTA on mobile) displaying every line item:
     - **Base Broadband Plan** (`fiber-300` `$49.99`, `fiber-500` `$69.99`, or `fiber-1000` `$89.99`)
     - **Unlimited 5G Mobile Line** (`$35.00` when selected, `$0.00` / omitted when unselected)
     - **Monthly Subtotal**
     - **Auto-Pay Discount** (`-$10.00/mo` when Auto-Pay enabled)
     - **Bundle Auto-Pay Bonus** (`-$15.00/mo` when both Mobile Bundle and Auto-Pay enabled)
     - **Total Monthly Savings** (`-$25.00/mo` highlighted badge when bundled + Auto-Pay)
     - **Estimated Monthly Total** (bold, high-contrast primary figure, e.g., `$79.99/mo` for `fiber-500` + Mobile + Auto-Pay)
  3. Provide an immediate nudge state when only one of the two promo toggles is active (e.g., if `bundle_mobile = true` and `autopay_enabled = false`, clearly show: *"Enable Auto-Pay to unlock $25.00/mo in total savings ($10 Auto-Pay + $15 Bundle bonus)."*).

---

### P0-2: Clear, Plain-Language Promo Eligibility Copy (CRO & Legal Compliance)

- **Observed Defect (`v1`):** Customers cannot confirm how long promotional discounts last or whether enrolling in Auto-Pay creates an early-termination penalty.
- **Required Fix (`v2`):**
  1. Position a dedicated eligibility callout directly beneath the Bundle / Auto-Pay controls and inside the Order Summary.
  2. When both `bundle_mobile = true` and `autopay_enabled = true`, display the exact legal-approved copy from Commercial Brief `ST-COM-2026-P1-001`:
     > *"Eligible for SimpleTelecom Internet + Mobile Bundle Auto-Pay Promo: Save $25.00/mo ($10 Auto-Pay + $15 Bundle bonus) for 24 months with active broadband + Unlimited 5G Mobile line enrolled in Auto-Pay."*
  3. When only Auto-Pay is selected, display clear standalone Auto-Pay savings copy (`Save $10.00/mo with Auto-Pay; add Unlimited 5G Mobile for an extra $15.00/mo Bundle bonus`).
  4. On order confirmation (`POST /api/checkout` response), echo the final `order_id`, applied promo code, itemized monthly total, and eligibility confirmation so customers retain full price confidence.

---

### P0-3: WCAG 2.1 AA Contrast, Semantic Structure & Keyboard Focus

- **Observed Defects (`v1`):**
  - Promo badge text (`#7A8BA3` on `#F1F5F9`) measured `3.1:1`, failing **WCAG 1.4.3 Contrast (Minimum)** (`>= 4.5:1` for normal text).
  - Custom plan selector cards suppressed browser focus outlines (`outline: none`), failing **WCAG 2.4.7 Focus Visible**.
  - Dynamic price updates occurred without an ARIA live region, failing **WCAG 4.1.3 Status Messages**.
  - Mobile toggle tap targets measured `28x28px`, below the recommended `44x44px` minimum.
- **Required Fixes (`v2`):**
  1. **Color Contrast (WCAG 1.4.3 & 1.4.11):** Enforce `>= 4.5:1` contrast ratio for all body text, promo badges, form labels, and error states, and `>= 3.0:1` for borders, focus rings, and interactive UI controls. Never communicate discount status by color alone — pair styling with explicit text labels (e.g., `Promo Applied: Save $25.00/mo`).
  2. **Keyboard Operability & Focus Management (WCAG 2.1.1 & 2.4.7):**
     - All plan selections, bundle/Auto-Pay toggles, customer inputs, and the checkout submit button MUST be native interactive HTML controls (`<input type="radio">`, `<input type="checkbox">`, `<button type="submit">`) reachable in logical visual Tab order.
     - Apply a high-contrast `:focus-visible` outline (`>= 2px solid` with `2px` offset) across all interactive elements.
  3. **Accessible Form Labels & Grouping (WCAG 1.3.1 & 3.3.2):**
     - Group broadband plans inside `<fieldset>` with `<legend>` and bind every input to an explicit `<label for="...">`.
     - Associate inline validation messages via `aria-describedby` and mark invalid fields with `aria-invalid="true"`.
  4. **Screen-Reader Price Announcements (WCAG 4.1.3):**
     - Wrap the live monthly total and promo eligibility region in `aria-live="polite"` with `aria-atomic="true"` so VoiceOver/NVDA announce updated totals and `$25.00/mo` savings immediately when a user toggles Mobile Bundle or Auto-Pay.
  5. **Touch Target Sizing & Responsive Layout:**
     - Ensure all plan cards, checkboxes/toggle labels, and submit CTA buttons have `>= 44px` minimum hit height on mobile viewports (`<= 768px`) with zero horizontal overflow at `375px` viewport width.

---

### P1-1: Frontend Security, CSP & Safe DOM Engineering

- **Audit Requirement:** In accordance with SimpleTelecom platform security standards and Google Cloud secure web guidelines, `simpletelecom-buyflow` Step 3 MUST enforce:
  1. **Strict Content Security Policy (CSP):** External `/static/buyflow.css` and `/static/buyflow.js` only; zero inline `<script>`, zero inline `<style>`, zero inline `style="..."` attributes, zero `on*` HTML event handlers, and system font stacks (no third-party font CDNs).
  2. **Safe DOM Construction:** Strictly use `document.createElement`, `textContent`, `replaceChildren`, `setAttribute`, and `classList` in `/static/buyflow.js` — **zero `innerHTML`, `outerHTML`, `insertAdjacentHTML`, or `document.write`** so customer inputs (name/email) can never introduce DOM XSS.
  3. **Defensive HTTP Headers:** Emit `X-Frame-Options: DENY`, `X-Content-Type-Options: nosniff`, `Referrer-Policy: no-referrer`, and strict `Content-Security-Policy` on every response.

---

### P1-2: Conversion Telemetry Instrumentation & Observability

- **Observed Defect (`v1`):** Baseline checkout logged local stdout messages only, preventing real-time funnel monitoring in the Stage 00 Control Tower or BigQuery `aidlc_telemetry`.
- **Required Fix (`v2`):**
  1. On successful `POST /api/checkout`, emit a structured `CONVERSION_TELEMETRY` event carrying `play_id="P1-BUYFLOW-001"`, `stage="09_OPERATE"`, `order_id`, `plan_id`, `bundle_mobile`, `autopay_enabled`, `promo_applied`, `total_discount`, and `monthly_total` to BigQuery `aidlc_telemetry.stage_events` and Cloud Pub/Sub `aidlc-stage-events`.
  2. Expose `GET /api/telemetry` returning aggregated order count, bundle attach percentage, Auto-Pay attach percentage, and recent non-PII checkout events so Product and Engineering teams can verify live conversion lift immediately after deployment.
  3. Support a toggleable verification health probe (`GET /api/verify/check`) so **Stage 06 Verify** automated tests and **Guardrail Watch** can validate promo calculation integrity and exercise the 2-retry Verify-to-Build back-loop safely during demos.

---

## 3. Acceptance Checklist for Stage 03 Design (`P1.5`) & Stage 06 Verify

Before Play 1 (`P1-BUYFLOW-001`) advances to Stage `07_RELEASE`, automated and maker-checker verification MUST confirm:

- [ ] Selecting `fiber-500` + `Unlimited 5G Mobile Line` + `Auto-Pay` updates the itemized breakdown live via `POST /api/quote` to `$104.99` subtotal, `-$10.00` Auto-Pay discount, `-$15.00` Bundle bonus, `-$25.00` total savings, and **`$79.99/mo`** total.
- [ ] Verbatim 24-month promo eligibility copy renders whenever `bundle_mobile = true` and `autopay_enabled = true`.
- [ ] Full keyboard-only checkout flow completes end-to-end without mouse interaction, with visible focus rings on every control and polite `aria-live` price announcements.
- [ ] Zero browser console errors, zero uncaught page exceptions, zero CSP violations, and zero `innerHTML` or inline style attributes across `index.html` and `/static/buyflow.js`.
- [ ] Submitting checkout displays confirmation (`order_id` + applied savings) and increments conversion metrics in `GET /api/telemetry` and BigQuery `aidlc_telemetry.stage_events`.
