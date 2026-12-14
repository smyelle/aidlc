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
"""Google Cloud persistence backends (GCS, Firestore, BigQuery, Pub/Sub) and offline store."""

from __future__ import annotations

import contextlib
import hashlib
import json
import logging
import os
import tempfile
import threading
import time
from abc import ABC, abstractmethod
from collections.abc import Iterator
from typing import Any

from aidlc_mcp.config import (
    BQ_TABLES,
    PUBSUB_TOPICS,
    Settings,
    get_settings,
    utc_now_iso,
    validate_identifier,
)

logger = logging.getLogger(__name__)

_PROCESS_OFFLINE_DIR: str | None = None
_BACKEND_LOCK = threading.Lock()
_OFFLINE_BACKENDS: dict[str, "OfflineBackend"] = {}
_GCP_BACKENDS: dict[tuple[str, str, str], "GcpBackend"] = {}


# ---------------------------------------------------------------------------
# BigQuery Row Builders (Exact Schema Match to infra/02_bq_schema.sql)
# ---------------------------------------------------------------------------


def build_stage_event_row(
    *,
    event_id: str,
    event_ts: str,
    play_id: str,
    stage: str,
    agent_name: str | None = None,
    actor_surface: str | None = None,
    model_id: str | None = None,
    artifact_uri: str | None = None,
    artifact_sha256: str | None = None,
    policy_status: str | None = None,
    latency_ms: int | None = None,
    details_json: str | None = None,
) -> dict[str, Any]:
    """Construct a validated BigQuery stage_events row."""
    if not event_id or not event_ts or not play_id or not stage:
        raise ValueError("stage_events requires event_id, event_ts, play_id, stage")
    return {
        "event_id": str(event_id),
        "event_ts": str(event_ts),
        "play_id": str(play_id),
        "stage": str(stage),
        "agent_name": str(agent_name) if agent_name is not None else None,
        "actor_surface": str(actor_surface) if actor_surface is not None else None,
        "model_id": str(model_id) if model_id is not None else None,
        "artifact_uri": str(artifact_uri) if artifact_uri is not None else None,
        "artifact_sha256": str(artifact_sha256) if artifact_sha256 is not None else None,
        "policy_status": str(policy_status) if policy_status is not None else None,
        "latency_ms": max(0, int(latency_ms)) if latency_ms is not None else None,
        "details_json": str(details_json) if details_json is not None else None,
    }


def build_gate_decision_row(
    *,
    decision_id: str,
    event_ts: str,
    play_id: str,
    gate_code: str,
    blast_radius: str,
    gate_tier: int,
    owner_role: str,
    decision: str,
    decided_by: str | None = None,
    wait_seconds: int | None = None,
    notes: str | None = None,
) -> dict[str, Any]:
    """Construct a validated BigQuery gate_decisions row."""
    if not all([decision_id, event_ts, play_id, gate_code, blast_radius, owner_role, decision]):
        raise ValueError("gate_decisions missing required NOT NULL fields")
    return {
        "decision_id": str(decision_id),
        "event_ts": str(event_ts),
        "play_id": str(play_id),
        "gate_code": str(gate_code),
        "blast_radius": str(blast_radius),
        "gate_tier": int(gate_tier),
        "owner_role": str(owner_role),
        "decision": str(decision),
        "decided_by": str(decided_by) if decided_by is not None else None,
        "wait_seconds": max(0, int(wait_seconds)) if wait_seconds is not None else None,
        "notes": str(notes) if notes is not None else None,
    }


def build_eval_score_row(
    *,
    eval_id: str,
    event_ts: str,
    agent_name: str,
    stage: str,
    current_tier: str,
    human_agreement_pct: float | None = None,
    rework_required: bool | None = None,
    policy_violation: bool | None = None,
    promoted_to: str | None = None,
    promoted_by: str | None = None,
) -> dict[str, Any]:
    """Construct a validated BigQuery eval_scores row."""
    if not all([eval_id, event_ts, agent_name, stage, current_tier]):
        raise ValueError("eval_scores missing required NOT NULL fields")
    return {
        "eval_id": str(eval_id),
        "event_ts": str(event_ts),
        "agent_name": str(agent_name),
        "stage": str(stage),
        "current_tier": str(current_tier),
        "human_agreement_pct": (
            float(human_agreement_pct) if human_agreement_pct is not None else None
        ),
        "rework_required": (
            bool(rework_required) if rework_required is not None else None
        ),
        "policy_violation": (
            bool(policy_violation) if policy_violation is not None else None
        ),
        "promoted_to": str(promoted_to) if promoted_to is not None else None,
        "promoted_by": str(promoted_by) if promoted_by is not None else None,
    }


