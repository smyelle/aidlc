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

"""Canonical idempotent Play 1 baseline seeder for live GCP and offline demo state."""

from __future__ import annotations

import hashlib
import logging
import uuid
from typing import Any

logger = logging.getLogger(__name__)

# Stage 01 Discover source documents seeded into GCS Context Steward so
# Gemini Enterprise / Sobi can pull them directly via get_latest_artifact.
STAGE01_DISCOVER_SOURCES: tuple[tuple[str, str, str], ...] = (
    (
        "q4_funnel_dropoff",
        "knowledge/play1/simpletelecom_q4_funnel_dropoff.md",
        "Analytics Lead",
    ),
    (
        "autopay_commercial_brief",
        "knowledge/play1/simpletelecom_autopay_commercial_brief.md",
        "Commercialize Lead",
    ),
    (
        "buyflow_a11y_ux_audit",
        "knowledge/play1/simpletelecom_buyflow_a11y_ux_audit.md",
        "UX & CRO Lead",
    ),
)

from control_tower.constants import (
    DEFAULT_PLAY_ID,
    DEFAULT_PLAY_TITLE,
    DEFAULT_TRACK,
    MODEL_ROUTING,
    SDLC_STAGES,
    build_stage_event_row,
    utc_now_iso,
)
from control_tower.storage import (
    _default_model_config,
    get_live_backend,
    get_offline_store,
    get_runtime_env,
)

BASELINE_PRD_V1 = """# Play 1 PRD: SimpleTelecom Internet + Mobile Bundle Auto-Pay Promo

- **Play ID:** `P1-BUYFLOW-001`
- **Owner:** SimpleTelecom Digital Commerce & Growth
- **Stage:** `02_DEFINE`
- **Status:** Baseline Contract (v1)

## 1. Executive Summary
Address checkout Step 3 cart abandonment on `simpletelecom-buyflow` by introducing a transparent **Internet + Mobile Bundle Auto-Pay Promo** saving customers **$25.00/mo** for 24 months (**$10.00/mo Auto-Pay discount** + **$15.00/mo Bundle bonus** when pairing any Fiber broadband plan with the Unlimited 5G Mobile Line `$35.00/mo` and enrolling in Auto-Pay).

## 2. Commercial Rules & Pricing
- Broadband tiers:
  - `fiber-300` (Fiber 300 Mbps): `$49.99/mo`
  - `fiber-500` (Fiber 500 Mbps): `$69.99/mo`
  - `fiber-1000` (Fiber 1 Gig): `$89.99/mo`
- Mobile add-on:
  - `mobile_addon` (Unlimited 5G Mobile Line): `$35.00/mo`
- Discount logic:
  - Auto-Pay enabled alone: `-$10.00/mo`
  - Broadband + Unlimited 5G Mobile Line + Auto-Pay enabled: `-$25.00/mo` (`$10.00` Auto-Pay + `$15.00` Bundle bonus)

## 3. Acceptance Criteria
1. Render clear itemized monthly subtotal, Auto-Pay discount, Bundle bonus, and final monthly total before checkout submission.
2. Display explicit eligibility copy when both Bundle Mobile and Auto-Pay are selected.
3. Emit `CONVERSION_TELEMETRY` to BigQuery `stage_events` (`09_OPERATE`) and Pub/Sub `aidlc-stage-events` on checkout confirmation.
4. Enforce strict CSP, zero `innerHTML`, and maker-checker review before releasing v2.
"""


