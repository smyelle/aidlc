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

"""Canonical shared constants, schemas, validators, and Eval Sentinel rules."""

from __future__ import annotations

import json
import math
import re
from datetime import datetime, timezone
from typing import Any

DEFAULT_PLAY_ID = "P1-BUYFLOW-001"
DEFAULT_PLAY_TITLE = "SimpleTelecom Internet + Mobile Bundle Auto-Pay Promo"

MAX_IDENTIFIER_LEN = 128
SAFE_IDENTIFIER_RE = re.compile(r"^[A-Za-z0-9._-]+$")
SAFE_GCP_ID_RE = re.compile(r"^[A-Za-z0-9_-]+$")

# Dec 2026 GA/LTS component-level model routing (zero deprecated models).
MODEL_ROUTING: dict[str, str] = {
    "orchestrator": "gemini-4-carbon",
    "coding": "gemini-4-neon",
    "fast_agent": "gemini-4-hydrogen",
    "eval_batch": "gemini-3.8-flash",
    "router": "gemini-3.5-flash-lite",
    "embedding": "gemini-embedding-001",
    "secondary": "claude-sonnet-5-5",
}

ALLOWED_BQ_TABLES: frozenset[str] = frozenset(
    {"stage_events", "gate_decisions", "eval_scores", "dora_metrics"}
)

PUBSUB_TOPICS: dict[str, str] = {
    "stage": "aidlc-stage-events",
    "gate": "aidlc-gate-events",
    "eval": "aidlc-eval-events",
    "incident": "aidlc-incident-events",
}

STAGE_CONTROL_TOWER = "00_CONTROL_TOWER"

SDLC_STAGES: list[dict[str, str]] = [
    {
        "order": "01",
        "key": "01_DISCOVER",
        "slug": "01-discover",
        "label": "01 Discover",
        "surface": "GEMINI_ENTERPRISE",
        "default_model": "gemini-3.8-flash",
        "default_agent": "Funnel Analyst",
    },
    {
        "order": "02",
        "key": "02_DEFINE",
        "slug": "02-define",
        "label": "02 Define",
        "surface": "GEMINI_ENTERPRISE",
        "default_model": "gemini-4-neon",
        "default_agent": "Spec Writer",
    },
    {
        "order": "03",
        "key": "03_DESIGN",
        "slug": "03-design",
        "label": "03 Design",
        "surface": "GEMINI_ENTERPRISE",
        "default_model": "gemini-3.8-flash",
        "default_agent": "UX & A11y Designer",
    },
    {
        "order": "04",
        "key": "04_ARCHITECT",
        "slug": "04-architect",
        "label": "04 Architect",
        "surface": "ANTIGRAVITY",
        "default_model": "gemini-4-carbon",
        "default_agent": "Architecture Review",
    },
    {
        "order": "05",
        "key": "05_BUILD",
        "slug": "05-build",
        "label": "05 Build",
        "surface": "ANTIGRAVITY",
        "default_model": "gemini-4-neon",
        "default_agent": "Implementation",
    },
    {
        "order": "06",
        "key": "06_VERIFY",
        "slug": "06-verify",
        "label": "06 Verify",
        "surface": "ANTIGRAVITY",
        "default_model": "gemini-4-hydrogen",
        "default_agent": "Test Automation",
    },
    {
        "order": "07",
        "key": "07_RELEASE",
        "slug": "07-release",
        "label": "07 Release",
        "surface": "ANTIGRAVITY",
        "default_model": "gemini-3.5-flash-lite",
        "default_agent": "Release Coordinator",
    },
    {
        "order": "08",
        "key": "08_COMMERCIALIZE",
        "slug": "08-commercialize",
        "label": "08 Commercialize",
        "surface": "GEMINI_ENTERPRISE",
        "default_model": "gemini-4-hydrogen",
        "default_agent": "Offer Modeler",
    },
    {
        "order": "09",
        "key": "09_OPERATE",
        "slug": "09-operate",
        "label": "09 Operate",
        "surface": "CONTROL_TOWER",
        "default_model": "gemini-3.5-flash-lite",
        "default_agent": "Guardrail Watch",
    },
    {
        "order": "10",
        "key": "10_LEARN",
        "slug": "10-learn",
        "label": "10 Learn",
        "surface": "CONTROL_TOWER",
        "default_model": "gemini-3.8-flash",
        "default_agent": "Eval Sentinel",
    },
]

