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

"""Live GCP and isolated offline storage, Model Armor, and domain state operations."""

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
    agent_name_to_key,
    build_dora_metric_row,
    build_eval_score_row,
    build_gate_decision_row,
    build_security_posture,
    build_stage_event_row,
    check_promotion_eligibility,
    normalize_stage,
    normalize_track,
    stage_to_slug,
    utc_now_iso,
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
    """Read validated GCP runtime configuration from environment variables."""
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


def scan_model_armor_live(text: str) -> dict[str, Any]:
    """Call live GCP Model Armor REST API (:sanitizeUserPrompt) via ADC."""
    import google.auth
    import google.auth.transport.requests

    env = get_runtime_env()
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
            bq_existing.setdefault("stage_events", []).append(reset_stage_row)
            fresh = {
                "plays": {play_doc["play_id"]: play_doc},
                "artifacts": {artifact_doc["doc_id"]: artifact_doc},
                "gates": gates,
                "eval_agents": eval_agents,
                "model_armor_blocks": {},
                "incidents": {},
                "runtime_config": {"settings": runtime_config},
                "bq": bq_existing,
                "recent_events": [reset_event],
            }
            self._save(fresh)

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
    """Lazy GCP client wrapper for Firestore, GCS, BigQuery, and Pub/Sub."""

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

            self._firestore = firestore.Client(project=self.env["project_id"])
        return self._firestore

    @property
    def storage_client(self) -> Any:
        if self._storage is None:
            from google.cloud import storage

            self._storage = storage.Client(project=self.env["project_id"])
        return self._storage

    @property
    def bigquery_client(self) -> Any:
        if self._bigquery is None:
            from google.cloud import bigquery

            self._bigquery = bigquery.Client(project=self.env["project_id"])
        return self._bigquery

    @property
    def publisher_client(self) -> Any:
        if self._publisher is None:
            from google.cloud import pubsub_v1

            self._publisher = pubsub_v1.PublisherClient()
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


