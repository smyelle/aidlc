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
"""Core domain logic for all 6 AI-DLC MCP tools, Eval Sentinel, and Model Config."""

from __future__ import annotations

import json
import math
import time
import uuid
from decimal import Decimal
from typing import Any

from aidlc_mcp import model_armor, model_router
from aidlc_mcp.config import (
    BYPASSABLE_P0_STAGES,
    SDLC_TEN_STAGES,
    STAGE_BY_KEY,
    agent_slug,
    normalize_actor_surface,
    normalize_stage,
    parse_utc_iso,
    stage_to_slug,
    utc_now_iso,
    validate_identifier,
)
from aidlc_mcp.storage import (
    StorageBackend,
    build_dora_metric_row,
    build_eval_score_row,
    build_gate_decision_row,
    build_stage_event_row,
    get_backend,
)

MAX_MARKDOWN_BYTES = 5 * 1024 * 1024  # 5 MiB safety cap

BLAST_RADIUS_TO_TIER: dict[str, int] = {
    "LOW": 1,
    "MEDIUM": 2,
    "HIGH": 3,
}

# Eval Sentinel thresholds
SHADOW_TO_ASSIST_MIN_RUNS = 20
SHADOW_TO_ASSIST_MIN_AGREEMENT = 85.0
ASSIST_TO_ACT_MIN_RUNS = 50
ASSIST_TO_ACT_MIN_NO_REWORK = 92.0


def _ensure_play_doc(backend: StorageBackend, play_id: str) -> dict[str, Any]:
    """Fetch existing play document or build a clean baseline structure."""
    existing = backend.get_doc("plays", play_id)
    now = utc_now_iso()
    if existing is not None:
        stages = existing.get("stages")
        if not isinstance(stages, dict):
            existing["stages"] = {}
        return existing

    stages_map: dict[str, dict[str, Any]] = {}
    for stage_key in SDLC_TEN_STAGES:
        stages_map[stage_key] = {
            "status": "PENDING",
            "updated_at": now,
            "last_artifact_uri": None,
            "model_id": STAGE_BY_KEY[stage_key]["default_model"],
        }
    return {
        "play_id": play_id,
        "title": "SimpleTelecom Internet + Mobile Bundle Auto-Pay Promo",
        "current_stage": "01_DISCOVER",
        "status": "ACTIVE",
        "retry_count": 0,
        "circuit_breaker_open": False,
        "p0_fasttrack": False,
        "stages": stages_map,
        "updated_at": now,
    }


def _active_model_for_stage(backend: StorageBackend, stage_norm: str) -> str:
    """Resolve the active GA/LTS model ID for a stage, respecting Model Garden toggle."""
    runtime_cfg = backend.get_doc("runtime_config", "settings") or {}
    if stage_norm in {"02_DEFINE", "05_BUILD"}:
        effective = runtime_cfg.get("effective_coding_model")
        if isinstance(effective, str) and effective in model_router.ALLOWED_MODELS:
            return effective
    return STAGE_BY_KEY[stage_norm]["default_model"]


def _resolve_play_status_after_tier3_approval(
    store: StorageBackend, play_id: str, play_doc: dict[str, Any]
) -> str:
    """Compute post-approval play status by inspecting all Tier 3 gates and CB state."""
    tier3_gates = [
        g
        for g in store.list_docs("gates")
        if g.get("play_id") == play_id and int(g.get("gate_tier", 0)) >= 3
    ]
    if any(str(g.get("decision", "")).upper() == "REJECTED" for g in tier3_gates):
        return "HALTED_GATE"
    if bool(play_doc.get("circuit_breaker_open", False)):
        return "ESCALATED_HUMAN"
    if any(str(g.get("decision", "")).upper() == "PENDING" for g in tier3_gates):
        return "PAUSED_GATE"
    if play_doc.get("status") == "COMPLETED":
        return "COMPLETED"
    return "ACTIVE"


# ---------------------------------------------------------------------------
# Pure Eval Sentinel Eligibility Helper (Strict One-Tier-At-A-Time)
# ---------------------------------------------------------------------------


def check_promotion_eligibility(
    current_tier: str,
    total_runs: int,
    avg_agreement_pct: float,
    no_rework_pct: float,
    critical_policy_blocks: int,
    exec_approver: str = "",
) -> tuple[str | None, list[str]]:
    """Evaluate exact Eval Sentinel promotion criteria one tier at a time.

    Returns ``(next_tier_or_None, blocking_reasons)``.
    """
    tier = str(current_tier).strip().upper()
    if tier not in {"SHADOW", "ASSIST", "ACT"}:
        raise ValueError(
            f"Invalid current_tier '{current_tier}'. Expected SHADOW, ASSIST, or ACT."
        )

    if isinstance(total_runs, bool) or not isinstance(total_runs, int) or total_runs < 0:
        raise ValueError(f"total_runs must be a non-negative integer (got {total_runs!r})")
    if (
        isinstance(critical_policy_blocks, bool)
        or not isinstance(critical_policy_blocks, int)
        or critical_policy_blocks < 0
    ):
        raise ValueError(
            f"critical_policy_blocks must be a non-negative integer "
            f"(got {critical_policy_blocks!r})"
        )

    avg_val = float(avg_agreement_pct)
    no_rework_val = float(no_rework_pct)
    if not math.isfinite(avg_val) or not (0.0 <= avg_val <= 100.0):
        raise ValueError(
            f"avg_agreement_pct must be a finite number in [0.0, 100.0] "
            f"(got {avg_agreement_pct!r})"
        )
    if not math.isfinite(no_rework_val) or not (0.0 <= no_rework_val <= 100.0):
        raise ValueError(
            f"no_rework_pct must be a finite number in [0.0, 100.0] "
            f"(got {no_rework_pct!r})"
        )

    if tier == "ACT":
        return None, []

    reasons: list[str] = []
    if tier == "SHADOW":
        if total_runs < SHADOW_TO_ASSIST_MIN_RUNS:
            reasons.append(
                f"Requires >= {SHADOW_TO_ASSIST_MIN_RUNS} runs "
                f"(currently {total_runs})"
            )
        if avg_val < SHADOW_TO_ASSIST_MIN_AGREEMENT:
            reasons.append(
                f"Requires >= {SHADOW_TO_ASSIST_MIN_AGREEMENT:.1f}% avg agreement "
                f"(currently {avg_val:.2f}%)"
            )
        if critical_policy_blocks != 0:
            reasons.append(
                f"Requires 0 critical policy blocks "
                f"(currently {critical_policy_blocks})"
            )
        if not reasons:
            return "ASSIST", []
        return None, reasons

    # tier == "ASSIST" -> evaluate ASSIST -> ACT
    if total_runs < ASSIST_TO_ACT_MIN_RUNS:
        reasons.append(
            f"Requires >= {ASSIST_TO_ACT_MIN_RUNS} runs (currently {total_runs})"
        )
    if no_rework_val < ASSIST_TO_ACT_MIN_NO_REWORK:
        reasons.append(
            f"Requires >= {ASSIST_TO_ACT_MIN_NO_REWORK:.1f}% no-rework rate "
            f"(currently {no_rework_val:.2f}%)"
        )
    if critical_policy_blocks != 0:
        reasons.append(
            f"Requires 0 critical policy blocks "
            f"(currently {critical_policy_blocks})"
        )
    if not (isinstance(exec_approver, str) and exec_approver.strip()):
        reasons.append("Requires named Exec/Eng Lead sign-off (exec_approver)")

    if not reasons:
        return "ACT", []
    return None, reasons


# ---------------------------------------------------------------------------
# Tool 1: publish_artifact
# ---------------------------------------------------------------------------