def build_dora_metric_row(
    *,
    metric_id: str,
    event_ts: str,
    play_id: str,
    deploy_version: str | None = None,
    idea_to_live_minutes: float | None = None,
    change_failure: bool | None = None,
    rollback_triggered: bool | None = None,
    mttr_minutes: float | None = None,
    p0_fasttrack: bool | None = None,
) -> dict[str, Any]:
    """Construct a validated BigQuery dora_metrics row."""
    if not all([metric_id, event_ts, play_id]):
        raise ValueError("dora_metrics missing required NOT NULL fields")
    return {
        "metric_id": str(metric_id),
        "event_ts": str(event_ts),
        "play_id": str(play_id),
        "deploy_version": str(deploy_version) if deploy_version is not None else None,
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


# ---------------------------------------------------------------------------
# Abstract Storage Interface
# ---------------------------------------------------------------------------


class StorageBackend(ABC):
    """Unified persistence contract across GCS, Firestore, BigQuery, and Pub/Sub."""

    @property
    @abstractmethod
    def is_offline(self) -> bool:
        """Return True if this backend operates in offline mode."""

    @abstractmethod
    def upload_markdown_artifact(
        self,
        *,
        play_id: str,
        stage_canonical: str,
        stage_slug: str,
        artifact_type: str,
        author_role: str,
        markdown_content: str,
    ) -> dict[str, str]:
        """Upload Markdown to versioned GCS and return uri, generation, sha256."""

    @abstractmethod
    def download_markdown_artifact(self, artifact_uri: str) -> tuple[str, str]:
        """Download Markdown text from GCS and return (content, computed_sha256)."""

    @abstractmethod
    def get_doc(self, collection: str, doc_id: str) -> dict[str, Any] | None:
        """Fetch a Firestore document by collection and document ID."""

    @abstractmethod
    def set_doc(
        self, collection: str, doc_id: str, data: dict[str, Any], merge: bool = False
    ) -> None:
        """Write or merge a Firestore document."""

    @abstractmethod
    def list_docs(self, collection: str) -> list[dict[str, Any]]:
        """List all documents in a Firestore collection."""

    @abstractmethod
    def insert_bq_row(self, table_name: str, row: dict[str, Any]) -> None:
        """Insert a single row into an allowlisted BigQuery telemetry table."""

    @abstractmethod
    def query_bq_by_play(
        self, table_name: str, play_id: str, limit: int = 50
    ) -> list[dict[str, Any]]:
        """Run a parameterized BigQuery SELECT filtered by play_id."""

    @abstractmethod
    def publish_event(self, topic_key: str, payload: dict[str, Any]) -> str:
        """Publish a UTF-8 JSON event to one of the 4 Pub/Sub topics."""

    @contextlib.contextmanager
    def transaction_lock(self) -> Iterator[None]:
        """Acquire a reentrant lock guarding multi-step read-modify-write ops."""
        yield


# ---------------------------------------------------------------------------
# Isolated Offline Backend (Deterministic Local State)
# ---------------------------------------------------------------------------


def _safe_join_under(root_dir: str, *parts: str) -> str:
    """Join path segments and enforce strict containment inside root_dir."""
    root_real = os.path.realpath(root_dir)
    candidate = os.path.realpath(os.path.join(root_real, *parts))
    if candidate != root_real and not candidate.startswith(root_real + os.sep):
        raise ValueError("Path escapes sandbox directory")
    return candidate


class OfflineBackend(StorageBackend):
    """Thread-safe local JSON/file backend for AIDLC_OFFLINE=true and tests."""

    def __init__(self, base_dir: str, bucket: str) -> None:
        self.base_dir = os.path.realpath(base_dir)
        self.bucket = bucket
        self._lock = threading.RLock()
        for sub in ("firestore", "gcs", "bigquery", "pubsub"):
            os.makedirs(os.path.join(self.base_dir, sub), exist_ok=True)

    @property
    def is_offline(self) -> bool:
        return True

    @contextlib.contextmanager
    def transaction_lock(self) -> Iterator[None]:
        with self._lock:
            yield

    def upload_markdown_artifact(
        self,
        *,
        play_id: str,
        stage_canonical: str,
        stage_slug: str,
        artifact_type: str,
        author_role: str,
        markdown_content: str,
    ) -> dict[str, str]:
        safe_play = validate_identifier(play_id, "play_id")
        safe_type = validate_identifier(artifact_type, "artifact_type")
        safe_slug = validate_identifier(stage_slug, "stage_slug")
        raw_bytes = markdown_content.encode("utf-8")
        sha256 = hashlib.sha256(raw_bytes).hexdigest()
        generation = str(time.time_ns() // 1000)
        object_path = f"plays/{safe_play}/{safe_slug}/{safe_type}.md"
        artifact_uri = f"gs://{self.bucket}/{object_path}"

        with self._lock:
            file_path = _safe_join_under(
                self.base_dir, "gcs", self.bucket, "plays", safe_play, safe_slug, f"{safe_type}.md"
            )
            os.makedirs(os.path.dirname(file_path), exist_ok=True)
            with open(file_path, "wb") as f:
                f.write(raw_bytes)
            meta_path = file_path + ".meta.json"
            with open(meta_path, "w", encoding="utf-8") as mf:
                json.dump(
                    {
                        "play_id": safe_play,
                        "stage": stage_canonical,
                        "artifact_type": safe_type,
                        "author_role": author_role,
                        "sha256": sha256,
                        "generation": generation,
                        "updated_at": utc_now_iso(),
                    },
                    mf,
                    indent=2,
                )
        return {
            "artifact_uri": artifact_uri,
            "gcs_generation": generation,
            "sha256": sha256,
        }

    def download_markdown_artifact(self, artifact_uri: str) -> tuple[str, str]:
        prefix = f"gs://{self.bucket}/"
        if not artifact_uri.startswith(prefix):
            raise ValueError(f"Unexpected artifact URI bucket: {artifact_uri}")
        rel_path = artifact_uri[len(prefix) :]
        parts = [p for p in rel_path.split("/") if p]
        if not parts or any(p in {".", ".."} for p in parts):
            raise ValueError("Invalid artifact URI path")
        with self._lock:
            file_path = _safe_join_under(self.base_dir, "gcs", self.bucket, *parts)
            if not os.path.exists(file_path):
                raise FileNotFoundError(f"Artifact object not found: {artifact_uri}")
            with open(file_path, "rb") as f:
                raw_bytes = f.read()
        return raw_bytes.decode("utf-8"), hashlib.sha256(raw_bytes).hexdigest()

    def _doc_path(self, collection: str, doc_id: str) -> str:
        safe_col = validate_identifier(collection, "collection")
        safe_id = validate_identifier(doc_id, "doc_id")
        return _safe_join_under(
            self.base_dir, "firestore", safe_col, f"{safe_id}.json"
        )

    def get_doc(self, collection: str, doc_id: str) -> dict[str, Any] | None:
        with self._lock:
            path = self._doc_path(collection, doc_id)
            if not os.path.exists(path):
                return None
            with open(path, "r", encoding="utf-8") as f:
                return json.load(f)

    def set_doc(
        self, collection: str, doc_id: str, data: dict[str, Any], merge: bool = False
    ) -> None:
        with self._lock:
            path = self._doc_path(collection, doc_id)
            os.makedirs(os.path.dirname(path), exist_ok=True)
            payload = dict(data)
            if merge and os.path.exists(path):
                with open(path, "r", encoding="utf-8") as f:
                    existing = json.load(f)
                existing.update(payload)
                payload = existing
            with open(path, "w", encoding="utf-8") as f:
                json.dump(payload, f, indent=2)

    def list_docs(self, collection: str) -> list[dict[str, Any]]:
        safe_col = validate_identifier(collection, "collection")
        col_dir = _safe_join_under(self.base_dir, "firestore", safe_col)
        with self._lock:
            if not os.path.isdir(col_dir):
                return []
            docs: list[dict[str, Any]] = []
            for entry in sorted(os.listdir(col_dir)):
                if not entry.endswith(".json"):
                    continue
                path = _safe_join_under(col_dir, entry)
                with open(path, "r", encoding="utf-8") as f:
                    docs.append(json.load(f))
            return docs

    def insert_bq_row(self, table_name: str, row: dict[str, Any]) -> None:
        if table_name not in BQ_TABLES:
            raise ValueError(f"Unsupported BigQuery table: {table_name}")
        path = _safe_join_under(self.base_dir, "bigquery", f"{table_name}.jsonl")
        with self._lock:
            with open(path, "a", encoding="utf-8") as f:
                f.write(json.dumps(row) + "\n")

    def read_bq_rows(self, table_name: str) -> list[dict[str, Any]]:
        """Read all offline BigQuery rows for a table (useful for testing)."""
        if table_name not in BQ_TABLES:
            raise ValueError(f"Unsupported BigQuery table: {table_name}")
        path = _safe_join_under(self.base_dir, "bigquery", f"{table_name}.jsonl")
        with self._lock:
            if not os.path.exists(path):
                return []
            with open(path, "r", encoding="utf-8") as f:
                return [json.loads(line) for line in f if line.strip()]

    def query_bq_by_play(
        self, table_name: str, play_id: str, limit: int = 50
    ) -> list[dict[str, Any]]:
        rows = self.read_bq_rows(table_name)
        filtered = [r for r in rows if r.get("play_id") == play_id]
        return filtered[-max(1, int(limit)) :]

    def publish_event(self, topic_key: str, payload: dict[str, Any]) -> str:
        if topic_key not in PUBSUB_TOPICS:
            raise ValueError(f"Unknown Pub/Sub topic key: {topic_key}")
        topic_name = PUBSUB_TOPICS[topic_key]
        path = _safe_join_under(self.base_dir, "pubsub", f"{topic_name}.jsonl")
        msg_id = f"offline-{time.time_ns()}"
        record = {"message_id": msg_id, "topic": topic_name, "payload": payload}
        with self._lock:
            with open(path, "a", encoding="utf-8") as f:
                f.write(json.dumps(record) + "\n")
        return msg_id

    def read_published_events(self, topic_key: str) -> list[dict[str, Any]]:
        """Read published offline Pub/Sub messages for a topic key."""
        if topic_key not in PUBSUB_TOPICS:
            raise ValueError(f"Unknown Pub/Sub topic key: {topic_key}")
        topic_name = PUBSUB_TOPICS[topic_key]
        path = _safe_join_under(self.base_dir, "pubsub", f"{topic_name}.jsonl")
        with self._lock:
            if not os.path.exists(path):
                return []
            with open(path, "r", encoding="utf-8") as f:
                return [json.loads(line) for line in f if line.strip()]


# ---------------------------------------------------------------------------
# Live Google Cloud Backend (GCS, Firestore Native, BigQuery, Pub/Sub)
# ---------------------------------------------------------------------------


class GcpBackend(StorageBackend):
    """Live Google Cloud backend using Application Default Credentials (ADC)."""

    def __init__(self, settings: Settings) -> None:
        from google.cloud import bigquery, firestore, pubsub_v1, storage

        self.settings = settings
        self.project_id = settings.project_id
        self.bucket_name = settings.artifact_bucket
        self.bq_dataset = settings.bq_dataset

        self._storage_client = storage.Client(project=self.project_id)
        self._firestore_client = firestore.Client(project=self.project_id)
        self._bq_client = bigquery.Client(project=self.project_id)
        self._publisher = pubsub_v1.PublisherClient()
        self._lock = threading.RLock()

    @property
    def is_offline(self) -> bool:
        return False

    @contextlib.contextmanager
    def transaction_lock(self) -> Iterator[None]:
        with self._lock:
            yield

    def upload_markdown_artifact(
        self,
        *,
        play_id: str,
        stage_canonical: str,
        stage_slug: str,
        artifact_type: str,
        author_role: str,
        markdown_content: str,
    ) -> dict[str, str]:
        safe_play = validate_identifier(play_id, "play_id")
        safe_type = validate_identifier(artifact_type, "artifact_type")
        safe_slug = validate_identifier(stage_slug, "stage_slug")
        raw_bytes = markdown_content.encode("utf-8")
        sha256 = hashlib.sha256(raw_bytes).hexdigest()

        object_path = f"plays/{safe_play}/{safe_slug}/{safe_type}.md"
        bucket = self._storage_client.bucket(self.bucket_name)
        blob = bucket.blob(object_path)
        blob.metadata = {
            "play_id": safe_play,
            "stage": stage_canonical,
            "artifact_type": safe_type,
            "author_role": author_role,
            "sha256": sha256,
        }
        blob.upload_from_string(
            raw_bytes,
            content_type="text/markdown; charset=utf-8",
        )
        generation = str(blob.generation or "")
        artifact_uri = f"gs://{self.bucket_name}/{object_path}"
        return {
            "artifact_uri": artifact_uri,
            "gcs_generation": generation,
            "sha256": sha256,
        }

    def download_markdown_artifact(self, artifact_uri: str) -> tuple[str, str]:
        prefix = f"gs://{self.bucket_name}/"
        if not artifact_uri.startswith(prefix):
            raise ValueError(f"Unexpected artifact URI bucket: {artifact_uri}")
        object_path = artifact_uri[len(prefix) :]
        bucket = self._storage_client.bucket(self.bucket_name)
        blob = bucket.blob(object_path)
        raw_bytes = blob.download_as_bytes()
        return raw_bytes.decode("utf-8"), hashlib.sha256(raw_bytes).hexdigest()

    def get_doc(self, collection: str, doc_id: str) -> dict[str, Any] | None:
        safe_col = validate_identifier(collection, "collection")
        safe_id = validate_identifier(doc_id, "doc_id")
        snap = self._firestore_client.collection(safe_col).document(safe_id).get()
        if not snap.exists:
            return None
        return snap.to_dict() or {}

    def set_doc(
        self, collection: str, doc_id: str, data: dict[str, Any], merge: bool = False
    ) -> None:
        safe_col = validate_identifier(collection, "collection")
        safe_id = validate_identifier(doc_id, "doc_id")
        self._firestore_client.collection(safe_col).document(safe_id).set(
            data, merge=merge
        )

    def list_docs(self, collection: str) -> list[dict[str, Any]]:
        safe_col = validate_identifier(collection, "collection")
        return [
            snap.to_dict() or {}
            for snap in self._firestore_client.collection(safe_col).stream()
        ]

    def insert_bq_row(self, table_name: str, row: dict[str, Any]) -> None:
        if table_name not in BQ_TABLES:
            raise ValueError(f"Unsupported BigQuery table: {table_name}")
        table_id = f"{self.project_id}.{self.bq_dataset}.{table_name}"
        errors = self._bq_client.insert_rows_json(table_id, [row])
        if errors:
            logger.error(
                "BigQuery insert_rows_json failed for %s: %s", table_id, errors
            )
            raise RuntimeError(
                f"BigQuery streaming insert failed for {table_name}: {errors}"
            )

    def query_bq_by_play(
        self, table_name: str, play_id: str, limit: int = 50
    ) -> list[dict[str, Any]]:
        if table_name not in BQ_TABLES:
            raise ValueError(f"Unsupported BigQuery table: {table_name}")
        if table_name == "eval_scores":
            raise ValueError("eval_scores is not keyed by play_id")
        from google.cloud import bigquery

        safe_play = validate_identifier(play_id, "play_id")
        table_ref = f"`{self.project_id}.{self.bq_dataset}.{table_name}`"
        sql = (
            f"SELECT * FROM {table_ref} "
            "WHERE play_id = @play_id "
            "ORDER BY event_ts DESC "
            "LIMIT @row_limit"
        )
        job_config = bigquery.QueryJobConfig(
            query_parameters=[
                bigquery.ScalarQueryParameter("play_id", "STRING", safe_play),
                bigquery.ScalarQueryParameter(
                    "row_limit", "INT64", max(1, min(int(limit), 500))
                ),
            ]
        )
        result = self._bq_client.query(sql, job_config=job_config).result()
        return [dict(row.items()) for row in result]

    def publish_event(self, topic_key: str, payload: dict[str, Any]) -> str:
        if topic_key not in PUBSUB_TOPICS:
            raise ValueError(f"Unknown Pub/Sub topic key: {topic_key}")
        topic_path = self._publisher.topic_path(
            self.project_id, PUBSUB_TOPICS[topic_key]
        )
        data = json.dumps(payload).encode("utf-8")
        attrs = {
            "event_type": str(payload.get("event_type", "")),
            "play_id": str(payload.get("play_id", "")),
        }
        future = self._publisher.publish(topic_path, data=data, **attrs)
        return str(future.result(timeout=15.0))


def _resolve_offline_dir(settings: Settings) -> str:
    """Resolve an isolated offline directory (never mutates repo files)."""
    global _PROCESS_OFFLINE_DIR
    if settings.offline_dir:
        os.makedirs(settings.offline_dir, exist_ok=True)
        return os.path.realpath(settings.offline_dir)
    if _PROCESS_OFFLINE_DIR is None:
        _PROCESS_OFFLINE_DIR = tempfile.mkdtemp(prefix="aidlc_offline_")
    return _PROCESS_OFFLINE_DIR


def get_backend(explicit_offline: bool | None = None) -> StorageBackend:
    """Return the active StorageBackend (live Google Cloud or isolated offline store)."""
    settings = get_settings(explicit_offline=explicit_offline)
    with _BACKEND_LOCK:
        if settings.offline:
            offline_dir = _resolve_offline_dir(settings)
            backend = _OFFLINE_BACKENDS.get(offline_dir)
            if backend is None:
                backend = OfflineBackend(
                    base_dir=offline_dir, bucket=settings.artifact_bucket
                )
                _OFFLINE_BACKENDS[offline_dir] = backend
            return backend

        key = (settings.project_id, settings.artifact_bucket, settings.bq_dataset)
        gcp_backend = _GCP_BACKENDS.get(key)
        if gcp_backend is None:
            gcp_backend = GcpBackend(settings)
            _GCP_BACKENDS[key] = gcp_backend
        return gcp_backend
