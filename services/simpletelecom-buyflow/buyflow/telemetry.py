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

"""Conversion telemetry builder, BigQuery/PubSub emitter, and isolated offline store."""

from __future__ import annotations

import collections
import json
import logging
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from buyflow.config import (
    Settings,
    get_offline_dir,
    resolve_gcp_credentials,
    validate_gcp_identifier,
)

logger = logging.getLogger(__name__)

STAGE_EVENTS_TABLE = "stage_events"
STAGE_OPERATE = "09_OPERATE"
AGENT_NAME = "SimpleTelecom Buyflow"
ACTOR_SURFACE = "ANTIGRAVITY"
POLICY_STATUS_PASS = "PASS"
EVENT_TYPE_CONVERSION = "CONVERSION_TELEMETRY"

STAGE_EVENTS_COLUMNS: tuple[str, ...] = (
    "event_id",
    "event_ts",
    "play_id",
    "stage",
    "agent_name",
    "actor_surface",
    "model_id",
    "artifact_uri",
    "artifact_sha256",
    "policy_status",
    "latency_ms",
    "details_json",
)

_MAX_MEMORY_RECORDS = 200
_MAX_OFFLINE_RECORDS = 500


def utc_now_iso() -> str:
  """Return current UTC timestamp formatted as ISO-8601 with microseconds + Z."""
  return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def mask_email(email: str) -> str:
  """Mask an email address before persisting or displaying in telemetry."""
  cleaned = (email or "").strip()
  if "@" not in cleaned:
    return "***"
  local, domain = cleaned.split("@", 1)
  prefix = local[0] if local else "*"
  return f"{prefix}***@{domain}"


def build_stage_event_row(
    *,
    play_id: str,
    order_id: str,
    quote: dict[str, Any],
    customer_email: str,
    latency_ms: int,
    model_id: str = "gemini-3.5-flash-lite",
    event_id: str | None = None,
    event_ts: str | None = None,
) -> tuple[dict[str, Any], dict[str, Any]]:
  """Build a schema-validated BigQuery stage_events row and Pub/Sub payload."""
  resolved_event_id = event_id or str(uuid.uuid4())
  resolved_event_ts = event_ts or utc_now_iso()
  safe_latency = max(0, int(latency_ms))

  details: dict[str, Any] = {
      "event_type": EVENT_TYPE_CONVERSION,
      "order_id": order_id,
      "plan_id": quote["plan_id"],
      "plan_name": quote["plan_name"],
      "bundle_mobile": bool(quote["bundle_mobile"]),
      "autopay_enabled": bool(quote["autopay_enabled"]),
      "promo_applied": bool(quote["promo_applied"]),
      "promo_code": quote["promo_code"],
      "autopay_discount": float(quote["autopay_discount"]),
      "bundle_promo_discount": float(quote["bundle_promo_discount"]),
      "total_discount": float(quote["total_discount"]),
      "monthly_total": float(quote["monthly_total"]),
      "buyflow_version": str(quote.get("version", "v2")),
      "customer_email_masked": mask_email(customer_email),
  }

  bq_row: dict[str, Any] = {
      "event_id": resolved_event_id,
      "event_ts": resolved_event_ts,
      "play_id": play_id,
      "stage": STAGE_OPERATE,
      "agent_name": AGENT_NAME,
      "actor_surface": ACTOR_SURFACE,
      "model_id": model_id,
      "artifact_uri": None,
      "artifact_sha256": None,
      "policy_status": POLICY_STATUS_PASS,
      "latency_ms": safe_latency,
      "details_json": json.dumps(details, sort_keys=True),
  }

  validate_stage_event_row(bq_row)

  pubsub_payload: dict[str, Any] = {
      "event_type": EVENT_TYPE_CONVERSION,
      "event_id": resolved_event_id,
      "event_ts": resolved_event_ts,
      "play_id": play_id,
      "stage": STAGE_OPERATE,
      "agent_name": AGENT_NAME,
      "actor_surface": ACTOR_SURFACE,
      "model_id": model_id,
      "artifact_type": None,
      "artifact_uri": None,
      "artifact_sha256": None,
      "policy_status": POLICY_STATUS_PASS,
      "details": details,
  }
  return bq_row, pubsub_payload