def publish_artifact(
    play_id: str,
    stage: str,
    artifact_type: str,
    markdown_content: str,
    author_role: str,
    actor_surface: str = "GEMINI_ENTERPRISE",
    agent_name: str = "Spec Writer",
    *,
    backend: StorageBackend | None = None,
) -> dict[str, Any]:
    """Scan Markdown via Model Armor, upload to versioned GCS, and emit telemetry."""
    start = time.perf_counter()
    safe_play = validate_identifier(play_id, "play_id")
    safe_type = validate_identifier(artifact_type, "artifact_type")
    stage_norm = normalize_stage(stage)
    stage_slug = stage_to_slug(stage_norm)
    surface_norm = normalize_actor_surface(actor_surface)

    if not isinstance(markdown_content, str) or not markdown_content.strip():
        raise ValueError("markdown_content must be a non-empty string")
    if len(markdown_content.encode("utf-8")) > MAX_MARKDOWN_BYTES:
        raise ValueError("markdown_content exceeds 5 MiB limit")
    if not isinstance(author_role, str) or not author_role.strip():
        raise ValueError("author_role must be a non-empty string")

    store = backend or get_backend()
    event_id = str(uuid.uuid4())
    now = utc_now_iso()
    model_id = _active_model_for_stage(store, stage_norm)

    # Step 1: Mandatory Model Armor policy scan BEFORE any GCS write
    scan = model_armor.scan_text(markdown_content, offline=store.is_offline)
    if scan.blocked:
        latency_ms = int((time.perf_counter() - start) * 1000)
        excerpt = model_armor.redact_excerpt(markdown_content, max_len=120)
        block_doc = {
            "event_id": event_id,
            "event_ts": now,
            "play_id": safe_play,
            "stage": stage_norm,
            "artifact_type": safe_type,
            "author_role": author_role.strip(),
            "template": scan.template,
            "matched_filters": scan.matched_filters,
            "redacted_excerpt": excerpt,
            "policy_status": "BLOCKED_MODEL_ARMOR",
        }
        store.set_doc("model_armor_blocks", event_id, block_doc)

        bq_row = build_stage_event_row(
            event_id=event_id,
            event_ts=now,
            play_id=safe_play,
            stage=stage_norm,
            agent_name="Model Armor",
            actor_surface=surface_norm,
            model_id=model_id,
            artifact_uri=None,
            artifact_sha256=None,
            policy_status="BLOCKED_MODEL_ARMOR",
            latency_ms=latency_ms,
            details_json=json.dumps(
                {
                    "artifact_type": safe_type,
                    "template": scan.template,
                    "matched_filters": scan.matched_filters,
                    "author_role": author_role.strip(),
                }
            ),
        )
        store.insert_bq_row("stage_events", bq_row)

        store.publish_event(
            "stage",
            {
                "event_type": "MODEL_ARMOR_BLOCKED",
                "event_id": event_id,
                "event_ts": now,
                "play_id": safe_play,
                "stage": stage_norm,
                "agent_name": "Model Armor",
                "actor_surface": surface_norm,
                "model_id": model_id,
                "artifact_type": safe_type,
                "artifact_uri": None,
                "artifact_sha256": None,
                "policy_status": "BLOCKED_MODEL_ARMOR",
                "details": {
                    "template": scan.template,
                    "matched_filters": scan.matched_filters,
                    "redacted_excerpt": excerpt,
                },
            },
        )
        return {
            "status": "BLOCKED_MODEL_ARMOR",
            "blocked": True,
            "event_id": event_id,
            "play_id": safe_play,
            "stage": stage_norm,
            "artifact_type": safe_type,
            "matched_filters": scan.matched_filters,
            "template": scan.template,
            "redacted_excerpt": excerpt,
            "policy_status": "BLOCKED_MODEL_ARMOR",
        }

    # Step 2: Clean Pass -> Versioned GCS write + Firestore + BigQuery + Pub/Sub
    upload_info = store.upload_markdown_artifact(
        play_id=safe_play,
        stage_canonical=stage_norm,
        stage_slug=stage_slug,
        artifact_type=safe_type,
        author_role=author_role.strip(),
        markdown_content=markdown_content,
    )
    artifact_uri = upload_info["artifact_uri"]
    gcs_generation = upload_info["gcs_generation"]
    sha256 = upload_info["sha256"]

    doc_id = f"{safe_play}_{safe_type}"
    existing_art = store.get_doc("artifacts", doc_id) or {}
    version = int(existing_art.get("version", 0)) + 1

    artifact_doc = {
        "doc_id": doc_id,
        "play_id": safe_play,
        "stage": stage_norm,
        "artifact_type": safe_type,
        "author_role": author_role.strip(),
        "actor_surface": surface_norm,
        "artifact_uri": artifact_uri,
        "gcs_generation": gcs_generation,
        "sha256": sha256,
        "version": version,
        "model_id": model_id,
        "policy_status": "PASS",
        "updated_at": now,
    }
    store.set_doc("artifacts", doc_id, artifact_doc)

    play_doc = _ensure_play_doc(store, safe_play)
    play_doc["current_stage"] = stage_norm
    play_doc["updated_at"] = now
    stages_map = play_doc.setdefault("stages", {})
    stages_map[stage_norm] = {
        "status": "COMPLETED",
        "updated_at": now,
        "last_artifact_uri": artifact_uri,
        "model_id": model_id,
    }
    store.set_doc("plays", safe_play, play_doc)

    latency_ms = int((time.perf_counter() - start) * 1000)
    bq_row = build_stage_event_row(
        event_id=event_id,
        event_ts=now,
        play_id=safe_play,
        stage=stage_norm,
        agent_name=agent_name.strip() if agent_name else "Spec Writer",
        actor_surface=surface_norm,
        model_id=model_id,
        artifact_uri=artifact_uri,
        artifact_sha256=sha256,
        policy_status="PASS",
        latency_ms=latency_ms,
        details_json=json.dumps(
            {
                "artifact_type": safe_type,
                "version": version,
                "gcs_generation": gcs_generation,
                "author_role": author_role.strip(),
            }
        ),
    )
    store.insert_bq_row("stage_events", bq_row)

    store.publish_event(
        "stage",
        {
            "event_type": "ARTIFACT_PUBLISHED",
            "event_id": event_id,
            "event_ts": now,
            "play_id": safe_play,
            "stage": stage_norm,
            "agent_name": agent_name.strip() if agent_name else "Spec Writer",
            "actor_surface": surface_norm,
            "model_id": model_id,
            "artifact_type": safe_type,
            "artifact_uri": artifact_uri,
            "artifact_sha256": sha256,
            "policy_status": "PASS",
            "details": {
                "version": version,
                "gcs_generation": gcs_generation,
                "author_role": author_role.strip(),
            },
        },
    )

    return {
        "status": "PUBLISHED",
        "blocked": False,
        "event_id": event_id,
        "play_id": safe_play,
        "stage": stage_norm,
        "artifact_type": safe_type,
        "artifact_uri": artifact_uri,
        "gcs_generation": gcs_generation,
        "sha256": sha256,
        "version": version,
        "model_id": model_id,
        "policy_status": "PASS",
    }


# ---------------------------------------------------------------------------
# Tool 2: get_latest_artifact
# ---------------------------------------------------------------------------


def get_latest_artifact(
    play_id: str,
    artifact_type: str,
    *,
    backend: StorageBackend | None = None,
) -> dict[str, Any]:
    """Fetch canonical Markdown artifact from GCS and verify SHA-256 integrity."""
    safe_play = validate_identifier(play_id, "play_id")
    safe_type = validate_identifier(artifact_type, "artifact_type")
    store = backend or get_backend()

    doc_id = f"{safe_play}_{safe_type}"
    meta = store.get_doc("artifacts", doc_id)
    if meta is None:
        return {
            "status": "NOT_FOUND",
            "play_id": safe_play,
            "artifact_type": safe_type,
        }

    artifact_uri = str(meta["artifact_uri"])
    stored_sha256 = str(meta.get("sha256", ""))
    content, computed_sha256 = store.download_markdown_artifact(artifact_uri)
    integrity_verified = bool(stored_sha256) and (computed_sha256 == stored_sha256)

    return {
        "status": "OK",
        "play_id": safe_play,
        "stage": meta.get("stage", ""),
        "artifact_type": safe_type,
        "artifact_uri": artifact_uri,
        "gcs_generation": str(meta.get("gcs_generation", "")),
        "sha256": stored_sha256,
        "computed_sha256": computed_sha256,
        "integrity_verified": integrity_verified,
        "version": int(meta.get("version", 1)),
        "author_role": str(meta.get("author_role", "")),
        "model_id": str(meta.get("model_id", "")),
        "markdown_content": content,
    }


# ---------------------------------------------------------------------------
# Tool 3: request_gate_approval
# ---------------------------------------------------------------------------


