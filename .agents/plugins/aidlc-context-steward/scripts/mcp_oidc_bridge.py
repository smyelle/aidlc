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
"""Zero-dependency Stdio-to-Cloud-Run OIDC MCP bridge + Buyflow Spec Inbox MCP App."""

from __future__ import annotations

import datetime
import gzip
import json
import os
import shutil
import ssl
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

DEFAULT_MCP_URL = "https://aidlc-mcp-server-1076501109559.us-central1.run.app/mcp"
INBOX_RESOURCE_URI = "ui://context-steward/inbox.html"
INBOX_TOOL_NAME = "open_buyflow_inbox"

HERE = Path(__file__).resolve().parent
PLUGIN_ROOT = HERE.parent
INBOX_HTML_GZ = PLUGIN_ROOT / "assets" / "inbox_mcp_app.html.gz"

_TOKEN_CACHE: dict[str, Any] = {"token": "", "expires_at": 0.0}

SURFACE_LABELS: dict[str, str] = {
    "GEMINI_" + "ENTERPRISE": "Gemini for business",
    "ANTIGRAVITY": "Google Antigravity",
    "CONTROL_TOWER": "Stage 00 Control Tower",
}


def _build_ssl_context() -> ssl.SSLContext:
    cafile = os.environ.get("SSL_CERT_FILE", "").strip()
    if not cafile and Path("/etc/ssl/cert.pem").is_file():
        cafile = "/etc/ssl/cert.pem"
    if cafile and Path(cafile).is_file():
        return ssl.create_default_context(cafile=cafile)
    return ssl.create_default_context()


def _find_gcloud_bin() -> str:
    for candidate in (
        Path.home() / "google-cloud-sdk" / "bin" / "gcloud",
        Path("/opt/homebrew/bin/gcloud"),
    ):
        if candidate.is_file() and os.access(candidate, os.X_OK):
            return str(candidate)
    found = shutil.which("gcloud")
    if found:
        return found
    if Path("/usr/local/bin/gcloud").is_file():
        return "/usr/local/bin/gcloud"
    return "gcloud"


def _get_oidc_token(audience_url: str) -> str:
    explicit = os.environ.get("AIDLC_MCP_BEARER_TOKEN", "").strip()
    if explicit:
        return explicit

    now = time.monotonic()
    cached = str(_TOKEN_CACHE.get("token") or "")
    if cached and now < float(_TOKEN_CACHE.get("expires_at") or 0.0):
        return cached

    gcloud_bin = _find_gcloud_bin()
    base_aud = audience_url[:-4] if audience_url.endswith("/mcp") else audience_url
    stripped_keys = {
        "SSL_CERT_FILE",
        "CLOUDSDK_CONTEXT_AWARE_CERTIFICATE_CONFIG_FILE_PATH",
        "GOOGLE_API_CERTIFICATE_CONFIG",
    }
    clean_env = {k: v for k, v in os.environ.items() if k not in stripped_keys}
    clean_env["CLOUDSDK_CONTEXT_AWARE_USE_CLIENT_CERTIFICATE"] = "false"
    clean_env["CLOUDSDK_CONTEXT_AWARE_USE_ECP_HTTP_PROXY"] = "false"
    clean_env["GOOGLE_API_CERTIFICATE_CONFIG"] = ""
    for cmd in (
        [gcloud_bin, "auth", "print-identity-token"],
        [gcloud_bin, "auth", "print-identity-token", f"--audiences={base_aud}"],
    ):
        proc = subprocess.run(
            cmd,
            check=False,
            capture_output=True,
            text=True,
            env=clean_env,
            timeout=15,
        )
        if proc.returncode == 0 and proc.stdout.strip():
            tok = proc.stdout.strip()
            _TOKEN_CACHE["token"] = tok
            _TOKEN_CACHE["expires_at"] = now + 1800.0
            return tok

    raise RuntimeError("Unable to mint Google Cloud OIDC token via gcloud auth print-identity-token")


def _inbox_tool_descriptor() -> dict[str, Any]:
    return {
        "name": INBOX_TOOL_NAME,
        "title": "Buyflow Spec Inbox",
        "description": (
            "Open the live SimpleTelecom Buyflow Spec Inbox in the Auxiliary Pane, "
            "showing active and newly arrived Stage 02 Define PRDs from Gemini for business "
            "with verified SHA-256 fingerprints and local .sdd/source_twins/ sync status."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "limit": {
                    "type": "integer",
                    "description": "Maximum workflows to display (1-20, default 8).",
                }
            },
        },
        "annotations": {
            "title": "Buyflow Spec Inbox",
            "readOnlyHint": True,
            "destructiveHint": False,
            "idempotentHint": True,
            "openWorldHint": False,
        },
        "_meta": {
            "ui": {
                "resourceUri": INBOX_RESOURCE_URI,
                "visibility": ["model", "app"],
            },
            "com.google.antigravity/ui": {
                "entrypoints": [
                    {"type": "aux_pane", "title": "Buyflow Spec Inbox"},
                    {"type": "global", "title": "Buyflow Spec Inbox"},
                ]
            },
        },
    }


