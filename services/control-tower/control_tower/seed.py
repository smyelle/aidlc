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

"""Canonical idempotent multi-instance fleet seeder for live Google Cloud and offline demo state."""

from __future__ import annotations

import hashlib
import logging
import uuid
from pathlib import Path
from typing import Any

from control_tower.constants import (
    DEFAULT_PLAY_ID,
    DEFAULT_PLAY_TITLE,
    DEFAULT_TRACK,
    MODEL_ROUTING,
    SDLC_STAGES,
    build_dora_metric_row,
    build_stage_event_row,
    default_stage_config,
    utc_now_iso,
    validate_and_merge_stage_config,
)
from control_tower.storage import (
    _default_model_config,
    get_live_backend,
    get_offline_store,
    get_runtime_env,
)

logger = logging.getLogger(__name__)

_SEED_FILE = Path(__file__).resolve()
REPO_SCENARIO_DOCS_DIR = (
    (_SEED_FILE.parents[3] if len(_SEED_FILE.parents) > 3 else _SEED_FILE.parent)
    / "scenarios"
    / "docs"
)

# Stage 01 Discover source documents seeded into GCS Context Steward so
# Gemini for business / Gemini agent can pull them directly via get_latest_artifact.
STAGE01_DISCOVER_SOURCES: tuple[tuple[str, str, str, str], ...] = (
    (
        "q4_funnel_dropoff",
        "knowledge/play1/simpletelecom_q4_funnel_dropoff.md",
        "simpletelecom_q4_funnel_dropoff.md",
        "Analytics Lead",
    ),
    (
        "autopay_commercial_brief",
        "knowledge/play1/simpletelecom_autopay_commercial_brief.md",
        "simpletelecom_autopay_commercial_brief.md",
        "Commercialize Lead",
    ),
    (
        "buyflow_a11y_ux_audit",
        "knowledge/play1/simpletelecom_buyflow_a11y_ux_audit.md",
        "simpletelecom_buyflow_a11y_ux_audit.md",
        "UX & CRO Lead",
    ),
)

