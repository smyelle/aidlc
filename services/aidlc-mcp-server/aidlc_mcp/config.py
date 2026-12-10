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
    for _alias in (
        _key,
        _s["slug"],
        _s["label"],
        _short,
        f"{_s['order']} {_short}",
        f"{_s['order']}_{_short}",
        f"{_s['order']}-{_short}",
    ):
        _STAGE_ALIAS_MAP[re.sub(r"[^a-z0-9]+", "_", _alias.lower()).strip("_")] = _key

ALLOWED_ACTOR_SURFACES: frozenset[str] = frozenset(
    {"GEMINI_ENTERPRISE", "ANTIGRAVITY", "CONTROL_TOWER"}
)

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