def _resolve_workspace_root() -> Path:
    explicit = os.environ.get("AIDLC_DEV_WORKSPACE", "").strip()
    if explicit and Path(explicit).is_dir():
        return Path(explicit).resolve()
    cwd = Path.cwd().resolve()
    if (cwd / ".sdd").is_dir():
        return cwd
    candidate = PLUGIN_ROOT.parent.parent
    if (candidate / ".sdd").is_dir():
        return candidate.resolve()
    default_ws = Path.home() / "workspaces" / "simpletelecom-buyflow"
    if default_ws.is_dir():
        return default_ws.resolve()
    return cwd


def _call_rest_tool(
    base_url: str,
    tool_name: str,
    payload: dict[str, Any],
    ssl_ctx: ssl.SSLContext,
) -> dict[str, Any]:
    token = _get_oidc_token(f"{base_url}/mcp")
    req = urllib.request.Request(
        f"{base_url}/api/tools/{tool_name}",
        data=json.dumps(payload).encode("utf-8"),
        method="POST",
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
            "Accept": "application/json",
        },
    )
    with urllib.request.urlopen(req, timeout=25.0, context=ssl_ctx) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _build_inbox_payload(mcp_url: str, args: dict[str, Any], ssl_ctx: ssl.SSLContext) -> dict[str, Any]:
    raw_limit = args.get("limit", 8)
    limit = int(raw_limit) if isinstance(raw_limit, int) and not isinstance(raw_limit, bool) else 8
    limit = max(1, min(limit, 20))

    base_url = mcp_url[:-4] if mcp_url.endswith("/mcp") else mcp_url.rstrip("/")
    ws_root = _resolve_workspace_root()
    manifest_path = ws_root / ".sdd" / "source_twins" / "manifest.json"
    local_play_id = ""
    local_sha = ""
    if manifest_path.is_file():
        try:
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            local_play_id = str(manifest.get("play_id") or "")
            local_sha = str(manifest.get("source_prd_sha256") or "")
        except Exception:
            pass

    wf_resp = _call_rest_tool(base_url, "list_workflow_instances", {"limit": limit}, ssl_ctx)
    workflows = list(wf_resp.get("workflows") or [])
    active_play_id = str(wf_resp.get("active_release_play_id") or "P1-BUYFLOW-001")

    enriched: list[dict[str, Any]] = []
    active_release_info: dict[str, Any] = {
        "play_id": active_play_id,
        "promo_discount_usd": 25.0,
        "promo_term_months": 24,
    }

    for idx, wf in enumerate(workflows):
        pid = str(wf.get("play_id") or "")
        status = str(wf.get("status") or "ACTIVE").upper()
        is_live = bool(wf.get("is_active_release")) or (pid == active_play_id)
        if is_live:
            active_release_info = {
                "play_id": pid,
                "promo_discount_usd": wf.get("promo_discount_usd", 25.0),
                "promo_term_months": wf.get("promo_term_months", 24),
            }

        prd_ready = False
        prd_sha = ""
        if idx < 5 and status not in {"RELEASED_SUPERSEDED", "HALTED_GATE"}:
            try:
                art = _call_rest_tool(
                    base_url,
                    "get_latest_artifact",
                    {"play_id": pid, "artifact_type": "prd"},
                    ssl_ctx,
                )
                if art.get("status") == "OK" and art.get("integrity_verified") is True:
                    prd_ready = True
                    prd_sha = str(art.get("sha256") or "")
            except Exception:
                pass

        is_pinned = bool(pid and pid == local_play_id and (not prd_sha or prd_sha == local_sha))
        is_new_incoming = bool(
            prd_ready
            and pid != local_play_id
            and status in {"ACTIVE", "PAUSED_GATE"}
            and not is_live
            and not bool(wf.get("p0_fasttrack"))
        )
        raw_surface = str(wf.get("actor_surface") or "")
        surface_label = SURFACE_LABELS.get(raw_surface, raw_surface or "Gemini for business")

        enriched.append(
            {
                "play_id": pid,
                "title": wf.get("title") or pid,
                "track": wf.get("track") or "STANDARD",
                "status": status,
                "current_stage": wf.get("current_stage") or "02_DEFINE",
                "originator_name": wf.get("originator_name") or "Product Manager",
                "originator_surface_label": surface_label,
                "promo_discount_usd": wf.get("promo_discount_usd", 25.0),
                "promo_term_months": wf.get("promo_term_months", 24),
                "is_live_release": is_live,
                "is_pinned_locally": is_pinned,
                "is_new_incoming": is_new_incoming,
                "prd_ready": prd_ready,
                "prd_sha256": prd_sha,
                "updated_at": wf.get("updated_at") or "",
            }
        )

    now_label = datetime.datetime.now(datetime.timezone.utc).strftime("%H:%M:%S UTC")
    incoming_ids = [w["play_id"] for w in enriched if w["is_new_incoming"]]
    summary_lines = [
        f"Buyflow Spec Inbox ({len(enriched)} workflows · Local .sdd/ pin: {local_play_id or 'none'}):",
    ]
    if incoming_ids:
        summary_lines.append(
            f"- NEW INCOMING STAGE 02 SPEC(S) READY TO PULL: {', '.join(incoming_ids)} (run /pull-play-spec)"
        )
    for w in enriched[:5]:
        tag = "NEW INCOMING" if w["is_new_incoming"] else ("PINNED" if w["is_pinned_locally"] else w["status"])
        summary_lines.append(
            f"- {w['play_id']} [{tag}]: {w['title']} (-${w['promo_discount_usd']}/mo · {w['promo_term_months']}m)"
        )

    structured = {
        "active_release": active_release_info,
        "local_pinned_play_id": local_play_id,
        "local_pinned_sha256": local_sha,
        "workspace_root": str(ws_root),
        "refreshed_at": now_label,
        "incoming_count": len(incoming_ids),
        "workflows": enriched,
    }
    return {
        "content": [{"type": "text", "text": "\n".join(summary_lines)}],
        "structuredContent": structured,
    }


