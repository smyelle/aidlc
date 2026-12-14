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

"""Service-to-service OIDC ID token client for IAM-authenticated aidlc-mcp-server."""

from __future__ import annotations

import logging
from typing import Any

import httpx

from control_tower.storage import get_runtime_env

logger = logging.getLogger(__name__)


def fetch_oidc_id_token(audience: str) -> str:
    """Mint a Google OIDC ID token (NOT an OAuth access token) for Cloud Run IAM."""
    import os
    import subprocess
    from google.auth.transport.requests import Request
    from google.oauth2 import id_token

    try:
        return str(id_token.fetch_id_token(Request(), audience=audience))
    except Exception:
        if os.getenv("K_SERVICE", "").strip():
            raise
        tok = subprocess.check_output(
            ["gcloud", "auth", "print-identity-token", "--quiet"],
            text=True,
            timeout=15,
        ).strip()
        if not tok:
            raise
        return tok


class MCPServerClient:
    """Thin authenticated HTTP proxy to aidlc-mcp-server /api/tools/* and /api/config/model."""

    def __init__(self, base_url: str | None = None, timeout: float = 45.0) -> None:
        self._explicit_url = base_url
        self._timeout = timeout

    @property
    def base_url(self) -> str:
        if self._explicit_url is not None:
            return self._explicit_url.strip().rstrip("/")
        return get_runtime_env()["mcp_server_url"]

    @property
    def is_configured(self) -> bool:
        return bool(self.base_url)

    def _auth_headers(self) -> dict[str, str]:
        token = fetch_oidc_id_token(self.base_url)
        return {
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
        }

    def _post_json(
        self, url: str, payload: dict[str, Any]
    ) -> tuple[int, dict[str, Any]]:
        headers = self._auth_headers()
        try:
            with httpx.Client(timeout=self._timeout) as client:
                resp = client.post(url, headers=headers, json=payload)
                try:
                    body = resp.json()
                except ValueError:
                    body = {"detail": resp.text}
                return (resp.status_code, body)
        except httpx.TimeoutException as exc:
            logger.warning("Upstream MCP request timed out (%s): %s", url, exc)
            return (
                504,
                {
                    "detail": f"Upstream aidlc-mcp-server timed out after {self._timeout:.0f}s",
                    "timeout": True,
                },
            )
        except httpx.HTTPError as exc:
            logger.warning("Upstream MCP HTTP error (%s): %s", url, exc)
            return (
                502,
                {
                    "detail": f"Upstream aidlc-mcp-server error ({type(exc).__name__})",
                },
            )

    def call_tool(self, tool_name: str, payload: dict[str, Any]) -> tuple[int, dict[str, Any]]:
        """Invoke POST /api/tools/{tool_name} on IAM-authenticated aidlc-mcp-server."""
        url = f"{self.base_url}/api/tools/{tool_name}"
        return self._post_json(url, payload)

    def toggle_model(self, provider: str) -> tuple[int, dict[str, Any]]:
        """Invoke POST /api/config/model on IAM-authenticated aidlc-mcp-server."""
        url = f"{self.base_url}/api/config/model"
        return self._post_json(url, {"provider": provider, "probe": True})

    def promote_release(self, payload: dict[str, Any]) -> tuple[int, dict[str, Any]]:
        """Invoke POST /api/workflows/release on IAM-authenticated aidlc-mcp-server."""
        url = f"{self.base_url}/api/workflows/release"
        return self._post_json(url, payload)


_MCP_CLIENT = MCPServerClient()


def get_mcp_client() -> MCPServerClient:
    return _MCP_CLIENT
