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
"""Configuration, canonical 10-stage taxonomy, and input validation helpers."""

from __future__ import annotations

import contextvars
import os
import re
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

# Per-request offline override (set via X-Aidlc-Offline: true header)
_OFFLINE_OVERRIDE: contextvars.ContextVar[bool | None] = contextvars.ContextVar(
    "aidlc_offline_override", default=None
)

IDENTIFIER_RE = re.compile(r"^[A-Za-z0-9._-]+$")
MAX_IDENTIFIER_LEN = 128

STAGES: tuple[dict[str, str], ...] = (
    {
        "order": "00",
        "key": "00_CONTROL_TOWER",
        "slug": "00-control-tower",
        "label": "Stage 00: Control Tower",
        "surface": "CONTROL_TOWER",
        "default_model": "gemini-4-carbon",
    },
    {
        "order": "01",
        "key": "01_DISCOVER",
        "slug": "01-discover",
        "label": "01 Discover",
        "surface": "GEMINI_ENTERPRISE",
        "default_model": "gemini-3.8-flash",
    },
    {
        "order": "02",
        "key": "02_DEFINE",
        "slug": "02-define",
        "label": "02 Define",
        "surface": "GEMINI_ENTERPRISE",
        "default_model": "gemini-4-neon",
    },
    {
        "order": "03",
        "key": "03_DESIGN",
        "slug": "03-design",
        "label": "03 Design",
        "surface": "GEMINI_ENTERPRISE",
        "default_model": "gemini-3.8-flash",
    },
    {
        "order": "04",
        "key": "04_ARCHITECT",
        "slug": "04-architect",
        "label": "04 Architect",
        "surface": "ANTIGRAVITY",
        "default_model": "gemini-4-carbon",
    },
    {
        "order": "05",
        "key": "05_BUILD",
        "slug": "05-build",
        "label": "05 Build",
        "surface": "ANTIGRAVITY",
        "default_model": "gemini-4-neon",
    },
    {
        "order": "06",
        "key": "06_VERIFY",
        "slug": "06-verify",
        "label": "06 Verify",
        "surface": "ANTIGRAVITY",
        "default_model": "gemini-4-hydrogen",
    },
    {
        "order": "07",
        "key": "07_RELEASE",
        "slug": "07-release",
        "label": "07 Release",
        "surface": "ANTIGRAVITY",
        "default_model": "gemini-3.5-flash-lite",
    },
    {
        "order": "08",
        "key": "08_COMMERCIALIZE",
        "slug": "08-commercialize",
        "label": "08 Commercialize",
        "surface": "GEMINI_ENTERPRISE",
        "default_model": "gemini-4-hydrogen",
    },
    {
        "order": "09",
        "key": "09_OPERATE",
        "slug": "09-operate",
        "label": "09 Operate",
        "surface": "CONTROL_TOWER",
        "default_model": "gemini-3.5-flash-lite",
    },
    {
        "order": "10",
        "key": "10_LEARN",
        "slug": "10-learn",
        "label": "10 Learn",
        "surface": "CONTROL_TOWER",
        "default_model": "gemini-3.8-flash",
    },
)

STAGE_BY_KEY: dict[str, dict[str, str]] = {s["key"]: s for s in STAGES}
STAGE_KEYS: tuple[str, ...] = tuple(s["key"] for s in STAGES)
SDLC_TEN_STAGES: tuple[str, ...] = tuple(
    s["key"] for s in STAGES if s["key"] != "00_CONTROL_TOWER"
)
BYPASSABLE_P0_STAGES: tuple[str, ...] = (
    "01_DISCOVER",
    "02_DEFINE",
    "03_DESIGN",
    "04_ARCHITECT",
)

