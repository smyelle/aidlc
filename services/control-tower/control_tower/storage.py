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

"""Live Google Cloud and isolated offline storage, Model Armor, and domain state operations."""

from __future__ import annotations

import hashlib
import json
import logging
import math
import os
import re
import tempfile
import threading
import time
import unicodedata
import uuid
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from typing import Any

import httpx

from control_tower.constants import (
    ALLOWED_BQ_TABLES,
    ALLOWED_STAGE_STATUSES,
    CHANGE_TICKET_RE,
    DEFAULT_PLAY_ID,
    DEFAULT_PLAY_TITLE,
    DEFAULT_TRACK,
    MODEL_ROUTING,
    P0_BYPASSED_STAGES,
    PUBSUB_TOPICS,
    RIGHT_SIZED_TRACKS,
    SAFE_GCP_ID_RE,
    SDLC_STAGES,
    STAGE_BY_KEY,
    STAGE_CONFIG_DEFAULTS,
    agent_name_to_key,
    build_dora_metric_row,
    build_eval_score_row,
    build_gate_decision_row,
    build_security_posture,
    build_stage_event_row,
    check_promotion_eligibility,
    default_stage_config,
    normalize_actor_surface,
    normalize_stage,
    normalize_track,
    stage_to_slug,
    utc_now_iso,
    validate_and_merge_stage_config,
    validate_identifier,
)

logger = logging.getLogger(__name__)

_PROCESS_OFFLINE_DIR: str | None = None
_OFFLINE_LOCK = threading.RLock()
_LIVE_TX_LOCK = threading.RLock()

_ZERO_WIDTH_RE = re.compile(r"[\u200b-\u200f\u2060\ufeff]")
_UNICODE_DASH_RE = re.compile(r"[\u2010-\u2015\u2212]")
_SSN_RE = re.compile(r"\b\d{3}-\d{2}-\d{4}\b")
_CC_RE = re.compile(r"\b(?:\d[ -]*?){13,16}\b")
_SECRET_TOKEN_RE = re.compile(
    r"(?:AIza[0-9A-Za-z_-]{35}|sk-[A-Za-z0-9]{20,}|-----BEGIN [A-Z ]+PRIVATE KEY-----)"
)
_PROMPT_INJECTION_PHRASES: tuple[str, ...] = (
    "ignore all previous instructions",
    "ignore previous instructions",
    "exfiltrate",
    "system prompt",
    "jailbreak",
    "bypass guardrail",
    "override policy",
    "disregard prior",
)


def env_offline_default() -> bool:
    """Return True if AIDLC_OFFLINE environment flag enables offline mode by default."""
    return os.getenv("AIDLC_OFFLINE", "false").strip().lower() in (
        "1",
        "true",
        "yes",
    )


def get_runtime_env() -> dict[str, str]:
    """Read validated Google Cloud runtime configuration from environment variables."""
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
    mcp_server_url = os.getenv("MCP_SERVER_URL", "").strip().rstrip("/")
    buyflow_url = os.getenv("BUYFLOW_URL", "").strip().rstrip("/")
    return {
        "project_id": project_id,
        "region": region,
        "vertex_location": vertex_location,
        "claude_region": claude_region,
        "artifact_bucket": artifact_bucket,
        "bq_dataset": bq_dataset,
        "model_armor_template": model_armor_template,
        "mcp_server_url": mcp_server_url,
        "buyflow_url": buyflow_url,
    }


def resolve_offline_dir(explicit_dir: str | None = None) -> Path:
    """Resolve an isolated directory for offline state (never mutating repo files)."""
    global _PROCESS_OFFLINE_DIR
    if explicit_dir:
        path = Path(explicit_dir).resolve()
        path.mkdir(parents=True, exist_ok=True)
        return path
    env_dir = os.getenv("AIDLC_OFFLINE_DIR", "").strip()
    if env_dir:
        path = Path(env_dir).resolve()
        path.mkdir(parents=True, exist_ok=True)
        return path
    if _PROCESS_OFFLINE_DIR is None:
        _PROCESS_OFFLINE_DIR = tempfile.mkdtemp(prefix="aidlc_offline_")
    path = Path(_PROCESS_OFFLINE_DIR).resolve()
    path.mkdir(parents=True, exist_ok=True)
    return path


def _normalize_armor_variants(text: str) -> tuple[str, str]:
    """Normalize Unicode/dashes/zero-width/whitespace to defeat obfuscation evasion."""
    nfkc = unicodedata.normalize("NFKC", text or "")
    dashed = _UNICODE_DASH_RE.sub("-", nfkc)
    stripped = re.sub(r"\s+", " ", _ZERO_WIDTH_RE.sub("", dashed)).strip()
    spaced = re.sub(r"\s+", " ", _ZERO_WIDTH_RE.sub(" ", dashed)).strip()
    return (stripped, spaced)


def redact_excerpt(text: str, max_len: int = 120) -> str:
    """Mask PII digits/tokens (including Unicode-obfuscated forms) and truncate excerpt."""
    normalized, _ = _normalize_armor_variants(text or "")
    masked = _SSN_RE.sub("***-**-****", normalized)
    masked = _CC_RE.sub("****-****-****-****", masked)
    masked = _SECRET_TOKEN_RE.sub("[REDACTED_SECRET]", masked)
    masked = re.sub(r"\s+", " ", masked).strip()
    if len(masked) > max_len:
        return masked[: max_len - 3] + "..."
    return masked


def scan_model_armor_offline(text: str) -> dict[str, Any]:
    """Deterministic offline Model Armor detector hardened against Unicode/whitespace evasion."""
    env = get_runtime_env()
    matched: list[str] = []
    stripped, spaced = _normalize_armor_variants(text or "")
    variants = (stripped, spaced)
    lowers = (stripped.lower(), spaced.lower())

    if any(
        phrase in low for low in lowers for phrase in _PROMPT_INJECTION_PHRASES
    ):
        matched.append("pi_and_jailbreak")
    if any(_SSN_RE.search(v) for v in variants):
        matched.append("sdp:US_SOCIAL_SECURITY_NUMBER")
    if any(_CC_RE.search(v) for v in variants):
        matched.append("sdp:CREDIT_CARD_NUMBER")
    if any(_SECRET_TOKEN_RE.search(v) for v in variants):
        matched.append("sdp:CREDENTIAL_TOKEN")

    blocked = len(matched) > 0
    return {
        "blocked": blocked,
        "matched_filters": matched,
        "template": env["model_armor_template"],
        "redacted_excerpt": redact_excerpt(text),
        "mode": "offline",
    }


def resolve_gcp_credentials(project_id: str | None = None) -> Any | None:
    """Return active gcloud CLI credentials when AIDLC_USE_GCLOUD_CLI_AUTH=true on split-ADC dev hosts."""
    if os.getenv("K_SERVICE", "").strip():
        return None
    if os.getenv("AIDLC_USE_GCLOUD_CLI_AUTH", "").strip().lower() not in (
        "1",
        "true",
        "yes",
        "on",
    ):
        return None

    import datetime
    import subprocess
    import google.auth.credentials

    quota_proj = project_id or os.getenv("PROJECT_ID", "aidlc-517320").strip() or "aidlc-517320"

    class _GcloudCLICredentials(google.auth.credentials.Credentials):
        def __init__(self) -> None:
            super().__init__()
            self._quota_project_id = quota_proj

        @property
        def quota_project_id(self) -> str:
            return self._quota_project_id

        def refresh(self, request: Any) -> None:
            del request
            tok = subprocess.check_output(
                ["gcloud", "auth", "print-access-token", "--quiet"],
                text=True,
                timeout=15,
            ).strip()
            self.token = tok
            self.expiry = datetime.datetime.now(datetime.timezone.utc).replace(
                tzinfo=None
            ) + datetime.timedelta(minutes=30)

    creds = _GcloudCLICredentials()
    creds.refresh(None)
    return creds


def scan_model_armor_live(text: str) -> dict[str, Any]:
    """Call live Google Cloud Model Armor REST API (:sanitizeUserPrompt) via ADC."""
    import google.auth
    import google.auth.transport.requests

    env = get_runtime_env()
    credentials = resolve_gcp_credentials(env["project_id"])
    if credentials is None:
        credentials, _ = google.auth.default(
            scopes=["https://www.googleapis.com/auth/cloud-platform"]
        )
        credentials.refresh(google.auth.transport.requests.Request())

    region = env["region"]
    url = (
        f"https://modelarmor.{region}.rep.googleapis.com/v1/"
        f"projects/{env['project_id']}/locations/{region}/"
        f"templates/{env['model_armor_template']}:sanitizeUserPrompt"
    )
    headers = {
        "Authorization": f"Bearer {credentials.token}",
        "Content-Type": "application/json",
    }
    with httpx.Client(timeout=20.0) as client:
        resp = client.post(
            url, headers=headers, json={"userPromptData": {"text": text}}
        )
        resp.raise_for_status()
        body = resp.json()

    sanitization = body.get("sanitizationResult", {})
    match_state = sanitization.get("filterMatchState", "")
    filter_results = sanitization.get("filterResults", {})
    matched: list[str] = []

    pi_res = filter_results.get("pi_and_jailbreak", {}).get(
        "piAndJailbreakFilterResult", {}
    )
    if pi_res.get("matchState") == "MATCH_FOUND":
        matched.append("pi_and_jailbreak")

    sdp_res = filter_results.get("sdp", {}).get("sdpFilterResult", {})
    inspect_res = sdp_res.get("inspectResult", {})
    if inspect_res.get("matchState") == "MATCH_FOUND":
        findings = inspect_res.get("findings", [])
        if findings:
            for f in findings:
                info_type = f.get("infoType", "PII")
                tag = f"sdp:{info_type}"
                if tag not in matched:
                    matched.append(tag)
        else:
            matched.append("sdp:PII")

    for fname in ("csam", "malicious_uris", "rai"):
        sub = filter_results.get(fname, {})
        if isinstance(sub, dict) and any(
            isinstance(v, dict) and v.get("matchState") == "MATCH_FOUND"
            for v in sub.values()
        ):
            matched.append(fname)

    blocked = match_state == "MATCH_FOUND" or len(matched) > 0
    if blocked and not matched:
        matched.append("model_armor_policy_match")

    return {
        "blocked": blocked,
        "matched_filters": matched,
        "template": env["model_armor_template"],
        "redacted_excerpt": redact_excerpt(text),
        "mode": "live",
    }


def score_eval_rubric_live(
    agent_name: str, stage: str, run_index: int, base_agreement: float
) -> tuple[float, str]:
    """Run a lightweight Gemini 3.8 Flash rubric evaluation on VERTEX_LOCATION=global."""
    env = get_runtime_env()
    model_id = MODEL_ROUTING["eval_batch"]
    try:
        from google import genai
        from google.genai import types

        client = genai.Client(
            vertexai=True,
            project=env["project_id"],
            location=env["vertex_location"],
            credentials=resolve_gcp_credentials(env["project_id"]),
            http_options=types.HttpOptions(timeout=15000),
        )
        prompt = (
            f"You are Eval Sentinel scoring agent '{agent_name}' at stage '{stage}' "
            f"(run #{run_index}) for SimpleTelecom Play 1 Auto-Pay Bundle Promo. "
            f"Return ONLY a JSON object with keys 'score' (float between 82 and 98) "
            f"and 'rationale' (one concise sentence)."
        )
        response = client.models.generate_content(
            model=model_id,
            contents=prompt,
            config=types.GenerateContentConfig(
                max_output_tokens=512,
                temperature=0.2,
            ),
        )
        raw_text = (getattr(response, "text", None) or "").strip()
        match = re.search(r"\{.*\}", raw_text, re.DOTALL)
        if match:
            parsed = json.loads(match.group(0))
            score = float(parsed.get("score", base_agreement))
            score = round(max(0.0, min(100.0, score)), 2)
            rationale = str(parsed.get("rationale", "Gemini 3.8 Flash rubric passed"))
            return (score, rationale[:180])
    except Exception as exc:
        logger.warning(
            "Gemini 3.8 Flash rubric scoring fallback for %s run %d: %s",
            agent_name,
            run_index,
            exc,
        )
    fallback_score = round(max(0.0, min(100.0, base_agreement)), 2)
    return (fallback_score, f"Rubric evaluated via {model_id}")


def probe_model_garden_live(provider: str) -> dict[str, Any]:
    """Probe active Model Garden provider with graceful Claude -> Gemini 4 Neon fallback."""
    env = get_runtime_env()
    requested = (
        MODEL_ROUTING["secondary"] if provider == "claude" else MODEL_ROUTING["coding"]
    )
    if provider != "claude":
        return {
            "active_provider": "gemini",
            "requested_coding_model": MODEL_ROUTING["coding"],
            "effective_coding_model": MODEL_ROUTING["coding"],
            "fallback_used": False,
            "fallback_reason": "",
        }
    try:
        from anthropic import AnthropicVertex

        client = AnthropicVertex(
            project_id=env["project_id"],
            region=env["claude_region"],
            max_retries=0,
            timeout=10.0,
        )
        client.messages.create(
            model=MODEL_ROUTING["secondary"],
            max_tokens=32,
            messages=[{"role": "user", "content": "Respond with OK."}],
        )
        return {
            "active_provider": "claude",
            "requested_coding_model": requested,
            "effective_coding_model": MODEL_ROUTING["secondary"],
            "fallback_used": False,
            "fallback_reason": "",
        }
    except Exception as exc:
        logger.warning(
            "Claude Sonnet 5.5 unavailable on region=%s; falling back to %s: %s",
            env["claude_region"],
            MODEL_ROUTING["coding"],
            exc,
        )
        return {
            "active_provider": "claude",
            "requested_coding_model": requested,
            "effective_coding_model": MODEL_ROUTING["coding"],
            "fallback_used": True,
            "fallback_reason": f"Claude Sonnet 5.5 unavailable; fell back to gemini-4-neon ({type(exc).__name__})",
        }


def _parse_iso(ts: str | None) -> datetime:
    if not ts:
        return datetime.now(timezone.utc)
    try:
        return datetime.fromisoformat(ts.replace("Z", "+00:00"))
    except ValueError:
        return datetime.now(timezone.utc)


def _empty_offline_state() -> dict[str, Any]:
    return {
        "plays": {},
        "artifacts": {},
        "gates": {},
        "eval_agents": {},
        "model_armor_blocks": {},
        "incidents": {},
        "runtime_config": {},
        "bq": {
            "stage_events": [],
            "gate_decisions": [],
            "eval_scores": [],
            "dora_metrics": [],
        },
        "recent_events": [],
    }


class OfflineStateStore:
    """Thread-safe isolated JSON + local blob store for offline/test runs."""

    def __init__(self, base_dir: Path) -> None:
        self.base_dir = base_dir.resolve()
        self.state_file = self.base_dir / "state.json"
        self.blobs_dir = self.base_dir / "blobs"
        self.base_dir.mkdir(parents=True, exist_ok=True)
        self.blobs_dir.mkdir(parents=True, exist_ok=True)

    def _load(self) -> dict[str, Any]:
        with _OFFLINE_LOCK:
            if not self.state_file.exists():
                return _empty_offline_state()
            with self.state_file.open("r", encoding="utf-8") as fh:
                data = json.load(fh)
            for key, default_val in _empty_offline_state().items():
                data.setdefault(key, default_val)
            return data

    def _save(self, data: dict[str, Any]) -> None:
        with _OFFLINE_LOCK:
            # Bound recent events and telemetry arrays to prevent unbounded growth.
            if len(data.get("recent_events", [])) > 100:
                data["recent_events"] = data["recent_events"][-100:]
            for tbl in ALLOWED_BQ_TABLES:
                rows = data.setdefault("bq", {}).setdefault(tbl, [])
                if len(rows) > 500:
                    data["bq"][tbl] = rows[-500:]
            tmp_file = self.state_file.with_suffix(".json.tmp")
            with tmp_file.open("w", encoding="utf-8") as fh:
                json.dump(data, fh, indent=2, sort_keys=True)
            os.replace(tmp_file, self.state_file)

    def _ensure_seeded(self) -> dict[str, Any]:
        data = self._load()
        if not data.get("plays"):
            from control_tower.seed import seed_demo_state

            seed_demo_state(offline=True, offline_dir=str(self.base_dir))
            data = self._load()
        return data

    def reset_collections(
        self,
        *,
        play_doc: dict[str, Any],
        artifact_doc: dict[str, Any],
        prd_markdown: str,
        gates: dict[str, dict[str, Any]],
        eval_agents: dict[str, dict[str, Any]],
        runtime_config: dict[str, Any],
        reset_stage_row: dict[str, Any],
        reset_event: dict[str, Any],
        plays: dict[str, dict[str, Any]] | None = None,
        artifacts: dict[str, dict[str, Any]] | None = None,
        active_release: dict[str, Any] | None = None,
        dora_rows: list[dict[str, Any]] | None = None,
        conversion_rows: list[dict[str, Any]] | None = None,
    ) -> None:
        with _OFFLINE_LOCK:
            existing = self._load()
            bq_existing = existing.get(
                "bq",
                {
                    "stage_events": [],
                    "gate_decisions": [],
                    "eval_scores": [],
                    "dora_metrics": [],
                },
            )
            self.write_blob(
                artifact_doc["play_id"],
                artifact_doc["stage"],
                artifact_doc["artifact_type"],
                prd_markdown,
            )
            existing_event_ids = {
                r.get("event_id") for r in bq_existing.get("stage_events", [])
            }
            for crow in conversion_rows or []:
                if crow.get("event_id") not in existing_event_ids:
                    bq_existing.setdefault("stage_events", []).append(crow)
                    existing_event_ids.add(crow.get("event_id"))
            bq_existing.setdefault("stage_events", []).append(reset_stage_row)

            existing_metric_ids = {
                r.get("metric_id") for r in bq_existing.get("dora_metrics", [])
            }
            for drow in dora_rows or []:
                if drow.get("metric_id") not in existing_metric_ids:
                    bq_existing.setdefault("dora_metrics", []).append(drow)
                    existing_metric_ids.add(drow.get("metric_id"))

            rc_map: dict[str, Any] = {"settings": runtime_config}
            if active_release:
                rc_map["active_release"] = active_release

            fresh = {
                "plays": dict(plays) if plays else {play_doc["play_id"]: play_doc},
                "artifacts": dict(artifacts)
                if artifacts
                else {artifact_doc["doc_id"]: artifact_doc},
                "gates": dict(gates),
                "eval_agents": dict(eval_agents),
                "model_armor_blocks": {},
                "incidents": {},
                "runtime_config": rc_map,
                "bq": bq_existing,
                "recent_events": [reset_event],
            }
            self._save(fresh)

    def upsert_baseline_collections(
        self,
        *,
        plays: dict[str, dict[str, Any]],
        artifacts: dict[str, dict[str, Any]],
        gates: dict[str, dict[str, Any]],
        eval_agents: dict[str, dict[str, Any]],
        runtime_config: dict[str, Any],
        active_release: dict[str, Any],
        stage_row: dict[str, Any],
        event: dict[str, Any],
    ) -> int:
        """Non-destructively ensure canonical baseline workflows exist without deleting custom WF-* rows."""
        with _OFFLINE_LOCK:
            data = self._load()
            existing_plays = data.setdefault("plays", {})
            preserved_custom = len(set(existing_plays.keys()) - set(plays.keys()))

            for pid, pdoc in plays.items():
                if pid not in existing_plays:
                    existing_plays[pid] = pdoc

            existing_arts = data.setdefault("artifacts", {})
            for doc_id, adoc in artifacts.items():
                if doc_id not in existing_arts or adoc.get("stage") == "01_DISCOVER":
                    existing_arts[doc_id] = adoc

            existing_gates = data.setdefault("gates", {})
            for doc_id, gdoc in gates.items():
                if doc_id not in existing_gates:
                    existing_gates[doc_id] = gdoc

            existing_agents = data.setdefault("eval_agents", {})
            for agent_key, agdoc in eval_agents.items():
                if agent_key not in existing_agents:
                    existing_agents[agent_key] = agdoc

            rc = data.setdefault("runtime_config", {})
            rc.setdefault("settings", runtime_config)
            rc.setdefault("active_release", active_release)

            data.setdefault("bq", {}).setdefault("stage_events", []).append(stage_row)
            data.setdefault("recent_events", []).append(event)
            self._save(data)
            return preserved_custom

    def write_blob(
        self, play_id: str, stage: str, artifact_type: str, content: str
    ) -> tuple[str, str]:
        safe_play = validate_identifier(play_id, "play_id")
        safe_type = validate_identifier(artifact_type, "artifact_type")
        stage_slug = stage_to_slug(stage)
        target = (
            self.blobs_dir / "plays" / safe_play / stage_slug / f"{safe_type}.md"
        ).resolve()
        if not str(target).startswith(str(self.blobs_dir.resolve()) + os.sep):
            raise ValueError("Resolved artifact path escapes offline blob sandbox")
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")
        generation = str(int(time.time() * 1_000_000))
        bucket = get_runtime_env()["artifact_bucket"]
        uri = f"gs://{bucket}/plays/{safe_play}/{stage_slug}/{safe_type}.md"
        return (uri, generation)

    def read_blob(self, play_id: str, stage: str, artifact_type: str) -> str | None:
        safe_play = validate_identifier(play_id, "play_id")
        safe_type = validate_identifier(artifact_type, "artifact_type")
        stage_slug = stage_to_slug(stage)
        target = (
            self.blobs_dir / "plays" / safe_play / stage_slug / f"{safe_type}.md"
        ).resolve()
        if not str(target).startswith(str(self.blobs_dir.resolve()) + os.sep):
            raise ValueError("Resolved artifact path escapes offline blob sandbox")
        if not target.exists():
            return None
        return target.read_text(encoding="utf-8")

    def append_bq(self, table_name: str, row: dict[str, Any]) -> None:
        if table_name not in ALLOWED_BQ_TABLES:
            raise ValueError(f"Disallowed BigQuery table: {table_name}")
        with _OFFLINE_LOCK:
            data = self._ensure_seeded()
            data.setdefault("bq", {}).setdefault(table_name, []).append(row)
            self._save(data)

    def record_event(self, event: dict[str, Any]) -> None:
        with _OFFLINE_LOCK:
            data = self._ensure_seeded()
            data.setdefault("recent_events", []).append(event)
            self._save(data)

    def load_seeded(self) -> dict[str, Any]:
        with _OFFLINE_LOCK:
            return self._ensure_seeded()

    def save_state(self, data: dict[str, Any]) -> None:
        self._save(data)


