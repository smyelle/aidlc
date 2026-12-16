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
"""Zero-dependency Stdio-to-Cloud-Run Streamable HTTP OIDC bridge for aidlc-mcp-server."""

from __future__ import annotations

import json
import os
import ssl
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

DEFAULT_MCP_URL = "https://aidlc-mcp-server-1076501109559.us-central1.run.app/mcp"

_TOKEN_CACHE: dict[str, Any] = {"token": "", "expires_at": 0.0}


def _build_ssl_context() -> ssl.SSLContext:
    cafile = os.environ.get("SSL_CERT_FILE", "").strip()
    if not cafile and Path("/etc/ssl/cert.pem").is_file():
        cafile = "/etc/ssl/cert.pem"
    if cafile and Path(cafile).is_file():
        return ssl.create_default_context(cafile=cafile)
    return ssl.create_default_context()


def _get_oidc_token(audience_url: str) -> str:
    explicit = os.environ.get("AIDLC_MCP_BEARER_TOKEN", "").strip()
    if explicit:
        return explicit

    now = time.monotonic()
    cached = str(_TOKEN_CACHE.get("token") or "")
    if cached and now < float(_TOKEN_CACHE.get("expires_at") or 0.0):
        return cached

    base_aud = audience_url[:-4] if audience_url.endswith("/mcp") else audience_url
    for cmd in (
        ["gcloud", "auth", "print-identity-token", f"--audiences={base_aud}"],
        ["gcloud", "auth", "print-identity-token"],
    ):
        proc = subprocess.run(
            cmd,
            check=False,
            capture_output=True,
            text=True,
            timeout=15,
        )
        if proc.returncode == 0 and proc.stdout.strip():
            tok = proc.stdout.strip()
            _TOKEN_CACHE["token"] = tok
            _TOKEN_CACHE["expires_at"] = now + 1800.0
            return tok

    raise RuntimeError("Unable to mint Google Cloud OIDC token via gcloud auth print-identity-token")


def _forward_rpc(mcp_url: str, raw_json: str, ssl_ctx: ssl.SSLContext) -> str | None:
    parsed = json.loads(raw_json)
    is_notification = isinstance(parsed, dict) and "id" not in parsed

    token = _get_oidc_token(mcp_url)
    req = urllib.request.Request(
        mcp_url,
        data=raw_json.encode("utf-8"),
        method="POST",
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
            "Accept": "application/json, text/event-stream",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=45.0, context=ssl_ctx) as resp:
            body_text = resp.read().decode("utf-8", errors="replace").strip()
    except urllib.error.HTTPError as exc:
        if exc.code in (401, 403):
            _TOKEN_CACHE["token"] = ""
            _TOKEN_CACHE["expires_at"] = 0.0
        err_body = exc.read().decode("utf-8", errors="replace")[:300]
        if is_notification:
            return None
        return json.dumps(
            {
                "jsonrpc": "2.0",
                "id": parsed.get("id") if isinstance(parsed, dict) else None,
                "error": {
                    "code": -32001,
                    "message": f"Upstream MCP HTTP {exc.code}: {err_body}",
                },
            }
        )

    if is_notification or not body_text:
        return None

    if body_text.startswith("event:") or "\ndata: " in f"\n{body_text}":
        data_lines = [
            ln[len("data: ") :].strip()
            for ln in body_text.splitlines()
            if ln.startswith("data: ")
        ]
        if data_lines:
            return data_lines[-1]

    # Normalize single-line JSON output for MCP Stdio framing
    return json.dumps(json.loads(body_text), separators=(",", ":"))


def main() -> int:
    mcp_url = os.environ.get("MCP_SERVER_URL", DEFAULT_MCP_URL).strip() or DEFAULT_MCP_URL
    ssl_ctx = _build_ssl_context()

    while True:
        line = sys.stdin.buffer.readline()
        if not line:
            break
        stripped = line.strip()
        if not stripped:
            continue

        use_content_length = False
        if stripped.lower().startswith(b"content-length:"):
            use_content_length = True
            length = int(stripped.split(b":", 1)[1].strip())
            while True:
                hdr = sys.stdin.buffer.readline()
                if not hdr or hdr in (b"\r\n", b"\n"):
                    break
            payload_bytes = sys.stdin.buffer.read(length)
            raw_msg = payload_bytes.decode("utf-8", errors="replace")
        else:
            raw_msg = stripped.decode("utf-8", errors="replace")

        try:
            reply = _forward_rpc(mcp_url, raw_msg, ssl_ctx)
        except Exception as exc:
            try:
                req_id = json.loads(raw_msg).get("id")
            except Exception:
                req_id = None
            if req_id is None:
                reply = None
            else:
                reply = json.dumps(
                    {
                        "jsonrpc": "2.0",
                        "id": req_id,
                        "error": {"code": -32000, "message": str(exc)},
                    }
                )

        if reply is not None:
            encoded = reply.encode("utf-8")
            try:
                if use_content_length:
                    sys.stdout.buffer.write(f"Content-Length: {len(encoded)}\r\n\r\n".encode("ascii"))
                    sys.stdout.buffer.write(encoded)
                else:
                    sys.stdout.buffer.write(encoded + b"\n")
                sys.stdout.buffer.flush()
            except BrokenPipeError:
                return 0

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
