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
"""Contract tests validating BigQuery SQL schemas, GCS SHA-256, and MCP contracts."""

from __future__ import annotations

import inspect
import re
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock

import pytest

from aidlc_mcp import model_router, tools
from aidlc_mcp.app import TOOL_REGISTRY
from aidlc_mcp.config import utc_now_iso
from aidlc_mcp.storage import (
    GcpBackend,
    OfflineBackend,
    build_dora_metric_row,
    build_eval_score_row,
    build_gate_decision_row,
    build_stage_event_row,
)

REPO_ROOT = Path(__file__).resolve().parents[3]
BQ_SCHEMA_SQL = REPO_ROOT / "infra" / "02_bq_schema.sql"


def parse_bq_schema(sql_path: Path) -> dict[str, dict[str, tuple[str, bool]]]:
    """Parse CREATE TABLE DDL into {table: {col_name: (bq_type, not_null)}}."""
    sql = sql_path.read_text(encoding="utf-8")
    tables: dict[str, dict[str, tuple[str, bool]]] = {}
    table_re = re.compile(
        r"CREATE\s+TABLE\s+IF\s+NOT\s+EXISTS\s+`[^`]+\.(\w+)`\s*\((.*?)\);",
        re.IGNORECASE | re.DOTALL,
    )
    for match in table_re.finditer(sql):
        table_name = match.group(1)
        body = match.group(2)
        cols: dict[str, tuple[str, bool]] = {}
        for raw_line in body.splitlines():
            line = raw_line.split("--", 1)[0].strip().rstrip(",")
            if not line:
                continue
            parts = line.split()
            col_name = parts[0]
            col_type = parts[1].upper()
            not_null = "NOT NULL" in " ".join(parts[2:]).upper()
            cols[col_name] = (col_type, not_null)
        tables[table_name] = cols
    return tables


def assert_row_matches_schema(
    row: dict[str, Any], schema: dict[str, tuple[str, bool]]
) -> None:
    """Assert a BigQuery row dictionary matches exact column names, types, nullability."""
    assert set(row.keys()) == set(schema.keys()), (
        f"Column mismatch: got {sorted(row.keys())}, expected {sorted(schema.keys())}"
    )
    for col, (bq_type, not_null) in schema.items():
        val = row[col]
        if not_null:
            assert val is not None, f"NOT NULL column '{col}' received None"
        if val is None:
            continue
        if bq_type == "STRING":
            assert isinstance(val, str), f"{col} expected str, got {type(val)}"
        elif bq_type == "TIMESTAMP":
            assert isinstance(val, str) and val.endswith("Z"), (
                f"{col} expected UTC ISO-8601 string, got {val!r}"
            )
        elif bq_type == "INT64":
            assert isinstance(val, int) and not isinstance(val, bool), (
                f"{col} expected int, got {type(val)}"
            )
        elif bq_type == "FLOAT64":
            assert isinstance(val, (int, float)) and not isinstance(val, bool), (
                f"{col} expected float, got {type(val)}"
            )
        elif bq_type == "BOOL":
            assert isinstance(val, bool), f"{col} expected bool, got {type(val)}"
        else:
            pytest.fail(f"Unhandled BigQuery type '{bq_type}' for column '{col}'")


def test_bq_schema_file_parses_all_four_tables() -> None:
    assert BQ_SCHEMA_SQL.exists(), f"Missing {BQ_SCHEMA_SQL}"
    schemas = parse_bq_schema(BQ_SCHEMA_SQL)
    assert set(schemas.keys()) == {
        "stage_events",
        "gate_decisions",
        "eval_scores",
        "dora_metrics",
    }


def test_row_builders_match_bq_schema_sql() -> None:
    schemas = parse_bq_schema(BQ_SCHEMA_SQL)
    now = utc_now_iso()

    assert_row_matches_schema(
        build_stage_event_row(
            event_id="evt-1",
            event_ts=now,
            play_id="P1-BUYFLOW-001",
            stage="02_DEFINE",
            agent_name="Spec Writer",
            actor_surface="GEMINI_ENTERPRISE",
            model_id="gemini-4-neon",
            artifact_uri="gs://aidlc-517320-aidlc-artifacts/plays/P1-BUYFLOW-001/02-define/prd.md",
            artifact_sha256="a" * 64,
            policy_status="PASS",
            latency_ms=42,
            details_json="{}",
        ),
        schemas["stage_events"],
    )
    assert_row_matches_schema(
        build_gate_decision_row(
            decision_id="dec-1",
            event_ts=now,
            play_id="P1-BUYFLOW-001",
            gate_code="P1.6_PM",
            blast_radius="HIGH",
            gate_tier=3,
            owner_role="PM_LEAD",
            decision="PENDING",
            decided_by=None,
            wait_seconds=0,
            notes="Awaiting PM sign-off",
        ),
        schemas["gate_decisions"],
    )
    assert_row_matches_schema(
        build_eval_score_row(
            eval_id="eval-1",
            event_ts=now,
            agent_name="Spec Writer",
            stage="02_DEFINE",
            current_tier="ASSIST",
            human_agreement_pct=88.5,
            rework_required=False,
            policy_violation=False,
            promoted_to="ASSIST",
            promoted_by="EVAL_SENTINEL",
        ),
        schemas["eval_scores"],
    )
    assert_row_matches_schema(
        build_dora_metric_row(
            metric_id="dora-1",
            event_ts=now,
            play_id="P1-BUYFLOW-001",
            deploy_version="p0-hotfix",
            idea_to_live_minutes=15.0,
            change_failure=True,
            rollback_triggered=False,
            mttr_minutes=12.5,
            p0_fasttrack=True,
        ),
        schemas["dora_metrics"],
    )