def validate_stage_event_row(row: dict[str, Any]) -> None:
  """Strictly validate a BigQuery stage_events row before streaming insert."""
  expected_keys = set(STAGE_EVENTS_COLUMNS)
  actual_keys = set(row.keys())
  if actual_keys != expected_keys:
    missing = sorted(expected_keys - actual_keys)
    extra = sorted(actual_keys - expected_keys)
    raise ValueError(
        f"stage_events row schema mismatch: missing={missing}, extra={extra}"
    )

  for required in ("event_id", "event_ts", "play_id", "stage"):
    if not isinstance(row[required], str) or not row[required].strip():
      raise ValueError(f"stage_events.{required} must be a non-empty string.")

  if row["latency_ms"] is not None and (
      isinstance(row["latency_ms"], bool)
      or not isinstance(row["latency_ms"], int)
      or row["latency_ms"] < 0
  ):
    raise ValueError("stage_events.latency_ms must be a non-negative int.")


class TelemetryStore:
  """Handles live BigQuery/PubSub telemetry emission and isolated offline state."""

  def __init__(
      self,
      bq_client: Any | None = None,
      pubsub_publisher: Any | None = None,
  ) -> None:
    self._bq_client = bq_client
    self._pubsub_publisher = pubsub_publisher
    self._lock = threading.Lock()
    self._live_recent: collections.deque[dict[str, Any]] = collections.deque(
        maxlen=_MAX_MEMORY_RECORDS
    )

  def _get_bq_client(self, project_id: str) -> Any:
    if self._bq_client is None:
      from google.cloud import bigquery  # pylint: disable=import-outside-toplevel

      self._bq_client = bigquery.Client(
          project=project_id,
          credentials=resolve_gcp_credentials(project_id),
      )
    return self._bq_client

  def _get_pubsub_publisher(self) -> Any:
    if self._pubsub_publisher is None:
      from google.cloud import pubsub_v1  # pylint: disable=import-outside-toplevel

      self._pubsub_publisher = pubsub_v1.PublisherClient(
          credentials=resolve_gcp_credentials()
      )
    return self._pubsub_publisher

  def _offline_file_path(self) -> Path:
    return get_offline_dir() / "buyflow_telemetry.json"

  def _read_offline_records(self) -> list[dict[str, Any]]:
    path = self._offline_file_path()
    if not path.exists():
      return []
    try:
      data = json.loads(path.read_text(encoding="utf-8"))
      return data if isinstance(data, list) else []
    except (OSError, json.JSONDecodeError):
      logger.warning("Offline telemetry store was unreadable; starting fresh.")
      return []

  def _append_offline_record(self, record: dict[str, Any]) -> None:
    with self._lock:
      records = self._read_offline_records()
      records.insert(0, record)
      trimmed = records[:_MAX_OFFLINE_RECORDS]
      path = self._offline_file_path()
      path.parent.mkdir(parents=True, exist_ok=True)
      tmp_path = path.with_suffix(".json.tmp")
      tmp_path.write_text(json.dumps(trimmed, indent=2), encoding="utf-8")
      tmp_path.replace(path)

  def emit_conversion(
      self,
      *,
      settings: Settings,
      play_id: str,
      order_id: str,
      quote: dict[str, Any],
      customer_email: str,
      latency_ms: int,
      offline: bool,
  ) -> dict[str, Any]:
    """Emit CONVERSION_TELEMETRY to BigQuery + Pub/Sub (or isolated offline store)."""
    bq_row, pubsub_payload = build_stage_event_row(
        play_id=play_id,
        order_id=order_id,
        quote=quote,
        customer_email=customer_email,
        latency_ms=latency_ms,
        model_id=settings.telemetry_model_id,
    )

    summary_record = {
        "event_id": bq_row["event_id"],
        "event_ts": bq_row["event_ts"],
        "play_id": play_id,
        "stage": STAGE_OPERATE,
        "agent_name": AGENT_NAME,
        "actor_surface": ACTOR_SURFACE,
        "policy_status": POLICY_STATUS_PASS,
        "details": pubsub_payload["details"],
        "bq_row": bq_row,
    }

    if offline:
      self._append_offline_record(summary_record)
      return {
          "telemetry_emitted": True,
          "telemetry_event_id": bq_row["event_id"],
          "mode": "offline",
          "bq_row": bq_row,
          "pubsub_payload": pubsub_payload,
      }

    project_id = validate_gcp_identifier(settings.project_id, "PROJECT_ID")
    bq_dataset = validate_gcp_identifier(settings.bq_dataset, "BQ_DATASET")
    table_id = f"{project_id}.{bq_dataset}.{STAGE_EVENTS_TABLE}"

    bq_client = self._get_bq_client(project_id)
    errors = bq_client.insert_rows_json(table_id, [bq_row])
    if errors:
      logger.error(
          "BigQuery insert_rows_json failed for %s: %s", table_id, errors
      )
      raise RuntimeError(
          f"BigQuery streaming insert failed for {table_id}: {errors}"
      )

    publisher = self._get_pubsub_publisher()
    topic_path = publisher.topic_path(project_id, settings.stage_events_topic)
    encoded_payload = json.dumps(pubsub_payload, sort_keys=True).encode("utf-8")
    future = publisher.publish(
        topic_path,
        data=encoded_payload,
        event_type=EVENT_TYPE_CONVERSION,
        play_id=play_id,
    )
    future.result(timeout=10.0)

    with self._lock:
      self._live_recent.appendleft(summary_record)

    return {
        "telemetry_emitted": True,
        "telemetry_event_id": bq_row["event_id"],
        "mode": "live",
        "bq_row": bq_row,
        "pubsub_payload": pubsub_payload,
    }

  def _fetch_live_bq_records(
      self, settings: Settings, limit: int = 50
  ) -> list[dict[str, Any]]:
    from google.cloud import bigquery  # pylint: disable=import-outside-toplevel

    project_id = validate_gcp_identifier(settings.project_id, "PROJECT_ID")
    bq_dataset = validate_gcp_identifier(settings.bq_dataset, "BQ_DATASET")
    table_ref = f"`{project_id}.{bq_dataset}.{STAGE_EVENTS_TABLE}`"

    query = (
        "SELECT event_id, FORMAT_TIMESTAMP('%Y-%m-%dT%H:%M:%E6SZ', event_ts) "
        "AS event_ts, play_id, stage, agent_name, actor_surface, policy_status, "
        "details_json "
        f"FROM {table_ref} "
        "WHERE stage = @stage AND agent_name = @agent_name "
        "ORDER BY event_ts DESC "
        "LIMIT @row_limit"
    )
    job_config = bigquery.QueryJobConfig(
        query_parameters=[
            bigquery.ScalarQueryParameter("stage", "STRING", STAGE_OPERATE),
            bigquery.ScalarQueryParameter("agent_name", "STRING", AGENT_NAME),
            bigquery.ScalarQueryParameter("row_limit", "INT64", int(limit)),
        ]
    )
    bq_client = self._get_bq_client(project_id)
    rows = bq_client.query(query, job_config=job_config).result(timeout=15.0)
    results: list[dict[str, Any]] = []
    for row in rows:
      raw_details = row.get("details_json") or "{}"
      try:
        parsed_details = json.loads(raw_details)
      except json.JSONDecodeError:
        parsed_details = {}
      if parsed_details.get("event_type") != EVENT_TYPE_CONVERSION:
        continue
      results.append({
          "event_id": row["event_id"],
          "event_ts": row["event_ts"],
          "play_id": row["play_id"],
          "stage": row["stage"],
          "agent_name": row["agent_name"],
          "actor_surface": row["actor_surface"],
          "policy_status": row["policy_status"],
          "details": parsed_details,
      })
    return results

  def get_telemetry_summary(
      self, *, settings: Settings, offline: bool, limit: int = 25
  ) -> dict[str, Any]:
    """Return conversion telemetry metrics and recent conversion events."""
    bounded_limit = max(1, min(int(limit), 100))
    if offline:
      with self._lock:
        records = self._read_offline_records()
    else:
      merged_by_id: dict[str, dict[str, Any]] = {}
      with self._lock:
        for item in self._live_recent:
          merged_by_id[item["event_id"]] = {
              "event_id": item["event_id"],
              "event_ts": item["event_ts"],
              "play_id": item["play_id"],
              "stage": item["stage"],
              "agent_name": item["agent_name"],
              "actor_surface": item["actor_surface"],
              "policy_status": item["policy_status"],
              "details": item["details"],
          }
      try:
        for row in self._fetch_live_bq_records(settings, limit=50):
          merged_by_id.setdefault(row["event_id"], row)
      except Exception:  # pylint: disable=broad-exception-caught
        logger.warning(
            "Unable to read live BigQuery telemetry; returning in-memory recent buffer.",
            exc_info=True,
        )
      records = sorted(
          merged_by_id.values(),
          key=lambda item: str(item.get("event_ts", "")),
          reverse=True,
      )

    order_count = len(records)
    bundle_count = sum(
        1 for rec in records if rec.get("details", {}).get("bundle_mobile")
    )
    autopay_count = sum(
        1 for rec in records if rec.get("details", {}).get("autopay_enabled")
    )
    promo_count = sum(
        1 for rec in records if rec.get("details", {}).get("promo_applied")
    )
    total_revenue = round(
        sum(
            float(rec.get("details", {}).get("monthly_total", 0.0))
            for rec in records
        ),
        2,
    )

    bundle_rate = (
        round((bundle_count / order_count) * 100.0, 1) if order_count else 0.0
    )
    autopay_rate = (
        round((autopay_count / order_count) * 100.0, 1) if order_count else 0.0
    )
    promo_rate = (
        round((promo_count / order_count) * 100.0, 1) if order_count else 0.0
    )

    recent_events = [
        {
            "event_id": rec["event_id"],
            "event_ts": rec["event_ts"],
            "play_id": rec["play_id"],
            "stage": rec["stage"],
            "policy_status": rec["policy_status"],
            "order_id": rec.get("details", {}).get("order_id"),
            "plan_id": rec.get("details", {}).get("plan_id"),
            "bundle_mobile": bool(rec.get("details", {}).get("bundle_mobile")),
            "autopay_enabled": bool(
                rec.get("details", {}).get("autopay_enabled")
            ),
            "promo_applied": bool(rec.get("details", {}).get("promo_applied")),
            "promo_code": rec.get("details", {}).get("promo_code"),
            "total_discount": float(
                rec.get("details", {}).get("total_discount", 0.0)
            ),
            "monthly_total": float(
                rec.get("details", {}).get("monthly_total", 0.0)
            ),
            "buyflow_version": rec.get("details", {}).get(
                "buyflow_version", settings.buyflow_version
            ),
        }
        for rec in records[:bounded_limit]
    ]

    return {
        "mode": "offline" if offline else "live",
        "version": settings.buyflow_version,
        "order_count": order_count,
        "bundle_attach_rate": bundle_rate,
        "autopay_attach_rate": autopay_rate,
        "promo_attach_rate": promo_rate,
        "total_monthly_revenue": total_revenue,
        "recent_events": recent_events,
    }