def request_gate_approval(
    play_id: str,
    gate_code: str,
    blast_radius: str,
    summary: str,
    owner_role: str = "",
    *,
    backend: StorageBackend | None = None,
) -> dict[str, Any]:
    """Open a Tier 1 (Auto), Tier 2 (Async SLA), or Tier 3 (Hard Pause) gate."""
    safe_play = validate_identifier(play_id, "play_id")
    safe_gate = validate_identifier(gate_code, "gate_code")
    if not isinstance(summary, str) or not summary.strip():
        raise ValueError("summary must be a non-empty string")

    br_norm = str(blast_radius).strip().upper()
    if br_norm not in BLAST_RADIUS_TO_TIER:
        raise ValueError(
            f"Invalid blast_radius '{blast_radius}'. Expected LOW, MEDIUM, or HIGH."
        )
    gate_tier = BLAST_RADIUS_TO_TIER[br_norm]

    store = backend or get_backend()
    with store.transaction_lock():
        return _request_gate_approval_locked(
            store=store,
            safe_play=safe_play,
            safe_gate=safe_gate,
            br_norm=br_norm,
            gate_tier=gate_tier,
            summary=summary,
            owner_role=owner_role,
        )


def _request_gate_approval_locked(
    *,
    store: StorageBackend,
    safe_play: str,
    safe_gate: str,
    br_norm: str,
    gate_tier: int,
    summary: str,
    owner_role: str,
) -> dict[str, Any]:
    """Create gate document(s) and update play status atomically under lock."""
    now = utc_now_iso()
    play_doc = _ensure_play_doc(store, safe_play)
    created_gates: list[dict[str, Any]] = []

    if gate_tier == 1:
        role = owner_role.strip() or "AUTO_GOVERNANCE"
        doc_id = f"{safe_play}_{safe_gate}"
        gate_doc = {
            "doc_id": doc_id,
            "play_id": safe_play,
            "gate_code": safe_gate,
            "parent_gate_code": None,
            "required_pair": [],
            "blast_radius": br_norm,
            "gate_tier": 1,
            "owner_role": role,
            "summary": summary.strip(),
            "decision": "AUTO_PASSED",
            "decided_by": "AUTO_GOVERNANCE",
            "notes": "Auto-passed under Tier 1 LOW blast-radius policy.",
            "requested_at": now,
            "decided_at": now,
            "wait_seconds": 0,
        }
        store.set_doc("gates", doc_id, gate_doc)
        store.set_doc("plays", safe_play, play_doc)

        decision_id = str(uuid.uuid4())
        store.insert_bq_row(
            "gate_decisions",
            build_gate_decision_row(
                decision_id=decision_id,
                event_ts=now,
                play_id=safe_play,
                gate_code=safe_gate,
                blast_radius=br_norm,
                gate_tier=1,
                owner_role=role,
                decision="AUTO_PASSED",
                decided_by="AUTO_GOVERNANCE",
                wait_seconds=0,
                notes=gate_doc["notes"],
            ),
        )
        store.publish_event(
            "gate",
            {
                "event_type": "GATE_AUTO_PASSED",
                "event_id": decision_id,
                "event_ts": now,
                "play_id": safe_play,
                "gate_code": safe_gate,
                "parent_gate_code": None,
                "blast_radius": br_norm,
                "gate_tier": 1,
                "owner_role": role,
                "decision": "AUTO_PASSED",
                "decided_by": "AUTO_GOVERNANCE",
                "notes": gate_doc["notes"],
                "play_status": play_doc["status"],
            },
        )
        created_gates.append(gate_doc)
        return {
            "status": "AUTO_PASSED",
            "play_id": safe_play,
            "gate_code": safe_gate,
            "blast_radius": br_norm,
            "gate_tier": 1,
            "play_status": play_doc["status"],
            "created_gates": created_gates,
        }

    if gate_tier == 2:
        role = owner_role.strip() or "PRODUCT_LEAD"
        doc_id = f"{safe_play}_{safe_gate}"
        gate_doc = {
            "doc_id": doc_id,
            "play_id": safe_play,
            "gate_code": safe_gate,
            "parent_gate_code": None,
            "required_pair": [],
            "blast_radius": br_norm,
            "gate_tier": 2,
            "owner_role": role,
            "summary": summary.strip(),
            "decision": "PENDING",
            "decided_by": None,
            "notes": "",
            "requested_at": now,
            "decided_at": None,
            "wait_seconds": 0,
        }
        store.set_doc("gates", doc_id, gate_doc)
        store.set_doc("plays", safe_play, play_doc)

        decision_id = str(uuid.uuid4())
        store.insert_bq_row(
            "gate_decisions",
            build_gate_decision_row(
                decision_id=decision_id,
                event_ts=now,
                play_id=safe_play,
                gate_code=safe_gate,
                blast_radius=br_norm,
                gate_tier=2,
                owner_role=role,
                decision="PENDING",
                decided_by=None,
                wait_seconds=0,
                notes=summary.strip(),
            ),
        )
        store.publish_event(
            "gate",
            {
                "event_type": "GATE_REQUESTED",
                "event_id": decision_id,
                "event_ts": now,
                "play_id": safe_play,
                "gate_code": safe_gate,
                "parent_gate_code": None,
                "blast_radius": br_norm,
                "gate_tier": 2,
                "owner_role": role,
                "decision": "PENDING",
                "decided_by": None,
                "notes": summary.strip(),
                "play_status": play_doc["status"],
            },
        )
        created_gates.append(gate_doc)
        return {
            "status": "PENDING",
            "play_id": safe_play,
            "gate_code": safe_gate,
            "blast_radius": br_norm,
            "gate_tier": 2,
            "play_status": play_doc["status"],
            "created_gates": created_gates,
        }

    # Tier 3 (HIGH blast radius) -> Hard pause (preserve ESCALATED_HUMAN for P1.CB)
    if safe_gate == "P1.CB" or play_doc.get("status") == "ESCALATED_HUMAN":
        play_doc["status"] = "ESCALATED_HUMAN"
    else:
        play_doc["status"] = "PAUSED_GATE"
    play_doc["updated_at"] = now
    store.set_doc("plays", safe_play, play_doc)

    if safe_gate == "P1.6":
        pair_codes = ["P1.6_PM", "P1.6_ARCH"]
        pair_specs = [
            ("P1.6_PM", "PM_LEAD", f"{summary.strip()} (PM Sign-Off)"),
            (
                "P1.6_ARCH",
                "STAFF_ARCHITECT",
                f"{summary.strip()} (Staff Architect Sign-Off)",
            ),
        ]
        for sub_code, sub_role, sub_summary in pair_specs:
            doc_id = f"{safe_play}_{sub_code}"
            gate_doc = {
                "doc_id": doc_id,
                "play_id": safe_play,
                "gate_code": sub_code,
                "parent_gate_code": "P1.6",
                "required_pair": pair_codes,
                "blast_radius": "HIGH",
                "gate_tier": 3,
                "owner_role": sub_role,
                "summary": sub_summary,
                "decision": "PENDING",
                "decided_by": None,
                "notes": "",
                "requested_at": now,
                "decided_at": None,
                "wait_seconds": 0,
            }
            store.set_doc("gates", doc_id, gate_doc)
            decision_id = str(uuid.uuid4())
            store.insert_bq_row(
                "gate_decisions",
                build_gate_decision_row(
                    decision_id=decision_id,
                    event_ts=now,
                    play_id=safe_play,
                    gate_code=sub_code,
                    blast_radius="HIGH",
                    gate_tier=3,
                    owner_role=sub_role,
                    decision="PENDING",
                    decided_by=None,
                    wait_seconds=0,
                    notes=sub_summary,
                ),
            )
            store.publish_event(
                "gate",
                {
                    "event_type": "GATE_REQUESTED",
                    "event_id": decision_id,
                    "event_ts": now,
                    "play_id": safe_play,
                    "gate_code": sub_code,
                    "parent_gate_code": "P1.6",
                    "blast_radius": "HIGH",
                    "gate_tier": 3,
                    "owner_role": sub_role,
                    "decision": "PENDING",
                    "decided_by": None,
                    "notes": sub_summary,
                    "play_status": play_doc["status"],
                },
            )
            created_gates.append(gate_doc)
    else:
        role = owner_role.strip() or (
            "ENG_LEAD" if safe_gate == "P1.CB" else "RELEASE_LEAD"
        )
        doc_id = f"{safe_play}_{safe_gate}"
        gate_doc = {
            "doc_id": doc_id,
            "play_id": safe_play,
            "gate_code": safe_gate,
            "parent_gate_code": None,
            "required_pair": [],
            "blast_radius": "HIGH",
            "gate_tier": 3,
            "owner_role": role,
            "summary": summary.strip(),
            "decision": "PENDING",
            "decided_by": None,
            "notes": "",
            "requested_at": now,
            "decided_at": None,
            "wait_seconds": 0,
        }
        store.set_doc("gates", doc_id, gate_doc)
        decision_id = str(uuid.uuid4())
        store.insert_bq_row(
            "gate_decisions",
            build_gate_decision_row(
                decision_id=decision_id,
                event_ts=now,
                play_id=safe_play,
                gate_code=safe_gate,
                blast_radius="HIGH",
                gate_tier=3,
                owner_role=role,
                decision="PENDING",
                decided_by=None,
                wait_seconds=0,
                notes=summary.strip(),
            ),
        )
        store.publish_event(
            "gate",
            {
                "event_type": "GATE_REQUESTED",
                "event_id": decision_id,
                "event_ts": now,
                "play_id": safe_play,
                "gate_code": safe_gate,
                "parent_gate_code": None,
                "blast_radius": "HIGH",
                "gate_tier": 3,
                "owner_role": role,
                "decision": "PENDING",
                "decided_by": None,
                "notes": summary.strip(),
                "play_status": play_doc["status"],
            },
        )
        created_gates.append(gate_doc)

    return {
        "status": play_doc["status"],
        "play_id": safe_play,
        "gate_code": safe_gate,
        "blast_radius": "HIGH",
        "gate_tier": 3,
        "play_status": play_doc["status"],
        "created_gates": created_gates,
    }


