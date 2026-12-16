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
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from typing import Any

from aidlc_mcp import model_armor, model_router
from aidlc_mcp.config import (
    ALLOWED_STAGE_STATUSES,
    ALLOWED_TRACKS,
    BYPASSABLE_P0_STAGES,
    CHANGE_TICKET_RE,
    SDLC_TEN_STAGES,
    STAGE_BY_KEY,
    agent_slug,
    default_stage_config,
    normalize_actor_surface,
    normalize_artifact_type,
    normalize_gate_code,
    normalize_stage,
    parse_utc_iso,
    stage_to_slug,
    utc_now_iso,
    validate_and_merge_stage_config,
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

GATE_TO_STAGE_MAP: dict[str, str] = {
    "P1.3": "02_DEFINE",
    "P1.5": "03_DESIGN",
    "P1.6": "04_ARCHITECT",
    "P1.6_PM": "04_ARCHITECT",
    "P1.6_ARCH": "04_ARCHITECT",
    "P1.9": "04_ARCHITECT",
    "P1.CB": "06_VERIFY",
}


def _stage_for_gate(gate_code: str) -> str | None:
    """Return the canonical SDLC stage key owning a governance gate code."""
    code = str(gate_code or "").strip().upper()
    if code in GATE_TO_STAGE_MAP:
        return GATE_TO_STAGE_MAP[code]
    if code.startswith("P1.6"):
        return "04_ARCHITECT"
    return None


def _sync_stage_statuses_with_gates(
    store: StorageBackend,
    safe_play: str,
    play_doc: dict[str, Any],
    now_iso: str,
    *,
    touched_stage: str | None = None,
) -> None:
    """Keep per-stage statuses strictly consistent with their governance gate decisions."""
    stages_map = play_doc.setdefault("stages", {})
    play_gates = [
        g for g in store.list_docs("gates") if str(g.get("play_id") or "") == safe_play
    ]
    by_stage: dict[str, list[dict[str, Any]]] = {}
    for g in play_gates:
        st_key = _stage_for_gate(str(g.get("gate_code") or ""))
        if st_key:
            by_stage.setdefault(st_key, []).append(g)

    play_status = str(play_doc.get("status") or "ACTIVE").upper()

    for st_key, g_list in by_stage.items():
        st_entry = dict(stages_map.get(st_key) or {})
        cur_st = str(st_entry.get("status") or "PENDING").upper()
        if cur_st == "SKIPPED_P0":
            continue

        decisions = [str(g.get("decision") or "PENDING").upper() for g in g_list]
        new_st = cur_st

        if any(d == "REJECTED" for d in decisions):
            new_st = "BLOCKED"
        elif any(d == "PENDING" for d in decisions):
            if st_key == "06_VERIFY":
                new_st = "BLOCKED"
            elif st_key == "04_ARCHITECT":
                has_partial_approval = any(d == "APPROVED" for d in decisions)
                if play_status == "PAUSED_GATE" and (
                    has_partial_approval or touched_stage == "04_ARCHITECT" or cur_st != "PENDING"
                ):
                    new_st = "PAUSED_GATE"
                elif cur_st in {"COMPLETED", "BLOCKED"}:
                    new_st = "PAUSED_GATE" if play_status == "PAUSED_GATE" else "IN_PROGRESS"
            elif st_key == "02_DEFINE":
                if cur_st in {"COMPLETED", "BLOCKED", "PENDING"} and (
                    touched_stage == "02_DEFINE" or cur_st != "PENDING"
                ):
                    new_st = "IN_PROGRESS"
            else:
                if cur_st in {"COMPLETED", "BLOCKED"}:
                    new_st = "IN_PROGRESS"
        elif all(d in {"APPROVED", "AUTO_PASSED"} for d in decisions):
            if touched_stage == st_key or cur_st == "BLOCKED":
                new_st = "IN_PROGRESS" if st_key == "06_VERIFY" else "COMPLETED"

        if new_st != cur_st or touched_stage == st_key:
            st_entry["status"] = new_st
            if new_st != cur_st:
                st_entry["updated_at"] = now_iso
            stages_map[st_key] = st_entry

    # When 02_DEFINE completes (P1.3 approved) and 03_DESIGN auto-passed P1.5, advance cleanly
    if touched_stage == "02_DEFINE":
        s02 = str((stages_map.get("02_DEFINE") or {}).get("status") or "")
        s03_entry = dict(stages_map.get("03_DESIGN") or {})
        s03_gates = by_stage.get("03_DESIGN", [])
        if (
            s02 == "COMPLETED"
            and str(s03_entry.get("status") or "PENDING") == "PENDING"
            and s03_gates
            and all(str(g.get("decision") or "").upper() in {"APPROVED", "AUTO_PASSED"} for g in s03_gates)
        ):
            s03_entry["status"] = "COMPLETED"
            s03_entry["updated_at"] = now_iso
            stages_map["03_DESIGN"] = s03_entry
            if play_doc.get("current_stage") in {"02_DEFINE", "03_DESIGN"}:
                play_doc["current_stage"] = "04_ARCHITECT"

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
        for stage_key in SDLC_TEN_STAGES:
            st = existing["stages"].setdefault(
                stage_key,
                {
                    "status": "PENDING",
                    "updated_at": now,
                    "last_artifact_uri": None,
                    "model_id": STAGE_BY_KEY[stage_key]["default_model"],
                },
            )
            st["config"] = validate_and_merge_stage_config(
                stage_key, st.get("config"), None
            )
        existing.setdefault("created_at", existing.get("updated_at") or now)
        existing.setdefault("track", "STANDARD")
        existing.setdefault("originator_name", "Maya Chen")
        existing.setdefault("originator_role", "Product Manager")
        existing.setdefault("actor_surface", "GEMINI_ENTERPRISE")
        return existing

    stages_map: dict[str, dict[str, Any]] = {}
    for stage_key in SDLC_TEN_STAGES:
        stages_map[stage_key] = {
            "status": "PENDING",
            "updated_at": now,
            "last_artifact_uri": None,
            "last_artifact_sha256": None,
            "model_id": STAGE_BY_KEY[stage_key]["default_model"],
            "config": default_stage_config(stage_key),
        }
    return {
        "play_id": play_id,
        "title": "SimpleTelecom Internet + Mobile Bundle Auto-Pay Promo",
        "track": "STANDARD",
        "originator_name": "Maya Chen",
        "originator_role": "Product Manager",
        "actor_surface": "GEMINI_ENTERPRISE",
        "parent_play_id": None,
        "current_stage": "01_DISCOVER",
        "status": "ACTIVE",
        "retry_count": 0,
        "circuit_breaker_open": False,
        "p0_fasttrack": False,
        "stages": stages_map,
        "created_at": now,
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
    safe_type = normalize_artifact_type(artifact_type)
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
    prev_stage = dict(stages_map.get(stage_norm) or {})
    prev_stage.update(
        {
            "status": "COMPLETED",
            "updated_at": now,
            "last_artifact_uri": artifact_uri,
            "last_artifact_sha256": sha256,
            "model_id": model_id,
            "config": validate_and_merge_stage_config(
                stage_norm, prev_stage.get("config"), None
            ),
        }
    )
    stages_map[stage_norm] = prev_stage
    _sync_stage_statuses_with_gates(
        store, safe_play, play_doc, now, touched_stage=stage_norm
    )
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
    safe_type = normalize_artifact_type(artifact_type)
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
    safe_gate = normalize_gate_code(gate_code)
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
        _sync_stage_statuses_with_gates(
            store,
            safe_play,
            play_doc,
            now,
            touched_stage=_stage_for_gate(safe_gate),
        )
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
        if play_doc.get("status") == "HALTED_GATE":
            all_gates = [
                g for g in store.list_docs("gates") if g.get("play_id") == safe_play
            ]
            if not any(str(g.get("decision") or "").upper() == "REJECTED" for g in all_gates):
                if bool(play_doc.get("circuit_breaker_open", False)):
                    play_doc["status"] = "ESCALATED_HUMAN"
                else:
                    t3_gates = [g for g in all_gates if int(g.get("gate_tier", 0)) >= 3]
                    has_partial_t3 = any(
                        str(g.get("decision") or "").upper() == "APPROVED" for g in t3_gates
                    ) and any(
                        str(g.get("decision") or "").upper() == "PENDING" for g in t3_gates
                    )
                    play_doc["status"] = "PAUSED_GATE" if has_partial_t3 else "ACTIVE"
        play_doc["updated_at"] = now
        _sync_stage_statuses_with_gates(
            store,
            safe_play,
            play_doc,
            now,
            touched_stage=_stage_for_gate(safe_gate),
        )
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

    _sync_stage_statuses_with_gates(
        store,
        safe_play,
        play_doc,
        now,
        touched_stage=_stage_for_gate(safe_gate),
    )
    store.set_doc("plays", safe_play, play_doc)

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
    safe_gate = normalize_gate_code(gate_code)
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
        owning_stage = _stage_for_gate(safe_gate)
        play_doc["status"] = "HALTED_GATE"
        if owning_stage:
            play_doc["current_stage"] = owning_stage
        play_doc["last_gate_notes"] = notes_clean
        play_doc["updated_at"] = now_iso
        _sync_stage_statuses_with_gates(
            store, safe_play, play_doc, now_iso, touched_stage=owning_stage
        )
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
            owning_stage = _stage_for_gate(safe_gate)
            play_doc["status"] = "HALTED_GATE"
            play_doc["updated_at"] = now_iso
            _sync_stage_statuses_with_gates(
                store, safe_play, play_doc, now_iso, touched_stage=owning_stage
            )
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
            _sync_stage_statuses_with_gates(
                store,
                safe_play,
                play_doc,
                now_iso,
                touched_stage=_stage_for_gate(safe_gate),
            )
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
        _sync_stage_statuses_with_gates(
            store,
            safe_play,
            play_doc,
            now_iso,
            touched_stage=_stage_for_gate(safe_gate),
        )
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
    _sync_stage_statuses_with_gates(
        store,
        safe_play,
        play_doc,
        now_iso,
        touched_stage=_stage_for_gate(safe_gate),
    )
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
    spawn_child_workflow: bool = False,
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
            spawn_child_workflow=bool(spawn_child_workflow),
        )


def _trigger_backloop_or_p0_locked(
    *,
    store: StorageBackend,
    safe_play: str,
    mode_norm: str,
    reason_clean: str,
    spawn_child_workflow: bool = False,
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
            prev_build = dict(stages_map.get("05_BUILD") or {})
            prev_build.update(
                {
                    "status": "IN_PROGRESS",
                    "updated_at": now,
                    "model_id": _active_model_for_stage(store, "05_BUILD"),
                }
            )
            stages_map["05_BUILD"] = prev_build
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
        prev_ver = dict(stages_map.get("06_VERIFY") or {})
        prev_ver.update(
            {
                "status": "BLOCKED",
                "updated_at": now,
                "model_id": STAGE_BY_KEY["06_VERIFY"]["default_model"],
            }
        )
        stages_map["06_VERIFY"] = prev_ver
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
    target_play = safe_play
    if spawn_child_workflow:
        target_play = _mint_workflow_id_locked(store, now)
        parent_title = str(play_doc.get("title") or "SimpleTelecom Buyflow")
        child_doc = _ensure_play_doc(store, target_play)
        child_doc.update(
            {
                "play_id": target_play,
                "title": f"P0 Hotfix: {parent_title[:80]}",
                "track": "FAST",
                "originator_name": "Guardrail Watch",
                "originator_role": "SRE Incident Responder",
                "actor_surface": "CONTROL_TOWER",
                "parent_play_id": safe_play,
                "created_at": now,
                "updated_at": now,
            }
        )
        play_doc = child_doc
        stages_map = play_doc["stages"]

    for bypass_stage in BYPASSABLE_P0_STAGES:
        existing_stage = dict(stages_map.get(bypass_stage) or {})
        if existing_stage.get("status") != "COMPLETED":
            existing_stage.update(
                {
                    "status": "SKIPPED_P0",
                    "updated_at": now,
                    "model_id": existing_stage.get(
                        "model_id", STAGE_BY_KEY[bypass_stage]["default_model"]
                    ),
                }
            )
            stages_map[bypass_stage] = existing_stage

    play_doc["current_stage"] = "05_BUILD"
    play_doc["status"] = "P0_HOTFIX"
    play_doc["p0_fasttrack"] = True
    play_doc["updated_at"] = now
    prev_p0_build = dict(stages_map.get("05_BUILD") or {})
    prev_p0_build.update(
        {
            "status": "IN_PROGRESS",
            "updated_at": now,
            "model_id": _active_model_for_stage(store, "05_BUILD"),
        }
    )
    stages_map["05_BUILD"] = prev_p0_build
    store.set_doc("plays", target_play, play_doc)

    incident_doc = {
        "incident_id": incident_id,
        "event_ts": now,
        "play_id": target_play,
        "parent_play_id": safe_play if spawn_child_workflow else None,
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
            play_id=target_play,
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
            play_id=target_play,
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
                    "parent_play_id": safe_play if spawn_child_workflow else None,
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
            "play_id": target_play,
            "parent_play_id": safe_play if spawn_child_workflow else None,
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
            "play_id": target_play,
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
                "parent_play_id": safe_play if spawn_child_workflow else None,
            },
        },
    )

    return {
        "status": "P0_FASTTRACK_ACTIVE",
        "mode": "P0_HOTFIX",
        "play_id": target_play,
        "parent_play_id": safe_play if spawn_child_workflow else None,
        "target_stage": "05_BUILD",
        "bypassed_stages": list(BYPASSABLE_P0_STAGES),
        "p0_fasttrack": True,
        "incident_id": incident_id,
        "play_status": "P0_HOTFIX",
    }