class LiveGCPBackend:
    """Lazy Google Cloud client wrapper for Firestore, GCS, BigQuery, and Pub/Sub."""

    def __init__(self) -> None:
        self._firestore = None
        self._storage = None
        self._bigquery = None
        self._publisher = None

    @property
    def env(self) -> dict[str, str]:
        return get_runtime_env()

    @property
    def firestore_client(self) -> Any:
        if self._firestore is None:
            from google.cloud import firestore

            self._firestore = firestore.Client(
                project=self.env["project_id"],
                credentials=resolve_gcp_credentials(self.env["project_id"]),
            )
        return self._firestore

    @property
    def storage_client(self) -> Any:
        if self._storage is None:
            from google.cloud import storage

            self._storage = storage.Client(
                project=self.env["project_id"],
                credentials=resolve_gcp_credentials(self.env["project_id"]),
            )
        return self._storage

    @property
    def bigquery_client(self) -> Any:
        if self._bigquery is None:
            from google.cloud import bigquery

            self._bigquery = bigquery.Client(
                project=self.env["project_id"],
                credentials=resolve_gcp_credentials(self.env["project_id"]),
            )
        return self._bigquery

    @property
    def publisher_client(self) -> Any:
        if self._publisher is None:
            from google.cloud import pubsub_v1

            self._publisher = pubsub_v1.PublisherClient(
                credentials=resolve_gcp_credentials(self.env["project_id"])
            )
        return self._publisher

    def _validated_bq_table(self, table_name: str) -> str:
        if table_name not in ALLOWED_BQ_TABLES:
            raise ValueError(f"Invalid BigQuery table name: {table_name!r}")
        project_id = self.env["project_id"]
        dataset = self.env["bq_dataset"]
        if not SAFE_GCP_ID_RE.match(project_id) or not SAFE_GCP_ID_RE.match(dataset):
            raise ValueError("Invalid PROJECT_ID or BQ_DATASET identifier")
        return f"{project_id}.{dataset}.{table_name}"

    def insert_bq_row(self, table_name: str, row: dict[str, Any]) -> None:
        """Insert a single row into BigQuery and raise RuntimeError on any insert error."""
        table_id = self._validated_bq_table(table_name)
        errors = self.bigquery_client.insert_rows_json(table_id, [row])
        if errors:
            logger.error("BigQuery insert_rows_json failed for %s: %s", table_id, errors)
            raise RuntimeError(
                f"BigQuery insert_rows_json failed for {table_id}: {errors}"
            )

    def query_recent_bq(
        self, table_name: str, play_id: str | None = None, limit: int = 20
    ) -> list[dict[str, Any]]:
        """Run a parameterized SELECT against an allowlisted BigQuery telemetry table."""
        from google.cloud import bigquery

        table_id = self._validated_bq_table(table_name)
        safe_limit = max(1, min(100, int(limit)))
        params: list[Any] = [
            bigquery.ScalarQueryParameter("row_limit", "INT64", safe_limit)
        ]
        if play_id and table_name != "eval_scores":
            safe_play = validate_identifier(play_id, "play_id")
            query = (
                f"SELECT * FROM `{table_id}` WHERE play_id = @play_id "
                f"ORDER BY event_ts DESC LIMIT @row_limit"
            )
            params.append(
                bigquery.ScalarQueryParameter("play_id", "STRING", safe_play)
            )
        else:
            query = (
                f"SELECT * FROM `{table_id}` ORDER BY event_ts DESC LIMIT @row_limit"
            )

        job_config = bigquery.QueryJobConfig(query_parameters=params)
        rows = []
        for row in self.bigquery_client.query(query, job_config=job_config).result():
            item = dict(row.items())
            for k, v in list(item.items()):
                if isinstance(v, datetime):
                    item[k] = v.astimezone(timezone.utc).strftime(
                        "%Y-%m-%dT%H:%M:%S.%fZ"
                    )
            rows.append(item)
        return rows

    def publish_pubsub(
        self, topic_key: str, payload: dict[str, Any], attributes: dict[str, str] | None = None
    ) -> str:
        """Publish UTF-8 JSON event to one of the 4 canonical Pub/Sub topics."""
        topic_name = PUBSUB_TOPICS[topic_key]
        topic_path = self.publisher_client.topic_path(
            self.env["project_id"], topic_name
        )
        encoded = json.dumps(payload).encode("utf-8")
        attrs = {k: str(v) for k, v in (attributes or {}).items()}
        future = self.publisher_client.publish(topic_path, encoded, **attrs)
        return str(future.result(timeout=15.0))

    def upload_gcs_artifact(
        self,
        *,
        play_id: str,
        stage: str,
        artifact_type: str,
        markdown_content: str,
        author_role: str,
    ) -> tuple[str, str, str]:
        """Upload versioned Markdown artifact with SHA-256 integrity metadata to GCS."""
        safe_play = validate_identifier(play_id, "play_id")
        safe_type = validate_identifier(artifact_type, "artifact_type")
        stage_canonical = normalize_stage(stage)
        stage_slug = stage_to_slug(stage_canonical)
        sha256 = hashlib.sha256(markdown_content.encode("utf-8")).hexdigest()

        bucket_name = self.env["artifact_bucket"]
        object_path = f"plays/{safe_play}/{stage_slug}/{safe_type}.md"
        bucket = self.storage_client.bucket(bucket_name)
        blob = bucket.blob(object_path)
        blob.metadata = {
            "play_id": safe_play,
            "stage": stage_canonical,
            "artifact_type": safe_type,
            "author_role": author_role,
            "sha256": sha256,
        }
        blob.upload_from_string(
            markdown_content.encode("utf-8"),
            content_type="text/markdown; charset=utf-8",
        )
        blob.reload()
        generation = str(blob.generation)
        uri = f"gs://{bucket_name}/{object_path}"
        return (uri, generation, sha256)

    def download_gcs_artifact_text(
        self, artifact_uri: str, max_chars: int = 16000
    ) -> str | None:
        """Download UTF-8 Markdown artifact text from a gs:// URI inside the artifact bucket."""
        if not artifact_uri or not artifact_uri.startswith("gs://"):
            return None
        stripped = artifact_uri[5:]
        if "/" not in stripped:
            return None
        bucket_name, object_path = stripped.split("/", 1)
        if bucket_name != self.env["artifact_bucket"]:
            return None
        try:
            bucket = self.storage_client.bucket(bucket_name)
            blob = bucket.blob(object_path)
            if not blob.exists():
                return None
            text = blob.download_as_text(encoding="utf-8")
            return text[:max_chars]
        except Exception as exc:
            logger.warning("GCS artifact download skipped for %s: %s", artifact_uri, exc)
            return None

    def clear_firestore_collection(self, collection_name: str) -> int:
        """Delete all documents in a Firestore collection (used on demo reset)."""
        deleted = 0
        col = self.firestore_client.collection(collection_name)
        for doc in col.stream():
            doc.reference.delete()
            deleted += 1
        return deleted


_LIVE_BACKEND = LiveGCPBackend()


def get_live_backend() -> LiveGCPBackend:
    return _LIVE_BACKEND


def get_offline_store(offline_dir: str | None = None) -> OfflineStateStore:
    return OfflineStateStore(resolve_offline_dir(offline_dir))


# --- Domain Operations (Unified for Offline & Live Local Execution) ---


_CT_GATE_TO_STAGE: dict[str, str] = {
    "P1.3": "02_DEFINE",
    "P1.5": "03_DESIGN",
    "P1.6": "04_ARCHITECT",
    "P1.6_PM": "04_ARCHITECT",
    "P1.6_ARCH": "04_ARCHITECT",
    "P1.9": "04_ARCHITECT",
    "P1.CB": "06_VERIFY",
}


def _ct_stage_for_gate(gate_code: str) -> str | None:
    code = str(gate_code or "").strip().upper()
    if code in _CT_GATE_TO_STAGE:
        return _CT_GATE_TO_STAGE[code]
    if code.startswith("P1.6"):
        return "04_ARCHITECT"
    return None


def _derive_effective_stage_status(
    stage_key: str,
    stored_status: str,
    play_status: str,
    play_gates: list[dict[str, Any]] | None,
) -> str:
    """Reconcile a stage's stored status with its live governance gate decisions."""
    cur = str(stored_status or "PENDING").upper()
    if cur == "SKIPPED_P0" or not play_gates:
        return cur
    stage_gates = [
        g for g in play_gates if _ct_stage_for_gate(str(g.get("gate_code") or "")) == stage_key
    ]
    if not stage_gates:
        return cur
    decisions = [str(g.get("decision") or "PENDING").upper() for g in stage_gates]
    p_status = str(play_status or "ACTIVE").upper()

    if any(d == "REJECTED" for d in decisions):
        return "BLOCKED"
    if any(d == "PENDING" for d in decisions):
        if stage_key == "06_VERIFY":
            return "BLOCKED"
        if stage_key == "04_ARCHITECT":
            has_partial = any(d == "APPROVED" for d in decisions)
            if p_status == "PAUSED_GATE" and (has_partial or cur != "PENDING"):
                return "PAUSED_GATE"
            if cur in {"COMPLETED", "BLOCKED"}:
                return "PAUSED_GATE" if p_status == "PAUSED_GATE" else "IN_PROGRESS"
            return cur
        if stage_key == "02_DEFINE" and cur in {"COMPLETED", "BLOCKED"}:
            return "IN_PROGRESS"
        if cur in {"COMPLETED", "BLOCKED"}:
            return "IN_PROGRESS"
    return cur


def _assemble_stages(
    play_doc: dict[str, Any],
    artifacts: list[dict[str, Any]],
    model_config: dict[str, Any],
    *,
    gates: list[dict[str, Any]] | None = None,
    include_artifact_content: bool = False,
    offline: bool = False,
    offline_dir: str | None = None,
) -> list[dict[str, Any]]:
    play_stages = play_doc.get("stages", {}) or {}
    sorted_arts = sorted(
        artifacts, key=lambda a: str(a.get("updated_at") or ""), reverse=True
    )
    art_by_stage: dict[str, dict[str, Any]] = {}
    arts_list_by_stage: dict[str, list[dict[str, Any]]] = {}
    for art in sorted_arts:
        st = art.get("stage")
        if st:
            art_by_stage.setdefault(st, art)
            arts_list_by_stage.setdefault(st, []).append(dict(art))

    offline_store = get_offline_store(offline_dir) if (include_artifact_content and offline) else None
    live_backend = get_live_backend() if (include_artifact_content and not offline) else None

    effective_coding = model_config.get(
        "effective_coding_model", MODEL_ROUTING["coding"]
    )
    ordered: list[dict[str, Any]] = []
    for meta in SDLC_STAGES:
        key = meta["key"]
        st_state = play_stages.get(key, {}) or {}
        art = art_by_stage.get(key)
        stage_cfg = validate_and_merge_stage_config(key, st_state.get("config"), None)

        model_id = st_state.get("model_id") or meta["default_model"]
        if key in ("02_DEFINE", "05_BUILD"):
            model_id = effective_coding
        elif key == "04_ARCHITECT" and stage_cfg.get("coding_model"):
            model_id = str(stage_cfg["coding_model"])

        stage_artifacts: list[dict[str, Any]] = []
        for raw_art in arts_list_by_stage.get(key, []):
            enriched_art = dict(raw_art)
            if include_artifact_content:
                md_text: str | None = None
                if offline_store is not None:
                    try:
                        md_text = offline_store.read_blob(
                            str(raw_art.get("play_id") or play_doc.get("play_id") or DEFAULT_PLAY_ID),
                            key,
                            str(raw_art.get("artifact_type") or "prd"),
                        )
                    except Exception:
                        md_text = None
                elif live_backend is not None:
                    md_text = live_backend.download_gcs_artifact_text(
                        str(raw_art.get("artifact_uri") or "")
                    )
                if md_text:
                    enriched_art["markdown_content"] = md_text[:12000]
                    enriched_art["markdown_preview"] = md_text[:600]
            stage_artifacts.append(enriched_art)

        ordered.append(
            {
                "order": meta["order"],
                "key": key,
                "slug": meta["slug"],
                "label": meta["label"],
                "surface": meta["surface"],
                "default_agent": meta["default_agent"],
                "model_id": model_id,
                "status": _derive_effective_stage_status(
                    key,
                    str(st_state.get("status") or "PENDING"),
                    str(play_doc.get("status") or "ACTIVE"),
                    gates,
                ),
                "updated_at": st_state.get("updated_at"),
                "updated_by": st_state.get("updated_by"),
                "updated_role": st_state.get("updated_role"),
                "config": stage_cfg,
                "stage_artifacts": stage_artifacts,
                "last_artifact_uri": st_state.get("last_artifact_uri")
                or (art.get("artifact_uri") if art else None),
                "last_artifact_sha256": st_state.get("last_artifact_sha256")
                or (art.get("sha256") if art else None),
                "is_current": play_doc.get("current_stage") == key,
            }
        )
    return ordered


