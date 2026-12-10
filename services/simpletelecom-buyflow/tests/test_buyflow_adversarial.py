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
"""Adversarial regression tests for SimpleTelecom Buyflow (Gate 2)."""

from __future__ import annotations

import concurrent.futures
import json
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

SERVICE_ROOT = Path(__file__).resolve().parents[1]
if str(SERVICE_ROOT) not in sys.path:
    sys.path.insert(0, str(SERVICE_ROOT))

from buyflow.app import create_app  # noqa: E402
from buyflow.pricing import calculate_quote  # noqa: E402
from buyflow.telemetry import TelemetryStore  # noqa: E402


@pytest.fixture()
def isolated_buyflow_dir(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
    """Configure isolated offline state for every Buyflow adversarial test."""
    offline_dir = tmp_path / "buyflow_adv"
    offline_dir.mkdir(parents=True, exist_ok=True)
    monkeypatch.setenv("AIDLC_OFFLINE", "true")
    monkeypatch.setenv("AIDLC_OFFLINE_DIR", str(offline_dir))
    monkeypatch.setenv("BUYFLOW_VERSION", "v2")
    monkeypatch.setenv("BUYFLOW_FORCE_VERIFY_FAIL", "false")
    return offline_dir


@pytest.mark.parametrize(
    "bad_email",
    [
        "",
        "notanemail",
        "a@b.c",
        "a@b..com",
        "a @simpletelecom.com",
        "user@simpletelecom.com\nBcc:evil@example.com",
    ],
)
def test_checkout_rejects_malformed_emails(
    isolated_buyflow_dir: Path, bad_email: str
) -> None:
    """Malformed emails (including consecutive dots like a@b..com) must be rejected."""
    client = TestClient(create_app(telemetry_store=TelemetryStore()))
    resp = client.post(
        "/api/checkout",
        json={
            "customer_name": "Alex Rivera",
            "customer_email": bad_email,
            "plan_id": "fiber-500",
            "bundle_mobile": True,
            "autopay_enabled": True,
        },
    )
    assert resp.status_code in (400, 422), (
        f"Malformed email {bad_email!r} unexpectedly accepted with HTTP {resp.status_code}"
    )


def test_pricing_v1_vs_v2_invariants_across_all_combinations() -> None:
    """Verify exact decimal pricing invariants across all 24 plan/bundle/autopay/version states."""
    for version in ("v1", "v2"):
        for plan_id, base in (
            ("fiber-300", 49.99),
            ("fiber-500", 69.99),
            ("fiber-1000", 89.99),
        ):
            for bundle in (False, True):
                for autopay in (False, True):
                    q = calculate_quote(plan_id, bundle, autopay, version=version)
                    exp_mobile = 35.0 if bundle else 0.0
                    exp_sub = round(base + exp_mobile, 2)
                    exp_ap = 10.0 if autopay else 0.0
                    exp_bp = 15.0 if (version == "v2" and bundle and autopay) else 0.0
                    exp_disc = round(exp_ap + exp_bp, 2)
                    exp_total = round(exp_sub - exp_disc, 2)
                    assert q["subtotal"] == exp_sub
                    assert q["autopay_discount"] == exp_ap
                    assert q["bundle_promo_discount"] == exp_bp
                    assert q["total_discount"] == exp_disc
                    assert q["monthly_total"] == exp_total
                    assert q["promo_applied"] is (
                        version == "v2" and bundle and autopay
                    )


def test_concurrent_checkouts_preserve_all_telemetry_records(
    isolated_buyflow_dir: Path,
) -> None:
    """30 concurrent checkouts must lose zero telemetry records and leave valid JSON."""
    client = TestClient(create_app(telemetry_store=TelemetryStore()))

    def _checkout(i: int) -> dict[str, object]:
        r = client.post(
            "/api/checkout",
            json={
                "customer_name": f"Customer {i}",
                "customer_email": f"cust{i}@simpletelecom.com",
                "plan_id": "fiber-500",
                "bundle_mobile": (i % 2 == 0),
                "autopay_enabled": True,
            },
        )
        assert r.status_code == 200
        return r.json()

    with concurrent.futures.ThreadPoolExecutor(max_workers=10) as ex:
        results = list(ex.map(_checkout, range(30)))

    order_ids = {r["order_id"] for r in results}
    assert len(order_ids) == 30

    tel = client.get("/api/telemetry?limit=100").json()
    assert tel["order_count"] == 30

    raw_file = isolated_buyflow_dir / "buyflow_telemetry.json"
    parsed = json.loads(raw_file.read_text(encoding="utf-8"))
    assert len(parsed) == 30