# ---------------------------------------------------------------------------
# Multi-Instance Workflow Tools (Tools 7, 8, 9 & Release Promotion)
# ---------------------------------------------------------------------------

_STAGE01_DISCOVER_DOC_SPECS: tuple[tuple[str, str, str], ...] = (
    ("q4_funnel_dropoff", "simpletelecom_q4_funnel_dropoff.md", "Analytics Lead"),
    (
        "autopay_commercial_brief",
        "simpletelecom_autopay_commercial_brief.md",
        "Commercialize Lead",
    ),
    ("buyflow_a11y_ux_audit", "simpletelecom_buyflow_a11y_ux_audit.md", "UX & CRO Lead"),
)


def _mint_workflow_id_locked(store: StorageBackend, now_iso: str) -> str:
    """Mint a unique monotonic WF-YYYYMMDD-NNN identifier."""
    day_prefix = parse_utc_iso(now_iso).strftime("WF-%Y%m%d-")
    max_seq = 0
    for doc in store.list_docs("plays"):
        pid = str(doc.get("play_id") or "")
        if pid.startswith(day_prefix):
            suffix = pid[len(day_prefix) :]
            if suffix.isdigit():
                max_seq = max(max_seq, int(suffix))
    candidate = f"{day_prefix}{max_seq + 1:03d}"
    while store.get_doc("plays", candidate) is not None:
        max_seq += 1
        candidate = f"{day_prefix}{max_seq + 1:03d}"
    return candidate