STAGE_BY_KEY: dict[str, dict[str, str]] = {
    **{s["key"]: s for s in SDLC_STAGES},
    STAGE_CONTROL_TOWER: {
        "order": "00",
        "key": STAGE_CONTROL_TOWER,
        "slug": "00-control-tower",
        "label": "Stage 00: Control Tower",
        "surface": "CONTROL_TOWER",
        "default_model": "gemini-4-carbon",
        "default_agent": "Play Conductor",
    },
}

_STAGE_ALIAS_MAP: dict[str, str] = {}
for _key, _meta in STAGE_BY_KEY.items():
    _STAGE_ALIAS_MAP[_key.lower()] = _key
    _STAGE_ALIAS_MAP[_meta["slug"].lower()] = _key
    _STAGE_ALIAS_MAP[_meta["label"].lower()] = _key
    _STAGE_ALIAS_MAP[_meta["label"].lower().replace(" ", "_")] = _key
    _STAGE_ALIAS_MAP[_meta["label"].lower().replace(" ", "-")] = _key
    _short = _key.split("_", 1)[1].lower()
    _STAGE_ALIAS_MAP[_short] = _key

P0_BYPASSED_STAGES: tuple[str, ...] = (
    "01_DISCOVER",
    "02_DEFINE",
    "03_DESIGN",
    "04_ARCHITECT",
)

ALLOWED_ACTOR_SURFACES: frozenset[str] = frozenset(
    {"GEMINI_ENTERPRISE", "ANTIGRAVITY", "CONTROL_TOWER"}
)
ALLOWED_STAGE_STATUSES: frozenset[str] = frozenset(
    {"PENDING", "IN_PROGRESS", "COMPLETED", "PAUSED_GATE", "BLOCKED", "SKIPPED_P0"}
)
CHANGE_TICKET_RE = re.compile(r"^CHG-\d{4}-\d{3,8}$")

STAGE_CONFIG_DEFAULTS: dict[str, dict[str, Any]] = {
    "01_DISCOVER": {
        "intake_id": "INT-2026-0104",
        "business_unit": "Digital Commerce & Growth",
        "discovery_hypothesis": "Surface $25/mo Bundle Auto-Pay savings upfront to cut Step 3 drop-off",
        "target_dropoff_reduction_pct": 10.0,
    },
    "02_DEFINE": {
        "track": "STANDARD",
        "promo_discount_usd": 25.0,
        "promo_term_months": 24,
        "require_autopay": True,
        "require_mobile_bundle": True,
    },
    "03_DESIGN": {
        "wcag_level": "AA",
        "csp_enforced": True,
        "ux_signoff_owner": "SimpleTelecom UX & CRO Lead",
    },
    "04_ARCHITECT": {
        "coding_model": "gemini-4-neon",
        "model_armor_tier": "STRICT",
        "avdh_mode": "ARMED",
        "architecture_notes": "Zero-trust IAM MCP + Model Armor pre-GCS sanitization",
    },
    "05_BUILD": {
        "target_service": "simpletelecom-buyflow",
        "target_version": "v2",
        "source_twins_sha256": "",
        "commit_ref": "HEAD",
    },
    "06_VERIFY": {
        "vdg_golden_cases_passed": "15/15",
        "goldfish_review_status": "PASSED",
        "reviewer_session_id": "goldfish-zero-ctx",
    },
    "07_RELEASE": {
        "change_ticket_id": "",
        "canary_pct": 100,
        "release_status": "UNRELEASED",
        "released_by": "",
        "released_at": "",
    },
    "08_COMMERCIALIZE": {
        "care_faq_enabled": True,
        "target_attach_rate_pct": 22.0,
        "launch_channel": "Web + Retail Care",
    },
    "09_OPERATE": {
        "guardrail_drop_threshold_pct": 15.0,
        "auto_p0_fasttrack": True,
        "slo_latency_ms": 400,
    },
    "10_LEARN": {
        "eval_target_agent": "Spec Writer",
        "dora_idea_to_live_minutes": 42.0,
        "retrospective_notes": "",
    },
}


def default_stage_config(stage_key: str) -> dict[str, Any]:
    """Return a fresh copy of default stakeholder configuration for a stage."""
    return dict(STAGE_CONFIG_DEFAULTS.get(stage_key, {}))