def build_baseline_documents(now: str | None = None) -> dict[str, Any]:
    """Construct the deterministic Play 1 baseline collections."""
    ts = now or utc_now_iso()
    env = get_runtime_env()
    sha256 = hashlib.sha256(BASELINE_PRD_V1.encode("utf-8")).hexdigest()
    artifact_uri = (
        f"gs://{env['artifact_bucket']}/plays/{DEFAULT_PLAY_ID}/02-define/prd.md"
    )

    stages: dict[str, dict[str, Any]] = {}
    for meta in SDLC_STAGES:
        key = meta["key"]
        if key == "01_DISCOVER":
            status = "COMPLETED"
        elif key == "02_DEFINE":
            status = "IN_PROGRESS"
        else:
            status = "PENDING"
        entry: dict[str, Any] = {
            "status": status,
            "updated_at": ts if status != "PENDING" else None,
            "model_id": meta["default_model"],
        }
        if key == "02_DEFINE":
            entry["last_artifact_uri"] = artifact_uri
            entry["last_artifact_sha256"] = sha256
        stages[key] = entry

    play_doc = {
        "play_id": DEFAULT_PLAY_ID,
        "title": DEFAULT_PLAY_TITLE,
        "track": DEFAULT_TRACK,
        "current_stage": "02_DEFINE",
        "status": "ACTIVE",
        "retry_count": 0,
        "circuit_breaker_open": False,
        "p0_fasttrack": False,
        "stages": stages,
        "updated_at": ts,
    }

    artifact_doc = {
        "doc_id": f"{DEFAULT_PLAY_ID}_prd",
        "play_id": DEFAULT_PLAY_ID,
        "stage": "02_DEFINE",
        "artifact_type": "prd",
        "author_role": "Product Manager",
        "actor_surface": "GEMINI_ENTERPRISE",
        "artifact_uri": artifact_uri,
        "gcs_generation": "1",
        "sha256": sha256,
        "version": 1,
        "model_id": MODEL_ROUTING["coding"],
        "policy_status": "PASS",
        "updated_at": ts,
    }

    gates = {
        f"{DEFAULT_PLAY_ID}_P1.5": {
            "doc_id": f"{DEFAULT_PLAY_ID}_P1.5",
            "play_id": DEFAULT_PLAY_ID,
            "gate_code": "P1.5",
            "parent_gate_code": "P1.5",
            "required_pair": [],
            "blast_radius": "LOW",
            "gate_tier": 1,
            "owner_role": "AUTO_GOVERNANCE",
            "summary": "Tier 1 Automated Policy, A11y & Lint Check",
            "decision": "AUTO_PASSED",
            "decided_by": "AUTO_GOVERNANCE",
            "notes": "Auto-passed under Tier 1 LOW blast-radius policy",
            "requested_at": ts,
            "decided_at": ts,
            "wait_seconds": 0,
        },
        f"{DEFAULT_PLAY_ID}_P1.3": {
            "doc_id": f"{DEFAULT_PLAY_ID}_P1.3",
            "play_id": DEFAULT_PLAY_ID,
            "gate_code": "P1.3",
            "parent_gate_code": "P1.3",
            "required_pair": [],
            "blast_radius": "MEDIUM",
            "gate_tier": 2,
            "owner_role": "PRODUCT_LEAD",
            "summary": "Play 1 PRD Scope & Commercial Promo Terms (Async SLA)",
            "decision": "PENDING",
            "decided_by": None,
            "notes": "",
            "requested_at": ts,
            "decided_at": None,
            "wait_seconds": 0,
        },
        f"{DEFAULT_PLAY_ID}_P1.6_PM": {
            "doc_id": f"{DEFAULT_PLAY_ID}_P1.6_PM",
            "play_id": DEFAULT_PLAY_ID,
            "gate_code": "P1.6_PM",
            "parent_gate_code": "P1.6",
            "required_pair": ["P1.6_PM", "P1.6_ARCH"],
            "blast_radius": "HIGH",
            "gate_tier": 3,
            "owner_role": "PM_LEAD",
            "summary": "Architecture & Commercial Blast-Radius Sign-Off (PM)",
            "decision": "PENDING",
            "decided_by": None,
            "notes": "",
            "requested_at": ts,
            "decided_at": None,
            "wait_seconds": 0,
        },
        f"{DEFAULT_PLAY_ID}_P1.6_ARCH": {
            "doc_id": f"{DEFAULT_PLAY_ID}_P1.6_ARCH",
            "play_id": DEFAULT_PLAY_ID,
            "gate_code": "P1.6_ARCH",
            "parent_gate_code": "P1.6",
            "required_pair": ["P1.6_PM", "P1.6_ARCH"],
            "blast_radius": "HIGH",
            "gate_tier": 3,
            "owner_role": "STAFF_ARCHITECT",
            "summary": "Architecture & Technical Blast-Radius Sign-Off (Staff Architect)",
            "decision": "PENDING",
            "decided_by": None,
            "notes": "",
            "requested_at": ts,
            "decided_at": None,
            "wait_seconds": 0,
        },
    }

    eval_agents = {
        "spec_writer": {
            "agent_key": "spec_writer",
            "agent_name": "Spec Writer",
            "stage": "02_DEFINE",
            "current_tier": "SHADOW",
            "total_runs": 18,
            "agreement_sum": 1551.6,
            "avg_agreement_pct": 86.2,
            "no_rework_runs": 17,
            "no_rework_pct": 94.44,
            "critical_policy_blocks": 0,
            "last_shadow_score": 88.0,
            "promoted_to": None,
            "promoted_by": None,
            "updated_at": ts,
        },
        "offer_modeler": {
            "agent_key": "offer_modeler",
            "agent_name": "Offer Modeler",
            "stage": "08_COMMERCIALIZE",
            "current_tier": "ASSIST",
            "total_runs": 48,
            "agreement_sum": 4344.0,
            "avg_agreement_pct": 90.5,
            "no_rework_runs": 45,
            "no_rework_pct": 93.75,
            "critical_policy_blocks": 0,
            "last_shadow_score": 92.4,
            "promoted_to": "ASSIST",
            "promoted_by": "EVAL_SENTINEL",
            "updated_at": ts,
        },
        "implementation": {
            "agent_key": "implementation",
            "agent_name": "Implementation",
            "stage": "05_BUILD",
            "current_tier": "ASSIST",
            "total_runs": 32,
            "agreement_sum": 2880.0,
            "avg_agreement_pct": 90.0,
            "no_rework_runs": 30,
            "no_rework_pct": 93.75,
            "critical_policy_blocks": 0,
            "last_shadow_score": 91.2,
            "promoted_to": "ASSIST",
            "promoted_by": "EVAL_SENTINEL",
            "updated_at": ts,
        },
        "test_automation": {
            "agent_key": "test_automation",
            "agent_name": "Test Automation",
            "stage": "06_VERIFY",
            "current_tier": "SHADOW",
            "total_runs": 12,
            "agreement_sum": 990.0,
            "avg_agreement_pct": 82.5,
            "no_rework_runs": 11,
            "no_rework_pct": 91.67,
            "critical_policy_blocks": 0,
            "last_shadow_score": 83.4,
            "promoted_to": None,
            "promoted_by": None,
            "updated_at": ts,
        },
        "pr_review": {
            "agent_key": "pr_review",
            "agent_name": "PR Review",
            "stage": "06_VERIFY",
            "current_tier": "SHADOW",
            "total_runs": 14,
            "agreement_sum": 1176.0,
            "avg_agreement_pct": 84.0,
            "no_rework_runs": 13,
            "no_rework_pct": 92.86,
            "critical_policy_blocks": 0,
            "last_shadow_score": 85.1,
            "promoted_to": None,
            "promoted_by": None,
            "updated_at": ts,
        },
    }

    runtime_config = _default_model_config()
    runtime_config["updated_at"] = ts

    return {
        "play_doc": play_doc,
        "artifact_doc": artifact_doc,
        "gates": gates,
        "eval_agents": eval_agents,
        "runtime_config": runtime_config,
        "timestamp": ts,
    }