def _seed_stage01_discover_pointers_for_play(
    store: StorageBackend, target_play_id: str, now_iso: str
) -> list[str]:
    """Attach Stage 01 Discover source document pointers to a newly created workflow."""
    seeded: list[str] = []
    _here = Path(__file__).resolve()
    repo_docs_dir = (
        (_here.parents[3] if len(_here.parents) > 3 else _here.parent)
        / "scenarios"
        / "docs"
    )
    for art_type, filename, role in _STAGE01_DISCOVER_DOC_SPECS:
        target_doc_id = f"{target_play_id}_{art_type}"
        if store.get_doc("artifacts", target_doc_id) is not None:
            seeded.append(art_type)
            continue
        base_doc = store.get_doc("artifacts", f"P1-BUYFLOW-001_{art_type}")
        if base_doc is not None and base_doc.get("artifact_uri"):
            copied = dict(base_doc)
            copied.update(
                {
                    "doc_id": target_doc_id,
                    "play_id": target_play_id,
                    "updated_at": now_iso,
                }
            )
            store.set_doc("artifacts", target_doc_id, copied)
            seeded.append(art_type)
            continue
        local_file = repo_docs_dir / filename
        if local_file.exists():
            md_text = local_file.read_text(encoding="utf-8")
            uploaded = store.upload_markdown_artifact(
                play_id=target_play_id,
                stage_canonical="01_DISCOVER",
                stage_slug="01-discover",
                artifact_type=art_type,
                author_role=role,
                markdown_content=md_text,
            )
            store.set_doc(
                "artifacts",
                target_doc_id,
                {
                    "doc_id": target_doc_id,
                    "play_id": target_play_id,
                    "stage": "01_DISCOVER",
                    "artifact_type": art_type,
                    "author_role": role,
                    "actor_surface": "GEMINI_ENTERPRISE",
                    "artifact_uri": uploaded["artifact_uri"],
                    "gcs_generation": uploaded["gcs_generation"],
                    "sha256": uploaded["sha256"],
                    "version": 1,
                    "model_id": STAGE_BY_KEY["01_DISCOVER"]["default_model"],
                    "policy_status": "PASS",
                    "updated_at": now_iso,
                },
            )
            seeded.append(art_type)
    return seeded