# ---------------------------------------------------------------------------
# Tool 4: approve_gate
# ---------------------------------------------------------------------------


def approve_gate(
    play_id: str,
    gate_code: str,
    approver_name: str,
    decision: str,
    notes: str = "",
    *,
    backend: StorageBackend | None = None,
) -> dict[str, Any]:
    """Approve or reject a gate with dual sign-off & idempotency enforcement."""
    safe_play = validate_identifier(play_id, "play_id")
    safe_gate = validate_identifier(gate_code, "gate_code")
    if not isinstance(approver_name, str) or not approver_name.strip():
        raise ValueError("approver_name must be a non-empty string")
    dec_norm = str(decision).strip().upper()
    if dec_norm not in {"APPROVED", "REJECTED"}:
        raise ValueError(
            f"Invalid decision '{decision}'. Expected APPROVED or REJECTED."
        )

    store = backend or get_backend()
    with store.transaction_lock():
        return _approve_gate_locked(
            store=store,
            safe_play=safe_play,
            safe_gate=safe_gate,
            approver_clean=approver_name.strip(),
            dec_norm=dec_norm,
            notes_clean=str(notes or "").strip(),
        )


def _approve_gate_locked(
    *,
    store: StorageBackend,
    safe_play: str,
    safe_gate: str,
    approver_clean: str,
    dec_norm: str,
    notes_clean: str,
) -> dict[str, Any]:
    """Execute gate approval/rejection inside the backend transaction lock."""
    doc_id = f"{safe_play}_{safe_gate}"
    gate_doc = store.get_doc("gates", doc_id)
    if gate_doc is None:
        return {
            "status": "NOT_FOUND",
            "play_id": safe_play,
            "gate_code": safe_gate,
        }

    play_doc = _ensure_play_doc(store, safe_play)
    existing_decision = str(gate_doc.get("decision", "PENDING")).upper()
    if existing_decision in {"APPROVED", "REJECTED", "AUTO_PASSED"}:
        current_play_status = str(play_doc.get("status", "ACTIVE"))
        return {
            "status": "ALREADY_DECIDED",
            "play_id": safe_play,
            "gate_code": safe_gate,
            "decision": existing_decision,
            "decided_by": gate_doc.get("decided_by"),
            "play_status": current_play_status,
            "gate_released": (
                existing_decision == "APPROVED" and current_play_status == "ACTIVE"
            ),
        }

    now_iso = utc_now_iso()
    now_dt = parse_utc_iso(now_iso)
    requested_dt = parse_utc_iso(gate_doc.get("requested_at"))
    wait_seconds = max(0, int((now_dt - requested_dt).total_seconds()))

    gate_doc["decision"] = dec_norm
    gate_doc["decided_by"] = approver_clean
    gate_doc["notes"] = notes_clean
    gate_doc["decided_at"] = now_iso
    gate_doc["wait_seconds"] = wait_seconds
    store.set_doc("gates", doc_id, gate_doc)

    decision_id = str(uuid.uuid4())
    store.insert_bq_row(
        "gate_decisions",
        build_gate_decision_row(
            decision_id=decision_id,
            event_ts=now_iso,
            play_id=safe_play,
            gate_code=safe_gate,
            blast_radius=str(gate_doc.get("blast_radius", "MEDIUM")),
            gate_tier=int(gate_doc.get("gate_tier", 2)),
            owner_role=str(gate_doc.get("owner_role", "PRODUCT_LEAD")),
            decision=dec_norm,
            decided_by=approver_clean,
            wait_seconds=wait_seconds,
            notes=notes_clean,
        ),
    )

    if dec_norm == "REJECTED":
        play_doc["status"] = "HALTED_GATE"
        play_doc["last_gate_notes"] = notes_clean
        play_doc["updated_at"] = now_iso
        store.set_doc("plays", safe_play, play_doc)
        store.publish_event(
            "gate",
            {
                "event_type": "GATE_REJECTED",
                "event_id": decision_id,
                "event_ts": now_iso,
                "play_id": safe_play,
                "gate_code": safe_gate,
                "parent_gate_code": gate_doc.get("parent_gate_code"),
                "blast_radius": gate_doc.get("blast_radius"),
                "gate_tier": gate_doc.get("gate_tier"),
                "owner_role": gate_doc.get("owner_role"),
                "decision": "REJECTED",
                "decided_by": approver_clean,
                "notes": notes_clean,
                "play_status": "HALTED_GATE",
                "gate_released": False,
            },
        )
        return {
            "status": "REJECTED",
            "play_id": safe_play,
            "gate_code": safe_gate,
            "decision": "REJECTED",
            "decided_by": approver_clean,
            "wait_seconds": wait_seconds,
            "notes": notes_clean,
            "gate_released": False,
            "play_status": "HALTED_GATE",
            "pending_siblings": [],
        }

    # decision == "APPROVED"
    required_pair = gate_doc.get("required_pair") or []
    if required_pair:
        sibling_states: dict[str, str] = {}
        for pair_code in required_pair:
            if pair_code == safe_gate:
                sibling_states[pair_code] = "APPROVED"
            else:
                sib_doc = store.get_doc("gates", f"{safe_play}_{pair_code}") or {}
                sibling_states[pair_code] = str(
                    sib_doc.get("decision", "PENDING")
                ).upper()

        # Rejected sibling guard: NEVER overwrite HALTED_GATE back to PAUSED_GATE/ACTIVE
        if any(state == "REJECTED" for state in sibling_states.values()):
            play_doc["status"] = "HALTED_GATE"
            play_doc["updated_at"] = now_iso
            store.set_doc("plays", safe_play, play_doc)
            store.publish_event(
                "gate",
                {
                    "event_type": "GATE_APPROVED",
                    "event_id": decision_id,
                    "event_ts": now_iso,
                    "play_id": safe_play,
                    "gate_code": safe_gate,
                    "parent_gate_code": gate_doc.get("parent_gate_code"),
                    "blast_radius": gate_doc.get("blast_radius"),
                    "gate_tier": gate_doc.get("gate_tier"),
                    "owner_role": gate_doc.get("owner_role"),
                    "decision": "APPROVED",
                    "decided_by": approver_clean,
                    "notes": notes_clean,
                    "play_status": "HALTED_GATE",
                    "gate_released": False,
                    "pending_siblings": [],
                },
            )
            return {
                "status": "HALTED_GATE",
                "play_id": safe_play,
                "gate_code": safe_gate,
                "decision": "APPROVED",
                "decided_by": approver_clean,
                "wait_seconds": wait_seconds,
                "notes": notes_clean,
                "gate_released": False,
                "play_status": "HALTED_GATE",
                "pending_siblings": [],
            }

        pending_siblings = [
            code for code, state in sibling_states.items() if state != "APPROVED"
        ]
        if not pending_siblings:
            if safe_gate == "P1.CB":
                play_doc["circuit_breaker_open"] = False
                play_doc["retry_count"] = 0
            next_status = _resolve_play_status_after_tier3_approval(
                store, safe_play, play_doc
            )
            play_doc["status"] = next_status
            play_doc["updated_at"] = now_iso
            store.set_doc("plays", safe_play, play_doc)
            released = next_status == "ACTIVE"

            base_evt = {
                "event_id": decision_id,
                "event_ts": now_iso,
                "play_id": safe_play,
                "gate_code": safe_gate,
                "parent_gate_code": gate_doc.get("parent_gate_code"),
                "blast_radius": gate_doc.get("blast_radius"),
                "gate_tier": gate_doc.get("gate_tier"),
                "owner_role": gate_doc.get("owner_role"),
                "decision": "APPROVED",
                "decided_by": approver_clean,
                "notes": notes_clean,
                "play_status": next_status,
                "gate_released": released,
                "pending_siblings": [],
            }
            store.publish_event("gate", {**base_evt, "event_type": "GATE_APPROVED"})
            if released:
                store.publish_event(
                    "gate",
                    {
                        **base_evt,
                        "event_id": str(uuid.uuid4()),
                        "event_type": "GATE_PAIR_RELEASED",
                    },
                )
            return {
                "status": "GATE_PAIR_RELEASED" if released else next_status,
                "play_id": safe_play,
                "gate_code": safe_gate,
                "decision": "APPROVED",
                "decided_by": approver_clean,
                "wait_seconds": wait_seconds,
                "notes": notes_clean,
                "gate_released": released,
                "play_status": next_status,
                "pending_siblings": [],
            }

        # 1 of 2 approved; sibling still PENDING -> keep PAUSED_GATE
        play_doc["status"] = "PAUSED_GATE"
        play_doc["updated_at"] = now_iso
        store.set_doc("plays", safe_play, play_doc)
        store.publish_event(
            "gate",
            {
                "event_type": "GATE_APPROVED",
                "event_id": decision_id,
                "event_ts": now_iso,
                "play_id": safe_play,
                "gate_code": safe_gate,
                "parent_gate_code": gate_doc.get("parent_gate_code"),
                "blast_radius": gate_doc.get("blast_radius"),
                "gate_tier": gate_doc.get("gate_tier"),
                "owner_role": gate_doc.get("owner_role"),
                "decision": "APPROVED",
                "decided_by": approver_clean,
                "notes": notes_clean,
                "play_status": "PAUSED_GATE",
                "gate_released": False,
                "pending_siblings": pending_siblings,
            },
        )
        return {
            "status": "AWAITING_SIBLING_APPROVAL",
            "play_id": safe_play,
            "gate_code": safe_gate,
            "decision": "APPROVED",
            "decided_by": approver_clean,
            "wait_seconds": wait_seconds,
            "notes": notes_clean,
            "gate_released": False,
            "play_status": "PAUSED_GATE",
            "pending_siblings": pending_siblings,
        }

    # Single gate approval (no required_pair):
    # - Tier 2 (gate_tier < 3) async approval MUST NEVER clear PAUSED_GATE / HALTED_GATE / ESCALATED_HUMAN.
    # - Only P1.CB clears circuit_breaker_open / retry_count / ESCALATED_HUMAN.
    # - Tier 3 single-gate approval checks all remaining Tier 3 gates and circuit-breaker state.
    gate_tier = int(gate_doc.get("gate_tier", 2))
    if safe_gate == "P1.CB":
        play_doc["circuit_breaker_open"] = False
        play_doc["retry_count"] = 0
        play_doc["status"] = _resolve_play_status_after_tier3_approval(
            store, safe_play, play_doc
        )
        gate_released = play_doc["status"] == "ACTIVE"
    elif gate_tier >= 3:
        play_doc["status"] = _resolve_play_status_after_tier3_approval(
            store, safe_play, play_doc
        )
        gate_released = play_doc["status"] == "ACTIVE"
    else:
        # Tier 2 async gate: leave play status untouched (never un-pause or un-halt play)
        gate_released = play_doc.get("status") not in {
            "PAUSED_GATE",
            "HALTED_GATE",
            "ESCALATED_HUMAN",
        }
    play_doc["updated_at"] = now_iso
    store.set_doc("plays", safe_play, play_doc)

    store.publish_event(
        "gate",
        {
            "event_type": "GATE_APPROVED",
            "event_id": decision_id,
            "event_ts": now_iso,
            "play_id": safe_play,
            "gate_code": safe_gate,
            "parent_gate_code": gate_doc.get("parent_gate_code"),
            "blast_radius": gate_doc.get("blast_radius"),
            "gate_tier": gate_doc.get("gate_tier"),
            "owner_role": gate_doc.get("owner_role"),
            "decision": "APPROVED",
            "decided_by": approver_clean,
            "notes": notes_clean,
            "play_status": play_doc["status"],
            "gate_released": gate_released,
            "pending_siblings": [],
        },
    )
    return {
        "status": "APPROVED",
        "play_id": safe_play,
        "gate_code": safe_gate,
        "decision": "APPROVED",
        "decided_by": approver_clean,
        "wait_seconds": wait_seconds,
        "notes": notes_clean,
        "gate_released": gate_released,
        "play_status": play_doc["status"],
        "pending_siblings": [],
    }