# Normalized lookup table accepting keys, slugs, display names, or short names
_STAGE_ALIAS_MAP: dict[str, str] = {}
for _s in STAGES:
    _key = _s["key"]
    _short = _key.split("_", 1)[1]
    _num = str(int(_s["order"]))
    for _alias in (
        _key,
        _s["slug"],
        _s["label"],
        _short,
        f"{_s['order']} {_short}",
        f"{_s['order']}_{_short}",
        f"{_s['order']}-{_short}",
        f"{_num} {_short}",
        f"stage {_s['order']}",
        f"stage {_num}",
        f"stage {_s['order']} {_short}",
        f"stage {_num} {_short}",
    ):
        _STAGE_ALIAS_MAP[re.sub(r"[^a-z0-9]+", "_", _alias.lower()).strip("_")] = _key

_ARTIFACT_TYPE_ALIASES: dict[str, str] = {
    "prd": "prd",
    "product_plan": "prd",
    "product_spec": "prd",
    "product_specification": "prd",
    "product_requirements": "prd",
    "product_requirements_doc": "prd",
    "product_requirements_document": "prd",
    "stage_02_prd": "prd",
    "stage_2_prd": "prd",
    "stage2_prd": "prd",
    "buyflow_prd": "prd",
    "gtm_brief": "gtm_brief",
    "gtm": "gtm_brief",
    "gtm_plan": "gtm_brief",
    "launch_brief": "gtm_brief",
    "enablement_brief": "gtm_brief",
    "retail_care_brief": "gtm_brief",
    "care_brief": "gtm_brief",
    "commercialize_brief": "gtm_brief",
    "go_to_market_brief": "gtm_brief",
    "q4_funnel_dropoff": "q4_funnel_dropoff",
    "01_q4_funnel_dropoff_report": "q4_funnel_dropoff",
    "simpletelecom_q4_funnel_dropoff": "q4_funnel_dropoff",
    "funnel_dropoff": "q4_funnel_dropoff",
    "autopay_commercial_brief": "autopay_commercial_brief",
    "02_autopay_commercial_brief": "autopay_commercial_brief",
    "simpletelecom_autopay_commercial_brief": "autopay_commercial_brief",
    "commercial_brief": "autopay_commercial_brief",
    "buyflow_a11y_ux_audit": "buyflow_a11y_ux_audit",
    "03_buyflow_cro_a11y_audit": "buyflow_a11y_ux_audit",
    "simpletelecom_buyflow_a11y_ux_audit": "buyflow_a11y_ux_audit",
    "a11y_audit": "buyflow_a11y_ux_audit",
    "ux_audit": "buyflow_a11y_ux_audit",
}

_GATE_CODE_ALIASES: dict[str, str] = {
    "p1_3": "P1.3",
    "stage_02": "P1.3",
    "stage_2": "P1.3",
    "commercial": "P1.3",
    "commercial_scope": "P1.3",
    "commercial_review": "P1.3",
    "prd_approval": "P1.3",
    "prd_review": "P1.3",
    "product_lead": "P1.3",
    "p1_5": "P1.5",
    "stage_03": "P1.5",
    "stage_3": "P1.5",
    "design_check": "P1.5",
    "ux_review": "P1.5",
    "p1_6": "P1.6",
    "stage_04": "P1.6",
    "stage_4": "P1.6",
    "dual_lock": "P1.6",
    "architecture_review": "P1.6",
    "p1_6_pm": "P1.6_PM",
    "p1_6_arch": "P1.6_ARCH",
    "p1_9": "P1.9",
    "avdh": "P1.9",
    "infosec": "P1.9",
    "p1_cb": "P1.CB",
    "circuit_breaker": "P1.CB",
}

ALLOWED_ACTOR_SURFACES: frozenset[str] = frozenset(
    {"GEMINI_ENTERPRISE", "ANTIGRAVITY", "CONTROL_TOWER"}
)
ALLOWED_TRACKS: frozenset[str] = frozenset({"FAST", "STANDARD", "DEEP"})
ALLOWED_STAGE_STATUSES: frozenset[str] = frozenset(
    {"PENDING", "IN_PROGRESS", "COMPLETED", "PAUSED_GATE", "BLOCKED", "SKIPPED_P0"}
)
CHANGE_TICKET_RE = re.compile(r"^CHG-\d{4}-\d{3,8}$")