def create_workflow_instance(
    title: str,
    originator_name: str,
    originator_role: str = "Product Manager",
    actor_surface: str = "GEMINI_ENTERPRISE",
    track: str = "STANDARD",
    intake_id: str = "",
    promo_discount_usd: float = 25.0,
    promo_term_months: int = 24,
    parent_play_id: str = "",
    play_id: str = "",
    *,
    backend: StorageBackend | None = None,
) -> dict[str, Any]:
    """Create a persistent AI-DLC workflow instance with unique WF-YYYYMMDD-NNN ID."""
    if not isinstance(title, str) or not title.strip():
        raise ValueError("title must be a non-empty string")
    if len(title.strip()) > 160:
        raise ValueError("title exceeds 160 characters")
    if not isinstance(originator_name, str) or not originator_name.strip():
        raise ValueError("originator_name must be a non-empty string")
    if len(originator_name.strip()) > 100:
        raise ValueError("originator_name exceeds 100 characters")

    norm_track = str(track or "STANDARD").strip().upper()
    if norm_track not in ALLOWED_TRACKS:
        raise ValueError(f"track must be one of {sorted(ALLOWED_TRACKS)}")
    surface_norm = normalize_actor_surface(actor_surface)
    discount_val = round(float(promo_discount_usd), 2)
    if discount_val < 0.0 or discount_val > 100.0:
        raise ValueError("promo_discount_usd must be between 0.0 and 100.0")
    term_val = int(promo_term_months)
    if isinstance(promo_term_months, bool) or term_val < 1 or term_val > 60:
        raise ValueError("promo_term_months must be an integer in [1, 60]")

    safe_parent: str | None = None
    if parent_play_id and str(parent_play_id).strip():
        safe_parent = validate_identifier(parent_play_id, "parent_play_id")

    store = backend or get_backend()
    with store.transaction_lock():
        now = utc_now_iso()
        explicit_id = str(play_id or "").strip()
        if explicit_id and explicit_id.upper() != "NEW":
            wf_id = validate_identifier(explicit_id, "play_id")
            if store.get_doc("plays", wf_id) is not None:
                raise ValueError(f"Workflow instance '{wf_id}' already exists")
        else:
            wf_id = _mint_workflow_id_locked(store, now)

        resolved_intake = (
            str(intake_id).strip()[:64]
            if intake_id and str(intake_id).strip()
            else f"INT-{wf_id}"
        )

        stages_map: dict[str, dict[str, Any]] = {}
        for stage_key in SDLC_TEN_STAGES:
            cfg = default_stage_config(stage_key)
            if stage_key == "01_DISCOVER":
                cfg["intake_id"] = resolved_intake
                disc_lbl = (
                    f"{int(discount_val)}"
                    if float(discount_val).is_integer()
                    else f"{discount_val:.2f}"
                )
                cfg["discovery_hypothesis"] = (
                    f"Surface ${disc_lbl}/mo ({term_val}-mo) Bundle Auto-Pay savings "
                    f"upfront to cut Step 3 drop-off"
                )
            elif stage_key == "02_DEFINE":
                cfg["track"] = norm_track
                cfg["promo_discount_usd"] = discount_val
                cfg["promo_term_months"] = term_val
            elif stage_key == "04_ARCHITECT":
                cfg["avdh_mode"] = "MANDATORY_GATE" if norm_track == "DEEP" else "ARMED"
            stages_map[stage_key] = {
                "status": "COMPLETED" if stage_key == "01_DISCOVER" else (
                    "IN_PROGRESS" if stage_key == "02_DEFINE" else "PENDING"
                ),
                "updated_at": now if stage_key in {"01_DISCOVER", "02_DEFINE"} else None,
                "last_artifact_uri": None,
                "last_artifact_sha256": None,
                "model_id": _active_model_for_stage(store, stage_key),
                "config": cfg,
            }

        seeded_docs = _seed_stage01_discover_pointers_for_play(store, wf_id, now)

        play_doc: dict[str, Any] = {
            "play_id": wf_id,
            "title": title.strip(),
            "track": norm_track,
            "originator_name": originator_name.strip(),
            "originator_role": (originator_role or "Product Manager").strip()[:80],
            "actor_surface": surface_norm,
            "intake_id": resolved_intake,
            "parent_play_id": safe_parent,
            "current_stage": "02_DEFINE",
            "status": "ACTIVE",
            "retry_count": 0,
            "circuit_breaker_open": False,
            "p0_fasttrack": False,
            "stages": stages_map,
            "created_at": now,
            "updated_at": now,
        }
        store.set_doc("plays", wf_id, play_doc)

        # Initialize default track-appropriate governance gates
        created_gates: list[str] = []
        p15_doc = {
            "doc_id": f"{wf_id}_P1.5",
            "play_id": wf_id,
            "gate_code": "P1.5",
            "parent_gate_code": "P1.5",
            "required_pair": [],
            "blast_radius": "LOW",
            "gate_tier": 1,
            "owner_role": "AUTO_GOVERNANCE",
            "summary": "Tier 1 Automated Policy, WCAG 2.1 AA & CSP Check",
            "decision": "AUTO_PASSED",
            "decided_by": "AUTO_GOVERNANCE",
            "notes": f"Auto-passed on workflow creation ({norm_track} track)",
            "requested_at": now,
            "decided_at": now,
            "wait_seconds": 0,
        }
        store.set_doc("gates", p15_doc["doc_id"], p15_doc)
        created_gates.append("P1.5")

        if norm_track in {"STANDARD", "DEEP"}:
            p13_doc = {
                "doc_id": f"{wf_id}_P1.3",
                "play_id": wf_id,
                "gate_code": "P1.3",
                "parent_gate_code": "P1.3",
                "required_pair": [],
                "blast_radius": "MEDIUM",
                "gate_tier": 2,
                "owner_role": "PRODUCT_LEAD",
                "summary": f"PRD Scope & Promo Terms (${discount_val:.2f}/mo for {term_val} mos)",
                "decision": "PENDING",
                "decided_by": None,
                "notes": "",
                "requested_at": now,
                "decided_at": None,
                "wait_seconds": 0,
            }
            store.set_doc("gates", p13_doc["doc_id"], p13_doc)
            created_gates.extend(["P1.3", "P1.6_PM", "P1.6_ARCH"])
            for gcode, grole, gsum in (
                ("P1.6_PM", "PM_LEAD", "Commercial Blast-Radius Sign-Off (PM Lead)"),
                (
                    "P1.6_ARCH",
                    "STAFF_ARCHITECT",
                    "Architecture & Security Sign-Off (Staff Architect)",
                ),
            ):
                store.set_doc(
                    "gates",
                    f"{wf_id}_{gcode}",
                    {
                        "doc_id": f"{wf_id}_{gcode}",
                        "play_id": wf_id,
                        "gate_code": gcode,
                        "parent_gate_code": "P1.6",
                        "required_pair": ["P1.6_PM", "P1.6_ARCH"],
                        "blast_radius": "HIGH",
                        "gate_tier": 3,
                        "owner_role": grole,
                        "summary": gsum,
                        "decision": "PENDING",
                        "decided_by": None,
                        "notes": "",
                        "requested_at": now,
                        "decided_at": None,
                        "wait_seconds": 0,
                    },
                )
        if norm_track == "DEEP":
            store.set_doc(
                "gates",
                f"{wf_id}_P1.9",
                {
                    "doc_id": f"{wf_id}_P1.9",
                    "play_id": wf_id,
                    "gate_code": "P1.9",
                    "parent_gate_code": "P1.9",
                    "required_pair": [],
                    "blast_radius": "HIGH",
                    "gate_tier": 3,
                    "owner_role": "INFOSEC_AVDH_LEAD",
                    "summary": "DEEP Track L4 AVDH Pre-Prod Red-Team Sign-Off",
                    "decision": "PENDING",
                    "decided_by": None,
                    "notes": "",
                    "requested_at": now,
                    "decided_at": None,
                    "wait_seconds": 0,
                },
            )
            created_gates.append("P1.9")

        event_id = str(uuid.uuid4())
        model_id = STAGE_BY_KEY["00_CONTROL_TOWER"]["default_model"]
        details_obj = {
            "event_type": "WORKFLOW_CREATED",
            "title": play_doc["title"],
            "track": norm_track,
            "originator_name": play_doc["originator_name"],
            "originator_role": play_doc["originator_role"],
            "intake_id": resolved_intake,
            "promo_discount_usd": discount_val,
            "promo_term_months": term_val,
            "seeded_stage01_docs": seeded_docs,
            "created_gates": created_gates,
        }
        store.insert_bq_row(
            "stage_events",
            build_stage_event_row(
                event_id=event_id,
                event_ts=now,
                play_id=wf_id,
                stage="01_DISCOVER",
                agent_name=play_doc["originator_name"],
                actor_surface=surface_norm,
                model_id=model_id,
                artifact_uri=None,
                artifact_sha256=None,
                policy_status="PASS",
                latency_ms=1,
                details_json=json.dumps(details_obj),
            ),
        )
        store.publish_event(
            "stage",
            {
                "event_type": "WORKFLOW_CREATED",
                "event_id": event_id,
                "event_ts": now,
                "play_id": wf_id,
                "stage": "02_DEFINE",
                "agent_name": play_doc["originator_name"],
                "actor_surface": surface_norm,
                "model_id": model_id,
                "policy_status": "PASS",
                "details": details_obj,
            },
        )

    return {
        "status": "CREATED",
        "play_id": wf_id,
        "title": play_doc["title"],
        "track": norm_track,
        "current_stage": "02_DEFINE",
        "play_status": "ACTIVE",
        "originator_name": play_doc["originator_name"],
        "originator_role": play_doc["originator_role"],
        "actor_surface": surface_norm,
        "intake_id": resolved_intake,
        "created_gates": created_gates,
        "seeded_stage01_docs": seeded_docs,
        "created_at": now,
    }