def seed_demo_state(
    *, offline: bool = False, offline_dir: str | None = None
) -> dict[str, Any]:
    """Idempotently restore Play 1 baseline state without running BigQuery DELETE DML."""
    now = utc_now_iso()
    baseline = build_baseline_documents(now=now)
    play_doc = baseline["play_doc"]
    artifact_doc = baseline["artifact_doc"]
    gates = baseline["gates"]
    eval_agents = baseline["eval_agents"]
    runtime_config = baseline["runtime_config"]

    reset_event_id = str(uuid.uuid4())

    if offline:
        store = get_offline_store(offline_dir)
        uri, generation = store.write_blob(
            DEFAULT_PLAY_ID, "02_DEFINE", "prd", BASELINE_PRD_V1
        )
        artifact_doc["artifact_uri"] = uri
        artifact_doc["gcs_generation"] = generation
        play_doc["stages"]["02_DEFINE"]["last_artifact_uri"] = uri

        reset_stage_row = build_stage_event_row(
            event_id=reset_event_id,
            event_ts=now,
            play_id=DEFAULT_PLAY_ID,
            stage="02_DEFINE",
            agent_name="Control Tower",
            actor_surface="CONTROL_TOWER",
            model_id=MODEL_ROUTING["orchestrator"],
            artifact_uri=uri,
            artifact_sha256=artifact_doc["sha256"],
            policy_status="PASS",
            latency_ms=0,
            details={"event": "DEMO_RESET", "offline": True},
        )
        reset_event = {
            "event_type": "DEMO_RESET",
            "event_id": reset_event_id,
            "event_ts": now,
            "play_id": DEFAULT_PLAY_ID,
            "stage": "02_DEFINE",
            "agent_name": "Control Tower",
            "actor_surface": "CONTROL_TOWER",
            "model_id": MODEL_ROUTING["orchestrator"],
            "artifact_uri": uri,
            "artifact_sha256": artifact_doc["sha256"],
            "policy_status": "PASS",
            "details": {"seeded_gates": len(gates), "seeded_agents": len(eval_agents)},
        }
        store.reset_collections(
            play_doc=play_doc,
            artifact_doc=artifact_doc,
            prd_markdown=BASELINE_PRD_V1,
            gates=gates,
            eval_agents=eval_agents,
            runtime_config=runtime_config,
            reset_stage_row=reset_stage_row,
            reset_event=reset_event,
        )
    else:
        backend = get_live_backend()
        fs = backend.firestore_client

        # Clear transient demo collections (NEVER run BigQuery DELETE DML).
        for col in (
            "plays",
            "artifacts",
            "gates",
            "eval_agents",
            "model_armor_blocks",
            "incidents",
            "runtime_config",
        ):
            backend.clear_firestore_collection(col)

        uri, generation, sha256 = backend.upload_gcs_artifact(
            play_id=DEFAULT_PLAY_ID,
            stage="02_DEFINE",
            artifact_type="prd",
            markdown_content=BASELINE_PRD_V1,
            author_role="Product Manager",
        )
        artifact_doc["artifact_uri"] = uri
        artifact_doc["gcs_generation"] = generation
        artifact_doc["sha256"] = sha256
        play_doc["stages"]["02_DEFINE"]["last_artifact_uri"] = uri
        play_doc["stages"]["02_DEFINE"]["last_artifact_sha256"] = sha256

        fs.collection("plays").document(DEFAULT_PLAY_ID).set(play_doc)
        fs.collection("artifacts").document(artifact_doc["doc_id"]).set(artifact_doc)

        # Seed Stage 01 Discover source docs from GCS knowledge/play1/ into Context Steward
        # so Gemini Enterprise (aidlc-mcp-sobi) can fetch them via get_latest_artifact after any reset.
        seeded_discover_artifacts: list[str] = []
        bucket = backend.storage_client.bucket(backend.env["artifact_bucket"])
        for art_type, knowledge_path, role in STAGE01_DISCOVER_SOURCES:
            try:
                src_blob = bucket.blob(knowledge_path)
                if not src_blob.exists():
                    continue
                md_text = src_blob.download_as_text(encoding="utf-8")
                d_uri, d_gen, d_sha = backend.upload_gcs_artifact(
                    play_id=DEFAULT_PLAY_ID,
                    stage="01_DISCOVER",
                    artifact_type=art_type,
                    markdown_content=md_text,
                    author_role=role,
                )
                d_doc_id = f"{DEFAULT_PLAY_ID}_{art_type}"
                fs.collection("artifacts").document(d_doc_id).set(
                    {
                        "doc_id": d_doc_id,
                        "play_id": DEFAULT_PLAY_ID,
                        "stage": "01_DISCOVER",
                        "artifact_type": art_type,
                        "author_role": role,
                        "actor_surface": "GEMINI_ENTERPRISE",
                        "artifact_uri": d_uri,
                        "gcs_generation": d_gen,
                        "sha256": d_sha,
                        "version": 1,
                        "model_id": MODEL_ROUTING["orchestrator"],
                        "policy_status": "PASS",
                        "updated_at": now,
                    }
                )
                seeded_discover_artifacts.append(art_type)
            except Exception:
                logger.warning(
                    "Could not seed Stage 01 Discover artifact %s from %s",
                    art_type,
                    knowledge_path,
                    exc_info=True,
                )

        for doc_id, gate_doc in gates.items():
            fs.collection("gates").document(doc_id).set(gate_doc)
        for agent_key, agent_doc in eval_agents.items():
            fs.collection("eval_agents").document(agent_key).set(agent_doc)
        fs.collection("runtime_config").document("settings").set(runtime_config)

        reset_stage_row = build_stage_event_row(
            event_id=reset_event_id,
            event_ts=now,
            play_id=DEFAULT_PLAY_ID,
            stage="02_DEFINE",
            agent_name="Control Tower",
            actor_surface="CONTROL_TOWER",
            model_id=MODEL_ROUTING["orchestrator"],
            artifact_uri=uri,
            artifact_sha256=sha256,
            policy_status="PASS",
            latency_ms=0,
            details={"event": "DEMO_RESET", "offline": False},
        )
        reset_event = {
            "event_type": "DEMO_RESET",
            "event_id": reset_event_id,
            "event_ts": now,
            "play_id": DEFAULT_PLAY_ID,
            "stage": "02_DEFINE",
            "agent_name": "Control Tower",
            "actor_surface": "CONTROL_TOWER",
            "model_id": MODEL_ROUTING["orchestrator"],
            "artifact_uri": uri,
            "artifact_sha256": sha256,
            "policy_status": "PASS",
            "details": {"seeded_gates": len(gates), "seeded_agents": len(eval_agents)},
        }
        backend.insert_bq_row("stage_events", reset_stage_row)
        backend.publish_pubsub(
            "stage",
            reset_event,
            {"event_type": "DEMO_RESET", "play_id": DEFAULT_PLAY_ID},
        )

    return {
        "status": "SEEDED",
        "offline": offline,
        "play_id": DEFAULT_PLAY_ID,
        "artifact_uri": artifact_doc["artifact_uri"],
        "artifact_sha256": artifact_doc["sha256"],
        "gcs_generation": artifact_doc["gcs_generation"],
        "seeded_gates": sorted(gates.keys()),
        "seeded_agents": sorted(eval_agents.keys()),
        "event": reset_event,
    }
