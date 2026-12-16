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

"""Unit, contract, and security tests for SimpleTelecom Buyflow."""

from __future__ import annotations

import json
import re
import sys
from datetime import datetime
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

SERVICE_ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = SERVICE_ROOT if (SERVICE_ROOT / ".agents").is_dir() else SERVICE_ROOT.parents[1]
if str(SERVICE_ROOT) not in sys.path:
  sys.path.insert(0, str(SERVICE_ROOT))

from buyflow.app import STRICT_CSP, create_app  # noqa: E402
from buyflow.config import load_settings  # noqa: E402
from buyflow.pricing import (  # noqa: E402
    BUNDLE_PROMO_CODE,
    BUNDLE_PROMO_ELIGIBILITY_COPY,
    calculate_quote,
)
from buyflow.telemetry import TelemetryStore, build_stage_event_row  # noqa: E402


def _parse_bq_table_columns(
    sql_path: Path, table_name: str
) -> dict[str, tuple[str, bool]]:
  """Parse column_name -> (bq_type, not_null) directly from infra/02_bq_schema.sql."""
  sql_text = sql_path.read_text(encoding="utf-8")
  pattern = re.compile(
      rf"CREATE TABLE IF NOT EXISTS\s+`[^`]+\.{re.escape(table_name)}`\s*\((.*?)\);",
      re.DOTALL | re.IGNORECASE,
  )
  match = pattern.search(sql_text)
  assert match is not None, f"Table {table_name} not found in {sql_path}"
  body = match.group(1)
  columns: dict[str, tuple[str, bool]] = {}
  for raw_line in body.splitlines():
    line = raw_line.split("--", 1)[0].strip().rstrip(",")
    if not line:
      continue
    parts = line.split()
    col_name = parts[0]
    col_type = parts[1].upper()
    not_null = "NOT NULL" in line.upper()
    columns[col_name] = (col_type, not_null)
  return columns