def list_workflow_instances(
    status_filter: str = "",
    limit: int = 25,
    *,
    backend: StorageBackend | None = None,
) -> dict[str, Any]:
    """List persistent workflow instances ordered newest-first."""
    if isinstance(limit, bool) or not isinstance(limit, int) or limit < 1 or limit > 200:
        raise ValueError("limit must be an integer between 1 and 200")
    norm_filter = str(status_filter or "").strip().upper()

    store = backend or get_backend()
    active_rel = store.get_doc("runtime_config", "active_release") or {}
    active_play_id = active_rel.get("active_play_id") or "P1-BUYFLOW-001"

    docs = store.list_docs("plays")
    summaries: list[dict[str, Any]] = []
    for raw in docs:
        pid = str(raw.get("play_id") or "")
        if not pid:
            continue
        pstatus = str(raw.get("status") or "ACTIVE").upper()
        if norm_filter and pstatus != norm_filter:
            continue
        created_at = str(raw.get("created_at") or raw.get("updated_at") or "")
        updated_at = str(raw.get("updated_at") or created_at)
        stages = raw.get("stages") or {}
        def_cfg = (stages.get("02_DEFINE") or {}).get("config") or {}
        rel_cfg = (stages.get("07_RELEASE") or {}).get("config") or {}
        summaries.append(
            {
                "play_id": pid,
                "title": raw.get("title") or pid,
                "track": str(raw.get("track") or "STANDARD").upper(),
                "status": pstatus,
                "current_stage": raw.get("current_stage") or "01_DISCOVER",
                "originator_name": raw.get("originator_name") or "Product Manager",
                "originator_role": raw.get("originator_role") or "Product Manager",
                "actor_surface": raw.get("actor_surface") or "GEMINI_ENTERPRISE",
                "intake_id": raw.get("intake_id") or f"INT-{pid}",
                "parent_play_id": raw.get("parent_play_id"),
                "p0_fasttrack": bool(raw.get("p0_fasttrack", False)),
                "circuit_breaker_open": bool(raw.get("circuit_breaker_open", False)),
                "retry_count": int(raw.get("retry_count", 0)),
                "promo_discount_usd": float(def_cfg.get("promo_discount_usd", 25.0)),
                "promo_term_months": int(def_cfg.get("promo_term_months", 24)),
                "change_ticket_id": str(rel_cfg.get("change_ticket_id") or ""),
                "is_active_release": pid == active_play_id,
                "created_at": created_at,
                "updated_at": updated_at,
            }
        )

    summaries.sort(
        key=lambda item: (item["created_at"], item["updated_at"], item["play_id"]),
        reverse=True,
    )
    sliced = summaries[:limit]
    return {
        "status": "OK",
        "count": len(sliced),
        "total_available": len(summaries),
        "active_release_play_id": active_play_id,
        "workflows": sliced,
    }