# Canonical per-stage stakeholder configuration defaults & schema rules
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
    """Return a fresh copy of default configuration for a canonical stage."""
    return dict(STAGE_CONFIG_DEFAULTS.get(stage_key, {}))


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
            norm_track = str(val or "").strip().upper()
            if norm_track not in ALLOWED_TRACKS:
                raise ValueError(f"track must be one of {sorted(ALLOWED_TRACKS)}")
            merged[key] = norm_track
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

PUBSUB_TOPICS: dict[str, str] = {
    "stage": "aidlc-stage-events",
    "gate": "aidlc-gate-events",
    "eval": "aidlc-eval-events",
    "incident": "aidlc-incident-events",
}

BQ_TABLES: frozenset[str] = frozenset(
    {"stage_events", "gate_decisions", "eval_scores", "dora_metrics"}
)


@dataclass(frozen=True)
class Settings:
    """Runtime settings loaded from environment variables."""

    project_id: str
    region: str
    vertex_location: str
    claude_region: str
    artifact_bucket: str
    bq_dataset: str
    model_armor_template: str
    offline: bool
    offline_dir: str | None


def is_offline_mode(explicit_offline: bool | None = None) -> bool:
    """Determine whether execution should use offline deterministic mode."""
    if explicit_offline is not None:
        return explicit_offline
    override = _OFFLINE_OVERRIDE.get()
    if override is not None:
        return override
    return os.getenv("AIDLC_OFFLINE", "false").strip().lower() in {
        "1",
        "true",
        "yes",
        "on",
    }


def set_offline_override(value: bool | None) -> contextvars.Token[bool | None]:
    """Set per-request offline mode override."""
    return _OFFLINE_OVERRIDE.set(value)


def reset_offline_override(token: contextvars.Token[bool | None]) -> None:
    """Reset per-request offline mode override."""
    _OFFLINE_OVERRIDE.reset(token)


def get_settings(explicit_offline: bool | None = None) -> Settings:
    """Load current runtime settings from environment variables."""
    project_id = os.getenv("PROJECT_ID", "aidlc-517320").strip()
    region = os.getenv("REGION", "us-central1").strip()
    vertex_location = os.getenv("VERTEX_LOCATION", "global").strip()
    claude_region = os.getenv("CLAUDE_REGION", "global").strip()
    artifact_bucket = os.getenv(
        "ARTIFACT_BUCKET", f"{project_id}-aidlc-artifacts"
    ).strip()
    bq_dataset = os.getenv("BQ_DATASET", "aidlc_telemetry").strip()
    model_armor_template = os.getenv(
        "MODEL_ARMOR_TEMPLATE", "aidlc-policy-guard"
    ).strip()
    offline_dir = os.getenv("AIDLC_OFFLINE_DIR")
    if offline_dir is not None:
        offline_dir = offline_dir.strip() or None
    return Settings(
        project_id=project_id,
        region=region,
        vertex_location=vertex_location,
        claude_region=claude_region,
        artifact_bucket=artifact_bucket,
        bq_dataset=bq_dataset,
        model_armor_template=model_armor_template,
        offline=is_offline_mode(explicit_offline),
        offline_dir=offline_dir,
    )


def utc_now_iso() -> str:
    """Return canonical UTC ISO-8601 timestamp with microsecond precision."""
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def parse_utc_iso(ts: str | None) -> datetime:
    """Parse an ISO-8601 UTC timestamp string safely."""
    if not ts:
        return datetime.now(timezone.utc)
    normalized = ts.strip()
    if normalized.endswith("Z"):
        normalized = normalized[:-1] + "+00:00"
    dt = datetime.fromisoformat(normalized)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt


def validate_identifier(value: str, field_name: str) -> str:
    """Validate an identifier against ^[A-Za-z0-9._-]+$ and reject traversal."""
    if not isinstance(value, str):
        raise ValueError(f"{field_name} must be a string")
    cleaned = value.strip()
    if not cleaned:
        raise ValueError(f"{field_name} must not be empty")
    if len(cleaned) > MAX_IDENTIFIER_LEN:
        raise ValueError(f"{field_name} exceeds maximum length of {MAX_IDENTIFIER_LEN}")
    if ".." in cleaned or "/" in cleaned or "\\" in cleaned or "\x00" in cleaned:
        raise ValueError(f"{field_name} contains disallowed path traversal characters")
    if not IDENTIFIER_RE.fullmatch(cleaned):
        raise ValueError(
            f"{field_name} must match ^[A-Za-z0-9._-]+$ (got invalid value)"
        )
    return cleaned


def normalize_artifact_type(artifact_type: str) -> str:
    """Normalize conversational artifact_type aliases (e.g. 'Product Plan', 'prd.md') while rejecting traversal."""
    if not isinstance(artifact_type, str):
        raise ValueError("artifact_type must be a string")
    raw = artifact_type.strip()
    if not raw:
        raise ValueError("artifact_type must not be empty")
    if ".." in raw or "/" in raw or "\\" in raw or "\x00" in raw:
        raise ValueError("artifact_type contains disallowed path traversal characters")
    stem = raw[:-3] if raw.lower().endswith(".md") and len(raw) > 3 else raw
    alias_key = re.sub(r"[^a-z0-9]+", "_", stem.lower()).strip("_")
    if alias_key in _ARTIFACT_TYPE_ALIASES:
        return _ARTIFACT_TYPE_ALIASES[alias_key]
    return validate_identifier(stem, "artifact_type")


def normalize_gate_code(gate_code: str) -> str:
    """Normalize conversational gate names (e.g. 'commercial_review' -> 'P1.3') while enforcing safe IDs."""
    if not isinstance(gate_code, str):
        raise ValueError("gate_code must be a string")
    raw = gate_code.strip()
    if not raw:
        raise ValueError("gate_code must not be empty")
    if ".." in raw or "/" in raw or "\\" in raw or "\x00" in raw:
        raise ValueError("gate_code contains disallowed path traversal characters")
    alias_key = re.sub(r"[^a-z0-9]+", "_", raw.lower()).strip("_")
    if alias_key in _GATE_CODE_ALIASES:
        return _GATE_CODE_ALIASES[alias_key]
    return validate_identifier(raw, "gate_code")


def normalize_stage(stage: str) -> str:
    """Normalize a stage name/slug/display label into canonical stage key."""
    if not isinstance(stage, str) or not stage.strip():
        raise ValueError("stage must be a non-empty string")
    token = re.sub(r"[^a-z0-9]+", "_", stage.strip().lower()).strip("_")
    if token in _STAGE_ALIAS_MAP:
        return _STAGE_ALIAS_MAP[token]
    raise ValueError(
        f"Unknown stage '{stage}'. Expected one of: {', '.join(STAGE_KEYS)}"
    )


def stage_to_slug(stage_key: str) -> str:
    """Return lowercase kebab-case GCS path slug for a canonical stage key."""
    canonical = normalize_stage(stage_key)
    return STAGE_BY_KEY[canonical]["slug"]


def normalize_actor_surface(actor_surface: str) -> str:
    """Validate and normalize actor_surface."""
    if not isinstance(actor_surface, str) or not actor_surface.strip():
        return "GEMINI_ENTERPRISE"
    norm = re.sub(r"[^A-Za-z0-9]+", "_", actor_surface.strip().upper()).strip("_")
    if norm not in ALLOWED_ACTOR_SURFACES:
        raise ValueError(
            f"Invalid actor_surface '{actor_surface}'. Expected one of: "
            f"{', '.join(sorted(ALLOWED_ACTOR_SURFACES))}"
        )
    return norm


def agent_slug(agent_name: str) -> str:
    """Convert an agent display name to a safe Firestore document key."""
    if not isinstance(agent_name, str) or not agent_name.strip():
        raise ValueError("agent_name must be a non-empty string")
    slug = re.sub(r"[^a-z0-9]+", "_", agent_name.strip().lower()).strip("_")
    if not slug:
        raise ValueError("agent_name must contain alphanumeric characters")
    return slug[:MAX_IDENTIFIER_LEN]