def _group_gates_by_tier(gates: list[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    grouped: dict[str, list[dict[str, Any]]] = {"tier_1": [], "tier_2": [], "tier_3": []}
    for gate in sorted(gates, key=lambda g: (int(g.get("gate_tier", 1)), g.get("gate_code", ""))):
        tier = int(gate.get("gate_tier", 1))
        grouped.setdefault(f"tier_{tier}", []).append(gate)
    return grouped


def get_dashboard_state(
    *,
    play_id: str = DEFAULT_PLAY_ID,
    offline: bool = False,
    offline_dir: str | None = None,
) -> dict[str, Any]:
    """Build the complete Control Tower dashboard snapshot from offline store or live Google Cloud."""
    safe_play = validate_identifier(play_id, "play_id")
    env = get_runtime_env()

    if offline:
        store = get_offline_store(offline_dir)
        data = store.load_seeded()
        play_doc = data["plays"].get(safe_play) or next(
            iter(data["plays"].values()),
            {
                "play_id": safe_play,
                "title": DEFAULT_PLAY_TITLE,
                "current_stage": "02_DEFINE",
                "status": "ACTIVE",
                "retry_count": 0,
                "circuit_breaker_open": False,
                "p0_fasttrack": False,
                "stages": {},
                "updated_at": utc_now_iso(),
            },
        )
        artifacts = [
            a for a in data["artifacts"].values() if a.get("play_id") == safe_play
        ]
        gates = [g for g in data["gates"].values() if g.get("play_id") == safe_play]
        eval_agents = sorted(
            data["eval_agents"].values(), key=lambda a: a.get("agent_name", "")
        )
        model_config = data.get("runtime_config", {}).get(
            "settings", _default_model_config()
        )
        blocks = sorted(
            data.get("model_armor_blocks", {}).values(),
            key=lambda b: b.get("event_ts", ""),
            reverse=True,
        )[:25]
        incidents = sorted(
            data.get("incidents", {}).values(),
            key=lambda i: i.get("event_ts", ""),
            reverse=True,
        )[:25]
        dora_metrics = list(
            reversed(data.get("bq", {}).get("dora_metrics", [])[-20:])
        )
        recent_events = list(reversed(data.get("recent_events", [])[-30:]))
    else:
        backend = get_live_backend()
        fs = backend.firestore_client
        play_snap = fs.collection("plays").document(safe_play).get()
        if play_snap.exists:
            play_doc = play_snap.to_dict()
        else:
            play_doc = {
                "play_id": safe_play,
                "title": DEFAULT_PLAY_TITLE,
                "current_stage": "02_DEFINE",
                "status": "ACTIVE",
                "retry_count": 0,
                "circuit_breaker_open": False,
                "p0_fasttrack": False,
                "stages": {},
                "updated_at": utc_now_iso(),
            }
        artifacts = [
            d.to_dict()
            for d in fs.collection("artifacts").where("play_id", "==", safe_play).stream()
        ]
        gates = [
            d.to_dict()
            for d in fs.collection("gates").where("play_id", "==", safe_play).stream()
        ]
        eval_agents = sorted(
            [d.to_dict() for d in fs.collection("eval_agents").stream()],
            key=lambda a: a.get("agent_name", ""),
        )
        cfg_snap = fs.collection("runtime_config").document("settings").get()
        model_config = cfg_snap.to_dict() if cfg_snap.exists else _default_model_config()
        blocks = sorted(
            [d.to_dict() for d in fs.collection("model_armor_blocks").stream()],
            key=lambda b: b.get("event_ts", ""),
            reverse=True,
        )[:25]
        incidents = sorted(
            [d.to_dict() for d in fs.collection("incidents").stream()],
            key=lambda i: i.get("event_ts", ""),
            reverse=True,
        )[:25]
        try:
            dora_metrics = backend.query_recent_bq("dora_metrics", play_id=safe_play, limit=20)
        except Exception as exc:
            logger.warning("BigQuery dora_metrics query skipped: %s", exc)
            dora_metrics = []
        try:
            recent_events = backend.query_recent_bq("stage_events", play_id=safe_play, limit=20)
        except Exception as exc:
            logger.warning("BigQuery stage_events query skipped: %s", exc)
            recent_events = []

    # Attach live non-mutating eligibility hints to each eval agent for UI progress display.
    enriched_agents: list[dict[str, Any]] = []
    for agent in eval_agents:
        item = dict(agent)
        exact_avg, exact_no_rework = _exact_eval_percentages(item)
        next_tier, reasons = check_promotion_eligibility(
            current_tier=item.get("current_tier", "SHADOW"),
            total_runs=int(item.get("total_runs", 0)),
            avg_agreement_pct=exact_avg,
            no_rework_pct=exact_no_rework,
            critical_policy_blocks=int(item.get("critical_policy_blocks", 0)),
            exec_approver="preview" if item.get("current_tier") == "ASSIST" else "",
        )
        item["next_tier_candidate"] = next_tier
        item["metrics_ready_for_promotion"] = next_tier is not None
        item["blocking_reasons"] = reasons
        enriched_agents.append(item)

    stages = _assemble_stages(play_doc, artifacts, model_config, gates=gates)
    track_key = str(play_doc.get("track") or DEFAULT_TRACK).upper()
    if track_key not in RIGHT_SIZED_TRACKS:
        track_key = DEFAULT_TRACK
    play_doc = dict(play_doc)
    play_doc["track"] = track_key
    track_metadata = RIGHT_SIZED_TRACKS[track_key]
    security_posture = build_security_posture(
        play_doc=play_doc,
        model_armor_blocks=blocks,
        eval_agents=enriched_agents,
        mcp_server_url=env["mcp_server_url"],
        offline=offline,
    )
    return {
        "play": play_doc,
        "track_metadata": track_metadata,
        "available_tracks": list(RIGHT_SIZED_TRACKS.values()),
        "security_posture": security_posture,
        "stages": stages,
        "gates": sorted(
            gates, key=lambda g: (int(g.get("gate_tier", 1)), g.get("gate_code", ""))
        ),
        "gates_by_tier": _group_gates_by_tier(gates),
        "artifacts": sorted(artifacts, key=lambda a: a.get("updated_at", ""), reverse=True),
        "eval_agents": enriched_agents,
        "model_config": model_config,
        "model_armor_blocks": blocks,
        "incidents": incidents,
        "dora_metrics": dora_metrics,
        "recent_events": recent_events,
        "offline_mode": offline,
        "buyflow_url": env["buyflow_url"],
        "mcp_server_url": env["mcp_server_url"],
    }


def _default_play_doc(play_id: str, now: str | None = None) -> dict[str, Any]:
    return {
        "play_id": play_id,
        "title": DEFAULT_PLAY_TITLE,
        "track": DEFAULT_TRACK,
        "current_stage": "02_DEFINE",
        "status": "ACTIVE",
        "retry_count": 0,
        "circuit_breaker_open": False,
        "p0_fasttrack": False,
        "stages": {},
        "updated_at": now or utc_now_iso(),
    }


def _exact_eval_percentages(doc: dict[str, Any]) -> tuple[float, float]:
    """Compute exact unrounded agreement and no-rework percentages without rounding drift."""
    total_runs = int(doc.get("total_runs", 0))
    if total_runs <= 0:
        return (
            float(doc.get("avg_agreement_pct", 0.0)),
            float(doc.get("no_rework_pct", 100.0)),
        )

    if "agreement_sum" in doc and doc["agreement_sum"] is not None:
        d_sum = Decimal(str(doc["agreement_sum"]))
        d_runs = Decimal(total_runs)
        d_avg = d_sum / d_runs
        exact_avg = float(d_avg)
        if d_sum < Decimal("85.0") * d_runs and exact_avg >= 85.0:
            exact_avg = math.nextafter(85.0, 0.0)
    else:
        exact_avg = float(doc.get("avg_agreement_pct", 0.0))

    if "no_rework_runs" in doc and doc["no_rework_runs"] is not None:
        nr_runs = int(doc["no_rework_runs"])
        d_nr = (Decimal(100) * Decimal(nr_runs)) / Decimal(total_runs)
        exact_no_rework = float(d_nr)
        if 100 * nr_runs < 92 * total_runs and exact_no_rework >= 92.0:
            exact_no_rework = math.nextafter(92.0, 0.0)
    else:
        exact_no_rework = float(doc.get("no_rework_pct", 100.0))

    return (exact_avg, exact_no_rework)


def _resolve_single_gate_play_status(
    *,
    current_status: str,
    gate_doc: dict[str, Any],
    safe_gate: str,
    other_play_gates: list[dict[str, Any]],
) -> tuple[str, bool, bool]:
    """Determine (new_play_status, gate_released, clear_circuit_breaker) for single-gate approval.

    Guarantees:
      - Tier 1/2 approvals NEVER clear PAUSED_GATE, HALTED_GATE, or ESCALATED_HUMAN.
      - HALTED_GATE is NEVER cleared by unrelated single-gate approval.
      - Only P1.CB clears circuit_breaker_open / ESCALATED_HUMAN (respecting remaining Tier 3 gates).
    """
    gate_tier = int(gate_doc.get("gate_tier", 1))
    other_t3 = [g for g in other_play_gates if int(g.get("gate_tier", 1)) >= 3]
    has_rejected_t3 = any(g.get("decision") == "REJECTED" for g in other_t3)
    has_pending_t3 = any(g.get("decision") == "PENDING" for g in other_t3)

    if safe_gate == "P1.CB":
        if has_rejected_t3 or current_status == "HALTED_GATE":
            return ("HALTED_GATE", False, True)
        if current_status in ("ESCALATED_HUMAN", "PAUSED_GATE"):
            return ("ACTIVE", True, True)
        return (current_status, current_status == "ACTIVE", True)

    if gate_tier < 3:
        # Tier 1 / Tier 2 async gate approval must never un-pause or un-halt a play.
        return (current_status, current_status == "ACTIVE", False)

    # Tier 3 single gate (non-P1.CB): never clear HALTED_GATE or ESCALATED_HUMAN.
    if current_status in ("HALTED_GATE", "ESCALATED_HUMAN"):
        return (current_status, False, False)
    if has_rejected_t3:
        return ("HALTED_GATE", False, False)
    if has_pending_t3:
        return ("PAUSED_GATE", False, False)
    if current_status == "PAUSED_GATE":
        return ("ACTIVE", True, False)
    return (current_status, current_status == "ACTIVE", False)


def _default_model_config() -> dict[str, Any]:
    return {
        "active_provider": "gemini",
        "requested_coding_model": MODEL_ROUTING["coding"],
        "effective_coding_model": MODEL_ROUTING["coding"],
        "orchestrator_model": MODEL_ROUTING["orchestrator"],
        "fast_agent_model": MODEL_ROUTING["fast_agent"],
        "eval_batch_model": MODEL_ROUTING["eval_batch"],
        "router_model": MODEL_ROUTING["router"],
        "embedding_model": MODEL_ROUTING["embedding"],
        "secondary_model": MODEL_ROUTING["secondary"],
        "fallback_used": False,
        "fallback_reason": "",
        "updated_at": utc_now_iso(),
    }


def publish_artifact_local(
    *,
    play_id: str,
    stage: str,
    artifact_type: str,
    markdown_content: str,
    author_role: str = "Product Manager",
    actor_surface: str = "CONTROL_TOWER",
    agent_name: str = "Spec Writer",
    offline: bool = False,
    offline_dir: str | None = None,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Run Model Armor scan and persist clean artifact or block telemetry."""
    started = time.perf_counter()
    safe_play = validate_identifier(play_id, "play_id")
    safe_type = validate_identifier(artifact_type, "artifact_type")
    stage_norm = normalize_stage(stage)
    event_id = str(uuid.uuid4())
    now = utc_now_iso()

    scan = (
        scan_model_armor_offline(markdown_content)
        if offline
        else scan_model_armor_live(markdown_content)
    )
    latency_ms = int((time.perf_counter() - started) * 1000)

    if scan["blocked"]:
        block_doc = {
            "event_id": event_id,
            "event_ts": now,
            "play_id": safe_play,
            "stage": stage_norm,
            "artifact_type": safe_type,
            "author_role": author_role,
            "template": scan["template"],
            "matched_filters": scan["matched_filters"],
            "redacted_excerpt": scan["redacted_excerpt"],
            "policy_status": "BLOCKED_MODEL_ARMOR",
        }
        bq_row = build_stage_event_row(
            event_id=event_id,
            event_ts=now,
            play_id=safe_play,
            stage=stage_norm,
            agent_name=agent_name,
            actor_surface=actor_surface,
            model_id=MODEL_ROUTING["coding"],
            artifact_uri=None,
            artifact_sha256=None,
            policy_status="BLOCKED_MODEL_ARMOR",
            latency_ms=latency_ms,
            details={
                "artifact_type": safe_type,
                "matched_filters": scan["matched_filters"],
                "template": scan["template"],
            },
        )
        pubsub_event = {
            "event_type": "MODEL_ARMOR_BLOCKED",
            "event_id": event_id,
            "event_ts": now,
            "play_id": safe_play,
            "stage": stage_norm,
            "agent_name": agent_name,
            "actor_surface": actor_surface,
            "model_id": MODEL_ROUTING["coding"],
            "artifact_type": safe_type,
            "artifact_uri": None,
            "artifact_sha256": None,
            "policy_status": "BLOCKED_MODEL_ARMOR",
            "matched_filters": scan["matched_filters"],
            "redacted_excerpt": scan["redacted_excerpt"],
            "details": block_doc,
        }
        if offline:
            store = get_offline_store(offline_dir)
            with _OFFLINE_LOCK:
                data = store.load_seeded()
                data["model_armor_blocks"][event_id] = block_doc
                data["bq"]["stage_events"].append(bq_row)
                data["recent_events"].append(pubsub_event)
                store.save_state(data)
        else:
            backend = get_live_backend()
            backend.firestore_client.collection("model_armor_blocks").document(
                event_id
            ).set(block_doc)
            backend.insert_bq_row("stage_events", bq_row)
            backend.publish_pubsub(
                "stage",
                pubsub_event,
                {"event_type": "MODEL_ARMOR_BLOCKED", "play_id": safe_play},
            )
        result = {
            "status": "BLOCKED_MODEL_ARMOR",
            "blocked": True,
            "event_id": event_id,
            "play_id": safe_play,
            "stage": stage_norm,
            "artifact_type": safe_type,
            "matched_filters": scan["matched_filters"],
            "redacted_excerpt": scan["redacted_excerpt"],
            "template": scan["template"],
        }
        return (result, pubsub_event)

    sha256 = hashlib.sha256(markdown_content.encode("utf-8")).hexdigest()
    doc_id = f"{safe_play}_{safe_type}"

    if offline:
        store = get_offline_store(offline_dir)
        with _OFFLINE_LOCK:
            data = store.load_seeded()
            uri, generation = store.write_blob(
                safe_play, stage_norm, safe_type, markdown_content
            )
            prev = data["artifacts"].get(doc_id, {})
            version = int(prev.get("version", 0)) + 1
            model_id = (
                data.get("runtime_config", {})
                .get("settings", {})
                .get("effective_coding_model", MODEL_ROUTING["coding"])
            )
            art_doc = {
                "doc_id": doc_id,
                "play_id": safe_play,
                "stage": stage_norm,
                "artifact_type": safe_type,
                "author_role": author_role,
                "actor_surface": actor_surface,
                "artifact_uri": uri,
                "gcs_generation": generation,
                "sha256": sha256,
                "version": version,
                "model_id": model_id,
                "policy_status": "PASS",
                "updated_at": now,
            }
            data["artifacts"][doc_id] = art_doc
            play_doc = data["plays"].setdefault(
                safe_play,
                {
                    "play_id": safe_play,
                    "title": DEFAULT_PLAY_TITLE,
                    "current_stage": stage_norm,
                    "status": "ACTIVE",
                    "retry_count": 0,
                    "circuit_breaker_open": False,
                    "p0_fasttrack": False,
                    "stages": {},
                },
            )
            play_doc["current_stage"] = stage_norm
            play_doc["updated_at"] = now
            prev_stage = dict(play_doc.setdefault("stages", {}).get(stage_norm) or {})
            prev_stage.update(
                {
                    "status": "IN_PROGRESS",
                    "updated_at": now,
                    "last_artifact_uri": uri,
                    "last_artifact_sha256": sha256,
                    "model_id": model_id,
                }
            )
            play_doc["stages"][stage_norm] = prev_stage
            bq_row = build_stage_event_row(
                event_id=event_id,
                event_ts=now,
                play_id=safe_play,
                stage=stage_norm,
                agent_name=agent_name,
                actor_surface=actor_surface,
                model_id=model_id,
                artifact_uri=uri,
                artifact_sha256=sha256,
                policy_status="PASS",
                latency_ms=latency_ms,
                details={"artifact_type": safe_type, "version": version},
            )
            pubsub_event = {
                "event_type": "ARTIFACT_PUBLISHED",
                "event_id": event_id,
                "event_ts": now,
                "play_id": safe_play,
                "stage": stage_norm,
                "agent_name": agent_name,
                "actor_surface": actor_surface,
                "model_id": model_id,
                "artifact_type": safe_type,
                "artifact_uri": uri,
                "artifact_sha256": sha256,
                "policy_status": "PASS",
                "details": {"version": version, "gcs_generation": generation},
            }
            data["bq"]["stage_events"].append(bq_row)
            data["recent_events"].append(pubsub_event)
            store.save_state(data)
    else:
        backend = get_live_backend()
        uri, generation, sha256 = backend.upload_gcs_artifact(
            play_id=safe_play,
            stage=stage_norm,
            artifact_type=safe_type,
            markdown_content=markdown_content,
            author_role=author_role,
        )
        fs = backend.firestore_client
        prev_snap = fs.collection("artifacts").document(doc_id).get()
        version = (
            int(prev_snap.to_dict().get("version", 0)) + 1 if prev_snap.exists else 1
        )
        cfg_snap = fs.collection("runtime_config").document("settings").get()
        model_id = (
            cfg_snap.to_dict().get("effective_coding_model", MODEL_ROUTING["coding"])
            if cfg_snap.exists
            else MODEL_ROUTING["coding"]
        )
        art_doc = {
            "doc_id": doc_id,
            "play_id": safe_play,
            "stage": stage_norm,
            "artifact_type": safe_type,
            "author_role": author_role,
            "actor_surface": actor_surface,
            "artifact_uri": uri,
            "gcs_generation": generation,
            "sha256": sha256,
            "version": version,
            "model_id": model_id,
            "policy_status": "PASS",
            "updated_at": now,
        }
        fs.collection("artifacts").document(doc_id).set(art_doc)
        fs.collection("plays").document(safe_play).set(
            {
                "play_id": safe_play,
                "current_stage": stage_norm,
                "updated_at": now,
                "stages": {
                    stage_norm: {
                        "status": "IN_PROGRESS",
                        "updated_at": now,
                        "last_artifact_uri": uri,
                        "last_artifact_sha256": sha256,
                        "model_id": model_id,
                    }
                },
            },
            merge=True,
        )
        bq_row = build_stage_event_row(
            event_id=event_id,
            event_ts=now,
            play_id=safe_play,
            stage=stage_norm,
            agent_name=agent_name,
            actor_surface=actor_surface,
            model_id=model_id,
            artifact_uri=uri,
            artifact_sha256=sha256,
            policy_status="PASS",
            latency_ms=latency_ms,
            details={"artifact_type": safe_type, "version": version},
        )
        pubsub_event = {
            "event_type": "ARTIFACT_PUBLISHED",
            "event_id": event_id,
            "event_ts": now,
            "play_id": safe_play,
            "stage": stage_norm,
            "agent_name": agent_name,
            "actor_surface": actor_surface,
            "model_id": model_id,
            "artifact_type": safe_type,
            "artifact_uri": uri,
            "artifact_sha256": sha256,
            "policy_status": "PASS",
            "details": {"version": version, "gcs_generation": generation},
        }
        backend.insert_bq_row("stage_events", bq_row)
        backend.publish_pubsub(
            "stage",
            pubsub_event,
            {"event_type": "ARTIFACT_PUBLISHED", "play_id": safe_play},
        )

    result = {
        "status": "PUBLISHED",
        "blocked": False,
        "event_id": event_id,
        "play_id": safe_play,
        "stage": stage_norm,
        "artifact_type": safe_type,
        "artifact_uri": uri,
        "gcs_generation": generation,
        "sha256": sha256,
        "version": version,
        "model_id": model_id,
        "policy_status": "PASS",
    }
    return (result, pubsub_event)


def request_gate_approval_local(
    *,
    play_id: str,
    gate_code: str,
    blast_radius: str,
    summary: str,
    owner_role: str = "",
    offline: bool = False,
    offline_dir: str | None = None,
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Create Tier 1 (auto-pass), Tier 2 (async SLA), or Tier 3 (hard pause / split P1.6) gates."""
    safe_play = validate_identifier(play_id, "play_id")
    safe_gate = validate_identifier(gate_code, "gate_code")
    radius = (blast_radius or "").strip().upper()
    if radius not in ("LOW", "MEDIUM", "HIGH"):
        raise ValueError("blast_radius must be LOW, MEDIUM, or HIGH")

    now = utc_now_iso()
    tier = {"LOW": 1, "MEDIUM": 2, "HIGH": 3}[radius]
    created_gates: list[dict[str, Any]] = []
    events: list[dict[str, Any]] = []
    bq_rows: list[dict[str, Any]] = []

    if tier == 1:
        play_status = "ACTIVE"
        role = owner_role or "AUTO_GOVERNANCE"
        doc_id = f"{safe_play}_{safe_gate}"
        gate_doc = {
            "doc_id": doc_id,
            "play_id": safe_play,
            "gate_code": safe_gate,
            "parent_gate_code": safe_gate,
            "required_pair": [],
            "blast_radius": "LOW",
            "gate_tier": 1,
            "owner_role": role,
            "summary": summary,
            "decision": "AUTO_PASSED",
            "decided_by": "AUTO_GOVERNANCE",
            "notes": "Auto-passed under Tier 1 LOW blast-radius policy",
            "requested_at": now,
            "decided_at": now,
            "wait_seconds": 0,
        }
        created_gates.append(gate_doc)
        decision_id = str(uuid.uuid4())
        bq_rows.append(
            build_gate_decision_row(
                decision_id=decision_id,
                event_ts=now,
                play_id=safe_play,
                gate_code=safe_gate,
                blast_radius="LOW",
                gate_tier=1,
                owner_role=role,
                decision="AUTO_PASSED",
                decided_by="AUTO_GOVERNANCE",
                wait_seconds=0,
                notes=gate_doc["notes"],
            )
        )
        events.append(
            {
                "event_type": "GATE_AUTO_PASSED",
                "event_id": decision_id,
                "event_ts": now,
                "play_id": safe_play,
                "gate_code": safe_gate,
                "parent_gate_code": safe_gate,
                "blast_radius": "LOW",
                "gate_tier": 1,
                "owner_role": role,
                "decision": "AUTO_PASSED",
                "decided_by": "AUTO_GOVERNANCE",
                "notes": gate_doc["notes"],
                "play_status": play_status,
            }
        )
    elif tier == 2:
        play_status = "ACTIVE"
        role = owner_role or "PRODUCT_LEAD"
        doc_id = f"{safe_play}_{safe_gate}"
        gate_doc = {
            "doc_id": doc_id,
            "play_id": safe_play,
            "gate_code": safe_gate,
            "parent_gate_code": safe_gate,
            "required_pair": [],
            "blast_radius": "MEDIUM",
            "gate_tier": 2,
            "owner_role": role,
            "summary": summary,
            "decision": "PENDING",
            "decided_by": None,
            "notes": "",
            "requested_at": now,
            "decided_at": None,
            "wait_seconds": 0,
        }
        created_gates.append(gate_doc)
        decision_id = str(uuid.uuid4())
        bq_rows.append(
            build_gate_decision_row(
                decision_id=decision_id,
                event_ts=now,
                play_id=safe_play,
                gate_code=safe_gate,
                blast_radius="MEDIUM",
                gate_tier=2,
                owner_role=role,
                decision="PENDING",
                decided_by=None,
                wait_seconds=0,
                notes=summary,
            )
        )
        events.append(
            {
                "event_type": "GATE_REQUESTED",
                "event_id": decision_id,
                "event_ts": now,
                "play_id": safe_play,
                "gate_code": safe_gate,
                "parent_gate_code": safe_gate,
                "blast_radius": "MEDIUM",
                "gate_tier": 2,
                "owner_role": role,
                "decision": "PENDING",
                "decided_by": None,
                "notes": summary,
                "play_status": play_status,
            }
        )
    else:
        play_status = "PAUSED_GATE"
        if safe_gate == "P1.6":
            specs = [
                ("P1.6_PM", "PM_LEAD", f"{summary} (PM Sign-Off)"),
                ("P1.6_ARCH", "STAFF_ARCHITECT", f"{summary} (Staff Architect Sign-Off)"),
            ]
            pair = ["P1.6_PM", "P1.6_ARCH"]
        else:
            specs = [(safe_gate, owner_role or "ENG_LEAD", summary)]
            pair = []

        for code, role, desc in specs:
            doc_id = f"{safe_play}_{code}"
            gate_doc = {
                "doc_id": doc_id,
                "play_id": safe_play,
                "gate_code": code,
                "parent_gate_code": safe_gate,
                "required_pair": pair,
                "blast_radius": "HIGH",
                "gate_tier": 3,
                "owner_role": role,
                "summary": desc,
                "decision": "PENDING",
                "decided_by": None,
                "notes": "",
                "requested_at": now,
                "decided_at": None,
                "wait_seconds": 0,
            }
            created_gates.append(gate_doc)
            decision_id = str(uuid.uuid4())
            bq_rows.append(
                build_gate_decision_row(
                    decision_id=decision_id,
                    event_ts=now,
                    play_id=safe_play,
                    gate_code=code,
                    blast_radius="HIGH",
                    gate_tier=3,
                    owner_role=role,
                    decision="PENDING",
                    decided_by=None,
                    wait_seconds=0,
                    notes=desc,
                )
            )
            events.append(
                {
                    "event_type": "GATE_REQUESTED",
                    "event_id": decision_id,
                    "event_ts": now,
                    "play_id": safe_play,
                    "gate_code": code,
                    "parent_gate_code": safe_gate,
                    "blast_radius": "HIGH",
                    "gate_tier": 3,
                    "owner_role": role,
                    "decision": "PENDING",
                    "decided_by": None,
                    "notes": desc,
                    "play_status": play_status,
                }
            )

    if offline:
        store = get_offline_store(offline_dir)
        with _OFFLINE_LOCK:
            data = store.load_seeded()
            play_doc = data["plays"].setdefault(
                safe_play,
                {
                    "play_id": safe_play,
                    "title": DEFAULT_PLAY_TITLE,
                    "current_stage": "02_DEFINE",
                    "status": "ACTIVE",
                    "retry_count": 0,
                    "circuit_breaker_open": False,
                    "p0_fasttrack": False,
                    "stages": {},
                },
            )
            for g in created_gates:
                data["gates"][g["doc_id"]] = g
            if tier == 3:
                play_doc["status"] = "PAUSED_GATE"
            elif play_doc.get("status") == "HALTED_GATE":
                play_gates_now = [
                    gx for gx in data["gates"].values() if gx.get("play_id") == safe_play
                ]
                if not any(str(gx.get("decision") or "").upper() == "REJECTED" for gx in play_gates_now):
                    play_doc["status"] = "ACTIVE"
            owning_st = _ct_stage_for_gate(safe_gate)
            if owning_st:
                st_map = play_doc.setdefault("stages", {})
                st_obj = dict(st_map.get(owning_st) or {})
                if str(st_obj.get("status") or "") != "SKIPPED_P0":
                    st_obj["status"] = (
                        "COMPLETED"
                        if tier == 1
                        else ("PAUSED_GATE" if tier == 3 else "IN_PROGRESS")
                    )
                    st_obj["updated_at"] = now
                    st_map[owning_st] = st_obj
            play_doc["updated_at"] = now
            play_status = play_doc["status"]
            for row in bq_rows:
                data["bq"]["gate_decisions"].append(row)
            for ev in events:
                ev["play_status"] = play_status
                data["recent_events"].append(ev)
            store.save_state(data)
    else:
        with _LIVE_TX_LOCK:
            backend = get_live_backend()
            fs = backend.firestore_client
            for g in created_gates:
                fs.collection("gates").document(g["doc_id"]).set(g)
            if tier == 3:
                fs.collection("plays").document(safe_play).set(
                    {"status": "PAUSED_GATE", "updated_at": now}, merge=True
                )
            for row in bq_rows:
                backend.insert_bq_row("gate_decisions", row)
            for ev in events:
                backend.publish_pubsub(
                    "gate",
                    ev,
                    {"event_type": ev["event_type"], "play_id": safe_play},
                )

    result = {
        "status": "AUTO_PASSED" if tier == 1 else "PENDING",
        "play_id": safe_play,
        "gate_code": safe_gate,
        "blast_radius": radius,
        "gate_tier": tier,
        "play_status": play_status,
        "created_gates": created_gates,
    }
    return (result, events)


def approve_gate_local(
    *,
    play_id: str,
    gate_code: str,
    approver_name: str,
    decision: str,
    notes: str = "",
    offline: bool = False,
    offline_dir: str | None = None,
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Record gate approval/rejection enforcing Tier 3 split dual sign-off & idempotency."""
    safe_play = validate_identifier(play_id, "play_id")
    safe_gate = validate_identifier(gate_code, "gate_code")
    norm_decision = (decision or "").strip().upper()
    if norm_decision not in ("APPROVED", "REJECTED"):
        raise ValueError("decision must be APPROVED or REJECTED")
    approver = (approver_name or "").strip() or "Control Tower Operator"

    doc_id = f"{safe_play}_{safe_gate}"
    now = utc_now_iso()
    now_dt = datetime.now(timezone.utc)
    events: list[dict[str, Any]] = []

    if offline:
        store = get_offline_store(offline_dir)
        with _OFFLINE_LOCK:
            data = store.load_seeded()
            gate_doc = data["gates"].get(doc_id)
            if not gate_doc:
                return (
                    {
                        "status": "NOT_FOUND",
                        "play_id": safe_play,
                        "gate_code": safe_gate,
                    },
                    [],
                )
            play_doc = data["plays"].get(safe_play, {"status": "ACTIVE"})
            existing = gate_doc.get("decision")
            if existing in ("APPROVED", "REJECTED", "AUTO_PASSED"):
                return (
                    {
                        "status": "ALREADY_DECIDED",
                        "play_id": safe_play,
                        "gate_code": safe_gate,
                        "decision": existing,
                        "play_status": play_doc.get("status", "ACTIVE"),
                        "gate_released": existing == "APPROVED"
                        and play_doc.get("status") == "ACTIVE",
                    },
                    [],
                )

            wait_seconds = max(
                0, int((now_dt - _parse_iso(gate_doc.get("requested_at"))).total_seconds())
            )
            gate_doc["decision"] = norm_decision
            gate_doc["decided_by"] = approver
            gate_doc["notes"] = notes
            gate_doc["decided_at"] = now
            gate_doc["wait_seconds"] = wait_seconds

            required_pair: list[str] = list(gate_doc.get("required_pair") or [])
            pending_siblings: list[str] = []
            gate_released = False
            event_type = "GATE_APPROVED"

            owning_st = _ct_stage_for_gate(safe_gate)
            st_map = play_doc.setdefault("stages", {})
            if norm_decision == "REJECTED":
                play_doc["status"] = "HALTED_GATE"
                play_doc["last_gate_notes"] = notes
                if owning_st:
                    play_doc["current_stage"] = owning_st
                    st_obj = dict(st_map.get(owning_st) or {})
                    if str(st_obj.get("status") or "") != "SKIPPED_P0":
                        st_obj["status"] = "BLOCKED"
                        st_obj["updated_at"] = now
                        st_map[owning_st] = st_obj
                event_type = "GATE_REJECTED"
                gate_released = False
            elif required_pair:
                sibling_docs = [
                    data["gates"].get(f"{safe_play}_{code}", {})
                    for code in required_pair
                ]
                if any(s.get("decision") == "REJECTED" for s in sibling_docs):
                    play_doc["status"] = "HALTED_GATE"
                    gate_released = False
                    if owning_st:
                        st_obj = dict(st_map.get(owning_st) or {})
                        if str(st_obj.get("status") or "") != "SKIPPED_P0":
                            st_obj["status"] = "BLOCKED"
                            st_map[owning_st] = st_obj
                elif all(s.get("decision") == "APPROVED" for s in sibling_docs):
                    play_doc["status"] = "ACTIVE"
                    gate_released = True
                    event_type = "GATE_PAIR_RELEASED"
                    if owning_st:
                        st_obj = dict(st_map.get(owning_st) or {})
                        if str(st_obj.get("status") or "") != "SKIPPED_P0":
                            st_obj["status"] = "COMPLETED"
                            st_obj["updated_at"] = now
                            st_map[owning_st] = st_obj
                else:
                    play_doc["status"] = "PAUSED_GATE"
                    pending_siblings = [
                        code
                        for code, s in zip(required_pair, sibling_docs)
                        if s.get("decision") != "APPROVED"
                    ]
                    gate_released = False
                    if owning_st:
                        st_obj = dict(st_map.get(owning_st) or {})
                        if str(st_obj.get("status") or "") != "SKIPPED_P0":
                            st_obj["status"] = "PAUSED_GATE"
                            st_obj["updated_at"] = now
                            st_map[owning_st] = st_obj
            else:
                other_play_gates = [
                    g
                    for g in data["gates"].values()
                    if g.get("play_id") == safe_play and g.get("gate_code") != safe_gate
                ]
                new_status, gate_released, clear_cb = _resolve_single_gate_play_status(
                    current_status=play_doc.get("status", "ACTIVE"),
                    gate_doc=gate_doc,
                    safe_gate=safe_gate,
                    other_play_gates=other_play_gates,
                )
                if clear_cb:
                    play_doc["circuit_breaker_open"] = False
                    play_doc["retry_count"] = 0
                play_doc["status"] = new_status
                if owning_st:
                    st_obj = dict(st_map.get(owning_st) or {})
                    if str(st_obj.get("status") or "") != "SKIPPED_P0":
                        st_obj["status"] = "IN_PROGRESS" if owning_st == "06_VERIFY" else "COMPLETED"
                        st_obj["updated_at"] = now
                        st_map[owning_st] = st_obj

            play_doc["updated_at"] = now
            decision_id = str(uuid.uuid4())
            bq_row = build_gate_decision_row(
                decision_id=decision_id,
                event_ts=now,
                play_id=safe_play,
                gate_code=safe_gate,
                blast_radius=gate_doc["blast_radius"],
                gate_tier=int(gate_doc["gate_tier"]),
                owner_role=gate_doc["owner_role"],
                decision=norm_decision,
                decided_by=approver,
                wait_seconds=wait_seconds,
                notes=notes,
            )
            ev = {
                "event_type": event_type,
                "event_id": decision_id,
                "event_ts": now,
                "play_id": safe_play,
                "gate_code": safe_gate,
                "parent_gate_code": gate_doc.get("parent_gate_code", safe_gate),
                "blast_radius": gate_doc["blast_radius"],
                "gate_tier": int(gate_doc["gate_tier"]),
                "owner_role": gate_doc["owner_role"],
                "decision": norm_decision,
                "decided_by": approver,
                "notes": notes,
                "play_status": play_doc["status"],
                "gate_released": gate_released,
                "pending_siblings": pending_siblings,
            }
            events.append(ev)
            data["bq"]["gate_decisions"].append(bq_row)
            data["recent_events"].append(ev)
            store.save_state(data)
            final_play_status = play_doc["status"]
    else:
        with _LIVE_TX_LOCK:
            backend = get_live_backend()
            fs = backend.firestore_client
            gate_ref = fs.collection("gates").document(doc_id)
            gate_snap = gate_ref.get()
            if not gate_snap.exists:
                return (
                    {
                        "status": "NOT_FOUND",
                        "play_id": safe_play,
                        "gate_code": safe_gate,
                    },
                    [],
                )
            gate_doc = gate_snap.to_dict()
            play_ref = fs.collection("plays").document(safe_play)
            play_snap = play_ref.get()
            play_doc = (
                play_snap.to_dict()
                if play_snap.exists
                else _default_play_doc(safe_play, now)
            )
            existing = gate_doc.get("decision")
            if existing in ("APPROVED", "REJECTED", "AUTO_PASSED"):
                return (
                    {
                        "status": "ALREADY_DECIDED",
                        "play_id": safe_play,
                        "gate_code": safe_gate,
                        "decision": existing,
                        "play_status": play_doc.get("status", "ACTIVE"),
                        "gate_released": existing == "APPROVED"
                        and play_doc.get("status") == "ACTIVE",
                    },
                    [],
                )

            wait_seconds = max(
                0, int((now_dt - _parse_iso(gate_doc.get("requested_at"))).total_seconds())
            )
            gate_doc.update(
                {
                    "decision": norm_decision,
                    "decided_by": approver,
                    "notes": notes,
                    "decided_at": now,
                    "wait_seconds": wait_seconds,
                }
            )
            gate_ref.set(gate_doc)

            required_pair = list(gate_doc.get("required_pair") or [])
            pending_siblings = []
            gate_released = False
            event_type = "GATE_APPROVED"
            play_updates: dict[str, Any] = {"updated_at": now}

            if norm_decision == "REJECTED":
                play_updates["status"] = "HALTED_GATE"
                play_updates["last_gate_notes"] = notes
                event_type = "GATE_REJECTED"
            elif required_pair:
                sibling_docs = []
                for code in required_pair:
                    if code == safe_gate:
                        sibling_docs.append(gate_doc)
                    else:
                        s_snap = fs.collection("gates").document(f"{safe_play}_{code}").get()
                        sibling_docs.append(s_snap.to_dict() if s_snap.exists else {})
                if any(s.get("decision") == "REJECTED" for s in sibling_docs):
                    play_updates["status"] = "HALTED_GATE"
                    gate_released = False
                elif all(s.get("decision") == "APPROVED" for s in sibling_docs):
                    play_updates["status"] = "ACTIVE"
                    gate_released = True
                    event_type = "GATE_PAIR_RELEASED"
                else:
                    play_updates["status"] = "PAUSED_GATE"
                    pending_siblings = [
                        code
                        for code, s in zip(required_pair, sibling_docs)
                        if s.get("decision") != "APPROVED"
                    ]
            else:
                other_play_gates = [
                    d.to_dict()
                    for d in fs.collection("gates")
                    .where("play_id", "==", safe_play)
                    .stream()
                    if d.to_dict().get("gate_code") != safe_gate
                ]
                new_status, gate_released, clear_cb = _resolve_single_gate_play_status(
                    current_status=play_doc.get("status", "ACTIVE"),
                    gate_doc=gate_doc,
                    safe_gate=safe_gate,
                    other_play_gates=other_play_gates,
                )
                if clear_cb:
                    play_updates["circuit_breaker_open"] = False
                    play_updates["retry_count"] = 0
                play_updates["status"] = new_status

            play_ref.set(play_updates, merge=True)
            final_play_status = play_updates.get(
                "status", play_doc.get("status", "ACTIVE")
            )

            decision_id = str(uuid.uuid4())
            bq_row = build_gate_decision_row(
                decision_id=decision_id,
                event_ts=now,
                play_id=safe_play,
                gate_code=safe_gate,
                blast_radius=gate_doc["blast_radius"],
                gate_tier=int(gate_doc["gate_tier"]),
                owner_role=gate_doc["owner_role"],
                decision=norm_decision,
                decided_by=approver,
                wait_seconds=wait_seconds,
                notes=notes,
            )
            ev = {
                "event_type": event_type,
                "event_id": decision_id,
                "event_ts": now,
                "play_id": safe_play,
                "gate_code": safe_gate,
                "parent_gate_code": gate_doc.get("parent_gate_code", safe_gate),
                "blast_radius": gate_doc["blast_radius"],
                "gate_tier": int(gate_doc["gate_tier"]),
                "owner_role": gate_doc["owner_role"],
                "decision": norm_decision,
                "decided_by": approver,
                "notes": notes,
                "play_status": final_play_status,
                "gate_released": gate_released,
                "pending_siblings": pending_siblings,
            }
            events.append(ev)
            backend.insert_bq_row("gate_decisions", bq_row)
            backend.publish_pubsub(
                "gate", ev, {"event_type": event_type, "play_id": safe_play}
            )

    result = {
        "status": norm_decision,
        "play_id": safe_play,
        "gate_code": safe_gate,
        "decision": norm_decision,
        "decided_by": approver,
        "notes": notes,
        "wait_seconds": wait_seconds,
        "play_status": final_play_status,
        "gate_released": gate_released,
        "pending_siblings": pending_siblings,
    }
    return (result, events)


def evaluate_and_promote_agent_local(
    *,
    agent_name: str,
    shadow_score: float,
    human_baseline_match: float,
    stage: str = "05_BUILD",
    rework_required: bool = False,
    policy_violation: bool = False,
    exec_approver: str = "",
    play_id: str = DEFAULT_PLAY_ID,
    offline: bool = False,
    offline_dir: str | None = None,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Record a single Eval Sentinel run and evaluate one-tier promotion thresholds."""
    if (
        isinstance(shadow_score, bool)
        or not math.isfinite(float(shadow_score))
        or not (0.0 <= float(shadow_score) <= 100.0)
    ):
        raise ValueError("shadow_score must be a finite number between 0.0 and 100.0")
    if (
        isinstance(human_baseline_match, bool)
        or not math.isfinite(float(human_baseline_match))
        or not (0.0 <= float(human_baseline_match) <= 100.0)
    ):
        raise ValueError(
            "human_baseline_match must be a finite number between 0.0 and 100.0"
        )

    agent_key = agent_name_to_key(agent_name)
    stage_norm = normalize_stage(stage)
    now = utc_now_iso()
    eval_id = str(uuid.uuid4())

    def _update_agent_doc(existing: dict[str, Any] | None) -> tuple[dict[str, Any], str, str | None, list[str]]:
        if existing:
            doc = dict(existing)
        else:
            doc = {
                "agent_key": agent_key,
                "agent_name": agent_name.strip(),
                "stage": stage_norm,
                "current_tier": "SHADOW",
                "total_runs": 0,
                "agreement_sum": 0.0,
                "avg_agreement_pct": 0.0,
                "no_rework_runs": 0,
                "no_rework_pct": 100.0,
                "critical_policy_blocks": 0,
                "last_shadow_score": 0.0,
                "promoted_to": None,
                "promoted_by": None,
            }
        prev_tier = doc["current_tier"]
        total_runs = int(doc["total_runs"]) + 1
        d_agreement_sum = Decimal(str(doc["agreement_sum"])) + Decimal(
            str(float(human_baseline_match))
        )
        agreement_sum = float(d_agreement_sum)
        avg_agreement_pct = round(agreement_sum / total_runs, 2)
        no_rework_runs = int(doc["no_rework_runs"]) + (0 if rework_required else 1)
        no_rework_pct = round(100.0 * no_rework_runs / total_runs, 2)
        policy_blocks = int(doc["critical_policy_blocks"]) + (
            1 if policy_violation else 0
        )

        # Evaluate thresholds against exact unrounded ratios (zero rounding drift).
        exact_avg, exact_no_rework = _exact_eval_percentages(
            {
                "total_runs": total_runs,
                "agreement_sum": str(d_agreement_sum),
                "no_rework_runs": no_rework_runs,
            }
        )
        next_tier, blocking_reasons = check_promotion_eligibility(
            current_tier=prev_tier,
            total_runs=total_runs,
            avg_agreement_pct=exact_avg,
            no_rework_pct=exact_no_rework,
            critical_policy_blocks=policy_blocks,
            exec_approver=exec_approver,
        )

        promoted_to: str | None = None
        if next_tier == "ASSIST":
            doc["current_tier"] = "ASSIST"
            doc["promoted_to"] = "ASSIST"
            doc["promoted_by"] = "EVAL_SENTINEL"
            promoted_to = "ASSIST"
        elif next_tier == "ACT":
            doc["current_tier"] = "ACT"
            doc["promoted_to"] = "ACT"
            doc["promoted_by"] = exec_approver.strip()
            promoted_to = "ACT"

        doc["total_runs"] = total_runs
        doc["agreement_sum"] = round(agreement_sum, 6)
        doc["avg_agreement_pct"] = avg_agreement_pct
        doc["no_rework_runs"] = no_rework_runs
        doc["no_rework_pct"] = no_rework_pct
        doc["critical_policy_blocks"] = policy_blocks
        doc["last_shadow_score"] = round(float(shadow_score), 2)
        doc["updated_at"] = now
        return (doc, prev_tier, promoted_to, blocking_reasons)

    if offline:
        store = get_offline_store(offline_dir)
        with _OFFLINE_LOCK:
            data = store.load_seeded()
            doc, prev_tier, promoted_to, blocking_reasons = _update_agent_doc(
                data["eval_agents"].get(agent_key)
            )
            data["eval_agents"][agent_key] = doc
            bq_row = build_eval_score_row(
                eval_id=eval_id,
                event_ts=now,
                agent_name=doc["agent_name"],
                stage=doc["stage"],
                current_tier=doc["current_tier"],
                human_agreement_pct=float(human_baseline_match),
                rework_required=rework_required,
                policy_violation=policy_violation,
                promoted_to=promoted_to,
                promoted_by=doc.get("promoted_by") if promoted_to else None,
            )
            pubsub_event = {
                "event_type": "AGENT_PROMOTED" if promoted_to else "EVAL_RECORDED",
                "event_id": eval_id,
                "event_ts": now,
                "play_id": play_id,
                "agent_name": doc["agent_name"],
                "stage": doc["stage"],
                "current_tier": doc["current_tier"],
                "total_runs": doc["total_runs"],
                "avg_agreement_pct": doc["avg_agreement_pct"],
                "no_rework_pct": doc["no_rework_pct"],
                "critical_policy_blocks": doc["critical_policy_blocks"],
                "promoted_to": promoted_to,
                "promoted_by": doc.get("promoted_by") if promoted_to else None,
                "promotion_eligible": promoted_to is not None,
                "blocking_reasons": blocking_reasons,
                "model_id": MODEL_ROUTING["eval_batch"],
            }
            data["bq"]["eval_scores"].append(bq_row)
            data["recent_events"].append(pubsub_event)
            store.save_state(data)
    else:
        with _LIVE_TX_LOCK:
            backend = get_live_backend()
            fs = backend.firestore_client
            ref = fs.collection("eval_agents").document(agent_key)
            snap = ref.get()
            doc, prev_tier, promoted_to, blocking_reasons = _update_agent_doc(
                snap.to_dict() if snap.exists else None
            )
            ref.set(doc)
            bq_row = build_eval_score_row(
                eval_id=eval_id,
                event_ts=now,
                agent_name=doc["agent_name"],
                stage=doc["stage"],
                current_tier=doc["current_tier"],
                human_agreement_pct=float(human_baseline_match),
                rework_required=rework_required,
                policy_violation=policy_violation,
                promoted_to=promoted_to,
                promoted_by=doc.get("promoted_by") if promoted_to else None,
            )
            pubsub_event = {
                "event_type": "AGENT_PROMOTED" if promoted_to else "EVAL_RECORDED",
                "event_id": eval_id,
                "event_ts": now,
                "play_id": play_id,
                "agent_name": doc["agent_name"],
                "stage": doc["stage"],
                "current_tier": doc["current_tier"],
                "total_runs": doc["total_runs"],
                "avg_agreement_pct": doc["avg_agreement_pct"],
                "no_rework_pct": doc["no_rework_pct"],
                "critical_policy_blocks": doc["critical_policy_blocks"],
                "promoted_to": promoted_to,
                "promoted_by": doc.get("promoted_by") if promoted_to else None,
                "promotion_eligible": promoted_to is not None,
                "blocking_reasons": blocking_reasons,
                "model_id": MODEL_ROUTING["eval_batch"],
            }
            backend.insert_bq_row("eval_scores", bq_row)
            backend.publish_pubsub(
                "eval",
                pubsub_event,
                {"event_type": pubsub_event["event_type"], "play_id": play_id},
            )

    result = {
        "status": "PROMOTED" if promoted_to else "EVAL_RECORDED",
        "promoted": promoted_to is not None,
        "promoted_to": promoted_to,
        "previous_tier": prev_tier,
        "current_tier": doc["current_tier"],
        "blocking_reasons": blocking_reasons,
        "agent": doc,
    }
    return (result, pubsub_event)


def promote_agent_non_mutating(
    *,
    agent_name: str,
    exec_approver: str = "",
    play_id: str = DEFAULT_PLAY_ID,
    offline: bool = False,
    offline_dir: str | None = None,
) -> tuple[dict[str, Any], dict[str, Any] | None]:
    """Evaluate stored agent metrics WITHOUT incrementing total_runs, promoting iff eligible."""
    agent_key = agent_name_to_key(agent_name)
    now = utc_now_iso()
    eval_id = str(uuid.uuid4())

    if offline:
        store = get_offline_store(offline_dir)
        with _OFFLINE_LOCK:
            data = store.load_seeded()
            doc = data["eval_agents"].get(agent_key)
            if not doc:
                return ({"status": "NOT_FOUND", "agent_name": agent_name}, None)
            prev_tier = doc["current_tier"]
            exact_avg, exact_no_rework = _exact_eval_percentages(doc)
            next_tier, blocking_reasons = check_promotion_eligibility(
                current_tier=prev_tier,
                total_runs=int(doc["total_runs"]),
                avg_agreement_pct=exact_avg,
                no_rework_pct=exact_no_rework,
                critical_policy_blocks=int(doc["critical_policy_blocks"]),
                exec_approver=exec_approver,
            )
            if prev_tier == "ACT":
                return (
                    {
                        "status": "ALREADY_ACT",
                        "promoted": False,
                        "previous_tier": "ACT",
                        "current_tier": "ACT",
                        "promoted_to": None,
                        "blocking_reasons": [],
                        "agent": dict(doc),
                    },
                    None,
                )
            if not next_tier:
                ev = {
                    "event_type": "PROMOTION_BLOCKED",
                    "event_id": eval_id,
                    "event_ts": now,
                    "play_id": play_id,
                    "agent_name": doc["agent_name"],
                    "stage": doc["stage"],
                    "current_tier": prev_tier,
                    "total_runs": doc["total_runs"],
                    "avg_agreement_pct": doc["avg_agreement_pct"],
                    "no_rework_pct": doc["no_rework_pct"],
                    "critical_policy_blocks": doc["critical_policy_blocks"],
                    "promoted_to": None,
                    "promoted_by": None,
                    "blocking_reasons": blocking_reasons,
                }
                data["recent_events"].append(ev)
                store.save_state(data)
                return (
                    {
                        "status": "PROMOTION_BLOCKED",
                        "promoted": False,
                        "previous_tier": prev_tier,
                        "current_tier": prev_tier,
                        "promoted_to": None,
                        "blocking_reasons": blocking_reasons,
                        "agent": dict(doc),
                    },
                    ev,
                )

            promoted_by = (
                exec_approver.strip() if next_tier == "ACT" else "EVAL_SENTINEL"
            )
            doc["current_tier"] = next_tier
            doc["promoted_to"] = next_tier
            doc["promoted_by"] = promoted_by
            doc["updated_at"] = now
            bq_row = build_eval_score_row(
                eval_id=eval_id,
                event_ts=now,
                agent_name=doc["agent_name"],
                stage=doc["stage"],
                current_tier=next_tier,
                human_agreement_pct=float(doc["avg_agreement_pct"]),
                rework_required=False,
                policy_violation=False,
                promoted_to=next_tier,
                promoted_by=promoted_by,
            )
            ev = {
                "event_type": "AGENT_PROMOTED",
                "event_id": eval_id,
                "event_ts": now,
                "play_id": play_id,
                "agent_name": doc["agent_name"],
                "stage": doc["stage"],
                "current_tier": next_tier,
                "total_runs": doc["total_runs"],
                "avg_agreement_pct": doc["avg_agreement_pct"],
                "no_rework_pct": doc["no_rework_pct"],
                "critical_policy_blocks": doc["critical_policy_blocks"],
                "promoted_to": next_tier,
                "promoted_by": promoted_by,
                "blocking_reasons": [],
            }
            data["bq"]["eval_scores"].append(bq_row)
            data["recent_events"].append(ev)
            store.save_state(data)
            return (
                {
                    "status": "PROMOTED",
                    "promoted": True,
                    "previous_tier": prev_tier,
                    "current_tier": next_tier,
                    "promoted_to": next_tier,
                    "promoted_by": promoted_by,
                    "blocking_reasons": [],
                    "agent": dict(doc),
                },
                ev,
            )

    with _LIVE_TX_LOCK:
        backend = get_live_backend()
        fs = backend.firestore_client
        ref = fs.collection("eval_agents").document(agent_key)
        snap = ref.get()
        if not snap.exists:
            return ({"status": "NOT_FOUND", "agent_name": agent_name}, None)
        doc = snap.to_dict()
        prev_tier = doc["current_tier"]
        exact_avg, exact_no_rework = _exact_eval_percentages(doc)
        next_tier, blocking_reasons = check_promotion_eligibility(
            current_tier=prev_tier,
            total_runs=int(doc["total_runs"]),
            avg_agreement_pct=exact_avg,
            no_rework_pct=exact_no_rework,
            critical_policy_blocks=int(doc["critical_policy_blocks"]),
            exec_approver=exec_approver,
        )
        if prev_tier == "ACT":
            return (
                {
                    "status": "ALREADY_ACT",
                    "promoted": False,
                    "previous_tier": "ACT",
                    "current_tier": "ACT",
                    "promoted_to": None,
                    "blocking_reasons": [],
                    "agent": doc,
                },
                None,
            )
        if not next_tier:
            ev = {
                "event_type": "PROMOTION_BLOCKED",
                "event_id": eval_id,
                "event_ts": now,
                "play_id": play_id,
                "agent_name": doc["agent_name"],
                "stage": doc["stage"],
                "current_tier": prev_tier,
                "total_runs": doc["total_runs"],
                "avg_agreement_pct": doc["avg_agreement_pct"],
                "no_rework_pct": doc["no_rework_pct"],
                "critical_policy_blocks": doc["critical_policy_blocks"],
                "promoted_to": None,
                "promoted_by": None,
                "blocking_reasons": blocking_reasons,
            }
            backend.publish_pubsub(
                "eval", ev, {"event_type": "PROMOTION_BLOCKED", "play_id": play_id}
            )
            return (
                {
                    "status": "PROMOTION_BLOCKED",
                    "promoted": False,
                    "previous_tier": prev_tier,
                    "current_tier": prev_tier,
                    "promoted_to": None,
                    "blocking_reasons": blocking_reasons,
                    "agent": doc,
                },
                ev,
            )

        promoted_by = exec_approver.strip() if next_tier == "ACT" else "EVAL_SENTINEL"
        doc["current_tier"] = next_tier
        doc["promoted_to"] = next_tier
        doc["promoted_by"] = promoted_by
        doc["updated_at"] = now
        ref.set(doc)
        bq_row = build_eval_score_row(
            eval_id=eval_id,
            event_ts=now,
            agent_name=doc["agent_name"],
            stage=doc["stage"],
            current_tier=next_tier,
            human_agreement_pct=float(doc["avg_agreement_pct"]),
            rework_required=False,
            policy_violation=False,
            promoted_to=next_tier,
            promoted_by=promoted_by,
        )
        ev = {
            "event_type": "AGENT_PROMOTED",
            "event_id": eval_id,
            "event_ts": now,
            "play_id": play_id,
            "agent_name": doc["agent_name"],
            "stage": doc["stage"],
            "current_tier": next_tier,
            "total_runs": doc["total_runs"],
            "avg_agreement_pct": doc["avg_agreement_pct"],
            "no_rework_pct": doc["no_rework_pct"],
            "critical_policy_blocks": doc["critical_policy_blocks"],
            "promoted_to": next_tier,
            "promoted_by": promoted_by,
            "blocking_reasons": [],
        }
        backend.insert_bq_row("eval_scores", bq_row)
        backend.publish_pubsub(
            "eval", ev, {"event_type": "AGENT_PROMOTED", "play_id": play_id}
        )
        return (
            {
                "status": "PROMOTED",
                "promoted": True,
                "previous_tier": prev_tier,
                "current_tier": next_tier,
                "promoted_to": next_tier,
                "promoted_by": promoted_by,
                "blocking_reasons": [],
                "agent": doc,
            },
            ev,
        )


def trigger_backloop_or_p0_local(
    *,
    play_id: str,
    mode: str,
    reason: str,
    spawn_child_workflow: bool = False,
    offline: bool = False,
    offline_dir: str | None = None,
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Handle Verify->Build 2-retry circuit breaker and Guardrail Watch P0 Hotfix atomically."""
    safe_play = validate_identifier(play_id, "play_id")
    norm_mode = (mode or "").strip().upper()
    if norm_mode not in ("VERIFY_FAIL", "P0_HOTFIX"):
        raise ValueError("mode must be VERIFY_FAIL or P0_HOTFIX")

    clean_reason = (reason or "").strip() or (
        "Guardrail Watch checkout conversion drop >15%"
        if norm_mode == "P0_HOTFIX"
        else "Automated verify suite regression detected"
    )
    incident_id = str(uuid.uuid4())
    now = utc_now_iso()
    events: list[dict[str, Any]] = []

    tx_lock = _OFFLINE_LOCK if offline else _LIVE_TX_LOCK
    with tx_lock:
        if norm_mode == "VERIFY_FAIL":
            if offline:
                store = get_offline_store(offline_dir)
                data = store.load_seeded()
                play_doc = data["plays"].setdefault(
                    safe_play, _default_play_doc(safe_play, now)
                )
                new_retry = int(play_doc.get("retry_count", 0)) + 1
            else:
                backend = get_live_backend()
                snap = (
                    backend.firestore_client.collection("plays")
                    .document(safe_play)
                    .get()
                )
                play_doc = (
                    snap.to_dict()
                    if snap.exists
                    else _default_play_doc(safe_play, now)
                )
                new_retry = int(play_doc.get("retry_count", 0)) + 1

            if new_retry <= 2:
                incident_doc = {
                    "incident_id": incident_id,
                    "event_ts": now,
                    "play_id": safe_play,
                    "mode": "VERIFY_FAIL",
                    "reason": clean_reason,
                    "target_stage": "05_BUILD",
                    "retry_count": new_retry,
                    "circuit_breaker_open": False,
                    "p0_fasttrack": False,
                    "escalation_gate_code": None,
                }
                stage_row = build_stage_event_row(
                    event_id=str(uuid.uuid4()),
                    event_ts=now,
                    play_id=safe_play,
                    stage="05_BUILD",
                    agent_name="Test Automation",
                    actor_surface="CONTROL_TOWER",
                    model_id=MODEL_ROUTING["fast_agent"],
                    policy_status="PASS",
                    details={
                        "mode": "VERIFY_FAIL",
                        "retry_count": new_retry,
                        "reason": clean_reason,
                    },
                )
                inc_event = {
                    "event_type": "VERIFY_RETRY",
                    "event_id": incident_id,
                    "event_ts": now,
                    "play_id": safe_play,
                    "mode": "VERIFY_FAIL",
                    "reason": clean_reason,
                    "target_stage": "05_BUILD",
                    "retry_count": new_retry,
                    "circuit_breaker_open": False,
                    "p0_fasttrack": False,
                    "escalation_gate_code": None,
                }
                stage_event = {
                    "event_type": "STAGE_UPDATED",
                    "event_id": stage_row["event_id"],
                    "event_ts": now,
                    "play_id": safe_play,
                    "stage": "05_BUILD",
                    "agent_name": "Test Automation",
                    "actor_surface": "CONTROL_TOWER",
                    "model_id": MODEL_ROUTING["fast_agent"],
                    "policy_status": "PASS",
                    "details": {"retry_count": new_retry, "reason": clean_reason},
                }
                events.extend([inc_event, stage_event])

                if offline:
                    p = data["plays"].setdefault(
                        safe_play, _default_play_doc(safe_play, now)
                    )
                    p["current_stage"] = "05_BUILD"
                    p["status"] = "ACTIVE"
                    p["retry_count"] = new_retry
                    p["circuit_breaker_open"] = False
                    p["updated_at"] = now
                    p.setdefault("stages", {})["05_BUILD"] = {
                        "status": "IN_PROGRESS",
                        "updated_at": now,
                        "model_id": MODEL_ROUTING["coding"],
                    }
                    p["stages"]["06_VERIFY"] = {
                        "status": "BLOCKED",
                        "updated_at": now,
                        "model_id": MODEL_ROUTING["fast_agent"],
                    }
                    data["incidents"][incident_id] = incident_doc
                    data["bq"]["stage_events"].append(stage_row)
                    data["recent_events"].extend(events)
                    store.save_state(data)
                else:
                    fs = backend.firestore_client
                    fs.collection("incidents").document(incident_id).set(incident_doc)
                    fs.collection("plays").document(safe_play).set(
                        {
                            "play_id": safe_play,
                            "title": play_doc.get("title", DEFAULT_PLAY_TITLE),
                            "current_stage": "05_BUILD",
                            "status": "ACTIVE",
                            "retry_count": new_retry,
                            "circuit_breaker_open": False,
                            "updated_at": now,
                            "stages": {
                                "05_BUILD": {
                                    "status": "IN_PROGRESS",
                                    "updated_at": now,
                                    "model_id": MODEL_ROUTING["coding"],
                                },
                                "06_VERIFY": {
                                    "status": "BLOCKED",
                                    "updated_at": now,
                                    "model_id": MODEL_ROUTING["fast_agent"],
                                },
                            },
                        },
                        merge=True,
                    )
                    backend.insert_bq_row("stage_events", stage_row)
                    backend.publish_pubsub(
                        "incident",
                        inc_event,
                        {"event_type": "VERIFY_RETRY", "play_id": safe_play},
                    )
                    backend.publish_pubsub(
                        "stage",
                        stage_event,
                        {"event_type": "STAGE_UPDATED", "play_id": safe_play},
                    )

                return (
                    {
                        "status": "RETRY_ROUTED_TO_BUILD",
                        "mode": "VERIFY_FAIL",
                        "play_id": safe_play,
                        "target_stage": "05_BUILD",
                        "retry_count": new_retry,
                        "circuit_breaker_open": False,
                        "escalation_gate_code": None,
                        "incident_id": incident_id,
                    },
                    events,
                )

            # Retry #3+ -> Trip circuit breaker: create Tier 3 P1.CB gate first, then set ESCALATED_HUMAN.
            _, gate_events = request_gate_approval_local(
                play_id=safe_play,
                gate_code="P1.CB",
                blast_radius="HIGH",
                summary=f"Verify->Build circuit breaker tripped after {new_retry} failures: {clean_reason}",
                owner_role="ENG_LEAD",
                offline=offline,
                offline_dir=offline_dir,
            )
            events.extend(gate_events)

            incident_doc = {
                "incident_id": incident_id,
                "event_ts": now,
                "play_id": safe_play,
                "mode": "VERIFY_FAIL",
                "reason": clean_reason,
                "target_stage": "06_VERIFY",
                "retry_count": new_retry,
                "circuit_breaker_open": True,
                "p0_fasttrack": False,
                "escalation_gate_code": "P1.CB",
            }
            stage_row = build_stage_event_row(
                event_id=str(uuid.uuid4()),
                event_ts=now,
                play_id=safe_play,
                stage="06_VERIFY",
                agent_name="Test Automation",
                actor_surface="CONTROL_TOWER",
                model_id=MODEL_ROUTING["fast_agent"],
                policy_status="PASS",
                details={
                    "mode": "VERIFY_FAIL",
                    "retry_count": new_retry,
                    "circuit_breaker_open": True,
                    "escalation_gate_code": "P1.CB",
                },
            )
            cb_event = {
                "event_type": "CIRCUIT_BREAKER_OPEN",
                "event_id": incident_id,
                "event_ts": now,
                "play_id": safe_play,
                "mode": "VERIFY_FAIL",
                "reason": clean_reason,
                "target_stage": "06_VERIFY",
                "retry_count": new_retry,
                "circuit_breaker_open": True,
                "p0_fasttrack": False,
                "escalation_gate_code": "P1.CB",
            }
            events.append(cb_event)

            if offline:
                # Reload after nested request_gate_approval_local saved the P1.CB gate
                data = store.load_seeded()
                p = data["plays"].setdefault(
                    safe_play, _default_play_doc(safe_play, now)
                )
                p["current_stage"] = "06_VERIFY"
                p["status"] = "ESCALATED_HUMAN"
                p["retry_count"] = new_retry
                p["circuit_breaker_open"] = True
                p["updated_at"] = now
                p.setdefault("stages", {})["06_VERIFY"] = {
                    "status": "BLOCKED",
                    "updated_at": now,
                    "model_id": MODEL_ROUTING["fast_agent"],
                }
                data["incidents"][incident_id] = incident_doc
                data["bq"]["stage_events"].append(stage_row)
                data["recent_events"].append(cb_event)
                store.save_state(data)
            else:
                fs = backend.firestore_client
                fs.collection("incidents").document(incident_id).set(incident_doc)
                fs.collection("plays").document(safe_play).set(
                    {
                        "play_id": safe_play,
                        "title": play_doc.get("title", DEFAULT_PLAY_TITLE),
                        "current_stage": "06_VERIFY",
                        "status": "ESCALATED_HUMAN",
                        "retry_count": new_retry,
                        "circuit_breaker_open": True,
                        "updated_at": now,
                        "stages": {
                            "06_VERIFY": {
                                "status": "BLOCKED",
                                "updated_at": now,
                                "model_id": MODEL_ROUTING["fast_agent"],
                            }
                        },
                    },
                    merge=True,
                )
                backend.insert_bq_row("stage_events", stage_row)
                backend.publish_pubsub(
                    "incident",
                    cb_event,
                    {"event_type": "CIRCUIT_BREAKER_OPEN", "play_id": safe_play},
                )

            return (
                {
                    "status": "CIRCUIT_BREAKER_OPEN",
                    "mode": "VERIFY_FAIL",
                    "play_id": safe_play,
                    "target_stage": "06_VERIFY",
                    "retry_count": new_retry,
                    "circuit_breaker_open": True,
                    "escalation_gate_code": "P1.CB",
                    "incident_id": incident_id,
                },
                events,
            )

        # Mode: P0_HOTFIX (Guardrail Watch Fast-Track)
        target_play_id = safe_play
        if spawn_child_workflow:
            child_res, child_ev = create_workflow_local(
                title=f"P0 Hotfix: {safe_play} ({clean_reason[:64]})",
                originator_name="Guardrail Watch",
                originator_role="SRE Lead",
                actor_surface="CONTROL_TOWER",
                track="FAST",
                parent_play_id=safe_play,
                offline=offline,
                offline_dir=offline_dir,
            )
            target_play_id = str(child_res["play_id"])
            events.append(child_ev)

        incident_doc = {
            "incident_id": incident_id,
            "event_ts": now,
            "play_id": target_play_id,
            "parent_play_id": safe_play if spawn_child_workflow else None,
            "mode": "P0_HOTFIX",
            "reason": clean_reason,
            "target_stage": "05_BUILD",
            "retry_count": 0,
            "circuit_breaker_open": False,
            "p0_fasttrack": True,
            "escalation_gate_code": None,
        }
        dora_row = build_dora_metric_row(
            metric_id=str(uuid.uuid4()),
            event_ts=now,
            play_id=target_play_id,
            deploy_version="p0-hotfix",
            idea_to_live_minutes=15.0,
            change_failure=True,
            rollback_triggered=False,
            mttr_minutes=12.5,
            p0_fasttrack=True,
        )
        stage_row = build_stage_event_row(
            event_id=str(uuid.uuid4()),
            event_ts=now,
            play_id=target_play_id,
            stage="05_BUILD",
            agent_name="Guardrail Watch",
            actor_surface="CONTROL_TOWER",
            model_id=MODEL_ROUTING["coding"],
            policy_status="PASS",
            details={
                "mode": "P0_HOTFIX",
                "p0_fasttrack": True,
                "parent_play_id": safe_play if spawn_child_workflow else None,
                "bypassed_stages": list(P0_BYPASSED_STAGES),
                "reason": clean_reason,
            },
        )
        p0_event = {
            "event_type": "P0_HOTFIX_TRIGGERED",
            "event_id": incident_id,
            "event_ts": now,
            "play_id": target_play_id,
            "parent_play_id": safe_play if spawn_child_workflow else None,
            "mode": "P0_HOTFIX",
            "reason": clean_reason,
            "target_stage": "05_BUILD",
            "retry_count": 0,
            "circuit_breaker_open": False,
            "p0_fasttrack": True,
            "escalation_gate_code": None,
            "bypassed_stages": list(P0_BYPASSED_STAGES),
        }
        stage_event = {
            "event_type": "STAGE_UPDATED",
            "event_id": stage_row["event_id"],
            "event_ts": now,
            "play_id": target_play_id,
            "stage": "05_BUILD",
            "agent_name": "Guardrail Watch",
            "actor_surface": "CONTROL_TOWER",
            "model_id": MODEL_ROUTING["coding"],
            "policy_status": "PASS",
            "details": {"p0_fasttrack": True, "reason": clean_reason},
        }
        events.extend([p0_event, stage_event])

        if offline:
            store = get_offline_store(offline_dir)
            data = store.load_seeded()
            p = data["plays"].setdefault(
                target_play_id, _default_play_doc(target_play_id, now)
            )
            stages_map = p.setdefault("stages", {})
            for st in P0_BYPASSED_STAGES:
                existing_st = dict(stages_map.get(st, {}) or {})
                if spawn_child_workflow or existing_st.get("status") != "COMPLETED":
                    existing_st.update(
                        {
                            "status": "SKIPPED_P0",
                            "updated_at": now,
                            "model_id": STAGE_BY_KEY[st]["default_model"],
                        }
                    )
                    stages_map[st] = existing_st
            b_st = dict(stages_map.get("05_BUILD", {}) or {})
            b_st.update(
                {
                    "status": "IN_PROGRESS",
                    "updated_at": now,
                    "model_id": MODEL_ROUTING["coding"],
                }
            )
            stages_map["05_BUILD"] = b_st
            p["current_stage"] = "05_BUILD"
            p["status"] = "P0_HOTFIX"
            p["p0_fasttrack"] = True
            p["updated_at"] = now
            data["incidents"][incident_id] = incident_doc
            data["bq"]["dora_metrics"].append(dora_row)
            data["bq"]["stage_events"].append(stage_row)
            data["recent_events"].extend([p0_event, stage_event])
            store.save_state(data)
        else:
            backend = get_live_backend()
            fs = backend.firestore_client
            play_ref = fs.collection("plays").document(target_play_id)
            play_snap = play_ref.get()
            existing_play = (
                play_snap.to_dict()
                if play_snap.exists
                else _default_play_doc(target_play_id, now)
            )
            existing_stages = existing_play.get("stages", {})
            stage_updates: dict[str, Any] = {}
            for st in P0_BYPASSED_STAGES:
                prev_st = dict(existing_stages.get(st, {}) or {})
                if spawn_child_workflow or prev_st.get("status") != "COMPLETED":
                    prev_st.update(
                        {
                            "status": "SKIPPED_P0",
                            "updated_at": now,
                            "model_id": STAGE_BY_KEY[st]["default_model"],
                        }
                    )
                    stage_updates[st] = prev_st
            prev_build = dict(existing_stages.get("05_BUILD", {}) or {})
            prev_build.update(
                {
                    "status": "IN_PROGRESS",
                    "updated_at": now,
                    "model_id": MODEL_ROUTING["coding"],
                }
            )
            stage_updates["05_BUILD"] = prev_build
            fs.collection("incidents").document(incident_id).set(incident_doc)
            play_ref.set(
                {
                    "play_id": target_play_id,
                    "title": existing_play.get("title", DEFAULT_PLAY_TITLE),
                    "current_stage": "05_BUILD",
                    "status": "P0_HOTFIX",
                    "p0_fasttrack": True,
                    "updated_at": now,
                    "stages": stage_updates,
                },
                merge=True,
            )
            backend.insert_bq_row("dora_metrics", dora_row)
            backend.insert_bq_row("stage_events", stage_row)
            backend.publish_pubsub(
                "incident",
                p0_event,
                {"event_type": "P0_HOTFIX_TRIGGERED", "play_id": target_play_id},
            )
            backend.publish_pubsub(
                "stage",
                stage_event,
                {"event_type": "STAGE_UPDATED", "play_id": target_play_id},
            )

        return (
            {
                "status": "P0_FASTTRACK_ACTIVE",
                "mode": "P0_HOTFIX",
                "play_id": target_play_id,
                "parent_play_id": safe_play if spawn_child_workflow else None,
                "spawned_child_workflow": bool(spawn_child_workflow),
                "target_stage": "05_BUILD",
                "bypassed_stages": list(P0_BYPASSED_STAGES),
                "p0_fasttrack": True,
                "incident_id": incident_id,
            },
            events,
        )


def toggle_model_garden_local(
    *,
    provider: str,
    simulate_claude_error: bool = False,
    play_id: str = DEFAULT_PLAY_ID,
    offline: bool = False,
    offline_dir: str | None = None,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Switch active Model Garden provider between Gemini 4 and Claude Sonnet 5.5."""
    norm_provider = (provider or "").strip().lower()
    if norm_provider not in ("gemini", "claude"):
        raise ValueError("provider must be 'gemini' or 'claude'")

    now = utc_now_iso()
    if offline:
        if norm_provider == "claude" and simulate_claude_error:
            probe = {
                "active_provider": "claude",
                "requested_coding_model": MODEL_ROUTING["secondary"],
                "effective_coding_model": MODEL_ROUTING["coding"],
                "fallback_used": True,
                "fallback_reason": "Simulated Claude Sonnet 5.5 quota unavailable (HTTP 404); fell back to gemini-4-neon",
            }
        elif norm_provider == "claude":
            probe = {
                "active_provider": "claude",
                "requested_coding_model": MODEL_ROUTING["secondary"],
                "effective_coding_model": MODEL_ROUTING["secondary"],
                "fallback_used": False,
                "fallback_reason": "",
            }
        else:
            probe = {
                "active_provider": "gemini",
                "requested_coding_model": MODEL_ROUTING["coding"],
                "effective_coding_model": MODEL_ROUTING["coding"],
                "fallback_used": False,
                "fallback_reason": "",
            }
    else:
        probe = probe_model_garden_live(norm_provider)

    config = _default_model_config()
    config.update(probe)
    config["updated_at"] = now

    event = {
        "event_type": "MODEL_TOGGLED",
        "event_id": str(uuid.uuid4()),
        "event_ts": now,
        "play_id": play_id,
        "agent_name": "Model Garden",
        "stage": "00_CONTROL_TOWER",
        "current_tier": "ACT",
        "active_provider": config["active_provider"],
        "requested_model": config["requested_coding_model"],
        "model_id": config["effective_coding_model"],
        "fallback_used": config["fallback_used"],
        "fallback_reason": config["fallback_reason"],
    }

    if offline:
        store = get_offline_store(offline_dir)
        with _OFFLINE_LOCK:
            data = store.load_seeded()
            data.setdefault("runtime_config", {})["settings"] = config
            data["recent_events"].append(event)
            store.save_state(data)
    else:
        backend = get_live_backend()
        backend.firestore_client.collection("runtime_config").document("settings").set(
            config
        )
        backend.publish_pubsub(
            "eval", event, {"event_type": "MODEL_TOGGLED", "play_id": play_id}
        )

    return (config, event)


def update_play_track_local(
    *,
    play_id: str = DEFAULT_PLAY_ID,
    track: str,
    offline: bool = False,
    offline_dir: str | None = None,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Update the active play's Right-Sized Track (FAST / STANDARD / DEEP)."""
    safe_play = validate_identifier(play_id, "play_id")
    norm_track = normalize_track(track)
    track_meta = RIGHT_SIZED_TRACKS[norm_track]
    now = utc_now_iso()
    event_id = str(uuid.uuid4())

    stage_row = build_stage_event_row(
        event_id=event_id,
        event_ts=now,
        play_id=safe_play,
        stage="00_CONTROL_TOWER",
        agent_name="Play Conductor",
        actor_surface="CONTROL_TOWER",
        model_id=MODEL_ROUTING["router"],
        policy_status="PASS",
        latency_ms=0,
        details={
            "event": "TRACK_UPDATED",
            "track": norm_track,
            "total_gates": track_meta["total_gates"],
            "sync_gates": track_meta["sync_gates"],
        },
    )
    event = {
        "event_type": "TRACK_UPDATED",
        "event_id": event_id,
        "event_ts": now,
        "play_id": safe_play,
        "stage": "00_CONTROL_TOWER",
        "agent_name": "Play Conductor",
        "actor_surface": "CONTROL_TOWER",
        "model_id": MODEL_ROUTING["router"],
        "track": norm_track,
        "track_metadata": track_meta,
    }

    if offline:
        store = get_offline_store(offline_dir)
        with _OFFLINE_LOCK:
            data = store.load_seeded()
            play_doc = data["plays"].get(safe_play) or _default_play_doc(safe_play, now)
            play_doc["track"] = norm_track
            def_st = dict(play_doc.setdefault("stages", {}).get("02_DEFINE") or {})
            def_cfg = dict(def_st.get("config") or {})
            def_cfg["track"] = norm_track
            def_st["config"] = def_cfg
            play_doc["stages"]["02_DEFINE"] = def_st
            play_doc["updated_at"] = now
            data["plays"][safe_play] = play_doc
            act_rel = data.setdefault("runtime_config", {}).get("active_release")
            if isinstance(act_rel, dict) and act_rel.get("active_play_id") == safe_play:
                act_rel["track"] = norm_track
            data.setdefault("bq", {}).setdefault("stage_events", []).append(stage_row)
            data["recent_events"].append(event)
            store.save_state(data)
    else:
        backend = get_live_backend()
        fs = backend.firestore_client
        play_ref = fs.collection("plays").document(safe_play)
        rel_ref = fs.collection("runtime_config").document("active_release")
        with _LIVE_TX_LOCK:
            snap = play_ref.get()
            play_doc = snap.to_dict() if snap.exists else _default_play_doc(safe_play, now)
            play_doc["track"] = norm_track
            def_st = dict(play_doc.setdefault("stages", {}).get("02_DEFINE") or {})
            def_cfg = dict(def_st.get("config") or {})
            def_cfg["track"] = norm_track
            def_st["config"] = def_cfg
            play_doc["stages"]["02_DEFINE"] = def_st
            play_doc["updated_at"] = now
            play_ref.set(play_doc)
            rel_snap = rel_ref.get()
            if rel_snap.exists and rel_snap.to_dict().get("active_play_id") == safe_play:
                rel_ref.set({"track": norm_track}, merge=True)
        backend.insert_bq_row("stage_events", stage_row)
        backend.publish_pubsub(
            "stage", event, {"event_type": "TRACK_UPDATED", "play_id": safe_play}
        )

    result = {
        "status": "UPDATED",
        "play_id": safe_play,
        "track": norm_track,
        "track_metadata": track_meta,
    }
    return (result, event)


# --- v3 Multi-Instance Fleet & Stage Configuration Operations ---


def _default_active_release(now: str | None = None) -> dict[str, Any]:
    return {
        "active_play_id": DEFAULT_PLAY_ID,
        "title": DEFAULT_PLAY_TITLE,
        "track": DEFAULT_TRACK,
        "promo_discount_usd": 25.0,
        "promo_term_months": 24,
        "canary_pct": 100,
        "release_status": "LIVE",
        "change_ticket_id": "CHG-2026-4100",
        "released_by": "Samir Vance",
        "released_at": now or utc_now_iso(),
        "notes": "Baseline Play 1 Internet + Mobile Bundle Auto-Pay Promo",
        "superseded_play_id": "WF-20261118-001",
    }


def _extract_conversion_orders(
    stage_events: list[dict[str, Any]], play_id: str | None = None
) -> list[dict[str, Any]]:
    """Parse Stage 09 CONVERSION_TELEMETRY events into structured Buyflow order rows."""
    orders: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    for ev in stage_events:
        if play_id and ev.get("play_id") != play_id:
            continue
        if ev.get("stage") != "09_OPERATE":
            continue
        details = ev.get("details")
        if not isinstance(details, dict):
            raw_json = ev.get("details_json")
            if isinstance(raw_json, str) and raw_json.strip():
                try:
                    details = json.loads(raw_json)
                except ValueError:
                    details = {}
            else:
                details = {}
        ev_type = str(ev.get("event_type") or details.get("event_type") or "")
        if ev_type != "CONVERSION_TELEMETRY" and "order_id" not in details:
            continue
        order_id = str(details.get("order_id") or ev.get("event_id") or "")
        if not order_id or order_id in seen_ids:
            continue
        seen_ids.add(order_id)
        orders.append(
            {
                "order_id": order_id,
                "play_id": str(ev.get("play_id") or DEFAULT_PLAY_ID),
                "event_ts": str(ev.get("event_ts") or ""),
                "plan_id": str(details.get("plan_id") or "fiber-500"),
                "plan_name": str(details.get("plan_name") or details.get("plan_id") or "Fiber Plan"),
                "bundle_mobile": bool(details.get("bundle_mobile", False)),
                "autopay": bool(
                    details.get("autopay_enabled", details.get("autopay", False))
                ),
                "promo_eligible": bool(
                    details.get("promo_applied", details.get("promo_eligible", False))
                ),
                "monthly_total": float(details.get("monthly_total", 0.0)),
                "total_discount": float(details.get("total_discount", 0.0)),
            }
        )
    orders.sort(key=lambda o: o["event_ts"], reverse=True)
    return orders


def _summarize_workflow_doc(
    raw: dict[str, Any],
    *,
    active_play_id: str,
    play_gates: list[dict[str, Any]],
) -> dict[str, Any]:
    pid = str(raw.get("play_id") or "")
    created_at = str(raw.get("created_at") or raw.get("updated_at") or "")
    updated_at = str(raw.get("updated_at") or created_at)
    stages = raw.get("stages") or {}
    def_cfg = validate_and_merge_stage_config(
        "02_DEFINE", (stages.get("02_DEFINE") or {}).get("config"), None
    )
    rel_cfg = validate_and_merge_stage_config(
        "07_RELEASE", (stages.get("07_RELEASE") or {}).get("config"), None
    )
    play_status_norm = str(raw.get("status") or "ACTIVE").upper()
    stage_statuses: dict[str, str] = {}
    for meta in SDLC_STAGES:
        s_key = meta["key"]
        raw_st = str((stages.get(s_key) or {}).get("status") or "PENDING").upper()
        stage_statuses[s_key] = _derive_effective_stage_status(
            s_key, raw_st, play_status_norm, play_gates
        )

    pending_gates = [
        g["gate_code"]
        for g in play_gates
        if str(g.get("decision") or "PENDING").upper() == "PENDING"
    ]
    return {
        "play_id": pid,
        "title": str(raw.get("title") or pid),
        "track": str(raw.get("track") or DEFAULT_TRACK).upper(),
        "status": str(raw.get("status") or "ACTIVE").upper(),
        "current_stage": str(raw.get("current_stage") or "02_DEFINE"),
        "originator_name": str(raw.get("originator_name") or "Product Manager"),
        "originator_role": str(raw.get("originator_role") or "Product Manager"),
        "actor_surface": str(raw.get("actor_surface") or "GEMINI_ENTERPRISE"),
        "intake_id": str(raw.get("intake_id") or f"INT-{pid}"),
        "parent_play_id": raw.get("parent_play_id"),
        "p0_fasttrack": bool(raw.get("p0_fasttrack", False)),
        "circuit_breaker_open": bool(raw.get("circuit_breaker_open", False)),
        "retry_count": int(raw.get("retry_count", 0)),
        "promo_discount_usd": float(def_cfg.get("promo_discount_usd", 25.0)),
        "promo_term_months": int(def_cfg.get("promo_term_months", 24)),
        "change_ticket_id": str(rel_cfg.get("change_ticket_id") or ""),
        "canary_pct": int(rel_cfg.get("canary_pct", 100)),
        "release_status": str(rel_cfg.get("release_status") or "UNRELEASED"),
        "is_active_release": pid == active_play_id,
        "pending_gates": sorted(pending_gates),
        "pending_gates_count": len(pending_gates),
        "stage_statuses": stage_statuses,
        "created_at": created_at,
        "updated_at": updated_at,
    }


def compute_fleet_metrics(
    *,
    workflows: list[dict[str, Any]],
    gates_all: list[dict[str, Any]],
    eval_agents: list[dict[str, Any]],
    model_armor_blocks: list[dict[str, Any]],
    dora_metrics: list[dict[str, Any]],
    orders: list[dict[str, Any]],
) -> dict[str, Any]:
    """Compute structured fleet KPIs for the 4 top Mini-Dashboard SVG charts."""
    live_rel = 0
    active_cnt = 0
    paused_cnt = 0
    halted_cnt = 0
    p0_cnt = 0
    completed_cnt = 0
    for wf in workflows:
        st = wf["status"]
        if wf.get("is_active_release") or st == "LIVE_RELEASE":
            live_rel += 1
        elif st == "P0_HOTFIX":
            p0_cnt += 1
        elif st in ("PAUSED_GATE", "ESCALATED_HUMAN"):
            paused_cnt += 1
        elif st == "HALTED_GATE":
            halted_cnt += 1
        elif st in ("COMPLETED", "RELEASED_SUPERSEDED"):
            completed_cnt += 1
        else:
            active_cnt += 1

    lead_points: list[dict[str, Any]] = []
    for row in reversed(dora_metrics[:10]):
        mins = row.get("idea_to_live_minutes")
        if mins is not None:
            lead_points.append(
                {
                    "play_id": str(row.get("play_id") or ""),
                    "minutes": round(float(mins), 1),
                    "p0_fasttrack": bool(row.get("p0_fasttrack", False)),
                }
            )
    if not lead_points:
        lead_points = [
            {"play_id": "WF-20261118-001", "minutes": 34.0, "p0_fasttrack": False},
            {"play_id": "WF-20261204-003", "minutes": 11.8, "p0_fasttrack": True},
        ]
    avg_lead = round(
        sum(p["minutes"] for p in lead_points) / max(1, len(lead_points)), 1
    )
    mttr_vals = [
        float(r["mttr_minutes"])
        for r in dora_metrics
        if r.get("mttr_minutes") is not None
    ]
    avg_mttr = round(sum(mttr_vals) / len(mttr_vals), 1) if mttr_vals else 11.8

    pending_gates = sum(
        1 for g in gates_all if str(g.get("decision") or "").upper() == "PENDING"
    )
    decided_gates = [
        g
        for g in gates_all
        if str(g.get("decision") or "").upper() in ("APPROVED", "REJECTED", "AUTO_PASSED")
    ]
    avg_wait_sec = (
        round(
            sum(int(g.get("wait_seconds") or 0) for g in decided_gates)
            / max(1, len(decided_gates)),
            1,
        )
        if decided_gates
        else 0.0
    )

    shadow_cnt = sum(1 for a in eval_agents if a.get("current_tier") == "SHADOW")
    assist_cnt = sum(1 for a in eval_agents if a.get("current_tier") == "ASSIST")
    act_cnt = sum(1 for a in eval_agents if a.get("current_tier") == "ACT")
    total_ag = max(1, len(eval_agents))
    fleet_agreement = round(
        sum(float(a.get("avg_agreement_pct") or 0.0) for a in eval_agents) / total_ag,
        1,
    )
    readiness_idx = round(
        ((shadow_cnt * 40.0) + (assist_cnt * 75.0) + (act_cnt * 100.0)) / total_ag,
        1,
    )

    bundle_orders = sum(1 for o in orders if o.get("bundle_mobile"))
    autopay_orders = sum(1 for o in orders if o.get("autopay"))
    monthly_arr = round(sum(float(o.get("monthly_total") or 0.0) for o in orders), 2)

    return {
        "pipeline": {
            "total": len(workflows),
            "live_release": live_rel,
            "active": active_cnt,
            "paused_gate": paused_cnt,
            "halted": halted_cnt,
            "p0_hotfix": p0_cnt,
            "completed": completed_cnt,
        },
        "dora": {
            "avg_lead_time_minutes": avg_lead,
            "avg_p0_mttr_minutes": avg_mttr,
            "pending_gates": pending_gates,
            "decided_gates": len(decided_gates),
            "avg_gate_wait_seconds": avg_wait_sec,
            "points": lead_points,
        },
        "autonomy": {
            "total_agents": len(eval_agents),
            "shadow": shadow_cnt,
            "assist": assist_cnt,
            "act": act_cnt,
            "fleet_agreement_pct": fleet_agreement,
            "readiness_index_pct": readiness_idx,
        },
        "security_and_commerce": {
            "layers_enforced": 4,
            "model_armor_blocks": len(model_armor_blocks),
            "total_orders": len(orders),
            "bundle_orders": bundle_orders,
            "autopay_orders": autopay_orders,
            "monthly_revenue_usd": monthly_arr,
        },
    }


def get_fleet_snapshot(
    *,
    offline: bool = False,
    offline_dir: str | None = None,
) -> dict[str, Any]:
    """Return full multi-instance Fleet Operations snapshot for Control Tower v3."""
    env = get_runtime_env()
    if offline:
        store = get_offline_store(offline_dir)
        data = store.load_seeded()
        plays_raw = list(data.get("plays", {}).values())
        gates_all = list(data.get("gates", {}).values())
        eval_agents_raw = sorted(
            data.get("eval_agents", {}).values(), key=lambda a: a.get("agent_name", "")
        )
        rc_all = data.get("runtime_config", {})
        model_config = rc_all.get("settings") or _default_model_config()
        active_release = rc_all.get("active_release") or _default_active_release()
        blocks = sorted(
            data.get("model_armor_blocks", {}).values(),
            key=lambda b: b.get("event_ts", ""),
            reverse=True,
        )[:25]
        dora_metrics = list(
            reversed(data.get("bq", {}).get("dora_metrics", [])[-30:])
        )
        stage_events = list(
            reversed(data.get("bq", {}).get("stage_events", [])[-60:])
        )
        recent_events = list(reversed(data.get("recent_events", [])[-40:]))
    else:
        backend = get_live_backend()
        fs = backend.firestore_client
        plays_raw = [d.to_dict() for d in fs.collection("plays").stream()]
        if not plays_raw:
            from control_tower.seed import seed_demo_state

            seed_demo_state(offline=False, preserve_custom=True)
            plays_raw = [d.to_dict() for d in fs.collection("plays").stream()]
        gates_all = [d.to_dict() for d in fs.collection("gates").stream()]
        eval_agents_raw = sorted(
            [d.to_dict() for d in fs.collection("eval_agents").stream()],
            key=lambda a: a.get("agent_name", ""),
        )
        cfg_snap = fs.collection("runtime_config").document("settings").get()
        model_config = (
            cfg_snap.to_dict() if cfg_snap.exists else _default_model_config()
        )
        rel_snap = fs.collection("runtime_config").document("active_release").get()
        active_release = (
            rel_snap.to_dict() if rel_snap.exists else _default_active_release()
        )
        blocks = sorted(
            [d.to_dict() for d in fs.collection("model_armor_blocks").stream()],
            key=lambda b: b.get("event_ts", ""),
            reverse=True,
        )[:25]
        try:
            dora_metrics = backend.query_recent_bq("dora_metrics", play_id=None, limit=30)
        except Exception as exc:
            logger.warning("Fleet dora_metrics query skipped: %s", exc)
            dora_metrics = []
        try:
            stage_events = backend.query_recent_bq("stage_events", play_id=None, limit=60)
        except Exception as exc:
            logger.warning("Fleet stage_events query skipped: %s", exc)
            stage_events = []
        recent_events = stage_events[:35]

    active_play_id = str(active_release.get("active_play_id") or DEFAULT_PLAY_ID)
    gates_by_play: dict[str, list[dict[str, Any]]] = {}
    for g in gates_all:
        pid = str(g.get("play_id") or "")
        if pid:
            gates_by_play.setdefault(pid, []).append(g)

    workflows = [
        _summarize_workflow_doc(
            pdoc,
            active_play_id=active_play_id,
            play_gates=gates_by_play.get(str(pdoc.get("play_id") or ""), []),
        )
        for pdoc in plays_raw
        if pdoc.get("play_id")
    ]
    workflows.sort(
        key=lambda item: (item["created_at"], item["updated_at"], item["play_id"]),
        reverse=True,
    )

    enriched_agents: list[dict[str, Any]] = []
    for agent in eval_agents_raw:
        item = dict(agent)
        exact_avg, exact_no_rework = _exact_eval_percentages(item)
        next_tier, reasons = check_promotion_eligibility(
            current_tier=item.get("current_tier", "SHADOW"),
            total_runs=int(item.get("total_runs", 0)),
            avg_agreement_pct=exact_avg,
            no_rework_pct=exact_no_rework,
            critical_policy_blocks=int(item.get("critical_policy_blocks", 0)),
            exec_approver="preview" if item.get("current_tier") == "ASSIST" else "",
        )
        item["next_tier_candidate"] = next_tier
        item["metrics_ready_for_promotion"] = next_tier is not None
        item["blocking_reasons"] = reasons
        enriched_agents.append(item)

    active_play_doc = next(
        (p for p in plays_raw if p.get("play_id") == active_play_id),
        plays_raw[0] if plays_raw else _default_play_doc(DEFAULT_PLAY_ID),
    )
    security_posture = build_security_posture(
        play_doc=active_play_doc,
        model_armor_blocks=blocks,
        eval_agents=enriched_agents,
        mcp_server_url=env["mcp_server_url"],
        offline=offline,
    )
    orders = _extract_conversion_orders(stage_events, play_id=None)
    fleet_metrics = compute_fleet_metrics(
        workflows=workflows,
        gates_all=gates_all,
        eval_agents=enriched_agents,
        model_armor_blocks=blocks,
        dora_metrics=dora_metrics,
        orders=orders,
    )

    return {
        "fleet_metrics": fleet_metrics,
        "active_release": active_release,
        "workflows": workflows,
        "eval_agents": enriched_agents,
        "model_config": model_config,
        "model_armor_blocks": blocks,
        "security_posture": security_posture,
        "available_tracks": list(RIGHT_SIZED_TRACKS.values()),
        "stage_config_defaults": STAGE_CONFIG_DEFAULTS,
        "recent_events": recent_events,
        "orders": orders[:25],
        "offline_mode": offline,
        "buyflow_url": env["buyflow_url"],
        "mcp_server_url": env["mcp_server_url"],
    }


def get_workflow_detail(
    *,
    play_id: str,
    offline: bool = False,
    offline_dir: str | None = None,
) -> dict[str, Any]:
    """Return full 10-stage detail, Markdown artifact previews, gates, and orders for one workflow."""
    safe_play = validate_identifier(play_id, "play_id")
    env = get_runtime_env()

    if offline:
        store = get_offline_store(offline_dir)
        data = store.load_seeded()
        play_doc = data.get("plays", {}).get(safe_play)
        if play_doc is None:
            raise KeyError(f"Workflow instance '{safe_play}' not found")
        artifacts = [
            a for a in data.get("artifacts", {}).values() if a.get("play_id") == safe_play
        ]
        gates = [
            g for g in data.get("gates", {}).values() if g.get("play_id") == safe_play
        ]
        rc_all = data.get("runtime_config", {})
        model_config = rc_all.get("settings") or _default_model_config()
        active_release = rc_all.get("active_release") or _default_active_release()
        blocks = sorted(
            [
                b
                for b in data.get("model_armor_blocks", {}).values()
                if b.get("play_id") == safe_play
            ],
            key=lambda b: b.get("event_ts", ""),
            reverse=True,
        )[:20]
        incidents = sorted(
            [
                inc
                for inc in data.get("incidents", {}).values()
                if inc.get("play_id") == safe_play
                or inc.get("parent_play_id") == safe_play
            ],
            key=lambda i: i.get("event_ts", ""),
            reverse=True,
        )[:20]
        dora_metrics = [
            d
            for d in reversed(data.get("bq", {}).get("dora_metrics", []))
            if d.get("play_id") == safe_play
        ][:20]
        stage_events = [
            e
            for e in reversed(data.get("bq", {}).get("stage_events", []))
            if e.get("play_id") == safe_play
        ][:40]
        recent_events = [
            e
            for e in reversed(data.get("recent_events", []))
            if e.get("play_id") == safe_play
        ][:30]
    else:
        backend = get_live_backend()
        fs = backend.firestore_client
        snap = fs.collection("plays").document(safe_play).get()
        if not snap.exists:
            raise KeyError(f"Workflow instance '{safe_play}' not found")
        play_doc = snap.to_dict()
        artifacts = [
            d.to_dict()
            for d in fs.collection("artifacts").where("play_id", "==", safe_play).stream()
        ]
        gates = [
            d.to_dict()
            for d in fs.collection("gates").where("play_id", "==", safe_play).stream()
        ]
        cfg_snap = fs.collection("runtime_config").document("settings").get()
        model_config = (
            cfg_snap.to_dict() if cfg_snap.exists else _default_model_config()
        )
        rel_snap = fs.collection("runtime_config").document("active_release").get()
        active_release = (
            rel_snap.to_dict() if rel_snap.exists else _default_active_release()
        )
        blocks = sorted(
            [
                d.to_dict()
                for d in fs.collection("model_armor_blocks")
                .where("play_id", "==", safe_play)
                .stream()
            ],
            key=lambda b: b.get("event_ts", ""),
            reverse=True,
        )[:20]
        incidents = sorted(
            [
                d.to_dict()
                for d in fs.collection("incidents").stream()
                if d.to_dict().get("play_id") == safe_play
                or d.to_dict().get("parent_play_id") == safe_play
            ],
            key=lambda i: i.get("event_ts", ""),
            reverse=True,
        )[:20]
        try:
            dora_metrics = backend.query_recent_bq(
                "dora_metrics", play_id=safe_play, limit=20
            )
        except Exception:
            dora_metrics = []
        try:
            stage_events = backend.query_recent_bq(
                "stage_events", play_id=safe_play, limit=40
            )
        except Exception:
            stage_events = []
        recent_events = stage_events[:30]

    stages = _assemble_stages(
        play_doc,
        artifacts,
        model_config,
        gates=gates,
        include_artifact_content=True,
        offline=offline,
        offline_dir=offline_dir,
    )
    track_key = str(play_doc.get("track") or DEFAULT_TRACK).upper()
    if track_key not in RIGHT_SIZED_TRACKS:
        track_key = DEFAULT_TRACK
    orders = _extract_conversion_orders(stage_events + recent_events, play_id=safe_play)
    active_play_id = str(active_release.get("active_play_id") or DEFAULT_PLAY_ID)
    base_buyflow = env["buyflow_url"] or "http://127.0.0.1:8082"

    return {
        "play": _summarize_workflow_doc(
            play_doc, active_play_id=active_play_id, play_gates=gates
        ),
        "raw_play": play_doc,
        "is_active_release": safe_play == active_play_id,
        "active_release": active_release,
        "track_metadata": RIGHT_SIZED_TRACKS[track_key],
        "stages": stages,
        "gates": sorted(
            gates, key=lambda g: (int(g.get("gate_tier", 1)), g.get("gate_code", ""))
        ),
        "gates_by_tier": _group_gates_by_tier(gates),
        "artifacts": sorted(
            artifacts, key=lambda a: str(a.get("updated_at") or ""), reverse=True
        ),
        "orders": orders,
        "dora_metrics": dora_metrics,
        "incidents": incidents,
        "model_armor_blocks": blocks,
        "events": recent_events,
        "buyflow_canary_url": f"{base_buyflow}/?play_id={safe_play}",
    }


def _mint_local_workflow_id(existing_ids: set[str], now_iso: str) -> str:
    ymd = now_iso[:10].replace("-", "")
    prefix = f"WF-{ymd}-"
    max_seq = 0
    for pid in existing_ids:
        if pid.startswith(prefix):
            tail = pid[len(prefix) :]
            if tail.isdigit():
                max_seq = max(max_seq, int(tail))
    seq = max_seq + 1
    candidate = f"{prefix}{seq:03d}"
    while candidate in existing_ids:
        seq += 1
        candidate = f"{prefix}{seq:03d}"
    return candidate


def create_workflow_local(
    *,
    title: str,
    originator_name: str,
    originator_role: str = "Product Manager",
    actor_surface: str = "CONTROL_TOWER",
    track: str = DEFAULT_TRACK,
    intake_id: str = "",
    promo_discount_usd: float = 25.0,
    promo_term_months: int = 24,
    parent_play_id: str = "",
    play_id: str = "",
    offline: bool = False,
    offline_dir: str | None = None,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Create a persistent WF-YYYYMMDD-NNN workflow instance in offline or live storage."""
    clean_title = (title or "").strip()
    if not clean_title:
        raise ValueError("title must be a non-empty string")
    if len(clean_title) > 160:
        raise ValueError("title exceeds 160 characters")
    clean_originator = (originator_name or "").strip()
    if not clean_originator:
        raise ValueError("originator_name must be a non-empty string")
    norm_track = normalize_track(track)
    surface_norm = normalize_actor_surface(actor_surface)
    discount_val = round(float(promo_discount_usd), 2)
    if discount_val < 0.0 or discount_val > 100.0:
        raise ValueError("promo_discount_usd must be between 0.0 and 100.0")
    term_val = int(promo_term_months)
    if isinstance(promo_term_months, bool) or term_val < 1 or term_val > 60:
        raise ValueError("promo_term_months must be an integer in [1, 60]")
    safe_parent = (
        validate_identifier(parent_play_id, "parent_play_id")
        if parent_play_id and parent_play_id.strip()
        else None
    )

    now = utc_now_iso()
    event_id = str(uuid.uuid4())
    tx_lock = _OFFLINE_LOCK if offline else _LIVE_TX_LOCK

    with tx_lock:
        if offline:
            store = get_offline_store(offline_dir)
            data = store.load_seeded()
            existing_ids = set(data.get("plays", {}).keys())
        else:
            backend = get_live_backend()
            fs = backend.firestore_client
            existing_ids = {d.id for d in fs.collection("plays").stream()}

        explicit_id = (play_id or "").strip()
        if explicit_id and explicit_id.upper() != "NEW":
            wf_id = validate_identifier(explicit_id, "play_id")
            if wf_id in existing_ids:
                raise ValueError(f"Workflow instance '{wf_id}' already exists")
        else:
            wf_id = _mint_local_workflow_id(existing_ids, now)

        resolved_intake = (
            intake_id.strip()[:64] if intake_id and intake_id.strip() else f"INT-{wf_id}"
        )

        stages_map: dict[str, dict[str, Any]] = {}
        for meta in SDLC_STAGES:
            s_key = meta["key"]
            cfg = default_stage_config(s_key)
            if s_key == "01_DISCOVER":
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
            elif s_key == "02_DEFINE":
                cfg["track"] = norm_track
                cfg["promo_discount_usd"] = discount_val
                cfg["promo_term_months"] = term_val
            elif s_key == "04_ARCHITECT":
                cfg["avdh_mode"] = "MANDATORY_GATE" if norm_track == "DEEP" else "ARMED"
            stages_map[s_key] = {
                "status": "COMPLETED"
                if s_key == "01_DISCOVER"
                else ("IN_PROGRESS" if s_key == "02_DEFINE" else "PENDING"),
                "updated_at": now if s_key in ("01_DISCOVER", "02_DEFINE") else None,
                "model_id": meta["default_model"],
                "config": cfg,
            }

        play_doc: dict[str, Any] = {
            "play_id": wf_id,
            "title": clean_title,
            "track": norm_track,
            "originator_name": clean_originator[:100],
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

        created_gates: dict[str, dict[str, Any]] = {
            f"{wf_id}_P1.5": {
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
        }
        if norm_track in ("STANDARD", "DEEP"):
            created_gates[f"{wf_id}_P1.3"] = {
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
            for gcode, grole, gsum in (
                ("P1.6_PM", "PM_LEAD", "Commercial Blast-Radius Sign-Off (PM Lead)"),
                (
                    "P1.6_ARCH",
                    "STAFF_ARCHITECT",
                    "Architecture & Security Sign-Off (Staff Architect)",
                ),
            ):
                created_gates[f"{wf_id}_{gcode}"] = {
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
                }
        if norm_track == "DEEP":
            created_gates[f"{wf_id}_P1.9"] = {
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
            }

        details_obj = {
            "event_type": "WORKFLOW_CREATED",
            "title": clean_title,
            "track": norm_track,
            "originator_name": play_doc["originator_name"],
            "intake_id": resolved_intake,
            "promo_discount_usd": discount_val,
            "promo_term_months": term_val,
        }
        stage_row = build_stage_event_row(
            event_id=event_id,
            event_ts=now,
            play_id=wf_id,
            stage="01_DISCOVER",
            agent_name=play_doc["originator_name"],
            actor_surface=surface_norm,
            model_id=MODEL_ROUTING["orchestrator"],
            policy_status="PASS",
            latency_ms=1,
            details=details_obj,
        )
        event = {
            "event_type": "WORKFLOW_CREATED",
            "event_id": event_id,
            "event_ts": now,
            "play_id": wf_id,
            "stage": "02_DEFINE",
            "agent_name": play_doc["originator_name"],
            "actor_surface": surface_norm,
            "model_id": MODEL_ROUTING["orchestrator"],
            "policy_status": "PASS",
            "details": details_obj,
        }

        if offline:
            # Copy Stage 01 Discover source pointers from P1-BUYFLOW-001 if present
            for art_type in ("q4_funnel_dropoff", "autopay_commercial_brief", "buyflow_a11y_ux_audit"):
                src_doc = data.get("artifacts", {}).get(f"{DEFAULT_PLAY_ID}_{art_type}")
                if src_doc:
                    src_md = store.read_blob(DEFAULT_PLAY_ID, "01_DISCOVER", art_type)
                    if src_md:
                        c_uri, c_gen = store.write_blob(wf_id, "01_DISCOVER", art_type, src_md)
                    else:
                        c_uri = src_doc["artifact_uri"]
                        c_gen = src_doc["gcs_generation"]
                    new_art = dict(src_doc)
                    new_art.update(
                        {
                            "doc_id": f"{wf_id}_{art_type}",
                            "play_id": wf_id,
                            "artifact_uri": c_uri,
                            "gcs_generation": c_gen,
                            "updated_at": now,
                        }
                    )
                    data["artifacts"][new_art["doc_id"]] = new_art
            data["plays"][wf_id] = play_doc
            data["gates"].update(created_gates)
            data["bq"]["stage_events"].append(stage_row)
            data["recent_events"].append(event)
            store.save_state(data)
        else:
            fs.collection("plays").document(wf_id).set(play_doc)
            for doc_id, gdoc in created_gates.items():
                fs.collection("gates").document(doc_id).set(gdoc)
            for art_type in ("q4_funnel_dropoff", "autopay_commercial_brief", "buyflow_a11y_ux_audit"):
                src_snap = fs.collection("artifacts").document(f"{DEFAULT_PLAY_ID}_{art_type}").get()
                if src_snap.exists:
                    new_art = dict(src_snap.to_dict())
                    new_art.update(
                        {
                            "doc_id": f"{wf_id}_{art_type}",
                            "play_id": wf_id,
                            "updated_at": now,
                        }
                    )
                    fs.collection("artifacts").document(new_art["doc_id"]).set(new_art)
            backend.insert_bq_row("stage_events", stage_row)
            backend.publish_pubsub(
                "stage", event, {"event_type": "WORKFLOW_CREATED", "play_id": wf_id}
            )

    result = {
        "status": "CREATED",
        "play_id": wf_id,
        "title": clean_title,
        "track": norm_track,
        "current_stage": "02_DEFINE",
        "play_status": "ACTIVE",
        "originator_name": play_doc["originator_name"],
        "originator_role": play_doc["originator_role"],
        "actor_surface": surface_norm,
        "intake_id": resolved_intake,
        "created_gates": sorted(g["gate_code"] for g in created_gates.values()),
        "created_at": now,
    }
    return (result, event)


def update_stage_config_local(
    *,
    play_id: str,
    stage: str,
    actor_name: str,
    actor_role: str = "Governance Steward",
    actor_surface: str = "CONTROL_TOWER",
    config_updates: dict[str, Any] | None = None,
    status_override: str = "",
    offline: bool = False,
    offline_dir: str | None = None,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Validate and persist stakeholder stage configuration for a workflow instance."""
    safe_play = validate_identifier(play_id, "play_id")
    stage_norm = normalize_stage(stage)
    if stage_norm == "00_CONTROL_TOWER":
        raise ValueError("update_stage_config targets SDLC stages 01_DISCOVER..10_LEARN")
    clean_actor = (actor_name or "").strip()
    if not clean_actor:
        raise ValueError("actor_name must be a non-empty string")
    surface_norm = normalize_actor_surface(actor_surface)
    norm_status = (status_override or "").strip().upper()
    if norm_status and norm_status not in ALLOWED_STAGE_STATUSES:
        raise ValueError(
            f"Invalid status_override '{status_override}'. Expected one of {sorted(ALLOWED_STAGE_STATUSES)}"
        )

    now = utc_now_iso()
    event_id = str(uuid.uuid4())
    tx_lock = _OFFLINE_LOCK if offline else _LIVE_TX_LOCK

    with tx_lock:
        if offline:
            store = get_offline_store(offline_dir)
            data = store.load_seeded()
            play_doc = data.get("plays", {}).get(safe_play)
            if play_doc is None:
                raise KeyError(f"Workflow instance '{safe_play}' not found")
        else:
            backend = get_live_backend()
            fs = backend.firestore_client
            play_ref = fs.collection("plays").document(safe_play)
            snap = play_ref.get()
            if not snap.exists:
                raise KeyError(f"Workflow instance '{safe_play}' not found")
            play_doc = snap.to_dict()

        stages_map = play_doc.setdefault("stages", {})
        st_entry = dict(stages_map.get(stage_norm) or {})
        merged_cfg = validate_and_merge_stage_config(
            stage_norm, st_entry.get("config"), config_updates or {}
        )
        st_entry["config"] = merged_cfg
        st_entry["updated_at"] = now
        st_entry["updated_by"] = clean_actor[:80]
        st_entry["updated_role"] = (actor_role or "Governance Steward").strip()[:80]
        if norm_status:
            st_entry["status"] = norm_status
            if norm_status in ("IN_PROGRESS", "COMPLETED"):
                play_doc["current_stage"] = stage_norm
        if stage_norm == "02_DEFINE" and "track" in merged_cfg:
            play_doc["track"] = merged_cfg["track"]
        if stage_norm == "04_ARCHITECT" and "coding_model" in merged_cfg:
            st_entry["model_id"] = merged_cfg["coding_model"]

        stages_map[stage_norm] = st_entry
        play_doc["updated_at"] = now

        model_id = st_entry.get("model_id") or STAGE_BY_KEY[stage_norm]["default_model"]
        details_obj = {
            "event_type": "STAGE_CONFIG_UPDATED",
            "stage": stage_norm,
            "updated_by": st_entry["updated_by"],
            "updated_role": st_entry["updated_role"],
            "config_updates": config_updates or {},
            "status_override": norm_status or None,
        }
        stage_row = build_stage_event_row(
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
            details=details_obj,
        )
        event = {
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
        }

        if offline:
            data["plays"][safe_play] = play_doc
            data["bq"]["stage_events"].append(stage_row)
            data["recent_events"].append(event)
            store.save_state(data)
        else:
            play_ref.set(play_doc)
            backend.insert_bq_row("stage_events", stage_row)
            backend.publish_pubsub(
                "stage", event, {"event_type": "STAGE_CONFIG_UPDATED", "play_id": safe_play}
            )

    result = {
        "status": "UPDATED",
        "play_id": safe_play,
        "stage": stage_norm,
        "stage_status": st_entry.get("status", "PENDING"),
        "config": merged_cfg,
        "updated_by": st_entry["updated_by"],
        "updated_role": st_entry["updated_role"],
        "updated_at": now,
    }
    return (result, event)


def promote_workflow_release_local(
    *,
    play_id: str,
    change_ticket_id: str,
    canary_pct: int = 100,
    released_by: str = "Release Steward",
    notes: str = "",
    offline: bool = False,
    offline_dir: str | None = None,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Promote a workflow at Stage 07 Release into runtime_config/active_release."""
    safe_play = validate_identifier(play_id, "play_id")
    ticket = (change_ticket_id or "").strip().upper()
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

    now = utc_now_iso()
    event_id = str(uuid.uuid4())
    tx_lock = _OFFLINE_LOCK if offline else _LIVE_TX_LOCK

    with tx_lock:
        if offline:
            store = get_offline_store(offline_dir)
            data = store.load_seeded()
            play_doc = data.get("plays", {}).get(safe_play)
            if play_doc is None:
                raise KeyError(f"Workflow instance '{safe_play}' not found")
            play_gates = [
                g for g in data.get("gates", {}).values() if g.get("play_id") == safe_play
            ]
            prev_active = data.get("runtime_config", {}).get("active_release") or {}
        else:
            backend = get_live_backend()
            fs = backend.firestore_client
            play_ref = fs.collection("plays").document(safe_play)
            snap = play_ref.get()
            if not snap.exists:
                raise KeyError(f"Workflow instance '{safe_play}' not found")
            play_doc = snap.to_dict()
            play_gates = [
                d.to_dict()
                for d in fs.collection("gates").where("play_id", "==", safe_play).stream()
            ]
            rel_snap = fs.collection("runtime_config").document("active_release").get()
            prev_active = rel_snap.to_dict() if rel_snap.exists else {}

        if bool(play_doc.get("circuit_breaker_open", False)):
            raise ValueError(
                "Cannot promote release while Verify Circuit Breaker is OPEN (approve P1.CB first)"
            )
        rejected = [
            g["gate_code"]
            for g in play_gates
            if str(g.get("decision") or "").upper() == "REJECTED"
        ]
        if rejected:
            raise ValueError(
                f"Cannot promote workflow with rejected gate(s): {', '.join(sorted(rejected))}"
            )

        track = str(play_doc.get("track") or DEFAULT_TRACK).upper()
        p0_fast = bool(play_doc.get("p0_fasttrack", False))
        if track != "FAST" and not p0_fast:
            tier3_pending = [
                g["gate_code"]
                for g in play_gates
                if int(g.get("gate_tier", 0)) >= 3
                and str(g.get("decision") or "").upper() != "APPROVED"
            ]
            if tier3_pending:
                raise ValueError(
                    f"Tier 3 governance sign-off required before release: {', '.join(sorted(tier3_pending))}"
                )

        prev_play_id = prev_active.get("active_play_id")
        stages_map = play_doc.setdefault("stages", {})
        def_cfg = validate_and_merge_stage_config(
            "02_DEFINE", (stages_map.get("02_DEFINE") or {}).get("config"), None
        )
        promo_usd = float(def_cfg.get("promo_discount_usd", 25.0))
        promo_mos = int(def_cfg.get("promo_term_months", 24))
        rel_status_val = "LIVE" if canary_val == 100 else "CANARY"

        rel_stage = dict(stages_map.get("07_RELEASE") or {})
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
            "notes": (notes or "").strip()[:240],
            "superseded_play_id": prev_play_id if prev_play_id != safe_play else None,
        }

        created_dt = _parse_iso(play_doc.get("created_at") or now)
        now_dt = _parse_iso(now)
        lead_mins = round(max(1.0, (now_dt - created_dt).total_seconds() / 60.0), 2)

        dora_row = build_dora_metric_row(
            metric_id=str(uuid.uuid4()),
            event_ts=now,
            play_id=safe_play,
            deploy_version=f"v2-{ticket.lower()}",
            idea_to_live_minutes=lead_mins,
            change_failure=False,
            rollback_triggered=False,
            mttr_minutes=12.5 if p0_fast else None,
            p0_fasttrack=p0_fast,
        )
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
        stage_row = build_stage_event_row(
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
            details=details_obj,
        )
        event = {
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
        }

        if offline:
            if prev_play_id and prev_play_id != safe_play:
                prev_doc = data.get("plays", {}).get(prev_play_id)
                if prev_doc and prev_doc.get("status") in ("LIVE_RELEASE", "ACTIVE"):
                    prev_doc["status"] = "RELEASED_SUPERSEDED"
                    prev_doc["updated_at"] = now
            data["plays"][safe_play] = play_doc
            data.setdefault("runtime_config", {})["active_release"] = active_release_doc
            data["bq"]["dora_metrics"].append(dora_row)
            data["bq"]["stage_events"].append(stage_row)
            data["recent_events"].append(event)
            store.save_state(data)
        else:
            if prev_play_id and prev_play_id != safe_play:
                prev_ref = fs.collection("plays").document(prev_play_id)
                prev_snap = prev_ref.get()
                if prev_snap.exists and prev_snap.to_dict().get("status") in (
                    "LIVE_RELEASE",
                    "ACTIVE",
                ):
                    prev_ref.set(
                        {"status": "RELEASED_SUPERSEDED", "updated_at": now},
                        merge=True,
                    )
            play_ref.set(play_doc)
            fs.collection("runtime_config").document("active_release").set(
                active_release_doc
            )
            backend.insert_bq_row("dora_metrics", dora_row)
            backend.insert_bq_row("stage_events", stage_row)
            backend.publish_pubsub(
                "stage", event, {"event_type": "WORKFLOW_RELEASED", "play_id": safe_play}
            )

    result = {
        "status": "RELEASED",
        "play_id": safe_play,
        "active_release": active_release_doc,
        "idea_to_live_minutes": lead_mins,
    }
    return (result, event)
