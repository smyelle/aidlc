# Copyright 2026 Google LLC
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

"""Deterministic SimpleTelecom Buyflow catalog and Auto-Pay Promo pricing."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, ROUND_HALF_UP
from typing import Any

CENT = Decimal("0.01")

AUTOPAY_DISCOUNT_AMOUNT = Decimal("10.00")
BUNDLE_PROMO_BONUS_AMOUNT = Decimal("15.00")
MOBILE_ADDON_PRICE = Decimal("35.00")

BUNDLE_PROMO_CODE = "AUTOPAY_BUNDLE_25"
AUTOPAY_ONLY_CODE = "AUTOPAY_10"

BUNDLE_PROMO_ELIGIBILITY_COPY = (
    "Eligible for SimpleTelecom Internet + Mobile Bundle Auto-Pay Promo: "
    "Save $25.00/mo ($10 Auto-Pay + $15 Bundle bonus) for 24 months with "
    "active broadband + Unlimited 5G Mobile line enrolled in Auto-Pay."
)


@dataclass(frozen=True)
class BroadbandPlan:
  """Broadband plan catalog definition."""

  plan_id: str
  name: str
  speed_mbps: int
  speed_label: str
  monthly_price: Decimal
  tagline: str
  badge: str


PLANS: tuple[BroadbandPlan, ...] = (
    BroadbandPlan(
        plan_id="fiber-300",
        name="Fiber 300 Mbps",
        speed_mbps=300,
        speed_label="300 Mbps symmetrical",
        monthly_price=Decimal("49.99"),
        tagline="Reliable everyday streaming, remote work, and smart home Wi-Fi.",
        badge="Essential",
    ),
    BroadbandPlan(
        plan_id="fiber-500",
        name="Fiber 500 Mbps",
        speed_mbps=500,
        speed_label="500 Mbps symmetrical",
        monthly_price=Decimal("69.99"),
        tagline="Multi-device 4K streaming, cloud backups, and low-latency calls.",
        badge="Most Popular",
    ),
    BroadbandPlan(
        plan_id="fiber-1000",
        name="Fiber 1 Gig",
        speed_mbps=1000,
        speed_label="1,000 Mbps symmetrical",
        monthly_price=Decimal("89.99"),
        tagline="Maximum gigabit throughput for power households and creators.",
        badge="Fastest",
    ),
)

PLAN_MAP: dict[str, BroadbandPlan] = {plan.plan_id: plan for plan in PLANS}


def _money(value: Decimal) -> float:
  """Round a Decimal to 2 decimal places and return a JSON-ready float."""
  return float(value.quantize(CENT, rounding=ROUND_HALF_UP))


def get_catalog(version: str = "v2") -> dict[str, Any]:
  """Return SimpleTelecom broadband plans, mobile add-on, and promo metadata."""
  normalized_version = "v1" if str(version).strip().lower() == "v1" else "v2"
  promos: dict[str, Any] = {
      "autopay_discount": {
          "code": AUTOPAY_ONLY_CODE,
          "amount": _money(AUTOPAY_DISCOUNT_AMOUNT),
          "description": "Save $10.00/mo when enrolled in Auto-Pay.",
      },
      "bundle_autopay_promo": {
          "enabled": normalized_version == "v2",
          "code": BUNDLE_PROMO_CODE,
          "bonus_amount": _money(BUNDLE_PROMO_BONUS_AMOUNT),
          "total_savings": _money(
              AUTOPAY_DISCOUNT_AMOUNT + BUNDLE_PROMO_BONUS_AMOUNT
          ),
          "term_months": 24,
          "eligibility_copy": BUNDLE_PROMO_ELIGIBILITY_COPY,
      },
  }
  return {
      "version": normalized_version,
      "plans": [
          {
              "plan_id": plan.plan_id,
              "name": plan.name,
              "speed_mbps": plan.speed_mbps,
              "speed_label": plan.speed_label,
              "monthly_price": _money(plan.monthly_price),
              "tagline": plan.tagline,
              "badge": plan.badge,
          }
          for plan in PLANS
      ],
      "mobile_addon": {
          "addon_id": "unlimited-5g-mobile",
          "name": "Unlimited 5G Mobile Line",
          "monthly_price": _money(MOBILE_ADDON_PRICE),
          "description": "Unlimited 5G talk, text, and nationwide data on SimpleTelecom Mobile.",
      },
      "promos": promos,
  }


def calculate_quote(
    plan_id: str,
    bundle_mobile: bool,
    autopay_enabled: bool,
    version: str = "v2",
    promo_discount_usd: float | None = None,
    promo_term_months: int | None = None,
) -> dict[str, Any]:
  """Compute deterministic monthly quote and promo eligibility breakdown."""
  plan = PLAN_MAP.get((plan_id or "").strip())
  if plan is None:
    valid_ids = ", ".join(PLAN_MAP.keys())
    raise ValueError(
        f"Unknown plan_id '{plan_id}'. Valid plans are: {valid_ids}."
    )

  normalized_version = "v1" if str(version).strip().lower() == "v1" else "v2"
  base_internet = plan.monthly_price
  mobile_addon = MOBILE_ADDON_PRICE if bundle_mobile else Decimal("0.00")
  subtotal = base_internet + mobile_addon

  is_custom_promo = (
      normalized_version == "v2"
      and (
          (promo_discount_usd is not None and round(float(promo_discount_usd), 2) != 25.0)
          or (promo_term_months is not None and int(promo_term_months) != 24)
      )
  )
  resolved_total_promo = (
      Decimal(str(round(float(promo_discount_usd), 2)))
      if promo_discount_usd is not None
      else (AUTOPAY_DISCOUNT_AMOUNT + BUNDLE_PROMO_BONUS_AMOUNT)
  )
  resolved_term = int(promo_term_months) if promo_term_months is not None else 24
  resolved_bonus = max(Decimal("0.00"), resolved_total_promo - AUTOPAY_DISCOUNT_AMOUNT)
  effective_autopay_amt = min(AUTOPAY_DISCOUNT_AMOUNT, resolved_total_promo) if is_custom_promo else AUTOPAY_DISCOUNT_AMOUNT

  autopay_discount = (
      effective_autopay_amt if autopay_enabled else Decimal("0.00")
  )

  bundle_promo_eligible = (
      normalized_version == "v2" and bundle_mobile and autopay_enabled
  )
  bundle_promo_discount = (
      resolved_bonus if bundle_promo_eligible else Decimal("0.00")
  )
  total_discount = autopay_discount + bundle_promo_discount
  monthly_total = max(Decimal("0.00"), subtotal - total_discount)

  custom_code = (
      f"AUTOPAY_BUNDLE_{int(resolved_total_promo)}"
      if is_custom_promo
      else BUNDLE_PROMO_CODE
  )

  if bundle_promo_eligible:
    promo_applied = True
    promo_code: str | None = custom_code
    eligibility_copy = (
        f"Eligible for SimpleTelecom Internet + Mobile Bundle Auto-Pay Promo: "
        f"Save ${_money(resolved_total_promo):.2f}/mo "
        f"(${_money(effective_autopay_amt):.0f} Auto-Pay + ${_money(resolved_bonus):.0f} Bundle bonus) "
        f"for {resolved_term} months with active broadband + Unlimited 5G Mobile line enrolled in Auto-Pay."
        if is_custom_promo
        else BUNDLE_PROMO_ELIGIBILITY_COPY
    )
  elif autopay_enabled:
    promo_applied = False
    promo_code = AUTOPAY_ONLY_CODE
    if normalized_version == "v2":
      eligibility_copy = (
          f"Auto-Pay discount applied (${_money(effective_autopay_amt):.2f}/mo). Add Unlimited 5G Mobile Line "
          f"to unlock an additional ${_money(resolved_bonus):.2f}/mo (${_money(resolved_total_promo):.2f}/mo total savings) "
          f"for {resolved_term} months with the SimpleTelecom Internet + Mobile Bundle Auto-Pay Promo."
          if is_custom_promo
          else (
              "Auto-Pay discount applied ($10.00/mo). Add Unlimited 5G Mobile Line "
              "to unlock an additional $15.00/mo ($25.00/mo total savings) for 24 "
              "months with the SimpleTelecom Internet + Mobile Bundle Auto-Pay Promo."
          )
      )
    else:
      eligibility_copy = (
          "Auto-Pay discount applied: Save $10.00/mo with active Auto-Pay."
      )
  elif bundle_mobile:
    promo_applied = False
    promo_code = None
    if normalized_version == "v2":
      eligibility_copy = (
          f"Enroll in Auto-Pay to unlock the SimpleTelecom Internet + Mobile "
          f"Bundle Auto-Pay Promo and save ${_money(resolved_total_promo):.2f}/mo "
          f"for {resolved_term} months."
          if is_custom_promo
          else (
              "Enroll in Auto-Pay to unlock the SimpleTelecom Internet + Mobile "
              "Bundle Auto-Pay Promo and save $25.00/mo ($10 Auto-Pay + $15 Bundle "
              "bonus) for 24 months."
          )
      )
    else:
      eligibility_copy = (
          "Enroll in Auto-Pay to save $10.00/mo on your monthly SimpleTelecom bill."
      )
  else:
    promo_applied = False
    promo_code = None
    if normalized_version == "v2":
      eligibility_copy = (
          f"Bundle an Unlimited 5G Mobile Line with Auto-Pay to unlock the "
          f"SimpleTelecom Internet + Mobile Bundle Auto-Pay Promo: save ${_money(resolved_total_promo):.2f}/mo "
          f"for {resolved_term} months."
          if is_custom_promo
          else (
              "Bundle an Unlimited 5G Mobile Line with Auto-Pay to unlock the "
              "SimpleTelecom Internet + Mobile Bundle Auto-Pay Promo: save $25.00/mo "
              "($10 Auto-Pay + $15 Bundle bonus) for 24 months."
          )
      )
    else:
      eligibility_copy = (
          "Enroll in Auto-Pay to save $10.00/mo on your monthly broadband bill."
      )

  return {
      "version": normalized_version,
      "plan_id": plan.plan_id,
      "plan_name": plan.name,
      "bundle_mobile": bool(bundle_mobile),
      "autopay_enabled": bool(autopay_enabled),
      "base_internet_price": _money(base_internet),
      "mobile_addon_price": _money(mobile_addon),
      "subtotal": _money(subtotal),
      "autopay_discount": _money(autopay_discount),
      "bundle_promo_discount": _money(bundle_promo_discount),
      "total_discount": _money(total_discount),
      "monthly_total": _money(monthly_total),
      "promo_applied": promo_applied,
      "promo_code": promo_code,
      "eligibility_copy": eligibility_copy,
  }