# ---------------------------------------------------------------------------
# Tool 5: evaluate_and_promote_agent (+ non-mutating promote_agent_if_eligible)
# ---------------------------------------------------------------------------


def evaluate_and_promote_agent(
    agent_name: str,
    shadow_score: float,
    human_baseline_match: float,
    stage: str = "05_BUILD",
    rework_required: bool = False,
    policy_violation: bool = False,
    exec_approver: str = "",
    play_id: str = "P1-BUYFLOW-001",
    *,
    backend: StorageBackend | None = None,
) -> dict[str, Any]:
    """Record a shadow/assist eval run and enforce SHADOW -> ASSIST -> ACT thresholds."""
    if not isinstance(agent_name, str) or not agent_name.strip():
        raise ValueError("agent_name must be a non-empty string")
    score_val = float(shadow_score)
    match_val = float(human_baseline_match)
    if not math.isfinite(score_val) or not (0.0 <= score_val <= 100.0):
        raise ValueError("shadow_score must be a finite number between 0.0 and 100.0")
    if not math.isfinite(match_val) or not (0.0 <= match_val <= 100.0):
        raise ValueError(
            "human_baseline_match must be a finite number between 0.0 and 100.0"
        )

    stage_norm = normalize_stage(stage)
    key = agent_slug(agent_name)
    store = backend or get_backend()
    with store.transaction_lock():
        return _evaluate_and_promote_locked(
            store=store,
            key=key,
            agent_name=agent_name.strip(),
            score_val=score_val,
            match_val=match_val,
            stage_norm=stage_norm,
            rework_required=rework_required,
            policy_violation=policy_violation,
            exec_approver=exec_approver,
            play_id=play_id,
        )


