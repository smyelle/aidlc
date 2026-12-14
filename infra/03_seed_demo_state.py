#!/usr/bin/env python3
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

"""Thin CLI wrapper executing canonical control_tower.seed.seed_demo_state."""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

import httpx

REPO_ROOT = Path(__file__).resolve().parent.parent
CONTROL_TOWER_DIR = REPO_ROOT / "services" / "control-tower"
if str(CONTROL_TOWER_DIR) not in sys.path:
    sys.path.insert(0, str(CONTROL_TOWER_DIR))

from control_tower.seed import seed_demo_state  # noqa: E402


def _seed_via_control_tower(tower_url: str) -> dict[str, Any]:
    """Invoke live IAM-authenticated POST /api/demo/reset via active gcloud identity."""
    token = subprocess.check_output(
        ["gcloud", "auth", "print-identity-token"],
        text=True,
    ).strip()
    url = f"{tower_url.rstrip('/')}/api/demo/reset"
    with httpx.Client(timeout=60.0) as client:
        resp = client.post(url, headers={"Authorization": f"Bearer {token}"})
        resp.raise_for_status()
        body = resp.json()
    return dict(body.get("seed", body))


def _discover_tower_url() -> str:
    env_url = os.getenv("CONTROL_TOWER_URL", "").strip()
    if env_url:
        return env_url
    project_id = os.getenv("PROJECT_ID", "aidlc-517320").strip()
    region = os.getenv("REGION", "us-central1").strip()
    return subprocess.check_output(
        [
            "gcloud",
            "run",
            "services",
            "describe",
            "control-tower",
            f"--project={project_id}",
            f"--region={region}",
            "--format=value(status.url)",
        ],
        text=True,
    ).strip()


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Idempotently seed Play 1 baseline state (never runs BigQuery DELETE DML)."
    )
    parser.add_argument(
        "--offline",
        action="store_true",
        default=os.getenv("AIDLC_OFFLINE", "false").strip().lower()
        in ("1", "true", "yes"),
        help="Seed into isolated offline JSON store instead of live Google Cloud.",
    )
    parser.add_argument(
        "--offline-dir",
        default=os.getenv("AIDLC_OFFLINE_DIR") or None,
        help="Explicit directory for offline JSON state.",
    )
    parser.add_argument(
        "--tower-url",
        default="",
        help="Optional live control-tower Cloud Run URL to invoke POST /api/demo/reset.",
    )
    args = parser.parse_args()

    if args.offline:
        result = seed_demo_state(offline=True, offline_dir=args.offline_dir)
    elif args.tower_url:
        result = _seed_via_control_tower(args.tower_url)
    else:
        try:
            result = seed_demo_state(offline=False, offline_dir=None)
        except Exception as exc:
            if "PermissionDenied" in type(exc).__name__ or "403" in str(exc):
                tower_url = _discover_tower_url()
                result = _seed_via_control_tower(tower_url)
            else:
                raise

    print(json.dumps(result, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