def normalize_actor_surface(actor_surface: str) -> str:
    """Validate and normalize actor_surface."""
    if not isinstance(actor_surface, str) or not actor_surface.strip():
        return "CONTROL_TOWER"
    norm = re.sub(r"[^A-Za-z0-9]+", "_", actor_surface.strip().upper()).strip("_")
    if norm not in ALLOWED_ACTOR_SURFACES:
        raise ValueError(
            f"Invalid actor_surface '{actor_surface}'. Expected one of: "
            f"{', '.join(sorted(ALLOWED_ACTOR_SURFACES))}"
        )
    return norm


def validate_and_merge_stage_config(
    stage_key: str,
    existing: dict[str, Any] | None,
    updates: dict[str, Any] | None,
) -> dict[str, Any]:
    """Validate stakeholder config_updates for stage_key and return merged config."""
    merged = default_stage_config(stage_key)
    if isinstance(existing, dict):
        merged.update(existing)
    if not updates:
        return merged
    if not isinstance(updates, dict):
        raise ValueError("config_updates must be a JSON object")

    allowed_keys = set(STAGE_CONFIG_DEFAULTS.get(stage_key, {}).keys())
    unknown = sorted(set(updates.keys()) - allowed_keys)
    if unknown:
        raise ValueError(
            f"Unsupported config keys for {stage_key}: {', '.join(unknown)}. "
            f"Allowed keys: {', '.join(sorted(allowed_keys))}"
        )

    for key, val in updates.items():
        if key == "track":
            norm_t = str(val or "").strip().upper()
            if norm_t not in RIGHT_SIZED_TRACKS:
                raise ValueError("track must be one of FAST, STANDARD, DEEP")
            merged[key] = norm_t
        elif key == "promo_discount_usd":
            fval = float(val)
            if fval < 0.0 or fval > 100.0:
                raise ValueError("promo_discount_usd must be between 0.0 and 100.0")
            merged[key] = round(fval, 2)
        elif key == "promo_term_months":
            ival = int(val)
            if isinstance(val, bool) or ival < 1 or ival > 60:
                raise ValueError("promo_term_months must be an integer in [1, 60]")
            merged[key] = ival
        elif key == "canary_pct":
            ival = int(val)
            if isinstance(val, bool) or ival not in {10, 25, 50, 100}:
                raise ValueError("canary_pct must be one of 10, 25, 50, 100")
            merged[key] = ival
        elif key == "coding_model":
            mval = str(val or "").strip()
            if mval not in {"gemini-4-neon", "gemini-4-carbon", "claude-sonnet-5-5"}:
                raise ValueError("coding_model must be a permitted GA/LTS coding model")
            merged[key] = mval
        elif key == "model_armor_tier":
            tval = str(val or "").strip().upper()
            if tval not in {"STRICT", "STANDARD"}:
                raise ValueError("model_armor_tier must be STRICT or STANDARD")
            merged[key] = tval
        elif key == "avdh_mode":
            aval = str(val or "").strip().upper()
            if aval not in {"ARMED", "MANDATORY_GATE"}:
                raise ValueError("avdh_mode must be ARMED or MANDATORY_GATE")
            merged[key] = aval
        elif key == "goldfish_review_status":
            gval = str(val or "").strip().upper()
            if gval not in {"PENDING", "PASSED", "CHANGES_REQUESTED"}:
                raise ValueError(
                    "goldfish_review_status must be PENDING, PASSED, or CHANGES_REQUESTED"
                )
            merged[key] = gval
        elif key == "wcag_level":
            wval = str(val or "").strip().upper()
            if wval not in {"A", "AA", "AAA"}:
                raise ValueError("wcag_level must be A, AA, or AAA")
            merged[key] = wval
        elif key == "release_status":
            rval = str(val or "").strip().upper()
            if rval not in {"UNRELEASED", "CANARY", "LIVE", "ROLLED_BACK"}:
                raise ValueError(
                    "release_status must be UNRELEASED, CANARY, LIVE, or ROLLED_BACK"
                )
            merged[key] = rval
        elif key in {
            "require_autopay",
            "require_mobile_bundle",
            "csp_enforced",
            "care_faq_enabled",
            "auto_p0_fasttrack",
        }:
            if isinstance(val, str):
                merged[key] = val.strip().lower() in {"1", "true", "yes", "on"}
            else:
                merged[key] = bool(val)
        elif key in {
            "target_dropoff_reduction_pct",
            "target_attach_rate_pct",
            "guardrail_drop_threshold_pct",
            "dora_idea_to_live_minutes",
        }:
            fval = float(val)
            if fval < 0.0 or fval > 10000.0:
                raise ValueError(f"{key} out of valid range")
            merged[key] = round(fval, 2)
        elif key == "slo_latency_ms":
            ival = int(val)
            if isinstance(val, bool) or ival < 10 or ival > 30000:
                raise ValueError("slo_latency_ms must be in [10, 30000]")
            merged[key] = ival
        else:
            sval = str(val if val is not None else "").strip()
            if len(sval) > 500:
                raise ValueError(f"{key} exceeds 500 characters")
            merged[key] = sval
    return merged