CANONICAL_WORKFLOW_IDS: tuple[str, ...] = (
    "WF-20261118-001",
    "WF-20261129-002",
    "WF-20261204-003",
    DEFAULT_PLAY_ID,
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

HISTORICAL_WF1_PRD = """# WF-20261118-001 PRD: Fiber Tier Baseline Checkout v1

- **Workflow ID:** `WF-20261118-001`
- **Originator:** Elena Rostova (Product Lead)
- **Track:** `FAST`
- **Release Ticket:** `CHG-2026-3102`

## Summary
Launched standard 3-tier SimpleTelecom Fiber checkout (`fiber-300`, `fiber-500`, `fiber-1000`) with baseline `$10.00/mo` paperless Auto-Pay enrollment credit for 12 months. Superseded by `P1-BUYFLOW-001` Bundle Auto-Pay Promo v2.
"""

HISTORICAL_WF2_PRD = """# WF-20261129-002 PRD: Holiday $40 Uncapped Promo Experiment

- **Workflow ID:** `WF-20261129-002`
- **Originator:** Marcus Thorne (Growth PM)
- **Track:** `DEEP`
- **Governance Outcome:** `HALTED_GATE` at `04_ARCHITECT` (`P1.6_ARCH` Rejected)

## Summary
Proposed `$40.00/mo` uncapped promotional discount for 36 months across all Fiber SKUs without requiring Mobile attach. Halted at Stage 04 Tier 3 split gate by Staff Architect due to ARPU margin floor breach.
"""

HISTORICAL_WF3_RUNBOOK = """# WF-20261204-003 P0 Hotfix: Checkout Step 3 Quote Latency Fix v1.1

- **Workflow ID:** `WF-20261204-003`
- **Originator:** Guardrail Watch (`CONTROL_TOWER`)
- **Track:** `FAST` (`P0_HOTFIX` Fast-Track, Stages 01-04 `SKIPPED_P0`)
- **Release Ticket:** `CHG-2026-3890` (MTTR `11.8 min`)

## Summary
Eliminated synchronous redundant quote recalculation on Step 3 mobile toggle, restoring p95 quote latency from `620ms` down to `84ms`. Verified against 15/15 VDG golden test vectors with post-hoc audit completed.
"""


def _build_stage_entries(
    *,
    statuses: dict[str, str],
    updated_ts: str,
    config_overrides: dict[str, dict[str, Any]] | None = None,
    artifact_links: dict[str, tuple[str, str]] | None = None,
) -> dict[str, dict[str, Any]]:
    overrides = config_overrides or {}
    links = artifact_links or {}
    stages: dict[str, dict[str, Any]] = {}
    for meta in SDLC_STAGES:
        key = meta["key"]
        st = statuses.get(key, "PENDING")
        cfg = validate_and_merge_stage_config(key, None, overrides.get(key))
        entry: dict[str, Any] = {
            "status": st,
            "updated_at": updated_ts if st != "PENDING" else None,
            "model_id": meta["default_model"],
            "config": cfg,
        }
        if key in links:
            entry["last_artifact_uri"] = links[key][0]
            entry["last_artifact_sha256"] = links[key][1]
        stages[key] = entry
    return stages


def build_baseline_documents(now: str | None = None) -> dict[str, Any]:
    """Construct the deterministic 4-instance SimpleTelecom fleet baseline."""
    ts = now or utc_now_iso()
    env = get_runtime_env()
    bucket = env["artifact_bucket"]

    # --- Play 1 (P1-BUYFLOW-001): Active Bundle Auto-Pay Promo v2 ---
    p1_created = "2026-12-10T12:00:00.000000Z"
    p1_sha = hashlib.sha256(BASELINE_PRD_V1.encode("utf-8")).hexdigest()
    p1_uri = f"gs://{bucket}/plays/{DEFAULT_PLAY_ID}/02-define/prd.md"
    p1_stages = _build_stage_entries(
        statuses={"01_DISCOVER": "COMPLETED", "02_DEFINE": "IN_PROGRESS"},
        updated_ts=ts,
        config_overrides={
            "01_DISCOVER": {"intake_id": "INT-2026-0104"},
            "02_DEFINE": {
                "track": DEFAULT_TRACK,
                "promo_discount_usd": 25.0,
                "promo_term_months": 24,
            },
        },
        artifact_links={"02_DEFINE": (p1_uri, p1_sha)},
    )
    play_doc = {
        "play_id": DEFAULT_PLAY_ID,
        "title": DEFAULT_PLAY_TITLE,
        "track": DEFAULT_TRACK,
        "originator_name": "Maya Chen",
        "originator_role": "Product Manager",
        "actor_surface": "GEMINI_ENTERPRISE",
        "intake_id": "INT-2026-0104",
        "parent_play_id": None,
        "current_stage": "02_DEFINE",
        "status": "ACTIVE",
        "retry_count": 0,
        "circuit_breaker_open": False,
        "p0_fasttrack": False,
        "stages": p1_stages,
        "created_at": p1_created,
        "updated_at": ts,
    }
    artifact_doc = {
        "doc_id": f"{DEFAULT_PLAY_ID}_prd",
        "play_id": DEFAULT_PLAY_ID,
        "stage": "02_DEFINE",
        "artifact_type": "prd",
        "author_role": "Product Manager",
        "actor_surface": "GEMINI_ENTERPRISE",
        "artifact_uri": p1_uri,
        "gcs_generation": "1",
        "sha256": p1_sha,
        "version": 1,
        "model_id": MODEL_ROUTING["coding"],
        "policy_status": "PASS",
        "updated_at": ts,
    }

    # --- Historical Workflow 1 (WF-20261118-001): Released & Superseded Baseline v1 ---
    wf1_id = "WF-20261118-001"
    wf1_created = "2026-11-18T14:20:00.000000Z"
    wf1_updated = "2026-11-18T14:54:00.000000Z"
    wf1_sha = hashlib.sha256(HISTORICAL_WF1_PRD.encode("utf-8")).hexdigest()
    wf1_uri = f"gs://{bucket}/plays/{wf1_id}/02-define/prd.md"
    wf1_stages = _build_stage_entries(
        statuses={m["key"]: "COMPLETED" for m in SDLC_STAGES},
        updated_ts=wf1_updated,
        config_overrides={
            "01_DISCOVER": {
                "intake_id": "INT-2026-0082",
                "discovery_hypothesis": "Launch 3-tier Fiber self-service checkout with $10 Auto-Pay incentive",
                "target_dropoff_reduction_pct": 6.0,
            },
            "02_DEFINE": {
                "track": "FAST",
                "promo_discount_usd": 10.0,
                "promo_term_months": 12,
                "require_autopay": True,
                "require_mobile_bundle": False,
            },
            "07_RELEASE": {
                "change_ticket_id": "CHG-2026-3102",
                "canary_pct": 100,
                "release_status": "LIVE",
                "released_by": "Samir Vance",
                "released_at": wf1_updated,
            },
            "10_LEARN": {
                "eval_target_agent": "Spec Writer",
                "dora_idea_to_live_minutes": 34.0,
                "retrospective_notes": "Baseline v1 stabilized; Step 3 bundle attach opportunity identified for Play 1 v2.",
            },
        },
        artifact_links={"02_DEFINE": (wf1_uri, wf1_sha)},
    )
    wf1_doc = {
        "play_id": wf1_id,
        "title": "Fiber Tier Baseline Checkout v1",
        "track": "FAST",
        "originator_name": "Elena Rostova",
        "originator_role": "Product Lead",
        "actor_surface": "GEMINI_ENTERPRISE",
        "intake_id": "INT-2026-0082",
        "parent_play_id": None,
        "current_stage": "10_LEARN",
        "status": "RELEASED_SUPERSEDED",
        "retry_count": 0,
        "circuit_breaker_open": False,
        "p0_fasttrack": False,
        "stages": wf1_stages,
        "created_at": wf1_created,
        "updated_at": wf1_updated,
    }
    wf1_art = {
        "doc_id": f"{wf1_id}_prd",
        "play_id": wf1_id,
        "stage": "02_DEFINE",
        "artifact_type": "prd",
        "author_role": "Product Lead",
        "actor_surface": "GEMINI_ENTERPRISE",
        "artifact_uri": wf1_uri,
        "gcs_generation": "1",
        "sha256": wf1_sha,
        "version": 1,
        "model_id": MODEL_ROUTING["coding"],
        "policy_status": "PASS",
        "updated_at": wf1_updated,
    }

    # --- Historical Workflow 2 (WF-20261129-002): Halted Tier-3 Margin Breach ---
    wf2_id = "WF-20261129-002"
    wf2_created = "2026-11-29T16:45:00.000000Z"
    wf2_updated = "2026-11-29T17:18:00.000000Z"
    wf2_sha = hashlib.sha256(HISTORICAL_WF2_PRD.encode("utf-8")).hexdigest()
    wf2_uri = f"gs://{bucket}/plays/{wf2_id}/02-define/prd.md"
    wf2_stages = _build_stage_entries(
        statuses={
            "01_DISCOVER": "COMPLETED",
            "02_DEFINE": "COMPLETED",
            "03_DESIGN": "COMPLETED",
            "04_ARCHITECT": "BLOCKED",
        },
        updated_ts=wf2_updated,
        config_overrides={
            "01_DISCOVER": {
                "intake_id": "INT-2026-0091",
                "discovery_hypothesis": "Test $40 uncapped holiday Fiber discount without mobile bundle",
                "target_dropoff_reduction_pct": 14.0,
            },
            "02_DEFINE": {
                "track": "DEEP",
                "promo_discount_usd": 40.0,
                "promo_term_months": 36,
                "require_autopay": False,
                "require_mobile_bundle": False,
            },
            "04_ARCHITECT": {
                "avdh_mode": "MANDATORY_GATE",
                "architecture_notes": "BLOCKED: Uncapped $40/mo discount violates billing ARPU floor guardrail.",
            },
        },
        artifact_links={"02_DEFINE": (wf2_uri, wf2_sha)},
    )
    wf2_doc = {
        "play_id": wf2_id,
        "title": "Holiday $40 Uncapped Promo Experiment",
        "track": "DEEP",
        "originator_name": "Marcus Thorne",
        "originator_role": "Growth PM",
        "actor_surface": "GEMINI_ENTERPRISE",
        "intake_id": "INT-2026-0091",
        "parent_play_id": None,
        "current_stage": "04_ARCHITECT",
        "status": "HALTED_GATE",
        "last_gate_notes": "Uncapped $40/mo discount violates billing ARPU floor guardrail",
        "retry_count": 0,
        "circuit_breaker_open": False,
        "p0_fasttrack": False,
        "stages": wf2_stages,
        "created_at": wf2_created,
        "updated_at": wf2_updated,
    }
    wf2_art = {
        "doc_id": f"{wf2_id}_prd",
        "play_id": wf2_id,
        "stage": "02_DEFINE",
        "artifact_type": "prd",
        "author_role": "Growth PM",
        "actor_surface": "GEMINI_ENTERPRISE",
        "artifact_uri": wf2_uri,
        "gcs_generation": "1",
        "sha256": wf2_sha,
        "version": 1,
        "model_id": MODEL_ROUTING["coding"],
        "policy_status": "PASS",
        "updated_at": wf2_updated,
    }

    # --- Historical Workflow 3 (WF-20261204-003): Completed P0 Checkout Hotfix ---
    wf3_id = "WF-20261204-003"
    wf3_created = "2026-12-04T09:12:00.000000Z"
    wf3_updated = "2026-12-04T09:23:48.000000Z"
    wf3_sha = hashlib.sha256(HISTORICAL_WF3_RUNBOOK.encode("utf-8")).hexdigest()
    wf3_uri = f"gs://{bucket}/plays/{wf3_id}/05-build/hotfix_patch.md"
    wf3_stages = _build_stage_entries(
        statuses={
            "01_DISCOVER": "SKIPPED_P0",
            "02_DEFINE": "SKIPPED_P0",
            "03_DESIGN": "SKIPPED_P0",
            "04_ARCHITECT": "SKIPPED_P0",
            "05_BUILD": "COMPLETED",
            "06_VERIFY": "COMPLETED",
            "07_RELEASE": "COMPLETED",
            "08_COMMERCIALIZE": "COMPLETED",
            "09_OPERATE": "COMPLETED",
            "10_LEARN": "COMPLETED",
        },
        updated_ts=wf3_updated,
        config_overrides={
            "01_DISCOVER": {"intake_id": "INC-2026-0419"},
            "02_DEFINE": {
                "track": "FAST",
                "promo_discount_usd": 10.0,
                "promo_term_months": 12,
            },
            "05_BUILD": {
                "target_service": "simpletelecom-buyflow",
                "target_version": "v1.1-hotfix",
                "commit_ref": "a91c4e2",
            },
            "07_RELEASE": {
                "change_ticket_id": "CHG-2026-3890",
                "canary_pct": 100,
                "release_status": "LIVE",
                "released_by": "Priya Nair, SRE",
                "released_at": wf3_updated,
            },
            "10_LEARN": {
                "eval_target_agent": "Implementation",
                "dora_idea_to_live_minutes": 11.8,
                "retrospective_notes": "P0 Fast-Track resolved Step 3 quote latency spike in 11.8m MTTR.",
            },
        },
        artifact_links={"05_BUILD": (wf3_uri, wf3_sha)},
    )
    wf3_doc = {
        "play_id": wf3_id,
        "title": "Checkout Step 3 Quote Latency P0 Hotfix v1.1",
        "track": "FAST",
        "originator_name": "Guardrail Watch",
        "originator_role": "SRE Lead",
        "actor_surface": "CONTROL_TOWER",
        "intake_id": "INC-2026-0419",
        "parent_play_id": wf1_id,
        "current_stage": "10_LEARN",
        "status": "COMPLETED",
        "retry_count": 0,
        "circuit_breaker_open": False,
        "p0_fasttrack": True,
        "stages": wf3_stages,
        "created_at": wf3_created,
        "updated_at": wf3_updated,
    }
    wf3_art = {
        "doc_id": f"{wf3_id}_hotfix_patch",
        "play_id": wf3_id,
        "stage": "05_BUILD",
        "artifact_type": "hotfix_patch",
        "author_role": "SRE Lead",
        "actor_surface": "ANTIGRAVITY",
        "artifact_uri": wf3_uri,
        "gcs_generation": "1",
        "sha256": wf3_sha,
        "version": 1,
        "model_id": MODEL_ROUTING["coding"],
        "policy_status": "PASS",
        "updated_at": wf3_updated,
    }

    plays = {
        wf1_id: wf1_doc,
        wf2_id: wf2_doc,
        wf3_id: wf3_doc,
        DEFAULT_PLAY_ID: play_doc,
    }

    artifacts = {
        wf1_art["doc_id"]: wf1_art,
        wf2_art["doc_id"]: wf2_art,
        wf3_art["doc_id"]: wf3_art,
        artifact_doc["doc_id"]: artifact_doc,
    }
    artifact_blobs: dict[str, tuple[str, str, str, str]] = {
        wf1_art["doc_id"]: (wf1_id, "02_DEFINE", "prd", HISTORICAL_WF1_PRD),
        wf2_art["doc_id"]: (wf2_id, "02_DEFINE", "prd", HISTORICAL_WF2_PRD),
        wf3_art["doc_id"]: (
            wf3_id,
            "05_BUILD",
            "hotfix_patch",
            HISTORICAL_WF3_RUNBOOK,
        ),
        artifact_doc["doc_id"]: (
            DEFAULT_PLAY_ID,
            "02_DEFINE",
            "prd",
            BASELINE_PRD_V1,
        ),
    }

    # Seed Stage 01 Discover local scenario docs onto P1-BUYFLOW-001 with older updated_at
    # so P1-BUYFLOW-001_prd remains index 0 when sorted newest-first.
    discover_ts = "2026-12-10T11:50:00.000000Z"
    for art_type, _gcs_path, filename, role in STAGE01_DISCOVER_SOURCES:
        local_file = REPO_SCENARIO_DOCS_DIR / filename
        if local_file.exists():
            md_text = local_file.read_text(encoding="utf-8")
            d_sha = hashlib.sha256(md_text.encode("utf-8")).hexdigest()
            d_uri = f"gs://{bucket}/plays/{DEFAULT_PLAY_ID}/01-discover/{art_type}.md"
            d_doc_id = f"{DEFAULT_PLAY_ID}_{art_type}"
            artifacts[d_doc_id] = {
                "doc_id": d_doc_id,
                "play_id": DEFAULT_PLAY_ID,
                "stage": "01_DISCOVER",
                "artifact_type": art_type,
                "author_role": role,
                "actor_surface": "GEMINI_ENTERPRISE",
                "artifact_uri": d_uri,
                "gcs_generation": "1",
                "sha256": d_sha,
                "version": 1,
                "model_id": MODEL_ROUTING["eval_batch"],
                "policy_status": "PASS",
                "updated_at": discover_ts,
            }
            artifact_blobs[d_doc_id] = (
                DEFAULT_PLAY_ID,
                "01_DISCOVER",
                art_type,
                md_text,
            )

    gates = {
        # Play 1 (P1-BUYFLOW-001) canonical gates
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
        # Historical WF-20261118-001 gates
        f"{wf1_id}_P1.5": {
            "doc_id": f"{wf1_id}_P1.5",
            "play_id": wf1_id,
            "gate_code": "P1.5",
            "parent_gate_code": "P1.5",
            "required_pair": [],
            "blast_radius": "LOW",
            "gate_tier": 1,
            "owner_role": "AUTO_GOVERNANCE",
            "summary": "Tier 1 Automated Policy, A11y & Lint Check",
            "decision": "AUTO_PASSED",
            "decided_by": "AUTO_GOVERNANCE",
            "notes": "Auto-passed on FAST track",
            "requested_at": wf1_created,
            "decided_at": wf1_created,
            "wait_seconds": 0,
        },
        # Historical WF-20261129-002 gates (showing rejected P1.6_ARCH)
        f"{wf2_id}_P1.5": {
            "doc_id": f"{wf2_id}_P1.5",
            "play_id": wf2_id,
            "gate_code": "P1.5",
            "parent_gate_code": "P1.5",
            "required_pair": [],
            "blast_radius": "LOW",
            "gate_tier": 1,
            "owner_role": "AUTO_GOVERNANCE",
            "summary": "Tier 1 Automated Policy & Lint Check",
            "decision": "AUTO_PASSED",
            "decided_by": "AUTO_GOVERNANCE",
            "notes": "Auto-passed",
            "requested_at": wf2_created,
            "decided_at": wf2_created,
            "wait_seconds": 0,
        },
        f"{wf2_id}_P1.3": {
            "doc_id": f"{wf2_id}_P1.3",
            "play_id": wf2_id,
            "gate_code": "P1.3",
            "parent_gate_code": "P1.3",
            "required_pair": [],
            "blast_radius": "MEDIUM",
            "gate_tier": 2,
            "owner_role": "PRODUCT_LEAD",
            "summary": "Holiday $40 Promo Commercial Review",
            "decision": "APPROVED",
            "decided_by": "Elena Rostova",
            "notes": "Forwarded for Stage 04 margin & billing architecture review",
            "requested_at": wf2_created,
            "decided_at": wf2_updated,
            "wait_seconds": 410,
        },
        f"{wf2_id}_P1.6_PM": {
            "doc_id": f"{wf2_id}_P1.6_PM",
            "play_id": wf2_id,
            "gate_code": "P1.6_PM",
            "parent_gate_code": "P1.6",
            "required_pair": ["P1.6_PM", "P1.6_ARCH"],
            "blast_radius": "HIGH",
            "gate_tier": 3,
            "owner_role": "PM_LEAD",
            "summary": "Commercial Sign-Off (PM Lead)",
            "decision": "APPROVED",
            "decided_by": "Marcus Thorne",
            "notes": "Requested holiday acquisition test",
            "requested_at": wf2_created,
            "decided_at": wf2_updated,
            "wait_seconds": 620,
        },
        f"{wf2_id}_P1.6_ARCH": {
            "doc_id": f"{wf2_id}_P1.6_ARCH",
            "play_id": wf2_id,
            "gate_code": "P1.6_ARCH",
            "parent_gate_code": "P1.6",
            "required_pair": ["P1.6_PM", "P1.6_ARCH"],
            "blast_radius": "HIGH",
            "gate_tier": 3,
            "owner_role": "STAFF_ARCHITECT",
            "summary": "Architecture & ARPU Guardrail Sign-Off (Staff Architect)",
            "decision": "REJECTED",
            "decided_by": "Devon Patel, Staff Architect",
            "notes": "Uncapped $40/mo discount violates billing ARPU floor guardrail",
            "requested_at": wf2_created,
            "decided_at": wf2_updated,
            "wait_seconds": 980,
        },
        # Historical WF-20261204-003 P0 Hotfix gate
        f"{wf3_id}_P1.5": {
            "doc_id": f"{wf3_id}_P1.5",
            "play_id": wf3_id,
            "gate_code": "P1.5",
            "parent_gate_code": "P1.5",
            "required_pair": [],
            "blast_radius": "LOW",
            "gate_tier": 1,
            "owner_role": "AUTO_GOVERNANCE",
            "summary": "P0 Fast-Track Automated Regression & VDG Golden Check",
            "decision": "AUTO_PASSED",
            "decided_by": "AUTO_GOVERNANCE",
            "notes": "15/15 VDG goldens passed during P0 fast-track",
            "requested_at": wf3_created,
            "decided_at": wf3_updated,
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

    active_release = {
        "active_play_id": DEFAULT_PLAY_ID,
        "title": DEFAULT_PLAY_TITLE,
        "track": DEFAULT_TRACK,
        "promo_discount_usd": 25.0,
        "promo_term_months": 24,
        "canary_pct": 100,
        "release_status": "LIVE",
        "change_ticket_id": "CHG-2026-4100",
        "released_by": "Samir Vance",
        "released_at": p1_created,
        "notes": "Baseline Play 1 Internet + Mobile Bundle Auto-Pay Promo ($25/mo for 24 mos)",
        "superseded_play_id": wf1_id,
    }

    dora_rows = [
        build_dora_metric_row(
            metric_id="dora-wf1-baseline",
            event_ts=wf1_updated,
            play_id=wf1_id,
            deploy_version="v1-chg-2026-3102",
            idea_to_live_minutes=34.0,
            change_failure=False,
            rollback_triggered=False,
            mttr_minutes=None,
            p0_fasttrack=False,
        ),
        build_dora_metric_row(
            metric_id="dora-wf3-hotfix",
            event_ts=wf3_updated,
            play_id=wf3_id,
            deploy_version="v1.1-chg-2026-3890",
            idea_to_live_minutes=11.8,
            change_failure=False,
            rollback_triggered=False,
            mttr_minutes=11.8,
            p0_fasttrack=False,
        ),
    ]

    conversion_rows = [
        build_stage_event_row(
            event_id="conv-wf1-88014",
            event_ts=wf1_updated,
            play_id=wf1_id,
            stage="09_OPERATE",
            agent_name="SimpleTelecom Buyflow",
            actor_surface="CONTROL_TOWER",
            model_id=MODEL_ROUTING["router"],
            policy_status="PASS",
            latency_ms=42,
            details={
                "event_type": "CONVERSION_TELEMETRY",
                "order_id": "ORD-ST-88014",
                "plan_id": "fiber-500",
                "plan_name": "Fiber 500 Mbps",
                "bundle_mobile": False,
                "autopay": True,
                "monthly_total": 59.99,
                "total_discount": 10.0,
                "promo_eligible": False,
            },
        ),
    ]

    return {
        "play_doc": play_doc,
        "plays": plays,
        "artifact_doc": artifact_doc,
        "artifacts": artifacts,
        "artifact_blobs": artifact_blobs,
        "gates": gates,
        "eval_agents": eval_agents,
        "runtime_config": runtime_config,
        "active_release": active_release,
        "dora_rows": dora_rows,
        "conversion_rows": conversion_rows,
        "timestamp": ts,
    }


def seed_demo_state(
    *,
    offline: bool = False,
    offline_dir: str | None = None,
    preserve_custom: bool = False,
) -> dict[str, Any]:
    """Seed 4-instance fleet state cleanly without running BigQuery DELETE DML.

    When `preserve_custom=True` ('Seed Baseline Fleet'), existing user-created WF-*
    instances, gates, artifacts, and custom active_release are preserved intact.
    When `preserve_custom=False` ('Hard Reset' / legacy '/api/demo/reset'), transient
    Firestore collections are wiped back to the clean 4-instance baseline.
    """
    now = utc_now_iso()
    baseline = build_baseline_documents(now=now)
    play_doc = baseline["play_doc"]
    plays = baseline["plays"]
    artifact_doc = baseline["artifact_doc"]
    artifacts = baseline["artifacts"]
    artifact_blobs = baseline["artifact_blobs"]
    gates = baseline["gates"]
    eval_agents = baseline["eval_agents"]
    runtime_config = baseline["runtime_config"]
    active_release = baseline["active_release"]

    reset_event_id = str(uuid.uuid4())
    event_kind = "FLEET_SEEDED" if preserve_custom else "DEMO_RESET"
    preserved_custom_count = 0

    if offline:
        store = get_offline_store(offline_dir)
        for doc_id, (b_play, b_stage, b_type, b_md) in artifact_blobs.items():
            b_uri, b_gen = store.write_blob(b_play, b_stage, b_type, b_md)
            if doc_id in artifacts:
                artifacts[doc_id]["artifact_uri"] = b_uri
                artifacts[doc_id]["gcs_generation"] = b_gen
            if b_play in plays and b_stage in plays[b_play].get("stages", {}):
                if doc_id.endswith("_prd") or doc_id.endswith("_hotfix_patch"):
                    plays[b_play]["stages"][b_stage]["last_artifact_uri"] = b_uri

        uri = artifact_doc["artifact_uri"]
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
            details={
                "event": event_kind,
                "offline": True,
                "preserve_custom": preserve_custom,
            },
        )
        reset_event = {
            "event_type": event_kind,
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
            "details": {
                "seeded_workflows": len(plays),
                "seeded_gates": len(gates),
                "seeded_agents": len(eval_agents),
                "preserve_custom": preserve_custom,
            },
        }
        if preserve_custom:
            preserved_custom_count = store.upsert_baseline_collections(
                plays=plays,
                artifacts=artifacts,
                gates=gates,
                eval_agents=eval_agents,
                runtime_config=runtime_config,
                active_release=active_release,
                stage_row=reset_stage_row,
                event=reset_event,
            )
        else:
            store.reset_collections(
                play_doc=play_doc,
                artifact_doc=artifact_doc,
                prd_markdown=BASELINE_PRD_V1,
                gates=gates,
                eval_agents=eval_agents,
                runtime_config=runtime_config,
                reset_stage_row=reset_stage_row,
                reset_event=reset_event,
                plays=plays,
                artifacts=artifacts,
                active_release=active_release,
                dora_rows=baseline["dora_rows"],
                conversion_rows=baseline["conversion_rows"],
            )
    else:
        backend = get_live_backend()
        fs = backend.firestore_client

        existing_play_ids: set[str] = set()
        if preserve_custom:
            for snap in fs.collection("plays").stream():
                existing_play_ids.add(snap.id)
            preserved_custom_count = len(
                existing_play_ids - set(CANONICAL_WORKFLOW_IDS)
            )
        else:
            # Hard Reset: clear transient demo collections (NEVER run BigQuery DELETE DML).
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

        # Upload primary artifacts for canonical workflows being seeded/refreshed
        for doc_id, (b_play, b_stage, b_type, b_md) in artifact_blobs.items():
            if preserve_custom and b_play in existing_play_ids and not doc_id.startswith(f"{DEFAULT_PLAY_ID}_q4_") and not doc_id.startswith(f"{DEFAULT_PLAY_ID}_autopay_") and not doc_id.startswith(f"{DEFAULT_PLAY_ID}_buyflow_"):
                continue
            role = artifacts.get(doc_id, {}).get("author_role", "Product Manager")
            b_uri, b_gen, b_sha = backend.upload_gcs_artifact(
                play_id=b_play,
                stage=b_stage,
                artifact_type=b_type,
                markdown_content=b_md,
                author_role=role,
            )
            if doc_id in artifacts:
                artifacts[doc_id]["artifact_uri"] = b_uri
                artifacts[doc_id]["gcs_generation"] = b_gen
                artifacts[doc_id]["sha256"] = b_sha
            if b_play in plays and b_stage in plays[b_play].get("stages", {}):
                if doc_id.endswith("_prd") or doc_id.endswith("_hotfix_patch"):
                    plays[b_play]["stages"][b_stage]["last_artifact_uri"] = b_uri
                    plays[b_play]["stages"][b_stage]["last_artifact_sha256"] = b_sha

        # Also check GCS knowledge/play1/ in case local repo scenario docs weren't bundled in container image
        bucket = backend.storage_client.bucket(backend.env["artifact_bucket"])
        for art_type, knowledge_path, _filename, role in STAGE01_DISCOVER_SOURCES:
            d_doc_id = f"{DEFAULT_PLAY_ID}_{art_type}"
            if d_doc_id in artifacts:
                fs.collection("artifacts").document(d_doc_id).set(artifacts[d_doc_id])
                continue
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
                d_doc = {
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
                    "updated_at": "2026-12-10T11:50:00.000000Z",
                }
                artifacts[d_doc_id] = d_doc
            except Exception:
                logger.warning(
                    "Could not seed Stage 01 Discover artifact %s from %s",
                    art_type,
                    knowledge_path,
                    exc_info=True,
                )

        for pid, pdoc in plays.items():
            if preserve_custom and pid in existing_play_ids:
                continue
            fs.collection("plays").document(pid).set(pdoc)

        for doc_id, adoc in artifacts.items():
            if preserve_custom and adoc.get("play_id") in existing_play_ids and adoc.get("stage") != "01_DISCOVER":
                continue
            fs.collection("artifacts").document(doc_id).set(adoc)

        for doc_id, gate_doc in gates.items():
            if preserve_custom and gate_doc.get("play_id") in existing_play_ids:
                continue
            fs.collection("gates").document(doc_id).set(gate_doc)

        for agent_key, agent_doc in eval_agents.items():
            if preserve_custom and fs.collection("eval_agents").document(agent_key).get().exists:
                continue
            fs.collection("eval_agents").document(agent_key).set(agent_doc)

        if not preserve_custom or not fs.collection("runtime_config").document("settings").get().exists:
            fs.collection("runtime_config").document("settings").set(runtime_config)
        if not preserve_custom or not fs.collection("runtime_config").document("active_release").get().exists:
            fs.collection("runtime_config").document("active_release").set(active_release)

        uri = artifact_doc["artifact_uri"]
        sha256 = artifact_doc["sha256"]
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
            details={
                "event": event_kind,
                "offline": False,
                "preserve_custom": preserve_custom,
            },
        )
        reset_event = {
            "event_type": event_kind,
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
            "details": {
                "seeded_workflows": len(plays),
                "preserved_custom_workflows": preserved_custom_count,
                "seeded_gates": len(gates),
                "seeded_agents": len(eval_agents),
            },
        }
        backend.insert_bq_row("stage_events", reset_stage_row)
        backend.publish_pubsub(
            "stage",
            reset_event,
            {"event_type": event_kind, "play_id": DEFAULT_PLAY_ID},
        )

    return {
        "status": "SEEDED",
        "mode": "upsert" if preserve_custom else "hard_reset",
        "offline": offline,
        "play_id": DEFAULT_PLAY_ID,
        "seeded_workflows": sorted(plays.keys()),
        "preserved_custom_workflows": preserved_custom_count,
        "artifact_uri": artifact_doc["artifact_uri"],
        "artifact_sha256": artifact_doc["sha256"],
        "gcs_generation": artifact_doc["gcs_generation"],
        "seeded_gates": sorted(gates.keys()),
        "seeded_agents": sorted(eval_agents.keys()),
        "active_release": active_release,
        "event": reset_event,
    }