@pytest.fixture()
def isolated_env(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
  """Configure isolated offline state for every test."""
  offline_dir = tmp_path / "offline_state"
  offline_dir.mkdir(parents=True, exist_ok=True)
  monkeypatch.setenv("AIDLC_OFFLINE", "true")
  monkeypatch.setenv("AIDLC_OFFLINE_DIR", str(offline_dir))
  monkeypatch.setenv("BUYFLOW_VERSION", "v2")
  monkeypatch.setenv("BUYFLOW_FORCE_VERIFY_FAIL", "false")
  return offline_dir


@pytest.fixture()
def client(isolated_env: Path) -> TestClient:
  """Return a fresh FastAPI TestClient per test."""
  del isolated_env
  return TestClient(create_app())


def test_healthz_and_plans_v2(client: TestClient) -> None:
  for health_path in ("/health", "/healthz"):
    health = client.get(health_path)
    assert health.status_code == 200
    body = health.json()
    assert body == {
        "status": "ok",
        "service": "simpletelecom-buyflow",
        "version": "v2",
        "verify_fail_mode": False,
    }

  plans_resp = client.get("/api/plans")
  assert plans_resp.status_code == 200
  catalog = plans_resp.json()
  assert catalog["version"] == "v2"
  plan_prices = {p["plan_id"]: p["monthly_price"] for p in catalog["plans"]}
  assert plan_prices == {
      "fiber-300": 49.99,
      "fiber-500": 69.99,
      "fiber-1000": 89.99,
  }
  assert catalog["mobile_addon"]["name"] == "Unlimited 5G Mobile Line"
  assert catalog["mobile_addon"]["monthly_price"] == 35.00
  assert catalog["promos"]["autopay_discount"]["amount"] == 10.00
  assert catalog["promos"]["bundle_autopay_promo"]["enabled"] is True
  assert catalog["promos"]["bundle_autopay_promo"]["bonus_amount"] == 15.00
  assert catalog["promos"]["bundle_autopay_promo"]["total_savings"] == 25.00
  assert (
      catalog["promos"]["bundle_autopay_promo"]["eligibility_copy"]
      == BUNDLE_PROMO_ELIGIBILITY_COPY
  )


@pytest.mark.parametrize(
    ("plan_id", "base_price"),
    [
        ("fiber-300", 49.99),
        ("fiber-500", 69.99),
        ("fiber-1000", 89.99),
    ],
)
def test_quote_all_combinations_v2(
    client: TestClient, plan_id: str, base_price: float
) -> None:
  # 1. Broadband only
  resp = client.post(
      "/api/quote",
      json={
          "plan_id": plan_id,
          "bundle_mobile": False,
          "autopay_enabled": False,
      },
  )
  assert resp.status_code == 200
  q = resp.json()
  assert q["base_internet_price"] == base_price
  assert q["mobile_addon_price"] == 0.0
  assert q["subtotal"] == base_price
  assert q["autopay_discount"] == 0.0
  assert q["bundle_promo_discount"] == 0.0
  assert q["total_discount"] == 0.0
  assert q["monthly_total"] == base_price
  assert q["promo_applied"] is False
  assert q["promo_code"] is None

  # 2. Broadband + Auto-Pay only ($10 off)
  resp = client.post(
      "/api/quote",
      json={
          "plan_id": plan_id,
          "bundle_mobile": False,
          "autopay_enabled": True,
      },
  )
  assert resp.status_code == 200
  q = resp.json()
  assert q["subtotal"] == base_price
  assert q["autopay_discount"] == 10.0
  assert q["bundle_promo_discount"] == 0.0
  assert q["total_discount"] == 10.0
  assert q["monthly_total"] == round(base_price - 10.0, 2)
  assert q["promo_applied"] is False
  assert q["promo_code"] == "AUTOPAY_10"

  # 3. Broadband + Mobile Bundle without Auto-Pay ($0 off)
  resp = client.post(
      "/api/quote",
      json={
          "plan_id": plan_id,
          "bundle_mobile": True,
          "autopay_enabled": False,
      },
  )
  assert resp.status_code == 200
  q = resp.json()
  assert q["mobile_addon_price"] == 35.0
  assert q["subtotal"] == round(base_price + 35.0, 2)
  assert q["autopay_discount"] == 0.0
  assert q["bundle_promo_discount"] == 0.0
  assert q["total_discount"] == 0.0
  assert q["monthly_total"] == round(base_price + 35.0, 2)
  assert q["promo_applied"] is False
  assert q["promo_code"] is None

  # 4. Broadband + Mobile Bundle + Auto-Pay ($25 off in v2)
  resp = client.post(
      "/api/quote",
      json={
          "plan_id": plan_id,
          "bundle_mobile": True,
          "autopay_enabled": True,
      },
  )
  assert resp.status_code == 200
  q = resp.json()
  assert q["base_internet_price"] == base_price
  assert q["mobile_addon_price"] == 35.0
  assert q["subtotal"] == round(base_price + 35.0, 2)
  assert q["autopay_discount"] == 10.0
  assert q["bundle_promo_discount"] == 15.0
  assert q["total_discount"] == 25.0
  assert q["monthly_total"] == round(base_price + 35.0 - 25.0, 2)
  assert q["promo_applied"] is True
  assert q["promo_code"] == BUNDLE_PROMO_CODE
  assert q["eligibility_copy"] == BUNDLE_PROMO_ELIGIBILITY_COPY


def test_v1_baseline_disables_bundle_bonus(
    monkeypatch: pytest.MonkeyPatch, isolated_env: Path
) -> None:
  del isolated_env
  monkeypatch.setenv("BUYFLOW_VERSION", "v1")
  v1_client = TestClient(create_app())

  plans = v1_client.get("/api/plans").json()
  assert plans["version"] == "v1"
  assert plans["promos"]["bundle_autopay_promo"]["enabled"] is False

  resp = v1_client.post(
      "/api/quote",
      json={
          "plan_id": "fiber-500",
          "bundle_mobile": True,
          "autopay_enabled": True,
      },
  )
  assert resp.status_code == 200
  q = resp.json()
  assert q["version"] == "v1"
  assert q["subtotal"] == 104.99
  assert q["autopay_discount"] == 10.0
  assert q["bundle_promo_discount"] == 0.0
  assert q["total_discount"] == 10.0
  assert q["monthly_total"] == 94.99
  assert q["promo_applied"] is False
  assert q["promo_code"] == "AUTOPAY_10"


def test_invalid_plan_rejected(client: TestClient) -> None:
  resp = client.post(
      "/api/quote",
      json={"plan_id": "fiber-9999", "bundle_mobile": False, "autopay_enabled": False},
  )
  assert resp.status_code == 400


def test_checkout_validation_errors(client: TestClient) -> None:
  bad_email = client.post(
      "/api/checkout",
      json={
          "customer_name": "Alex Rivera",
          "customer_email": "not-an-email",
          "plan_id": "fiber-500",
          "bundle_mobile": True,
          "autopay_enabled": True,
      },
  )
  assert bad_email.status_code == 422

  bad_name = client.post(
      "/api/checkout",
      json={
          "customer_name": " ",
          "customer_email": "alex.rivera@simpletelecom.com",
          "plan_id": "fiber-500",
      },
  )
  assert bad_name.status_code in (400, 422)

  bad_play = client.post(
      "/api/checkout",
      json={
          "customer_name": "Alex Rivera",
          "customer_email": "alex.rivera@simpletelecom.com",
          "plan_id": "fiber-500",
          "play_id": "../escape",
      },
  )
  assert bad_play.status_code == 400


def test_checkout_and_offline_telemetry_stats(
    client: TestClient, isolated_env: Path
) -> None:
  first = client.post(
      "/api/checkout",
      json={
          "customer_name": "Alex Rivera",
          "customer_email": "alex.rivera@simpletelecom.com",
          "plan_id": "fiber-500",
          "bundle_mobile": True,
          "autopay_enabled": True,
          "play_id": "P1-BUYFLOW-001",
      },
  )
  assert first.status_code == 200
  first_body = first.json()
  assert first_body["status"] == "CONFIRMED"
  assert first_body["order_id"].startswith("ST-")
  assert first_body["telemetry_emitted"] is True
  assert first_body["telemetry_event_id"]
  assert first_body["telemetry_mode"] == "offline"
  assert first_body["customer_email_masked"] == "a***@simpletelecom.com"
  assert first_body["quote"]["monthly_total"] == 79.99
  assert first_body["quote"]["promo_code"] == BUNDLE_PROMO_CODE

  second = client.post(
      "/api/checkout",
      json={
          "customer_name": "Jordan Patel",
          "customer_email": "jordan.patel@simpletelecom.com",
          "plan_id": "fiber-300",
          "bundle_mobile": False,
          "autopay_enabled": False,
          "play_id": "P1-BUYFLOW-001",
      },
  )
  assert second.status_code == 200

  telemetry_file = isolated_env / "buyflow_telemetry.json"
  assert telemetry_file.exists()
  persisted = json.loads(telemetry_file.read_text(encoding="utf-8"))
  assert len(persisted) == 2
  # Verify raw email is never stored in telemetry details
  serialized = json.dumps(persisted)
  assert "alex.rivera@simpletelecom.com" not in serialized
  assert "a***@simpletelecom.com" in serialized

  summary_resp = client.get("/api/telemetry")
  assert summary_resp.status_code == 200
  summary = summary_resp.json()
  assert summary["mode"] == "offline"
  assert summary["order_count"] == 2
  assert summary["bundle_attach_rate"] == 50.0
  assert summary["autopay_attach_rate"] == 50.0
  assert summary["promo_attach_rate"] == 50.0
  assert summary["total_monthly_revenue"] == round(79.99 + 49.99, 2)
  assert len(summary["recent_events"]) == 2
  assert summary["recent_events"][0]["stage"] == "09_OPERATE"


def test_bq_stage_events_row_contract_matches_sql_schema() -> None:
  sql_path = REPO_ROOT / "infra" / "02_bq_schema.sql"
  if sql_path.exists():
    schema = _parse_bq_table_columns(sql_path, "stage_events")
  else:
    schema = {
        "event_id": ("STRING", True),
        "event_ts": ("TIMESTAMP", True),
        "play_id": ("STRING", True),
        "stage": ("STRING", True),
        "agent_name": ("STRING", False),
        "actor_surface": ("STRING", False),
        "model_id": ("STRING", False),
        "artifact_uri": ("STRING", False),
        "artifact_sha256": ("STRING", False),
        "policy_status": ("STRING", False),
        "latency_ms": ("INT64", False),
        "details_json": ("STRING", False),
    }

  quote = calculate_quote(
      plan_id="fiber-1000",
      bundle_mobile=True,
      autopay_enabled=True,
      version="v2",
  )
  row, pubsub_payload = build_stage_event_row(
      play_id="P1-BUYFLOW-001",
      order_id="ST-ABCD1234",
      quote=quote,
      customer_email="maya.chen@simpletelecom.com",
      latency_ms=14,
  )

  assert set(row.keys()) == set(schema.keys())

  for col_name, (col_type, not_null) in schema.items():
    val = row[col_name]
    if not_null:
      assert val is not None, f"{col_name} is NOT NULL in 02_bq_schema.sql"
    if val is None:
      continue
    if col_type == "STRING":
      assert isinstance(val, str), f"{col_name} must be str"
    elif col_type == "TIMESTAMP":
      assert isinstance(val, str) and val.endswith("Z")
      datetime.fromisoformat(val.replace("Z", "+00:00"))
    elif col_type == "INT64":
      assert isinstance(val, int) and not isinstance(val, bool)
    else:
      pytest.fail(f"Unexpected BigQuery type {col_type} for {col_name}")

  assert row["stage"] == "09_OPERATE"
  assert row["agent_name"] == "SimpleTelecom Buyflow"
  assert row["actor_surface"] == "ANTIGRAVITY"
  assert row["model_id"] == "gemini-3.5-flash-lite"
  assert row["artifact_uri"] is None
  assert row["artifact_sha256"] is None
  assert row["policy_status"] == "PASS"

  details = json.loads(row["details_json"])
  assert details["event_type"] == "CONVERSION_TELEMETRY"
  assert details["order_id"] == "ST-ABCD1234"
  assert details["plan_id"] == "fiber-1000"
  assert details["bundle_mobile"] is True
  assert details["autopay_enabled"] is True
  assert details["promo_applied"] is True
  assert details["promo_code"] == BUNDLE_PROMO_CODE
  assert details["total_discount"] == 25.0
  assert details["monthly_total"] == 99.99
  assert details["buyflow_version"] == "v2"
  assert details["customer_email_masked"] == "m***@simpletelecom.com"

  assert pubsub_payload["event_type"] == "CONVERSION_TELEMETRY"
  assert pubsub_payload["stage"] == "09_OPERATE"
  assert pubsub_payload["event_id"] == row["event_id"]


def test_live_bq_insert_errors_raise_and_success_publishes(
    isolated_env: Path,
) -> None:
  del isolated_env
  settings = load_settings()
  quote = calculate_quote("fiber-500", True, True, version="v2")

  class _FailingBQ:
    def insert_rows_json(self, table_id: str, rows: list[dict[str, Any]]) -> list[Any]:
      del table_id, rows
      return [{"index": 0, "errors": [{"reason": "invalid", "message": "bad row"}]}]

  class _StubFuture:
    def result(self, timeout: float = 10.0) -> str:
      del timeout
      return "msg-1"

  class _StubPublisher:
    def __init__(self) -> None:
      self.published: list[tuple[str, bytes, dict[str, Any]]] = []

    def topic_path(self, project: str, topic: str) -> str:
      return f"projects/{project}/topics/{topic}"

    def publish(self, topic: str, data: bytes, **attrs: Any) -> _StubFuture:
      self.published.append((topic, data, attrs))
      return _StubFuture()

  failing_store = TelemetryStore(
      bq_client=_FailingBQ(), pubsub_publisher=_StubPublisher()
  )
  with pytest.raises(RuntimeError, match="BigQuery streaming insert failed"):
    failing_store.emit_conversion(
        settings=settings,
        play_id="P1-BUYFLOW-001",
        order_id="ST-FAIL0001",
        quote=quote,
        customer_email="ops@simpletelecom.com",
        latency_ms=5,
        offline=False,
    )

  class _OkBQ:
    def __init__(self) -> None:
      self.inserts: list[tuple[str, list[dict[str, Any]]]] = []

    def insert_rows_json(self, table_id: str, rows: list[dict[str, Any]]) -> list[Any]:
      self.inserts.append((table_id, rows))
      return []

  ok_bq = _OkBQ()
  pub = _StubPublisher()
  live_store = TelemetryStore(bq_client=ok_bq, pubsub_publisher=pub)
  result = live_store.emit_conversion(
      settings=settings,
      play_id="P1-BUYFLOW-001",
      order_id="ST-LIVE0001",
      quote=quote,
      customer_email="ops@simpletelecom.com",
      latency_ms=9,
      offline=False,
  )
  assert result["telemetry_emitted"] is True
  assert result["mode"] == "live"
  assert len(ok_bq.inserts) == 1
  assert ok_bq.inserts[0][0].endswith(".stage_events")
  assert len(pub.published) == 1
  topic, payload_bytes, attrs = pub.published[0]
  assert topic.endswith("/topics/aidlc-stage-events")
  assert attrs["event_type"] == "CONVERSION_TELEMETRY"
  decoded = json.loads(payload_bytes.decode("utf-8"))
  assert decoded["details"]["order_id"] == "ST-LIVE0001"


def test_toggleable_verify_failure_runtime_and_env(
    monkeypatch: pytest.MonkeyPatch, isolated_env: Path
) -> None:
  del isolated_env
  app_client = TestClient(create_app())

  # Default passes
  assert app_client.get("/api/verify/check").status_code == 200
  assert app_client.get("/api/verify/check").json()["status"] == "VERIFY_PASS"

  # Runtime toggle on -> 503 VERIFY_FAIL
  toggled_on = app_client.post(
      "/api/verify/toggle-failure", json={"enabled": True}
  )
  assert toggled_on.status_code == 200
  assert toggled_on.json()["verify_fail_mode"] is True

  fail_check = app_client.get("/api/verify/check")
  assert fail_check.status_code == 503
  assert fail_check.json()["status"] == "VERIFY_FAIL"
  assert (
      fail_check.json()["reason"] == "Simulated promo calculation regression"
  )
  assert app_client.get("/healthz").json()["verify_fail_mode"] is True

  # Runtime toggle off -> 200 VERIFY_PASS
  toggled_off = app_client.post(
      "/api/verify/toggle-failure", json={"enabled": False}
  )
  assert toggled_off.status_code == 200
  assert toggled_off.json()["verify_fail_mode"] is False
  assert app_client.get("/api/verify/check").status_code == 200

  # Env var BUYFLOW_FORCE_VERIFY_FAIL=true on fresh app instance -> 503
  monkeypatch.setenv("BUYFLOW_FORCE_VERIFY_FAIL", "true")
  env_client = TestClient(create_app())
  env_status = env_client.get("/api/verify/status").json()
  assert env_status["verify_fail_mode"] is True
  assert env_status["env_forced"] is True
  assert env_client.get("/api/verify/check").status_code == 503


def test_security_headers_and_strict_csp_all_routes(
    client: TestClient,
) -> None:
  for route in (
      "/",
      "/health",
      "/healthz",
      "/api/plans",
      "/api/telemetry",
      "/api/verify/status",
      "/static/buyflow.js",
      "/static/buyflow.css",
  ):
    resp = client.get(route)
    assert resp.status_code == 200, f"Unexpected status on {route}"
    assert resp.headers["Content-Security-Policy"] == STRICT_CSP
    assert resp.headers["X-Frame-Options"] == "DENY"
    assert resp.headers["X-Content-Type-Options"] == "nosniff"
    assert resp.headers["Referrer-Policy"] == "no-referrer"
    if route.startswith("/api/"):
      assert resp.headers.get("Cache-Control") == "no-store"


def test_static_security_and_compliance_controls() -> None:
  html = (SERVICE_ROOT / "buyflow" / "static" / "index.html").read_text(
      encoding="utf-8"
  )
  js = (SERVICE_ROOT / "buyflow" / "static" / "buyflow.js").read_text(
      encoding="utf-8"
  )

  # Zero unsafe DOM sinks in JS or HTML
  for forbidden in (
      "innerHTML",
      "outerHTML",
      "insertAdjacentHTML",
      "document.write",
  ):
    assert forbidden not in js, f"Forbidden DOM API {forbidden} in buyflow.js"
    assert forbidden not in html, f"Forbidden DOM API {forbidden} in index.html"

  # Zero inline scripts, inline styles, style= attributes, or on* handlers in HTML
  assert "<style" not in html.lower()
  assert re.search(r"<script(?![^>]*\bsrc=)", html, re.IGNORECASE) is None
  assert re.search(r"\bstyle\s*=", html, re.IGNORECASE) is None
  assert re.search(r"\bon[a-z]+\s*=", html, re.IGNORECASE) is None

  # Apache-2.0 header on every .py and .js file under services/simpletelecom-buyflow
  for path in list(SERVICE_ROOT.rglob("*.py")) + list(
      SERVICE_ROOT.rglob("*.js")
  ):
    text = path.read_text(encoding="utf-8")
    assert "Copyright 2026 Google LLC" in text, f"Missing copyright in {path}"
    assert (
        "Apache License, Version 2.0" in text
    ), f"Missing Apache-2.0 header in {path}"

  # Verify Antigravity governance assets exist and contain zero deprecated models or banned names
  expected_agent_files = [
      REPO_ROOT / ".agents" / "rules" / "buyflow_rules.md",
      REPO_ROOT / ".agents" / "skills" / "pull-play-spec" / "SKILL.md",
      REPO_ROOT / ".agents" / "skills" / "maker-checker-review" / "SKILL.md",
      REPO_ROOT / ".agents" / "skills" / "p0-hotfix-fasttrack" / "SKILL.md",
  ]
  banned_tokens = (
      "Agent" + "space",
      "Gemini Code " + "Assist",
      "gemini-" + "2.5-pro",
      "gemini-" + "2.5-flash",
      "gemini-" + "3.5-flash\"",
      "gemini-" + "4-argon",
      "claude-" + "sonnet-4-5",
  )
  for agent_file in expected_agent_files:
    assert agent_file.exists(), f"Missing Antigravity governance asset {agent_file}"
    content = agent_file.read_text(encoding="utf-8")
    for token in banned_tokens:
      assert token not in content, f"Banned token {token} found in {agent_file}"


def test_release_context_canary_and_governed_promo_checkout(
    client: TestClient,
) -> None:
  """Verify /api/release-context, ?play_id= canary routing, and dynamic promo quote/checkout."""
  r_default = client.get("/api/release-context")
  assert r_default.status_code == 200
  ctx = r_default.json()
  assert ctx["play_id"] == "P1-BUYFLOW-001"
  assert ctx["promo_discount_usd"] == 25.0
  assert ctx["promo_term_months"] == 24
  assert ctx["canary_preview"] is False

  r_canary = client.get("/api/release-context?play_id=WF-20261213-007")
  assert r_canary.status_code == 200
  c_ctx = r_canary.json()
  assert c_ctx["play_id"] == "WF-20261213-007"
  assert c_ctx["canary_preview"] is True

  # Path traversal rejected with HTTP 400
  assert client.get("/api/release-context?play_id=../bad").status_code == 400

  # Custom governed promo ($30/mo for 18 months -> $10 Auto-Pay + $20 Bundle bonus)
  r_quote = client.post(
      "/api/quote",
      json={
          "plan_id": "fiber-500",
          "bundle_mobile": True,
          "autopay_enabled": True,
          "promo_discount_usd": 30.0,
          "promo_term_months": 18,
      },
  )
  assert r_quote.status_code == 200
  q = r_quote.json()
  assert q["total_discount"] == 30.0
  assert q["bundle_promo_discount"] == 20.0
  assert q["monthly_total"] == pytest.approx(74.99)
  assert q["promo_code"] == "AUTOPAY_BUNDLE_30"
  assert "18 months" in q["eligibility_copy"]

  r_chk = client.post(
      "/api/checkout",
      json={
          "customer_name": "Taylor Jordan",
          "customer_email": "taylor.jordan@simpletelecom.com",
          "plan_id": "fiber-500",
          "bundle_mobile": True,
          "autopay_enabled": True,
          "play_id": "WF-20261213-007",
          "promo_discount_usd": 30.0,
          "promo_term_months": 18,
      },
  )
  assert r_chk.status_code == 200
  chk = r_chk.json()
  assert chk["play_id"] == "WF-20261213-007"
  assert chk["quote"]["total_discount"] == 30.0


def test_buyflow_iap_es256_jwt_verification_and_fail_closed(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
  import time
  from cryptography.hazmat.primitives import serialization
  from cryptography.hazmat.primitives.asymmetric import ec
  from google.auth import jwt as google_jwt
  from google.auth.crypt import es256
  from google.oauth2 import id_token
  import buyflow.iap_auth as buyflow_iap_mod

  expected_aud = (
      "/projects/1076501109559/locations/us-central1/services/simpletelecom-buyflow"
  )
  priv = ec.generate_private_key(ec.SECP256R1())
  pub_pem = priv.public_key().public_bytes(
      serialization.Encoding.PEM,
      serialization.PublicFormat.SubjectPublicKeyInfo,
  ).decode("utf-8")
  priv_pem = priv.private_bytes(
      serialization.Encoding.PEM,
      serialization.PrivateFormat.PKCS8,
      serialization.NoEncryption(),
  )
  signer = es256.ES256Signer.from_string(priv_pem, key_id="bf-iap-k1")
  certs_bytes = json.dumps({"bf-iap-k1": pub_pem}).encode("utf-8")

  class _FakeCertsResp:
    status = 200
    data = certs_bytes
    headers = {"cache-control": "max-age=3600"}

  def _patched_verify(tok: str, aud: str, **_kw: Any) -> dict[str, Any]:
    claims = id_token.verify_token(
        tok,
        lambda url, method="GET", **kw: _FakeCertsResp(),
        audience=aud,
        certs_url="https://www.gstatic.com/iap/verify/public_key",
    )
    if claims.get("iss") != "https://cloud.google.com/iap":
      raise ValueError("Invalid issuer")
    return dict(claims)

  monkeypatch.setattr(buyflow_iap_mod, "verify_iap_jwt", _patched_verify)
  monkeypatch.setenv("IAP_ENFORCE_JWT", "true")
  monkeypatch.setenv("IAP_EXPECTED_AUDIENCE", expected_aud)

  r_unauth = client.get("/api/plans", headers={"X-Forwarded-For": "198.51.100.9"})
  assert r_unauth.status_code == 401
  assert r_unauth.json()["iap_required"] is True

  now = int(time.time())
  valid_tok = google_jwt.encode(
      signer,
      {
          "iss": "https://cloud.google.com/iap",
          "aud": expected_aud,
          "email": "admin@scottmyelle.altostrat.com",
          "sub": "accounts.google.com:123",
          "iat": now - 5,
          "exp": now + 300,
      },
  ).decode("utf-8")
  r_me = client.get("/api/auth/me", headers={"X-Goog-IAP-JWT-Assertion": valid_tok})
  assert r_me.status_code == 200
  assert r_me.json()["iap_verified"] is True
  assert r_me.json()["email"] == "admin@scottmyelle.altostrat.com"