# Exact Eval Sentinel promotion thresholds
SHADOW_TO_ASSIST_MIN_RUNS = 20
SHADOW_TO_ASSIST_MIN_AGREEMENT = 85.0
ASSIST_TO_ACT_MIN_RUNS = 50
ASSIST_TO_ACT_MIN_NO_REWORK = 92.0

# Right-Sized SDLC Tracks (scales gate density by blast radius instead of 41 sync gates)
DEFAULT_TRACK = "STANDARD"
RIGHT_SIZED_TRACKS: dict[str, dict[str, Any]] = {
    "FAST": {
        "track": "FAST",
        "label": "FAST Track",
        "blast_radius": "LOW",
        "total_gates": 1,
        "sync_gates": 0,
        "summary": "Tier 1 automated policy/lint checks only (0 sync pauses) — UI copy, docs, and isolated bugfixes.",
    },
    "STANDARD": {
        "track": "STANDARD",
        "label": "STANDARD Track",
        "blast_radius": "MEDIUM",
        "total_gates": 4,
        "sync_gates": 1,
        "summary": "Tier 1 auto + Tier 2 async SLA (P1.3) + Tier 3 split P1.6 dual sign-off — Play 1 Buyflow features.",
    },
    "DEEP": {
        "track": "DEEP",
        "label": "DEEP Track",
        "blast_radius": "HIGH",
        "total_gates": 7,
        "sync_gates": 3,
        "summary": "Full Architecture, InfoSec, AVDH red-team, and Exec release gates — core billing/regulated systems.",
    },
}


def normalize_track(track: str) -> str:
    """Validate and normalize Right-Sized Track selector ('FAST', 'STANDARD', 'DEEP')."""
    cleaned = (track or "").strip().upper()
    if cleaned not in RIGHT_SIZED_TRACKS:
        raise ValueError(
            f"Unknown Right-Sized Track {track!r}; expected one of FAST, STANDARD, DEEP"
        )
    return cleaned