def _evaluate_and_promote_locked(
    *,
    store: StorageBackend,
    key: str,
    agent_name: str,
    score_val: float,
    match_val: float,
    stage_norm: str,
    rework_required: bool,
    policy_violation: bool,
    exec_approver: str,
    play_id: str,
) -> dict[str, Any]:
    """Record an eval run and check promotion atomically under the backend lock."""
    now = utc_now_iso()

    existing = store.get_doc("eval_agents", key) or {
        "agent_key": key,
        "agent_name": agent_name,
        "stage": stage_norm,
        "current_tier": "SHADOW",
        "total_runs": 0,
        "agreement_sum": 0.0,
        "avg_agreement_pct": 0.0,
        "no_rework_runs": 0,
        "no_rework_pct": 0.0,
        "critical_policy_blocks": 0,
        "last_shadow_score": 0.0,
        "promoted_to": None,
        "promoted_by": None,
        "updated_at": now,
    }

    previous_tier = str(existing.get("current_tier", "SHADOW")).upper()
    total_runs = int(existing.get("total_runs", 0)) + 1
    agreement_sum_dec = Decimal(str(existing.get("agreement_sum", 0.0))) + Decimal(
        str(match_val)
    )
    exact_avg_agreement = float(agreement_sum_dec / Decimal(total_runs))
    avg_agreement_pct = round(exact_avg_agreement, 2)
    no_rework_runs = int(existing.get("no_rework_runs", 0)) + (
        0 if rework_required else 1
    )
    exact_no_rework = float(Decimal(no_rework_runs * 100) / Decimal(total_runs))
    no_rework_pct = round(exact_no_rework, 2)
    critical_policy_blocks = int(existing.get("critical_policy_blocks", 0)) + (
        1 if policy_violation else 0
    )

    # Compare exact unrounded ratios to eliminate floating-point rounding drift
    next_tier, blocking_reasons = check_promotion_eligibility(
        current_tier=previous_tier,
        total_runs=total_runs,
        avg_agreement_pct=exact_avg_agreement,
        no_rework_pct=exact_no_rework,
        critical_policy_blocks=critical_policy_blocks,
        exec_approver=exec_approver,
    )

    promoted = next_tier is not None
    current_tier = next_tier if promoted else previous_tier
    promoted_to = next_tier
    promoted_by: str | None = None
    if next_tier == "ASSIST":
        promoted_by = "EVAL_SENTINEL"
    elif next_tier == "ACT":
        promoted_by = exec_approver.strip()

    agent_doc = {
        "agent_key": key,
        "agent_name": str(existing.get("agent_name", agent_name)),
        "stage": stage_norm,
        "current_tier": current_tier,
        "total_runs": total_runs,
        "agreement_sum": float(agreement_sum_dec),
        "avg_agreement_pct": avg_agreement_pct,
        "no_rework_runs": no_rework_runs,
        "no_rework_pct": no_rework_pct,
        "critical_policy_blocks": critical_policy_blocks,
        "last_shadow_score": round(score_val, 2),
        "promoted_to": promoted_to or existing.get("promoted_to"),
        "promoted_by": promoted_by or existing.get("promoted_by"),
        "updated_at": now,
    }
    store.set_doc("eval_agents", key, agent_doc)

    eval_id = str(uuid.uuid4())
    store.insert_bq_row(
        "eval_scores",
        build_eval_score_row(
            eval_id=eval_id,
            event_ts=now,
            agent_name=agent_doc["agent_name"],
            stage=stage_norm,
            current_tier=current_tier,
            human_agreement_pct=match_val,
            rework_required=bool(rework_required),
            policy_violation=bool(policy_violation),
            promoted_to=promoted_to,
            promoted_by=promoted_by,
        ),
    )

    event_type = "AGENT_PROMOTED" if promoted else "EVAL_RECORDED"
    store.publish_event(
        "eval",
        {
            "event_type": event_type,
            "event_id": eval_id,
            "event_ts": now,
            "play_id": play_id,
            "agent_name": agent_doc["agent_name"],
            "stage": stage_norm,
            "current_tier": current_tier,
            "total_runs": total_runs,
            "avg_agreement_pct": avg_agreement_pct,
            "no_rework_pct": no_rework_pct,
            "critical_policy_blocks": critical_policy_blocks,
            "promoted_to": promoted_to,
            "promoted_by": promoted_by,
            "promotion_eligible": promoted,
            "blocking_reasons": blocking_reasons,
            "model_id": model_router.WORKLOAD_MODELS["eval_batch"],
        },
    )

    return {
        "status": "PROMOTED" if promoted else "EVAL_RECORDED",
        "eval_id": eval_id,
        "agent_key": key,
        "agent_name": agent_doc["agent_name"],
        "stage": stage_norm,
        "previous_tier": previous_tier,
        "current_tier": current_tier,
        "promoted": promoted,
        "promoted_to": promoted_to,
        "promoted_by": promoted_by,
        "total_runs": total_runs,
        "avg_agreement_pct": avg_agreement_pct,
        "no_rework_runs": no_rework_runs,
        "no_rework_pct": no_rework_pct,
        "critical_policy_blocks": critical_policy_blocks,
        "last_shadow_score": round(score_val, 2),
        "promotion_eligible": promoted,
        "blocking_reasons": blocking_reasons,
    }


def promote_agent_if_eligible(
    agent_name: str,
    exec_approver: str = "",
    play_id: str = "P1-BUYFLOW-001",
    *,
    backend: StorageBackend | None = None,
) -> dict[str, Any]:
    """Check eligibility and promote an agent WITHOUT adding a fake eval run."""
    if not isinstance(agent_name, str) or not agent_name.strip():
        raise ValueError("agent_name must be a non-empty string")
    key = agent_slug(agent_name)
    store = backend or get_backend()
    with store.transaction_lock():
        return _promote_agent_if_eligible_locked(
            store=store,
            key=key,
            agent_name=agent_name.strip(),
            exec_approver=exec_approver,
            play_id=play_id,
        )


def _promote_agent_if_eligible_locked(
    *,
    store: StorageBackend,
    key: str,
    agent_name: str,
    exec_approver: str,
    play_id: str,
) -> dict[str, Any]:
    """Evaluate stored agent metrics and promote atomically without adding a run."""
    existing = store.get_doc("eval_agents", key)
    if existing is None:
        return {
            "status": "NOT_FOUND",
            "agent_key": key,
            "agent_name": agent_name,
            "promoted": False,
            "blocking_reasons": [f"Agent '{agent_name}' not found"],
        }

    previous_tier = str(existing.get("current_tier", "SHADOW")).upper()
    total_runs = int(existing.get("total_runs", 0))
    if total_runs > 0 and "agreement_sum" in existing:
        exact_avg_agreement = float(
            Decimal(str(existing["agreement_sum"])) / Decimal(total_runs)
        )
    else:
        exact_avg_agreement = float(existing.get("avg_agreement_pct", 0.0))
    if total_runs > 0 and "no_rework_runs" in existing:
        exact_no_rework = float(
            Decimal(int(existing["no_rework_runs"]) * 100) / Decimal(total_runs)
        )
    else:
        exact_no_rework = float(existing.get("no_rework_pct", 0.0))

    avg_agreement_pct = round(exact_avg_agreement, 2)
    no_rework_pct = round(exact_no_rework, 2)
    critical_policy_blocks = int(existing.get("critical_policy_blocks", 0))

    next_tier, blocking_reasons = check_promotion_eligibility(
        current_tier=previous_tier,
        total_runs=total_runs,
        avg_agreement_pct=exact_avg_agreement,
        no_rework_pct=exact_no_rework,
        critical_policy_blocks=critical_policy_blocks,
        exec_approver=exec_approver,
    )

    now = utc_now_iso()
    eval_id = str(uuid.uuid4())
    stage_norm = str(existing.get("stage", "05_BUILD"))

    if next_tier is None:
        status = "ALREADY_ACT" if previous_tier == "ACT" else "PROMOTION_BLOCKED"
        store.publish_event(
            "eval",
            {
                "event_type": "PROMOTION_BLOCKED",
                "event_id": eval_id,
                "event_ts": now,
                "play_id": play_id,
                "agent_name": existing["agent_name"],
                "stage": stage_norm,
                "current_tier": previous_tier,
                "total_runs": total_runs,
                "avg_agreement_pct": avg_agreement_pct,
                "no_rework_pct": no_rework_pct,
                "critical_policy_blocks": critical_policy_blocks,
                "promoted_to": None,
                "promoted_by": None,
                "blocking_reasons": blocking_reasons,
                "model_id": model_router.WORKLOAD_MODELS["eval_batch"],
            },
        )
        return {
            "status": status,
            "agent_key": key,
            "agent_name": existing["agent_name"],
            "stage": stage_norm,
            "previous_tier": previous_tier,
            "current_tier": previous_tier,
            "promoted": False,
            "promoted_to": None,
            "promoted_by": None,
            "total_runs": total_runs,
            "avg_agreement_pct": avg_agreement_pct,
            "no_rework_pct": no_rework_pct,
            "critical_policy_blocks": critical_policy_blocks,
            "blocking_reasons": blocking_reasons,
        }

    promoted_by = (
        "EVAL_SENTINEL" if next_tier == "ASSIST" else exec_approver.strip()
    )
    updated = dict(existing)
    updated["current_tier"] = next_tier
    updated["promoted_to"] = next_tier
    updated["promoted_by"] = promoted_by
    updated["updated_at"] = now
    store.set_doc("eval_agents", key, updated)

    store.insert_bq_row(
        "eval_scores",
        build_eval_score_row(
            eval_id=eval_id,
            event_ts=now,
            agent_name=updated["agent_name"],
            stage=stage_norm,
            current_tier=next_tier,
            human_agreement_pct=avg_agreement_pct,
            rework_required=False,
            policy_violation=False,
            promoted_to=next_tier,
            promoted_by=promoted_by,
        ),
    )
    store.publish_event(
        "eval",
        {
            "event_type": "AGENT_PROMOTED",
            "event_id": eval_id,
            "event_ts": now,
            "play_id": play_id,
            "agent_name": updated["agent_name"],
            "stage": stage_norm,
            "current_tier": next_tier,
            "total_runs": total_runs,
            "avg_agreement_pct": avg_agreement_pct,
            "no_rework_pct": no_rework_pct,
            "critical_policy_blocks": critical_policy_blocks,
            "promoted_to": next_tier,
            "promoted_by": promoted_by,
            "blocking_reasons": [],
            "model_id": model_router.WORKLOAD_MODELS["eval_batch"],
        },
    )

    return {
        "status": "PROMOTED",
        "agent_key": key,
        "agent_name": updated["agent_name"],
        "stage": stage_norm,
        "previous_tier": previous_tier,
        "current_tier": next_tier,
        "promoted": True,
        "promoted_to": next_tier,
        "promoted_by": promoted_by,
        "total_runs": total_runs,
        "avg_agreement_pct": avg_agreement_pct,
        "no_rework_pct": no_rework_pct,
        "critical_policy_blocks": critical_policy_blocks,
        "blocking_reasons": [],
    }


