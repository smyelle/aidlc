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

"""Configuration helpers for the SimpleTelecom Buyflow service."""

from __future__ import annotations

import os
import re
import tempfile
from dataclasses import dataclass
from pathlib import Path

_SAFE_ID_RE = re.compile(r"^[A-Za-z0-9._-]+$")
_SAFE_GCP_ID_RE = re.compile(r"^[a-z0-9_-]+$")
_FALLBACK_OFFLINE_DIR: Path | None = None


def _parse_bool(value: str | None, default: bool = False) -> bool:
  """Parse a standard boolean environment variable string."""
  if value is None:
    return default
  return value.strip().lower() in {"1", "true", "yes", "on"}


def get_offline_dir() -> Path:
  """Return the isolated offline state directory without mutating repo files."""
  global _FALLBACK_OFFLINE_DIR
  env_dir = os.getenv("AIDLC_OFFLINE_DIR", "").strip()
  if env_dir:
    path = Path(env_dir).resolve()
    path.mkdir(parents=True, exist_ok=True)
    return path
  if _FALLBACK_OFFLINE_DIR is None:
    _FALLBACK_OFFLINE_DIR = Path(
        tempfile.mkdtemp(prefix="aidlc_buyflow_offline_")
    ).resolve()
  _FALLBACK_OFFLINE_DIR.mkdir(parents=True, exist_ok=True)
  return _FALLBACK_OFFLINE_DIR


def validate_safe_identifier(value: str, field_name: str) -> str:
  """Validate a path-safe identifier (e.g., play_id) against traversal."""
  cleaned = (value or "").strip()
  if not cleaned or ".." in cleaned or not _SAFE_ID_RE.match(cleaned):
    raise ValueError(
        f"Invalid {field_name}: must match ^[A-Za-z0-9._-]+$ with no '..'."
    )
  return cleaned


def validate_gcp_identifier(value: str, field_name: str) -> str:
  """Validate Google Cloud project or BigQuery dataset identifiers for safe table refs."""
  cleaned = (value or "").strip()
  if not cleaned or not _SAFE_GCP_ID_RE.match(cleaned):
    raise ValueError(f"Invalid {field_name}: must match ^[a-z0-9_-]+$.")
  return cleaned


def resolve_gcp_credentials(project_id: str = "aidlc-517320"):
  """Return active gcloud CLI credentials on split-ADC dev hosts when requested."""
  if os.getenv("K_SERVICE", "").strip():
    return None
  if not _parse_bool(os.getenv("AIDLC_USE_GCLOUD_CLI_AUTH"), False):
    return None

  import datetime  # pylint: disable=import-outside-toplevel
  import subprocess  # pylint: disable=import-outside-toplevel
  import google.auth.credentials  # pylint: disable=import-outside-toplevel

  class _GcloudCLICredentials(google.auth.credentials.Credentials):

    def __init__(self) -> None:
      super().__init__()
      self._quota_project_id = project_id

    @property
    def quota_project_id(self) -> str:
      return self._quota_project_id

    def refresh(self, request) -> None:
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


@dataclass(frozen=True)
class Settings:
  """Immutable runtime settings loaded from environment variables."""

  project_id: str
  region: str
  bq_dataset: str
  stage_events_topic: str
  mcp_server_url: str
  buyflow_version: str
  force_verify_fail_env: bool
  offline_default: bool
  default_play_id: str
  telemetry_model_id: str


def load_settings() -> Settings:
  """Load current runtime settings from environment variables."""
  raw_version = os.getenv("BUYFLOW_VERSION", "v2").strip().lower()
  version = "v1" if raw_version == "v1" else "v2"
  project_id = validate_gcp_identifier(
      os.getenv("PROJECT_ID", "aidlc-517320"), "PROJECT_ID"
  )
  bq_dataset = validate_gcp_identifier(
      os.getenv("BQ_DATASET", "aidlc_telemetry"), "BQ_DATASET"
  )
  default_play_id = validate_safe_identifier(
      os.getenv("PLAY_ID", "P1-BUYFLOW-001"), "PLAY_ID"
  )
  return Settings(
      project_id=project_id,
      region=os.getenv("REGION", "us-central1").strip(),
      bq_dataset=bq_dataset,
      stage_events_topic=os.getenv(
          "STAGE_EVENTS_TOPIC", "aidlc-stage-events"
      ).strip(),
      mcp_server_url=os.getenv("MCP_SERVER_URL", "").strip(),
      buyflow_version=version,
      force_verify_fail_env=_parse_bool(
          os.getenv("BUYFLOW_FORCE_VERIFY_FAIL"), default=False
      ),
      offline_default=_parse_bool(os.getenv("AIDLC_OFFLINE"), default=False),
      default_play_id=default_play_id,
      telemetry_model_id=os.getenv(
          "ROUTER_MODEL", "gemini-3.5-flash-lite"
      ).strip(),
  )