def build_security_posture(
    *,
    play_doc: dict[str, Any],
    model_armor_blocks: list[dict[str, Any]],
    eval_agents: list[dict[str, Any]],
    mcp_server_url: str = "",
    offline: bool = False,
) -> list[dict[str, Any]]:
    """Build live 4-Layer Secured Agentic SDLC posture strip (L1-L4)."""
    block_count = len(model_armor_blocks)
    pr_agent = next(
        (a for a in eval_agents if a.get("agent_key") == "pr_review"),
        None,
    )
    pr_tier = (pr_agent or {}).get("current_tier", "SHADOW")
    pr_runs = int((pr_agent or {}).get("total_runs", 0))

    p0_active = bool(play_doc.get("p0_fasttrack"))
    cb_open = bool(play_doc.get("circuit_breaker_open"))
    track = str(play_doc.get("track") or DEFAULT_TRACK).upper()
    if track not in RIGHT_SIZED_TRACKS:
        track = DEFAULT_TRACK

    l4_status = "RETEST_REQUIRED" if (p0_active or cb_open) else (
        "MANDATORY_GATE" if track == "DEEP" else "ARMED"
    )
    l4_detail = (
        "AVDH autonomous exploit re-simulation required before post-hoc release sign-off."
        if (p0_active or cb_open)
        else "AVDH (Agentic Vulnerability Discovery Harness) autonomous exploit simulation before Stage 07 Release."
    )

    iam_mcp_label = (
        "IAM-Auth MCP (Offline Sim)"
        if offline
        else (
            "IAM-Auth MCP (--no-allow-unauthenticated)"
            if mcp_server_url
            else "IAM-Auth MCP (Local)"
        )
    )

    iap_label = (
        "Cloud Run IAP (Offline Sim)"
        if offline
        else "Cloud Run IAP (--iap + Signed ES256 JWT)"
    )

    return [
        {
            "layer": "L1",
            "title": "L1 Local Harness (Step 0)",
            "status": "ENFORCED",
            "tone": "success",
            "detail": "Secret scan, .gitignore (PLAN.md/.env), pre-commit hooks & .sdd/ Source Twins guardrails.",
            "badges": [
                {"id": "l1-step0-badge", "label": "Step 0 Guardrails: PASS"},
                {"id": "l1-secrets-badge", "label": "Secrets/NDA: 0"},
            ],
        },
        {
            "layer": "L2",
            "title": "L2 Agentic PR Review",
            "status": f"ELEPHANT-GOLDFISH ({pr_tier})",
            "tone": "info",
            "detail": (
                f"Zero-context reviewer audits git diff against .sdd/ Source Twins "
                f"(PR Review: {pr_runs} runs, VDG Golden Provenance enforced)."
            ),
            "badges": [
                {"id": "l2-elephant-goldfish-badge", "label": "Zero-Context Audit: ON"},
                {"id": "l2-vdg-badge", "label": "VDG Goldens: PINNED"},
            ],
        },
        {
            "layer": "L3",
            "title": "L3 CI/CD & Runtime Defense",
            "status": "DEFENSE_ACTIVE" if block_count > 0 else "HARDENED",
            "tone": "warning" if block_count > 0 else "success",
            "detail": (
                f"CodeMender auto-remediation + Model Armor (aidlc-policy-guard: {block_count} blocks) + "
                f"{iam_mcp_label} + {iap_label}."
            ),
            "badges": [
                {"id": "l3-codemender-badge", "label": "CodeMender: READY"},
                {"id": "l3-model-armor-count", "label": f"Model Armor Blocks: {block_count}"},
                {"id": "l3-iam-mcp-badge", "label": iam_mcp_label},
                {"id": "l3-iap-badge", "label": iap_label},
            ],
        },
        {
            "layer": "L4",
            "title": "L4 Pre-Prod Red Teaming",
            "status": l4_status,
            "tone": "danger" if (p0_active or cb_open) else ("purple" if track == "DEEP" else "success"),
            "detail": l4_detail,
            "badges": [
                {"id": "l4-avdh-badge", "label": f"AVDH Exploit Sim: {l4_status}"},
                {"id": "l4-track-badge", "label": f"Track: {track}"},
            ],
        },
    ]


def utc_now_iso() -> str:
    """Return an ISO-8601 UTC timestamp matching BigQuery TIMESTAMP expectations."""
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def validate_identifier(value: str, field_name: str) -> str:
    """Reject empty strings, oversized identifiers (>128), path traversal, or unsafe characters."""
    cleaned = (value or "").strip()
    if len(cleaned) > MAX_IDENTIFIER_LEN:
        raise ValueError(
            f"Invalid {field_name}: length {len(cleaned)} exceeds max {MAX_IDENTIFIER_LEN}"
        )
    if not cleaned or ".." in cleaned or not SAFE_IDENTIFIER_RE.match(cleaned):
        raise ValueError(
            f"Invalid {field_name}: must match ^[A-Za-z0-9._-]+$ without '..'"
        )
    return cleaned


def normalize_stage(stage: str) -> str:
    """Normalize flexible stage names ('02 Define', '02-define', '02_DEFINE') to canonical key."""
    raw = (stage or "").strip()
    if not raw:
        raise ValueError("Stage is required")
    key = _STAGE_ALIAS_MAP.get(raw.lower())
    if key:
        return key
    normalized = re.sub(r"[\s-]+", "_", raw).upper()
    if normalized in STAGE_BY_KEY:
        return normalized
    raise ValueError(f"Unknown SDLC stage: {stage!r}")


def stage_to_slug(stage: str) -> str:
    """Convert any valid stage name to its lowercase kebab slug for GCS paths."""
    canonical = normalize_stage(stage)
    return STAGE_BY_KEY[canonical]["slug"]