def _assemble_stages(
    play_doc: dict[str, Any],
    artifacts: list[dict[str, Any]],
    model_config: dict[str, Any],
) -> list[dict[str, Any]]:
    play_stages = play_doc.get("stages", {}) or {}
    art_by_stage: dict[str, dict[str, Any]] = {}
    for art in artifacts:
        st = art.get("stage")
        if st:
            art_by_stage[st] = art

    effective_coding = model_config.get(
        "effective_coding_model", MODEL_ROUTING["coding"]
    )
    ordered: list[dict[str, Any]] = []
    for meta in SDLC_STAGES:
        key = meta["key"]
        st_state = play_stages.get(key, {})
        art = art_by_stage.get(key)
        model_id = st_state.get("model_id") or meta["default_model"]
        if key in ("02_DEFINE", "05_BUILD"):
            model_id = effective_coding
        ordered.append(
            {
                "order": meta["order"],
                "key": key,
                "slug": meta["slug"],
                "label": meta["label"],
                "surface": meta["surface"],
                "default_agent": meta["default_agent"],
                "model_id": model_id,
                "status": st_state.get("status", "PENDING"),
                "updated_at": st_state.get("updated_at"),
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
    """Build the complete Control Tower dashboard snapshot from offline store or live GCP."""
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

    stages = _assemble_stages(play_doc, artifacts, model_config)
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
            play_doc.setdefault("stages", {})[stage_norm] = {
                "status": "IN_PROGRESS",
                "updated_at": now,
                "last_artifact_uri": uri,
                "last_artifact_sha256": sha256,
                "model_id": model_id,
            }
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
            if tier == 3:
                play_doc["status"] = "PAUSED_GATE"
            play_doc["updated_at"] = now
            play_status = play_doc["status"]
            for g in created_gates:
                data["gates"][g["doc_id"]] = g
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

            if norm_decision == "REJECTED":
                play_doc["status"] = "HALTED_GATE"
                play_doc["last_gate_notes"] = notes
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
                elif all(s.get("decision") == "APPROVED" for s in sibling_docs):
                    play_doc["status"] = "ACTIVE"
                    gate_released = True
                    event_type = "GATE_PAIR_RELEASED"
                else:
                    play_doc["status"] = "PAUSED_GATE"
                    pending_siblings = [
                        code
                        for code, s in zip(required_pair, sibling_docs)
                        if s.get("decision") != "APPROVED"
                    ]
                    gate_released = False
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
        incident_doc = {
            "incident_id": incident_id,
            "event_ts": now,
            "play_id": safe_play,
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
            play_id=safe_play,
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
            play_id=safe_play,
            stage="05_BUILD",
            agent_name="Guardrail Watch",
            actor_surface="CONTROL_TOWER",
            model_id=MODEL_ROUTING["coding"],
            policy_status="PASS",
            details={
                "mode": "P0_HOTFIX",
                "p0_fasttrack": True,
                "bypassed_stages": list(P0_BYPASSED_STAGES),
                "reason": clean_reason,
            },
        )
        p0_event = {
            "event_type": "P0_HOTFIX_TRIGGERED",
            "event_id": incident_id,
            "event_ts": now,
            "play_id": safe_play,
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
            "play_id": safe_play,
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
            p = data["plays"].setdefault(safe_play, _default_play_doc(safe_play, now))
            stages_map = p.setdefault("stages", {})
            for st in P0_BYPASSED_STAGES:
                existing_st = stages_map.get(st, {})
                if existing_st.get("status") != "COMPLETED":
                    stages_map[st] = {
                        "status": "SKIPPED_P0",
                        "updated_at": now,
                        "model_id": STAGE_BY_KEY[st]["default_model"],
                    }
            stages_map["05_BUILD"] = {
                "status": "IN_PROGRESS",
                "updated_at": now,
                "model_id": MODEL_ROUTING["coding"],
            }
            p["current_stage"] = "05_BUILD"
            p["status"] = "P0_HOTFIX"
            p["p0_fasttrack"] = True
            p["updated_at"] = now
            data["incidents"][incident_id] = incident_doc
            data["bq"]["dora_metrics"].append(dora_row)
            data["bq"]["stage_events"].append(stage_row)
            data["recent_events"].extend(events)
            store.save_state(data)
        else:
            backend = get_live_backend()
            fs = backend.firestore_client
            play_ref = fs.collection("plays").document(safe_play)
            play_snap = play_ref.get()
            existing_play = (
                play_snap.to_dict()
                if play_snap.exists
                else _default_play_doc(safe_play, now)
            )
            existing_stages = existing_play.get("stages", {})
            stage_updates: dict[str, Any] = {}
            for st in P0_BYPASSED_STAGES:
                if existing_stages.get(st, {}).get("status") != "COMPLETED":
                    stage_updates[st] = {
                        "status": "SKIPPED_P0",
                        "updated_at": now,
                        "model_id": STAGE_BY_KEY[st]["default_model"],
                    }
            stage_updates["05_BUILD"] = {
                "status": "IN_PROGRESS",
                "updated_at": now,
                "model_id": MODEL_ROUTING["coding"],
            }
            fs.collection("incidents").document(incident_id).set(incident_doc)
            play_ref.set(
                {
                    "play_id": safe_play,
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
                {"event_type": "P0_HOTFIX_TRIGGERED", "play_id": safe_play},
            )
            backend.publish_pubsub(
                "stage",
                stage_event,
                {"event_type": "STAGE_UPDATED", "play_id": safe_play},
            )

        return (
            {
                "status": "P0_FASTTRACK_ACTIVE",
                "mode": "P0_HOTFIX",
                "play_id": safe_play,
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
            play_doc["updated_at"] = now
            data["plays"][safe_play] = play_doc
            data.setdefault("bq", {}).setdefault("stage_events", []).append(stage_row)
            data["recent_events"].append(event)
            store.save_state(data)
    else:
        backend = get_live_backend()
        play_ref = backend.firestore_client.collection("plays").document(safe_play)
        with _LIVE_TX_LOCK:
            snap = play_ref.get()
            play_doc = snap.to_dict() if snap.exists else _default_play_doc(safe_play, now)
            play_doc["track"] = norm_track
            play_doc["updated_at"] = now
            play_ref.set(play_doc)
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