def test_end_to_end_tool_emitted_bq_rows_match_schema(tmp_path: Path) -> None:
    schemas = parse_bq_schema(BQ_SCHEMA_SQL)
    backend = OfflineBackend(
        base_dir=str(tmp_path), bucket="aidlc-517320-aidlc-artifacts"
    )

    tools.publish_artifact(
        play_id="P1-BUYFLOW-001",
        stage="02_DEFINE",
        artifact_type="prd",
        markdown_content="# Play 1 PRD\nAuto-Pay bundle promo.",
        author_role="Product Manager",
        backend=backend,
    )
    tools.request_gate_approval(
        play_id="P1-BUYFLOW-001",
        gate_code="P1.6",
        blast_radius="HIGH",
        summary="Architecture & commercial sign-off",
        backend=backend,
    )
    tools.evaluate_and_promote_agent(
        agent_name="Spec Writer",
        shadow_score=90.0,
        human_baseline_match=91.0,
        stage="02_DEFINE",
        backend=backend,
    )
    tools.trigger_backloop_or_p0(
        play_id="P1-BUYFLOW-001",
        mode="P0_HOTFIX",
        reason="Guardrail Watch conversion drop",
        backend=backend,
    )

    for table_name, table_schema in schemas.items():
        rows = backend.read_bq_rows(table_name)
        assert len(rows) >= 1, f"Expected at least 1 row in {table_name}"
        for row in rows:
            assert_row_matches_schema(row, table_schema)


def test_gcs_sha256_detects_tampering(tmp_path: Path) -> None:
    backend = OfflineBackend(
        base_dir=str(tmp_path), bucket="aidlc-517320-aidlc-artifacts"
    )
    pub = tools.publish_artifact(
        play_id="P1-SHA-001",
        stage="02_DEFINE",
        artifact_type="prd",
        markdown_content="# Canonical PRD\nExact bytes.",
        author_role="Product Manager",
        backend=backend,
    )
    assert pub["status"] == "PUBLISHED"

    # Untampered read verifies True
    ok = tools.get_latest_artifact("P1-SHA-001", "prd", backend=backend)
    assert ok["integrity_verified"] is True

    # Tamper with stored bytes -> integrity_verified MUST be False
    tamper_path = (
        tmp_path
        / "gcs"
        / "aidlc-517320-aidlc-artifacts"
        / "plays"
        / "P1-SHA-001"
        / "02-define"
        / "prd.md"
    )
    tamper_path.write_text("# Tampered PRD\nModified bytes.", encoding="utf-8")
    tampered = tools.get_latest_artifact("P1-SHA-001", "prd", backend=backend)
    assert tampered["integrity_verified"] is False
    assert tampered["computed_sha256"] != tampered["sha256"]


def test_gcp_backend_insert_bq_row_raises_on_streaming_errors() -> None:
    fake_backend = object.__new__(GcpBackend)
    fake_backend.project_id = "aidlc-517320"
    fake_backend.bq_dataset = "aidlc_telemetry"
    fake_client = MagicMock()
    fake_client.insert_rows_json.return_value = [{"index": 0, "errors": [{"reason": "invalid"}]}]
    fake_backend._bq_client = fake_client

    with pytest.raises(RuntimeError, match="BigQuery streaming insert failed"):
        fake_backend.insert_bq_row("stage_events", {"event_id": "e1"})


def test_mcp_tool_signatures_and_ga_models_contract() -> None:
    expected_tools = {
        "publish_artifact": {"play_id", "stage", "artifact_type", "markdown_content", "author_role"},
        "get_latest_artifact": {"play_id", "artifact_type"},
        "request_gate_approval": {"play_id", "gate_code", "blast_radius", "summary"},
        "approve_gate": {"play_id", "gate_code", "approver_name", "decision"},
        "evaluate_and_promote_agent": {"agent_name", "shadow_score", "human_baseline_match"},
        "trigger_backloop_or_p0": {"play_id", "mode", "reason"},
        "create_workflow_instance": {"title", "originator_name"},
        "list_workflow_instances": {"status_filter", "limit"},
        "update_stage_config": {"play_id", "stage", "actor_name"},
    }
    assert set(TOOL_REGISTRY.keys()) == set(expected_tools.keys())
    for tool_name, required_params in expected_tools.items():
        sig = inspect.signature(TOOL_REGISTRY[tool_name])
        assert required_params.issubset(set(sig.parameters.keys()))

    # Verify strictly Dec 2026 GA/LTS models (zero deprecated models)
    assert model_router.ALLOWED_MODELS == {
        "gemini-4-carbon",
        "gemini-4-neon",
        "gemini-4-hydrogen",
        "gemini-3.8-flash",
        "gemini-3.5-flash-lite",
        "gemini-embedding-001",
        "claude-sonnet-5-5",
    }