# ---------------------------------------------------------------------------
# Tool 6: trigger_backloop_or_p0
# ---------------------------------------------------------------------------


def trigger_backloop_or_p0(
    play_id: str,
    mode: str,
    reason: str,
    *,
    backend: StorageBackend | None = None,
) -> dict[str, Any]:
    """Handle Verify->Build 2-retry circuit breaker and P0 Hotfix fast-track."""
    safe_play = validate_identifier(play_id, "play_id")
    mode_norm = str(mode).strip().upper()
    if mode_norm not in {"VERIFY_FAIL", "P0_HOTFIX"}:
        raise ValueError(
            f"Invalid mode '{mode}'. Expected VERIFY_FAIL or P0_HOTFIX."
        )
    if not isinstance(reason, str) or not reason.strip():
        raise ValueError("reason must be a non-empty string")
    reason_clean = reason.strip()

    store = backend or get_backend()
    with store.transaction_lock():
        return _trigger_backloop_or_p0_locked(
            store=store,
            safe_play=safe_play,
            mode_norm=mode_norm,
            reason_clean=reason_clean,
        )


def _trigger_backloop_or_p0_locked(
    *,
    store: StorageBackend,
    safe_play: str,
    mode_norm: str,
    reason_clean: str,
) -> dict[str, Any]:
    """Execute Verify->Build retry / CB / P0 hotfix atomically under backend lock."""
    now = utc_now_iso()
    incident_id = str(uuid.uuid4())
    play_doc = _ensure_play_doc(store, safe_play)
    stages_map = play_doc.setdefault("stages", {})

    if mode_norm == "VERIFY_FAIL":
        new_retry = int(play_doc.get("retry_count", 0)) + 1
        if new_retry <= 2:
            play_doc["current_stage"] = "05_BUILD"
            play_doc["status"] = "ACTIVE"
            play_doc["retry_count"] = new_retry
            play_doc["circuit_breaker_open"] = False
            play_doc["updated_at"] = now
            stages_map["05_BUILD"] = {
                "status": "IN_PROGRESS",
                "updated_at": now,
                "last_artifact_uri": (
                    stages_map.get("05_BUILD", {}).get("last_artifact_uri")
                ),
                "model_id": _active_model_for_stage(store, "05_BUILD"),
            }
            store.set_doc("plays", safe_play, play_doc)

            incident_doc = {
                "incident_id": incident_id,
                "event_ts": now,
                "play_id": safe_play,
                "mode": "VERIFY_FAIL",
                "reason": reason_clean,
                "target_stage": "05_BUILD",
                "retry_count": new_retry,
                "circuit_breaker_open": False,
                "p0_fasttrack": False,
                "escalation_gate_code": None,
            }
            store.set_doc("incidents", incident_id, incident_doc)

            stage_event_id = str(uuid.uuid4())
            store.insert_bq_row(
                "stage_events",
                build_stage_event_row(
                    event_id=stage_event_id,
                    event_ts=now,
                    play_id=safe_play,
                    stage="05_BUILD",
                    agent_name="Verify Circuit Breaker",
                    actor_surface="ANTIGRAVITY",
                    model_id=_active_model_for_stage(store, "05_BUILD"),
                    artifact_uri=None,
                    artifact_sha256=None,
                    policy_status="PASS",
                    latency_ms=0,
                    details_json=json.dumps(
                        {
                            "mode": "VERIFY_FAIL",
                            "retry_count": new_retry,
                            "reason": reason_clean,
                            "circuit_breaker_open": False,
                        }
                    ),
                ),
            )
            store.publish_event(
                "incident",
                {
                    "event_type": "VERIFY_RETRY",
                    "event_id": incident_id,
                    "event_ts": now,
                    "play_id": safe_play,
                    "mode": "VERIFY_FAIL",
                    "reason": reason_clean,
                    "target_stage": "05_BUILD",
                    "retry_count": new_retry,
                    "circuit_breaker_open": False,
                    "p0_fasttrack": False,
                    "escalation_gate_code": None,
                },
            )
            store.publish_event(
                "stage",
                {
                    "event_type": "STAGE_UPDATED",
                    "event_id": stage_event_id,
                    "event_ts": now,
                    "play_id": safe_play,
                    "stage": "05_BUILD",
                    "agent_name": "Verify Circuit Breaker",
                    "actor_surface": "ANTIGRAVITY",
                    "model_id": _active_model_for_stage(store, "05_BUILD"),
                    "artifact_type": None,
                    "artifact_uri": None,
                    "artifact_sha256": None,
                    "policy_status": "PASS",
                    "details": {"retry_count": new_retry, "reason": reason_clean},
                },
            )
            return {
                "status": "RETRY_ROUTED_TO_BUILD",
                "mode": "VERIFY_FAIL",
                "play_id": safe_play,
                "target_stage": "05_BUILD",
                "retry_count": new_retry,
                "circuit_breaker_open": False,
                "escalation_gate_code": None,
                "incident_id": incident_id,
                "play_status": "ACTIVE",
            }

        # Retry #3+: Trip circuit breaker -> create P1.CB Tier 3 gate & ESCALATED_HUMAN
        request_gate_approval(
            play_id=safe_play,
            gate_code="P1.CB",
            blast_radius="HIGH",
            summary=(
                f"Verify->Build Circuit Breaker tripped after retry #{new_retry}: "
                f"{reason_clean}"
            ),
            owner_role="ENG_LEAD",
            backend=store,
        )

        # Explicitly persist ESCALATED_HUMAN so it is never overwritten by PAUSED_GATE
        play_doc = _ensure_play_doc(store, safe_play)
        stages_map = play_doc.setdefault("stages", {})
        play_doc["current_stage"] = "06_VERIFY"
        play_doc["status"] = "ESCALATED_HUMAN"
        play_doc["retry_count"] = new_retry
        play_doc["circuit_breaker_open"] = True
        play_doc["updated_at"] = now
        stages_map["06_VERIFY"] = {
            "status": "BLOCKED",
            "updated_at": now,
            "last_artifact_uri": (
                stages_map.get("06_VERIFY", {}).get("last_artifact_uri")
            ),
            "model_id": STAGE_BY_KEY["06_VERIFY"]["default_model"],
        }
        store.set_doc("plays", safe_play, play_doc)

        incident_doc = {
            "incident_id": incident_id,
            "event_ts": now,
            "play_id": safe_play,
            "mode": "VERIFY_FAIL",
            "reason": reason_clean,
            "target_stage": "06_VERIFY",
            "retry_count": new_retry,
            "circuit_breaker_open": True,
            "p0_fasttrack": False,
            "escalation_gate_code": "P1.CB",
        }
        store.set_doc("incidents", incident_id, incident_doc)

        stage_event_id = str(uuid.uuid4())
        store.insert_bq_row(
            "stage_events",
            build_stage_event_row(
                event_id=stage_event_id,
                event_ts=now,
                play_id=safe_play,
                stage="06_VERIFY",
                agent_name="Verify Circuit Breaker",
                actor_surface="ANTIGRAVITY",
                model_id=STAGE_BY_KEY["06_VERIFY"]["default_model"],
                artifact_uri=None,
                artifact_sha256=None,
                policy_status="PASS",
                latency_ms=0,
                details_json=json.dumps(
                    {
                        "mode": "VERIFY_FAIL",
                        "retry_count": new_retry,
                        "reason": reason_clean,
                        "circuit_breaker_open": True,
                        "escalation_gate_code": "P1.CB",
                    }
                ),
            ),
        )
        store.publish_event(
            "incident",
            {
                "event_type": "CIRCUIT_BREAKER_OPEN",
                "event_id": incident_id,
                "event_ts": now,
                "play_id": safe_play,
                "mode": "VERIFY_FAIL",
                "reason": reason_clean,
                "target_stage": "06_VERIFY",
                "retry_count": new_retry,
                "circuit_breaker_open": True,
                "p0_fasttrack": False,
                "escalation_gate_code": "P1.CB",
            },
        )
        return {
            "status": "CIRCUIT_BREAKER_OPEN",
            "mode": "VERIFY_FAIL",
            "play_id": safe_play,
            "target_stage": "06_VERIFY",
            "retry_count": new_retry,
            "circuit_breaker_open": True,
            "escalation_gate_code": "P1.CB",
            "incident_id": incident_id,
            "play_status": "ESCALATED_HUMAN",
        }

    # Mode P0_HOTFIX (Guardrail Watch Fast-Track)
    for bypass_stage in BYPASSABLE_P0_STAGES:
        existing_stage = stages_map.get(bypass_stage) or {}
        if existing_stage.get("status") != "COMPLETED":
            stages_map[bypass_stage] = {
                "status": "SKIPPED_P0",
                "updated_at": now,
                "last_artifact_uri": existing_stage.get("last_artifact_uri"),
                "model_id": existing_stage.get(
                    "model_id", STAGE_BY_KEY[bypass_stage]["default_model"]
                ),
            }

    play_doc["current_stage"] = "05_BUILD"
    play_doc["status"] = "P0_HOTFIX"
    play_doc["p0_fasttrack"] = True
    play_doc["updated_at"] = now
    stages_map["05_BUILD"] = {
        "status": "IN_PROGRESS",
        "updated_at": now,
        "last_artifact_uri": stages_map.get("05_BUILD", {}).get("last_artifact_uri"),
        "model_id": _active_model_for_stage(store, "05_BUILD"),
    }
    store.set_doc("plays", safe_play, play_doc)

    incident_doc = {
        "incident_id": incident_id,
        "event_ts": now,
        "play_id": safe_play,
        "mode": "P0_HOTFIX",
        "reason": reason_clean,
        "target_stage": "05_BUILD",
        "retry_count": int(play_doc.get("retry_count", 0)),
        "circuit_breaker_open": bool(play_doc.get("circuit_breaker_open", False)),
        "p0_fasttrack": True,
        "escalation_gate_code": None,
    }
    store.set_doc("incidents", incident_id, incident_doc)

    dora_id = str(uuid.uuid4())
    store.insert_bq_row(
        "dora_metrics",
        build_dora_metric_row(
            metric_id=dora_id,
            event_ts=now,
            play_id=safe_play,
            deploy_version="p0-hotfix",
            idea_to_live_minutes=15.0,
            change_failure=True,
            rollback_triggered=False,
            mttr_minutes=12.5,
            p0_fasttrack=True,
        ),
    )

    stage_event_id = str(uuid.uuid4())
    store.insert_bq_row(
        "stage_events",
        build_stage_event_row(
            event_id=stage_event_id,
            event_ts=now,
            play_id=safe_play,
            stage="05_BUILD",
            agent_name="Guardrail Watch",
            actor_surface="CONTROL_TOWER",
            model_id=_active_model_for_stage(store, "05_BUILD"),
            artifact_uri=None,
            artifact_sha256=None,
            policy_status="PASS",
            latency_ms=0,
            details_json=json.dumps(
                {
                    "mode": "P0_HOTFIX",
                    "reason": reason_clean,
                    "p0_fasttrack": True,
                    "bypassed_stages": list(BYPASSABLE_P0_STAGES),
                }
            ),
        ),
    )

    store.publish_event(
        "incident",
        {
            "event_type": "P0_HOTFIX_TRIGGERED",
            "event_id": incident_id,
            "event_ts": now,
            "play_id": safe_play,
            "mode": "P0_HOTFIX",
            "reason": reason_clean,
            "target_stage": "05_BUILD",
            "retry_count": int(play_doc.get("retry_count", 0)),
            "circuit_breaker_open": False,
            "p0_fasttrack": True,
            "escalation_gate_code": None,
        },
    )
    store.publish_event(
        "stage",
        {
            "event_type": "STAGE_UPDATED",
            "event_id": stage_event_id,
            "event_ts": now,
            "play_id": safe_play,
            "stage": "05_BUILD",
            "agent_name": "Guardrail Watch",
            "actor_surface": "CONTROL_TOWER",
            "model_id": _active_model_for_stage(store, "05_BUILD"),
            "artifact_type": None,
            "artifact_uri": None,
            "artifact_sha256": None,
            "policy_status": "PASS",
            "details": {
                "p0_fasttrack": True,
                "bypassed_stages": list(BYPASSABLE_P0_STAGES),
                "reason": reason_clean,
            },
        },
    )

    return {
        "status": "P0_FASTTRACK_ACTIVE",
        "mode": "P0_HOTFIX",
        "play_id": safe_play,
        "target_stage": "05_BUILD",
        "bypassed_stages": list(BYPASSABLE_P0_STAGES),
        "p0_fasttrack": True,
        "incident_id": incident_id,
        "play_status": "P0_HOTFIX",
    }