def agent_name_to_key(agent_name: str) -> str:
    """Convert an agent display name to a URL- and Firestore-safe document key."""
    cleaned = (agent_name or "").strip().lower()
    slug = re.sub(r"[^a-z0-9]+", "_", cleaned).strip("_")
    if not slug:
        raise ValueError("agent_name must contain alphanumeric characters")
    return slug


def check_promotion_eligibility(
    current_tier: str,
    total_runs: int,
    avg_agreement_pct: float,
    no_rework_pct: float,
    critical_policy_blocks: int,
    exec_approver: str = "",
) -> tuple[str | None, list[str]]:
    """Pure, non-mutating Eval Sentinel promotion evaluator.

    Enforces strict one-tier-at-a-time promotion and rejects invalid/non-finite metrics:
      - SHADOW -> ASSIST: >=20 runs, >=85.0% agreement, 0 critical policy blocks.
      - ASSIST -> ACT: >=50 runs, >=92.0% no-rework, 0 critical policy blocks,
        named Exec/Eng Lead sign-off.
      - ACT: already at highest tier -> (None, []).
    """
    tier = (current_tier or "").strip().upper()
    if tier not in ("SHADOW", "ASSIST", "ACT"):
        raise ValueError(f"Unknown Eval Sentinel tier: {current_tier!r}")

    invalid_reasons: list[str] = []
    if isinstance(total_runs, bool) or not isinstance(total_runs, int) or total_runs < 0:
        invalid_reasons.append(f"Invalid total_runs: {total_runs!r}")
    if (
        isinstance(critical_policy_blocks, bool)
        or not isinstance(critical_policy_blocks, int)
        or critical_policy_blocks < 0
    ):
        invalid_reasons.append(
            f"Invalid critical_policy_blocks (must be >= 0): {critical_policy_blocks!r}"
        )
    if (
        isinstance(avg_agreement_pct, bool)
        or not math.isfinite(float(avg_agreement_pct))
        or not (0.0 <= float(avg_agreement_pct) <= 100.0)
    ):
        invalid_reasons.append(
            f"Invalid avg_agreement_pct (must be finite in [0, 100]): {avg_agreement_pct!r}"
        )
    if (
        isinstance(no_rework_pct, bool)
        or not math.isfinite(float(no_rework_pct))
        or not (0.0 <= float(no_rework_pct) <= 100.0)
    ):
        invalid_reasons.append(
            f"Invalid no_rework_pct (must be finite in [0, 100]): {no_rework_pct!r}"
        )
    if invalid_reasons:
        return (None, invalid_reasons)

    if tier == "ACT":
        return (None, [])

    reasons: list[str] = []
    if tier == "SHADOW":
        if total_runs < SHADOW_TO_ASSIST_MIN_RUNS:
            reasons.append(
                f"Requires >= {SHADOW_TO_ASSIST_MIN_RUNS} shadow runs (currently {total_runs})"
            )
        if avg_agreement_pct < SHADOW_TO_ASSIST_MIN_AGREEMENT:
            reasons.append(
                f"Requires >= {SHADOW_TO_ASSIST_MIN_AGREEMENT:.1f}% human agreement "
                f"(currently {avg_agreement_pct:.2f}%)"
            )
        if critical_policy_blocks != 0:
            reasons.append(
                f"Requires 0 critical policy blocks (currently {critical_policy_blocks})"
            )
        return ("ASSIST", []) if not reasons else (None, reasons)

    if total_runs < ASSIST_TO_ACT_MIN_RUNS:
        reasons.append(
            f"Requires >= {ASSIST_TO_ACT_MIN_RUNS} runs (currently {total_runs})"
        )
    if no_rework_pct < ASSIST_TO_ACT_MIN_NO_REWORK:
        reasons.append(
            f"Requires >= {ASSIST_TO_ACT_MIN_NO_REWORK:.1f}% no-rework rate "
            f"(currently {no_rework_pct:.2f}%)"
        )
    if critical_policy_blocks != 0:
        reasons.append(
            f"Requires 0 critical policy blocks (currently {critical_policy_blocks})"
        )
    if not (exec_approver and exec_approver.strip()):
        reasons.append("Requires named Exec/Eng Lead sign-off")
    return ("ACT", []) if not reasons else (None, reasons)


# --- BigQuery Row Builders (Exact Schema Match to infra/02_bq_schema.sql) ---