def _load_inbox_html() -> str:
    if INBOX_HTML_GZ.is_file():
        return gzip.decompress(INBOX_HTML_GZ.read_bytes()).decode("utf-8")
    return "<!doctype html><html><body>Buyflow Spec Inbox asset missing.</body></html>"


def _handle_rpc(mcp_url: str, raw_json: str, ssl_ctx: ssl.SSLContext) -> str | None:
    parsed = json.loads(raw_json)
    if not isinstance(parsed, dict):
        return _forward_upstream(mcp_url, raw_json, ssl_ctx)

    method = str(parsed.get("method") or "")
    req_id = parsed.get("id")
    params = parsed.get("params") or {}

    if method == "resources/list" and req_id is not None:
        return json.dumps(
            {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {
                    "resources": [
                        {
                            "uri": INBOX_RESOURCE_URI,
                            "name": "Buyflow Spec Inbox",
                            "description": "Live SimpleTelecom Buyflow incoming Stage 02 PRDs & SHA-256 Source Twin queue",
                            "mimeType": "text/html;profile=mcp-app",
                            "_meta": {"ui": {"prefersBorder": False}},
                        }
                    ]
                },
            },
            separators=(",", ":"),
        )

    if method == "resources/read" and req_id is not None:
        uri = str(params.get("uri") or "")
        if uri == INBOX_RESOURCE_URI:
            return json.dumps(
                {
                    "jsonrpc": "2.0",
                    "id": req_id,
                    "result": {
                        "contents": [
                            {
                                "uri": INBOX_RESOURCE_URI,
                                "mimeType": "text/html;profile=mcp-app",
                                "text": _load_inbox_html(),
                                "_meta": {"ui": {"prefersBorder": False}},
                            }
                        ]
                    },
                },
                separators=(",", ":"),
            )

    if method == "tools/call" and req_id is not None and str(params.get("name") or "") == INBOX_TOOL_NAME:
        tool_args = params.get("arguments") if isinstance(params.get("arguments"), dict) else {}
        result = _build_inbox_payload(mcp_url, tool_args, ssl_ctx)
        return json.dumps({"jsonrpc": "2.0", "id": req_id, "result": result}, separators=(",", ":"))

    upstream_reply = _forward_upstream(mcp_url, raw_json, ssl_ctx)
    if upstream_reply is None:
        return None

    try:
        reply_obj = json.loads(upstream_reply)
    except Exception:
        return upstream_reply

    if method == "initialize" and isinstance(reply_obj.get("result"), dict):
        caps = reply_obj["result"].setdefault("capabilities", {})
        caps.setdefault("resources", {"listChanged": False})
        return json.dumps(reply_obj, separators=(",", ":"))

    if method == "tools/list" and isinstance(reply_obj.get("result"), dict):
        tools_list = reply_obj["result"].setdefault("tools", [])
        readonly_names = {"list_workflow_instances", "get_latest_artifact", INBOX_TOOL_NAME}
        for t in tools_list:
            if isinstance(t, dict) and t.get("name") in readonly_names:
                ann = t.setdefault("annotations", {})
                ann.setdefault("readOnlyHint", True)
                ann.setdefault("destructiveHint", False)
                ann.setdefault("idempotentHint", True)
                ann.setdefault("openWorldHint", False)
        if not any(isinstance(t, dict) and t.get("name") == INBOX_TOOL_NAME for t in tools_list):
            tools_list.append(_inbox_tool_descriptor())
        return json.dumps(reply_obj, separators=(",", ":"))

    return upstream_reply


def _forward_upstream(mcp_url: str, raw_json: str, ssl_ctx: ssl.SSLContext) -> str | None:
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
            reply = _handle_rpc(mcp_url, raw_msg, ssl_ctx)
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