def test_multi_instance_workflow_lifecycle_and_release_contracts(tmp_path: Path) -> None:
    """Verify create_workflow_instance, list_workflow_instances, update_stage_config, and release gates."""
    schemas = parse_bq_schema(BQ_SCHEMA_SQL)
    backend = OfflineBackend(
        base_dir=str(tmp_path), bucket="aidlc-517320-aidlc-artifacts"
    )

    created1 = tools.create_workflow_instance(
        title="Bundle Promo Experiment A",
        originator_name="Maya Chen",
        originator_role="Product Lead",
        actor_surface="GEMINI_ENTERPRISE",
        track="STANDARD",
        promo_discount_usd=30.0,
        promo_term_months=12,
        backend=backend,
    )
    assert created1["status"] == "CREATED"
    wf1 = created1["play_id"]
    assert wf1.startswith("WF-")
    assert "P1.6_PM" in created1["created_gates"]
    assert "P1.6_ARCH" in created1["created_gates"]
    assert "q4_funnel_dropoff" in created1["seeded_stage01_docs"]

    # Stage 01 Discover docs are immediately readable via get_latest_artifact on new WF
    s01 = tools.get_latest_artifact(wf1, "q4_funnel_dropoff", backend=backend)
    assert s01["status"] == "OK"
    assert s01["integrity_verified"] is True

    # Create a second FAST-track workflow and verify newest-first ordering
    created2 = tools.create_workflow_instance(
        title="Fast UI Copy Tweak",
        originator_name="Alex Rivera",
        track="FAST",
        backend=backend,
    )
    wf2 = created2["play_id"]
    assert wf2 != wf1

    listed = tools.list_workflow_instances(limit=10, backend=backend)
    assert listed["status"] == "OK"
    assert listed["count"] == 2
    assert listed["workflows"][0]["play_id"] == wf2
    assert listed["workflows"][1]["play_id"] == wf1

    # Update stage configuration with strict schema validation
    upd = tools.update_stage_config(
        play_id=wf1,
        stage="04_ARCHITECT",
        actor_name="Devon Patel",
        actor_role="Staff Architect",
        config_updates={"avdh_mode": "MANDATORY_GATE", "coding_model": "gemini-4-neon"},
        status_override="IN_PROGRESS",
        backend=backend,
    )
    assert upd["status"] == "UPDATED"
    assert upd["config"]["avdh_mode"] == "MANDATORY_GATE"

    with pytest.raises(ValueError, match="Unsupported config keys"):
        tools.update_stage_config(
            play_id=wf1,
            stage="04_ARCHITECT",
            actor_name="Devon Patel",
            config_updates={"bogus_field": "nope"},
            backend=backend,
        )

    # Release promotion rejects invalid change tickets and unapproved Tier 3 gates
    with pytest.raises(ValueError, match="CHG-YYYY-NNNN"):
        tools.promote_workflow_release(wf1, "", backend=backend)

    with pytest.raises(ValueError, match="Tier 3 governance sign-off required"):
        tools.promote_workflow_release(wf1, "CHG-2026-4410", backend=backend)

    # Approve split P1.6_PM + P1.6_ARCH -> promote wf1 -> then promote FAST wf2 to supersede wf1
    tools.approve_gate(wf1, "P1.6_PM", "Maya Chen", "APPROVED", backend=backend)
    tools.approve_gate(wf1, "P1.6_ARCH", "Devon Patel", "APPROVED", backend=backend)
    rel1 = tools.promote_workflow_release(
        wf1, "CHG-2026-4410", canary_pct=100, released_by="Samira Khan", backend=backend
    )
    assert rel1["status"] == "RELEASED"
    assert rel1["active_release"]["promo_discount_usd"] == 30.0
    assert rel1["active_release"]["promo_term_months"] == 12

    rel2 = tools.promote_workflow_release(
        wf2, "CHG-2026-4411", canary_pct=50, released_by="Samira Khan", backend=backend
    )
    assert rel2["active_release"]["superseded_play_id"] == wf1
    wf1_doc = backend.get_doc("plays", wf1)
    assert wf1_doc is not None and wf1_doc["status"] == "RELEASED_SUPERSEDED"

    # Spawn child P0 hotfix workflow
    p0_child = tools.trigger_backloop_or_p0(
        wf2,
        "P0_HOTFIX",
        "Conversion drop >15%",
        spawn_child_workflow=True,
        backend=backend,
    )
    assert p0_child["play_id"] != wf2
    assert p0_child["parent_play_id"] == wf2
    assert p0_child["play_status"] == "P0_HOTFIX"

    # Every BigQuery row emitted by all new tools must strictly match 02_bq_schema.sql
    for table_name in ("stage_events", "dora_metrics"):
        rows = backend.read_bq_rows(table_name)
        assert len(rows) >= 1
        for row in rows:
            assert_row_matches_schema(row, schemas[table_name])