def update_stage_config(
    play_id: str,
    stage: str,
    actor_name: str,
    actor_role: str = "Governance Steward",
    actor_surface: str = "CONTROL_TOWER",
    config_updates: dict[str, Any] | None = None,
    status_override: str = "",
    *,
    backend: StorageBackend | None = None,
) -> dict[str, Any]:
    """Validate and persist stakeholder stage configuration and emit live telemetry."""
    safe_play = validate_identifier(play_id, "play_id")
    stage_norm = normalize_stage(stage)
    if stage_norm == "00_CONTROL_TOWER":
        raise ValueError("update_stage_config targets SDLC stages 01_DISCOVER..10_LEARN")
    if not isinstance(actor_name, str) or not actor_name.strip():
        raise ValueError("actor_name must be a non-empty string")
    surface_norm = normalize_actor_surface(actor_surface)

    norm_status = str(status_override or "").strip().upper()
    if norm_status and norm_status not in ALLOWED_STAGE_STATUSES:
        raise ValueError(
            f"Invalid status_override '{status_override}'. Expected one of: "
            f"{sorted(ALLOWED_STAGE_STATUSES)}"
        )

    store = backend or get_backend()
    with store.transaction_lock():
        now = utc_now_iso()
        play_doc = _ensure_play_doc(store, safe_play)
        stages_map = play_doc.setdefault("stages", {})
        st_entry = dict(stages_map.get(stage_norm) or {})
        merged_cfg = validate_and_merge_stage_config(
            stage_norm, st_entry.get("config"), config_updates or {}
        )
        st_entry["config"] = merged_cfg
        st_entry["updated_at"] = now
        st_entry["updated_by"] = actor_name.strip()[:80]
        st_entry["updated_role"] = (actor_role or "Governance Steward").strip()[:80]
        if norm_status:
            st_entry["status"] = norm_status
            if norm_status in {"IN_PROGRESS", "COMPLETED"}:
                play_doc["current_stage"] = stage_norm
        stages_map[stage_norm] = st_entry

        if stage_norm == "02_DEFINE" and "track" in merged_cfg:
            play_doc["track"] = merged_cfg["track"]
        if stage_norm == "04_ARCHITECT" and "coding_model" in merged_cfg:
            st_entry["model_id"] = merged_cfg["coding_model"]

        play_doc["updated_at"] = now
        store.set_doc("plays", safe_play, play_doc)

        event_id = str(uuid.uuid4())
        model_id = st_entry.get("model_id") or _active_model_for_stage(store, stage_norm)
        details_obj = {
            "event_type": "STAGE_CONFIG_UPDATED",
            "stage": stage_norm,
            "updated_by": st_entry["updated_by"],
            "updated_role": st_entry["updated_role"],
            "config_updates": config_updates or {},
            "status_override": norm_status or None,
        }
        store.insert_bq_row(
            "stage_events",
            build_stage_event_row(
                event_id=event_id,
                event_ts=now,
                play_id=safe_play,
                stage=stage_norm,
                agent_name=st_entry["updated_by"],
                actor_surface=surface_norm,
                model_id=model_id,
                artifact_uri=st_entry.get("last_artifact_uri"),
                artifact_sha256=st_entry.get("last_artifact_sha256"),
                policy_status="PASS",
                latency_ms=1,
                details_json=json.dumps(details_obj),
            ),
        )
        store.publish_event(
            "stage",
            {
                "event_type": "STAGE_CONFIG_UPDATED",
                "event_id": event_id,
                "event_ts": now,
                "play_id": safe_play,
                "stage": stage_norm,
                "agent_name": st_entry["updated_by"],
                "actor_surface": surface_norm,
                "model_id": model_id,
                "policy_status": "PASS",
                "details": details_obj,
            },
        )

    return {
        "status": "UPDATED",
        "play_id": safe_play,
        "stage": stage_norm,
        "stage_status": st_entry.get("status", "PENDING"),
        "config": merged_cfg,
        "updated_by": st_entry["updated_by"],
        "updated_role": st_entry["updated_role"],
        "updated_at": now,
    }