def build_stage_event_row(
    *,
    event_id: str,
    play_id: str,
    stage: str,
    agent_name: str | None = None,
    actor_surface: str | None = "CONTROL_TOWER",
    model_id: str | None = None,
    artifact_uri: str | None = None,
    artifact_sha256: str | None = None,
    policy_status: str | None = "PASS",
    latency_ms: int | None = 0,
    details: dict[str, Any] | None = None,
    event_ts: str | None = None,
) -> dict[str, Any]:
    """Construct a BigQuery row matching aidlc_telemetry.stage_events."""
    return {
        "event_id": str(event_id),
        "event_ts": event_ts or utc_now_iso(),
        "play_id": validate_identifier(play_id, "play_id"),
        "stage": normalize_stage(stage),
        "agent_name": agent_name,
        "actor_surface": actor_surface,
        "model_id": model_id,
        "artifact_uri": artifact_uri,
        "artifact_sha256": artifact_sha256,
        "policy_status": policy_status,
        "latency_ms": max(0, int(latency_ms)) if latency_ms is not None else None,
        "details_json": json.dumps(details or {}, sort_keys=True),
    }


def build_gate_decision_row(
    *,
    decision_id: str,
    play_id: str,
    gate_code: str,
    blast_radius: str,
    gate_tier: int,
    owner_role: str,
    decision: str,
    decided_by: str | None = None,
    wait_seconds: int | None = 0,
    notes: str | None = "",
    event_ts: str | None = None,
) -> dict[str, Any]:
    """Construct a BigQuery row matching aidlc_telemetry.gate_decisions."""
    return {
        "decision_id": str(decision_id),
        "event_ts": event_ts or utc_now_iso(),
        "play_id": validate_identifier(play_id, "play_id"),
        "gate_code": validate_identifier(gate_code, "gate_code"),
        "blast_radius": blast_radius.upper(),
        "gate_tier": int(gate_tier),
        "owner_role": str(owner_role),
        "decision": decision.upper(),
        "decided_by": decided_by,
        "wait_seconds": max(0, int(wait_seconds)) if wait_seconds is not None else None,
        "notes": notes or "",
    }


def build_eval_score_row(
    *,
    eval_id: str,
    agent_name: str,
    stage: str,
    current_tier: str,
    human_agreement_pct: float | None = None,
    rework_required: bool | None = None,
    policy_violation: bool | None = None,
    promoted_to: str | None = None,
    promoted_by: str | None = None,
    event_ts: str | None = None,
) -> dict[str, Any]:
    """Construct a BigQuery row matching aidlc_telemetry.eval_scores."""
    return {
        "eval_id": str(eval_id),
        "event_ts": event_ts or utc_now_iso(),
        "agent_name": str(agent_name),
        "stage": normalize_stage(stage),
        "current_tier": current_tier.upper(),
        "human_agreement_pct": (
            float(human_agreement_pct) if human_agreement_pct is not None else None
        ),
        "rework_required": (
            bool(rework_required) if rework_required is not None else None
        ),
        "policy_violation": (
            bool(policy_violation) if policy_violation is not None else None
        ),
        "promoted_to": promoted_to,
        "promoted_by": promoted_by,
    }


def build_dora_metric_row(
    *,
    metric_id: str,
    play_id: str,
    deploy_version: str | None = None,
    idea_to_live_minutes: float | None = None,
    change_failure: bool | None = False,
    rollback_triggered: bool | None = False,
    mttr_minutes: float | None = None,
    p0_fasttrack: bool | None = False,
    event_ts: str | None = None,
) -> dict[str, Any]:
    """Construct a BigQuery row matching aidlc_telemetry.dora_metrics."""
    return {
        "metric_id": str(metric_id),
        "event_ts": event_ts or utc_now_iso(),
        "play_id": validate_identifier(play_id, "play_id"),
        "deploy_version": deploy_version,
        "idea_to_live_minutes": (
            float(idea_to_live_minutes) if idea_to_live_minutes is not None else None
        ),
        "change_failure": bool(change_failure) if change_failure is not None else None,
        "rollback_triggered": (
            bool(rollback_triggered) if rollback_triggered is not None else None
        ),
        "mttr_minutes": float(mttr_minutes) if mttr_minutes is not None else None,
        "p0_fasttrack": bool(p0_fasttrack) if p0_fasttrack is not None else None,
    }