# ---------------------------------------------------------------------------
# Runtime Model Garden Configuration (/api/config/model)
# ---------------------------------------------------------------------------


def get_model_config(*, backend: StorageBackend | None = None) -> dict[str, Any]:
    """Read current active Model Garden routing config from Firestore."""
    store = backend or get_backend()
    cfg = store.get_doc("runtime_config", "settings")
    if cfg is None:
        cfg = model_router.default_runtime_model_config()
        cfg["updated_at"] = utc_now_iso()
    return cfg


def set_model_config(
    provider: str,
    *,
    probe: bool = True,
    play_id: str = "P1-BUYFLOW-001",
    backend: StorageBackend | None = None,
    simulate_claude_error: Exception | None = None,
) -> dict[str, Any]:
    """Switch active coding provider (gemini <-> claude) with live probe & fallback."""
    norm_provider = str(provider).strip().lower()
    if norm_provider not in {"gemini", "claude"}:
        raise ValueError(
            f"Invalid provider '{provider}'. Expected 'gemini' or 'claude'."
        )

    store = backend or get_backend()
    now = utc_now_iso()
    requested_model = model_router.resolve_model_for_workload(
        workload="coding", provider=norm_provider
    )
    effective_model = requested_model
    fallback_used = False
    fallback_reason = ""
    probe_latency_ms = 0

    if probe:
        call_res = model_router.generate_text(
            "Respond with OK to confirm Model Garden routing health.",
            workload="coding",
            provider=norm_provider,
            max_output_tokens=512,
            offline=store.is_offline,
            simulate_claude_error=simulate_claude_error,
        )
        requested_model = call_res.requested_model
        effective_model = call_res.effective_model
        fallback_used = call_res.fallback_used
        fallback_reason = call_res.fallback_reason
        probe_latency_ms = call_res.latency_ms

    cfg = model_router.default_runtime_model_config()
    cfg.update(
        {
            "active_provider": norm_provider,
            "requested_coding_model": requested_model,
            "effective_coding_model": effective_model,
            "fallback_used": fallback_used,
            "fallback_reason": fallback_reason,
            "probe_latency_ms": probe_latency_ms,
            "updated_at": now,
        }
    )
    store.set_doc("runtime_config", "settings", cfg)

    store.publish_event(
        "eval",
        {
            "event_type": "MODEL_TOGGLED",
            "event_id": str(uuid.uuid4()),
            "event_ts": now,
            "play_id": play_id,
            "agent_name": "Model Garden Router",
            "stage": "00_CONTROL_TOWER",
            "current_tier": "ACT",
            "total_runs": 0,
            "avg_agreement_pct": 100.0,
            "no_rework_pct": 100.0,
            "critical_policy_blocks": 0,
            "promoted_to": None,
            "promoted_by": None,
            "model_id": effective_model,
            "requested_model": requested_model,
            "fallback_used": fallback_used,
            "fallback_reason": fallback_reason,
        },
    )
    return cfg
