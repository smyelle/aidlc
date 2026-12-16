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

"""VDG (Verification-Driven Generation) Golden Provenance test harness (Artifact 5 of 5).

Enforces the Golden Provenance Rule:
  1. Verifies SHA-256 hashes of `.sdd/source_twins/intent.md` and
     `.sdd/source_twins/pricing_contract.md` match `.sdd/source_twins/manifest.json`.
  2. Verifies `testdata/output_golden.json` provenance headers match the exact
     on-disk SHA-256 hashes of the Source Twins and `testdata/input_golden.json`
     and record explicit human/governance approval.
  3. Evaluates every synthetic case in `testdata/input_golden.json` against both
     `buyflow.pricing.calculate_quote` and HTTP `POST /api/quote`, failing loudly
     if any price, discount, promo code, or legal eligibility copy drifts from
     the committed golden fixture.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from buyflow.app import create_app
from buyflow.pricing import BUNDLE_PROMO_ELIGIBILITY_COPY, calculate_quote

BUYFLOW_ROOT = Path(__file__).resolve().parent.parent
REPO_ROOT = BUYFLOW_ROOT.parent.parent
TWINS_DIR = (
    BUYFLOW_ROOT / ".sdd" / "source_twins"
    if (BUYFLOW_ROOT / ".sdd" / "source_twins").is_dir()
    else REPO_ROOT / ".sdd" / "source_twins"
)
TESTDATA_DIR = BUYFLOW_ROOT / "testdata"


def _sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _load_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def test_vdg_five_artifacts_exist_and_source_twins_sha256_pinned() -> None:
    """Confirm all 5 VDG artifacts exist and Source Twin SHA-256 pins have zero drift."""
    intent_path = TWINS_DIR / "intent.md"
    pricing_path = TWINS_DIR / "pricing_contract.md"
    manifest_path = TWINS_DIR / "manifest.json"
    input_path = TESTDATA_DIR / "input_golden.json"
    output_path = TESTDATA_DIR / "output_golden.json"

    for artifact in (intent_path, pricing_path, manifest_path, input_path, output_path):
        assert artifact.is_file(), f"Missing required VDG / SDD artifact: {artifact}"

    manifest = _load_json(manifest_path)
    assert manifest["play_id"] == "P1-BUYFLOW-001"
    assert len(manifest["source_prd_sha256"]) == 64

    twins = manifest["source_twins"]
    assert _sha256_file(intent_path) == twins["intent.md"]["sha256"], (
        "Source Twin intent.md drifted from manifest.json SHA-256 pin! "
        "Re-run /pull-play-spec and review changes before updating pins."
    )
    assert _sha256_file(pricing_path) == twins["pricing_contract.md"]["sha256"], (
        "Source Twin pricing_contract.md drifted from manifest.json SHA-256 pin! "
        "Re-run /pull-play-spec and review changes before updating pins."
    )


def test_golden_provenance_rule_metadata_matches_pinned_artifacts() -> None:
    """Enforce Golden Provenance Rule: output_golden.json must bind to exact pinned hashes."""
    intent_path = TWINS_DIR / "intent.md"
    pricing_path = TWINS_DIR / "pricing_contract.md"
    input_path = TESTDATA_DIR / "input_golden.json"
    output_path = TESTDATA_DIR / "output_golden.json"

    input_golden = _load_json(input_path)
    output_golden = _load_json(output_path)

    assert input_golden.get("synthetic_data_only") is True
    provenance = output_golden.get("provenance", {})

    assert provenance.get("play_id") == "P1-BUYFLOW-001"
    assert provenance.get("approved_by", "").strip(), (
        "Golden Provenance Rule violation: output_golden.json missing approved_by"
    )
    assert provenance.get("golden_provenance_rule", "").strip(), (
        "Golden Provenance Rule violation: output_golden.json missing rule declaration"
    )
    assert provenance.get("intent_twin_sha256") == _sha256_file(intent_path), (
        "output_golden.json intent_twin_sha256 does not match .sdd/source_twins/intent.md"
    )
    assert provenance.get("pricing_contract_twin_sha256") == _sha256_file(pricing_path), (
        "output_golden.json pricing_contract_twin_sha256 does not match .sdd/source_twins/pricing_contract.md"
    )
    assert provenance.get("input_golden_sha256") == _sha256_file(input_path), (
        "output_golden.json input_golden_sha256 does not match testdata/input_golden.json"
    )

    input_ids = {case["case_id"] for case in input_golden["cases"]}
    output_ids = set(output_golden["expected_outputs"].keys())
    assert input_ids == output_ids, (
        f"Case ID mismatch between input_golden.json and output_golden.json: "
        f"missing={input_ids - output_ids}, extra={output_ids - input_ids}"
    )


def test_buyflow_pricing_matches_committed_vdg_goldens() -> None:
    """Every case in input_golden.json MUST match output_golden.json field-for-field."""
    input_golden = _load_json(TESTDATA_DIR / "input_golden.json")
    output_golden = _load_json(TESTDATA_DIR / "output_golden.json")
    expected_map = output_golden["expected_outputs"]

    assert len(input_golden["cases"]) >= 12
    for case in input_golden["cases"]:
        case_id = case["case_id"]
        actual = calculate_quote(
            plan_id=case["plan_id"],
            bundle_mobile=case["bundle_mobile"],
            autopay_enabled=case["autopay_enabled"],
            version=case["version"],
        )
        expected = expected_map[case_id]
        assert actual == expected, (
            f"VDG Golden Provenance drift detected on case '{case_id}'!\n"
            f"Actual:   {actual}\n"
            f"Expected: {expected}\n"
            "Do NOT silently overwrite output_golden.json; fix pricing logic or request human review."
        )

    # Confirm verbatim eligibility copy stays anchored to pricing_contract.md
    pricing_contract_text = (TWINS_DIR / "pricing_contract.md").read_text(encoding="utf-8")
    assert BUNDLE_PROMO_ELIGIBILITY_COPY in pricing_contract_text


def test_buyflow_http_quote_endpoint_matches_v2_vdg_goldens(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Verify HTTP POST /api/quote matches every committed v2 VDG golden case verbatim."""
    monkeypatch.setenv("AIDLC_OFFLINE", "true")
    monkeypatch.setenv("AIDLC_OFFLINE_DIR", str(tmp_path))
    monkeypatch.setenv("BUYFLOW_VERSION", "v2")

    input_golden = _load_json(TESTDATA_DIR / "input_golden.json")
    expected_map = _load_json(TESTDATA_DIR / "output_golden.json")["expected_outputs"]

    client = TestClient(create_app())
    v2_cases = [c for c in input_golden["cases"] if c["version"] == "v2"]
    assert len(v2_cases) == 12

    for case in v2_cases:
        resp = client.post(
            "/api/quote",
            json={
                "plan_id": case["plan_id"],
                "bundle_mobile": case["bundle_mobile"],
                "autopay_enabled": case["autopay_enabled"],
            },
        )
        assert resp.status_code == 200, f"HTTP quote failed for {case['case_id']}: {resp.text}"
        assert resp.json() == expected_map[case["case_id"]], (
            f"HTTP /api/quote drifted from committed VDG golden for {case['case_id']}"
        )