def promote_workflow_release(
    play_id: str,
    change_ticket_id: str,
    canary_pct: int = 100,
    released_by: str = "Release Steward",
    notes: str = "",
    *,
    backend: StorageBackend | None = None,
) -> dict[str, Any]:
    """Promote a governed workflow at Stage 07 Release into active_release."""
    safe_play = validate_identifier(play_id, "play_id")
    ticket = str(change_ticket_id or "").strip().upper()
    if not CHANGE_TICKET_RE.fullmatch(ticket):
        raise ValueError(
            "change_ticket_id is required and must match CHG-YYYY-NNNN (e.g., CHG-2026-4410)"
        )
    if isinstance(canary_pct, bool) or int(canary_pct) not in {10, 25, 50, 100}:
        raise ValueError("canary_pct must be one of 10, 25, 50, 100")
    canary_val = int(canary_pct)
    steward = (released_by or "Release Steward").strip()[:80]
    if not steward:
        raise ValueError("released_by must be a non-empty string")

    store = backend or get_backend()
    with store.transaction_lock():
        existing_play = store.get_doc("plays", safe_play)
        if existing_play is None:
            raise ValueError(f"Workflow instance '{safe_play}' not found")
        play_doc = _ensure_play_doc(store, safe_play)

        if bool(play_doc.get("circuit_breaker_open", False)):
            raise ValueError(
                "Cannot promote release while Verify Circuit Breaker is OPEN (approve P1.CB first)"
            )

        play_gates = [
            g for g in store.list_docs("gates") if g.get("play_id") == safe_play
        ]
        rejected = [
            g["gate_code"]
            for g in play_gates
            if str(g.get("decision", "")).upper() == "REJECTED"
        ]
        if rejected:
            raise ValueError(
                f"Cannot promote workflow with rejected gate(s): {', '.join(sorted(rejected))}"
            )

        track = str(play_doc.get("track") or "STANDARD").upper()
        p0_fast = bool(play_doc.get("p0_fasttrack", False))
        if track != "FAST" and not p0_fast:
            tier3_pending = [
                g["gate_code"]
                for g in play_gates
                if int(g.get("gate_tier", 0)) >= 3
                and str(g.get("decision", "")).upper() != "APPROVED"
            ]
            if tier3_pending:
                raise ValueError(
                    f"Tier 3 governance sign-off required before release: "
                    f"{', '.join(sorted(tier3_pending))}"
                )

        now = utc_now_iso()
        prev_active = store.get_doc("runtime_config", "active_release") or {}
        prev_play_id = prev_active.get("active_play_id")
        if prev_play_id and prev_play_id != safe_play:
            prev_doc = store.get_doc("plays", prev_play_id)
            if prev_doc is not None and prev_doc.get("status") == "LIVE_RELEASE":
                prev_doc["status"] = "RELEASED_SUPERSEDED"
                prev_doc["updated_at"] = now
                store.set_doc("plays", prev_play_id, prev_doc)

        stages_map = play_doc.setdefault("stages", {})
        def_cfg = validate_and_merge_stage_config(
            "02_DEFINE", (stages_map.get("02_DEFINE") or {}).get("config"), None
        )
        promo_usd = float(def_cfg.get("promo_discount_usd", 25.0))
        promo_mos = int(def_cfg.get("promo_term_months", 24))

        rel_stage = dict(stages_map.get("07_RELEASE") or {})
        rel_status_val = "LIVE" if canary_val == 100 else "CANARY"
        rel_cfg = validate_and_merge_stage_config(
            "07_RELEASE",
            rel_stage.get("config"),
            {
                "change_ticket_id": ticket,
                "canary_pct": canary_val,
                "release_status": rel_status_val,
                "released_by": steward,
                "released_at": now,
            },
        )
        rel_stage.update(
            {
                "status": "COMPLETED",
                "updated_at": now,
                "updated_by": steward,
                "updated_role": "Release Steward",
                "config": rel_cfg,
            }
        )
        stages_map["07_RELEASE"] = rel_stage

        op_stage = dict(stages_map.get("09_OPERATE") or {})
        op_stage.update(
            {
                "status": "IN_PROGRESS",
                "updated_at": now,
                "config": validate_and_merge_stage_config(
                    "09_OPERATE", op_stage.get("config"), None
                ),
            }
        )
        stages_map["09_OPERATE"] = op_stage

        play_doc["status"] = "LIVE_RELEASE"
        play_doc["current_stage"] = "09_OPERATE"
        play_doc["updated_at"] = now
        store.set_doc("plays", safe_play, play_doc)

        active_release_doc = {
            "active_play_id": safe_play,
            "title": play_doc.get("title") or safe_play,
            "track": track,
            "promo_discount_usd": promo_usd,
            "promo_term_months": promo_mos,
            "canary_pct": canary_val,
            "release_status": rel_status_val,
            "change_ticket_id": ticket,
            "released_by": steward,
            "released_at": now,
            "notes": str(notes or "").strip()[:240],
            "superseded_play_id": prev_play_id if prev_play_id != safe_play else None,
        }
        store.set_doc("runtime_config", "active_release", active_release_doc)

        created_dt = parse_utc_iso(play_doc.get("created_at") or now)
        now_dt = parse_utc_iso(now)
        lead_mins = round(max(1.0, (now_dt - created_dt).total_seconds() / 60.0), 2)

        store.insert_bq_row(
            "dora_metrics",
            build_dora_metric_row(
                metric_id=str(uuid.uuid4()),
                event_ts=now,
                play_id=safe_play,
                deploy_version=f"v2-{ticket.lower()}",
                idea_to_live_minutes=lead_mins,
                change_failure=False,
                rollback_triggered=False,
                mttr_minutes=12.5 if p0_fast else None,
                p0_fasttrack=p0_fast,
            ),
        )

        event_id = str(uuid.uuid4())
        details_obj = {
            "event_type": "WORKFLOW_RELEASED",
            "change_ticket_id": ticket,
            "canary_pct": canary_val,
            "release_status": rel_status_val,
            "promo_discount_usd": promo_usd,
            "promo_term_months": promo_mos,
            "released_by": steward,
            "superseded_play_id": active_release_doc["superseded_play_id"],
            "idea_to_live_minutes": lead_mins,
        }
        store.insert_bq_row(
            "stage_events",
            build_stage_event_row(
                event_id=event_id,
                event_ts=now,
                play_id=safe_play,
                stage="07_RELEASE",
                agent_name=steward,
                actor_surface="CONTROL_TOWER",
                model_id=STAGE_BY_KEY["07_RELEASE"]["default_model"],
                artifact_uri=rel_stage.get("last_artifact_uri"),
                artifact_sha256=rel_stage.get("last_artifact_sha256"),
                policy_status="PASS",
                latency_ms=1,
                details_json=json.dumps(details_obj),
            ),
        )
        store.publish_event(
            "stage",
            {
                "event_type": "WORKFLOW_RELEASED",
                "event_id": event_id,
                "event_ts": now,
                "play_id": safe_play,
                "stage": "07_RELEASE",
                "agent_name": steward,
                "actor_surface": "CONTROL_TOWER",
                "model_id": STAGE_BY_KEY["07_RELEASE"]["default_model"],
                "policy_status": "PASS",
                "details": details_obj,
            },
        )

    return {
        "status": "RELEASED",
        "play_id": safe_play,
        "active_release": active_release_doc,
        "idea_to_live_minutes": lead_mins,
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
