# Source Twin: Play 1 Commercial Pricing & Promo Contract (`P1-BUYFLOW-001`)

- **Play ID:** `P1-BUYFLOW-001`
- **Twin Role:** Bounded Pricing & Eligibility Contract (VDG Artifact 2 of 5)
- **Canonical Upstream Source:** `gs://aidlc-517320-aidlc-artifacts/plays/P1-BUYFLOW-001/02-define/prd.md`
- **Enforcement:** Verified deterministically by `services/simpletelecom-buyflow/tests/test_vdg_golden.py` against `testdata/input_golden.json` and `testdata/output_golden.json`.

## 1. Authoritative SKU Catalog (Synthetic `SimpleTelecom`)
| SKU ID | Display Name | Speed | Monthly Price |
| :--- | :--- | :--- | :--- |
| `fiber-300` | Fiber 300 Mbps | 300 Mbps symmetrical | `$49.99` |
| `fiber-500` | Fiber 500 Mbps | 500 Mbps symmetrical | `$69.99` |
| `fiber-1000` | Fiber 1 Gig | 1,000 Mbps symmetrical | `$89.99` |
| `unlimited-5g-mobile` | Unlimited 5G Mobile Line | Nationwide 5G | `$35.00` |

## 2. Deterministic Discount Stacking Rules
1. **Auto-Pay Only (`autopay_enabled=true`, `bundle_mobile=false`):**
   - `autopay_discount = $10.00`, `bundle_promo_discount = $0.00`, `total_discount = $10.00`
   - `promo_code = "AUTOPAY_10"`, `promo_applied = false`
2. **Bundle Only (`bundle_mobile=true`, `autopay_enabled=false`):**
   - `autopay_discount = $0.00`, `bundle_promo_discount = $0.00`, `total_discount = $0.00`
   - `promo_code = null`, `promo_applied = false`
3. **Internet + Mobile Bundle Auto-Pay Promo (`version="v2"`, `bundle_mobile=true`, `autopay_enabled=true`):**
   - `autopay_discount = $10.00`, `bundle_promo_discount = $15.00`, `total_discount = $25.00`
   - `promo_code = "AUTOPAY_BUNDLE_25"`, `promo_applied = true`, term = `24 months`
4. **Baseline `v1` Compatibility (`version="v1"`, `bundle_mobile=true`, `autopay_enabled=true`):**
   - Bundle bonus disabled (`$0.00`); only `$10.00` Auto-Pay discount (`AUTOPAY_10`) applies.

## 3. Verbatim Legal Eligibility Copy (`v2` Eligible State)
> `Eligible for SimpleTelecom Internet + Mobile Bundle Auto-Pay Promo: Save $25.00/mo ($10 Auto-Pay + $15 Bundle bonus) for 24 months with active broadband + Unlimited 5G Mobile line enrolled in Auto-Pay.`

## 4. Exact Monthly Total Truth Table (`v2`)
| Plan | Bundle Mobile | Auto-Pay | Subtotal | Total Discount | Monthly Total | Promo Code |
| :--- | :---: | :---: | ---: | ---: | ---: | :--- |
| `fiber-300` | No | No | `$49.99` | `$0.00` | `$49.99` | `null` |
| `fiber-300` | No | Yes | `$49.99` | `$10.00` | `$39.99` | `AUTOPAY_10` |
| `fiber-300` | Yes | No | `$84.99` | `$0.00` | `$84.99` | `null` |
| `fiber-300` | Yes | Yes | `$84.99` | `$25.00` | `$59.99` | `AUTOPAY_BUNDLE_25` |
| `fiber-500` | No | No | `$69.99` | `$0.00` | `$69.99` | `null` |
| `fiber-500` | No | Yes | `$69.99` | `$10.00` | `$59.99` | `AUTOPAY_10` |
| `fiber-500` | Yes | No | `$104.99` | `$0.00` | `$104.99` | `null` |
| `fiber-500` | Yes | Yes | `$104.99` | `$25.00` | `$79.99` | `AUTOPAY_BUNDLE_25` |
| `fiber-1000` | No | No | `$89.99` | `$0.00` | `$89.99` | `null` |
| `fiber-1000` | No | Yes | `$89.99` | `$10.00` | `$79.99` | `AUTOPAY_10` |
| `fiber-1000` | Yes | No | `$124.99` | `$0.00` | `$124.99` | `null` |
| `fiber-1000` | Yes | Yes | `$124.99` | `$25.00` | `$99.99` | `AUTOPAY_BUNDLE_25` |
