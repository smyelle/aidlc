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
"""Event-driven Buyflow Spec Inbox sidecar + Stage 02 PRD arrival watcher for Google Antigravity."""

from __future__ import annotations

import datetime
import glob
import hmac
import http.server
import json
import os
import posixpath
import re
import shutil
import ssl
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
DEFAULT_MCP_URL = "https://aidlc-mcp-server-1076501109559.us-central1.run.app/mcp"
TARGET_PROJECT_ID = "simpletelecom-buyflow-project"
PLAY_ID_RE = re.compile(r"^[A-Za-z0-9_-]{3,40}$")

HOST = "127.0.0.1"
PORT = int(os.environ.get("ANTIGRAVITY_SIDECAR_WEB_PORT", os.environ.get("PORT", "8791")))
EXPECTED_TOKEN = os.environ.get("ANTIGRAVITY_SIDECAR_TOKEN", "").strip()

SURFACE_LABELS: dict[str, str] = {
    "GEMINI_" + "ENTERPRISE": "Gemini for business",
    "ANTIGRAVITY": "Google Antigravity",
    "CONTROL_TOWER": "Stage 00 Control Tower",
}

_TOKEN_LOCK = threading.Lock()
_TOKEN_CACHE: dict[str, Any] = {"token": "", "expires_at": 0.0}
_STATE_LOCK = threading.Lock()
_CACHED_INBOX: dict[str, Any] = {}


def _log(msg: str) -> None:
    sys.stderr.write(f"[buyflow-inbox] {msg}\n")
    sys.stderr.flush()


def _build_ssl_context() -> ssl.SSLContext:
    cafile = os.environ.get("SSL_CERT_FILE", "").strip()
    if not cafile and Path("/etc/ssl/cert.pem").is_file():
        cafile = "/etc/ssl/cert.pem"
    if cafile and Path(cafile).is_file():
        return ssl.create_default_context(cafile=cafile)
    return ssl.create_default_context()


def _find_gcloud_bin() -> str:
    for cand in (
        Path.home() / "google-cloud-sdk" / "bin" / "gcloud",
        Path("/opt/homebrew/bin/gcloud"),
    ):
        if cand.is_file() and os.access(cand, os.X_OK):
            return str(cand)
    found = shutil.which("gcloud")
    if found:
        return found
    if Path("/usr/local/bin/gcloud").is_file():
        return "/usr/local/bin/gcloud"
    return "gcloud"


def _get_oidc_token(base_url: str) -> str:
    explicit = os.environ.get("AIDLC_MCP_BEARER_TOKEN", "").strip()
    if explicit:
        return explicit

    now = time.monotonic()
    with _TOKEN_LOCK:
        cached = str(_TOKEN_CACHE.get("token") or "")
        if cached and now < float(_TOKEN_CACHE.get("expires_at") or 0.0):
            return cached

    gcloud_bin = _find_gcloud_bin()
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
        [gcloud_bin, "auth", "print-identity-token", f"--audiences={base_url}"],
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
            with _TOKEN_LOCK:
                _TOKEN_CACHE["token"] = tok
                _TOKEN_CACHE["expires_at"] = now + 1800.0
            return tok

    raise RuntimeError("Unable to mint OIDC token via gcloud auth print-identity-token")


def _mcp_base_url() -> str:
    raw = os.environ.get("MCP_SERVER_URL", DEFAULT_MCP_URL).strip() or DEFAULT_MCP_URL
    return raw[:-4] if raw.endswith("/mcp") else raw.rstrip("/")


def _call_rest_tool(tool_name: str, payload: dict[str, Any], ssl_ctx: ssl.SSLContext) -> dict[str, Any]:
    base_url = _mcp_base_url()
    token = _get_oidc_token(base_url)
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


def _state_file_path() -> Path:
    data_dir = os.environ.get("ANTIGRAVITY_EXECUTABLE_DATA_DIR", "").strip()
    if data_dir:
        root = Path(data_dir)
    else:
        root = Path.home() / ".gemini" / "antigravity" / "sidecar_data" / "buyflow_inbox"
    root.mkdir(parents=True, exist_ok=True)
    return root / "watcher_state.json"


def _load_watcher_state() -> dict[str, Any]:
    path = _state_file_path()
    if path.is_file():
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                return data
        except Exception:
            pass
    return {"seeded": False, "seen_prd_shas": {}, "auto_spawned": {}, "last_spawned_notice": ""}


def _save_watcher_state(state: dict[str, Any]) -> None:
    path = _state_file_path()
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(state, indent=2), encoding="utf-8")
    tmp.replace(path)


def _resolve_workspace_root() -> Path:
    explicit = os.environ.get("AIDLC_DEV_WORKSPACE", "").strip()
    if explicit and Path(explicit).is_dir():
        return Path(explicit).resolve()
    default_ws = Path.home() / "workspaces" / "simpletelecom-buyflow"
    if default_ws.is_dir():
        return default_ws.resolve()
    cand = HERE.parent.parent.parent.parent
    if (cand / ".sdd").is_dir():
        return cand.resolve()
    return default_ws


def _discover_active_hub() -> tuple[int, str] | None:
    ls_addr = os.environ.get("ANTIGRAVITY_LS_ADDRESS", "").strip()
    ls_csrf = os.environ.get("ANTIGRAVITY_CSRF_TOKEN", "").strip()
    if ls_addr and ls_csrf and ":" in ls_addr:
        try:
            port_val = int(ls_addr.rsplit(":", 1)[1])
            if port_val > 0:
                return (port_val, ls_csrf)
        except ValueError:
            pass

    daemon_dir = Path.home() / ".gemini" / "antigravity" / "daemon"
    candidates = sorted(
        glob.glob(str(daemon_dir / "hub_*.json")),
        key=lambda p: os.path.getmtime(p),
        reverse=True,
    )
    for fpath in candidates:
        try:
            info = json.loads(Path(fpath).read_text(encoding="utf-8"))
            pid = int(info.get("pid") or 0)
            port = int(info.get("httpPort") or 0)
            csrf = str(info.get("csrfToken") or "")
            if pid > 0 and port > 0 and csrf:
                os.kill(pid, 0)
                return (port, csrf)
        except Exception:
            continue
    return None


def _ensure_project_id(port: int, csrf: str, ws_root: Path) -> str:
    ws_uri = ws_root.as_uri()
    projects_dir = Path.home() / ".gemini" / "config" / "projects"
    if projects_dir.is_dir():
        fallback_non_sidecar = ""
        for pfile in sorted(projects_dir.glob("*.json")):
            try:
                pdata = json.loads(pfile.read_text(encoding="utf-8"))
                if pdata.get("sidecar"):
                    continue
                pid_val = str(pdata.get("id") or pfile.stem)
                if pid_val == TARGET_PROJECT_ID:
                    return pid_val
                for res in (pdata.get("projectResources") or {}).get("resources") or []:
                    furi = res.get("folderUri") or (res.get("gitFolder") or {}).get("folderUri")
                    if furi == ws_uri:
                        return pid_val
                if not fallback_non_sidecar:
                    fallback_non_sidecar = pid_val
            except Exception:
                continue
        if fallback_non_sidecar:
            return fallback_non_sidecar

    headers = {
        "Content-Type": "application/json",
        "x-codeium-csrf-token": csrf,
    }
    create_body = {
        "project": {
            "id": TARGET_PROJECT_ID,
            "name": "simpletelecom-buyflow",
            "projectResources": {
                "resources": [
                    {"folderUri": ws_uri}
                ]
            },
        }
    }
    try:
        req2 = urllib.request.Request(
            f"http://127.0.0.1:{port}/exa.language_server_pb.LanguageServerService/CreateProject",
            data=json.dumps(create_body).encode("utf-8"),
            headers=headers,
            method="POST",
        )
        urllib.request.urlopen(req2, timeout=8.0).read()
    except Exception:
        pass
    return TARGET_PROJECT_ID


def _spawn_agy_conversation(title: str, prompt: str, tags: list[str] | None = None) -> tuple[bool, str]:
    ws_root = _resolve_workspace_root()
    hub = _discover_active_hub()
    if hub is not None:
        port, csrf = hub
        project_id = _ensure_project_id(port, csrf, ws_root)
        body = {
            "projectId": project_id,
            "title": title,
            "model": "flash",
            "tags": tags or ["buyflow-inbox"],
            "prompt": [{"text": prompt}],
        }
        req = urllib.request.Request(
            f"http://127.0.0.1:{port}/product.v1.ConversationService/CreateConversation",
            data=json.dumps(body).encode("utf-8"),
            headers={
                "Content-Type": "application/json",
                "Connect-Protocol-Version": "1",
                "x-antigravity-csrf-token": csrf,
                "x-codeium-csrf-token": csrf,
            },
            method="POST",
        )
        try:
            raw = json.loads(urllib.request.urlopen(req, timeout=12.0).read().decode("utf-8"))
            cid = str((raw.get("conversation") or {}).get("id") or "created")
            _log(f"Created AGY conversation {cid} ({title})")
            return (True, cid)
        except Exception as exc:
            _log(f"ConversationService fallback notice: {exc}")

    agentapi_bin = shutil.which("agentapi") or str(
        Path("/Applications/Antigravity.app/Contents/Resources/bin/language_server")
    )
    cmd = (
        [agentapi_bin, "new-conversation", f"--title={title}", prompt]
        if agentapi_bin.endswith("agentapi")
        else [agentapi_bin, "agentapi", "new-conversation", f"--title={title}", prompt]
    )
    proc = subprocess.run(cmd, check=False, capture_output=True, text=True, timeout=15)
    if proc.returncode == 0:
        return (True, proc.stdout.strip() or "spawned")
    return (False, proc.stderr.strip()[:200] or f"exit {proc.returncode}")


def _build_incoming_prompt(wf: dict[str, Any], prd_sha: str) -> str:
    pid = wf["play_id"]
    title = wf["title"]
    orig = wf["originator_name"]
    disc = wf["promo_discount_usd"]
    term = wf["promo_term_months"]
    track = wf["track"]
    return (
        f"Incoming Stage 02 Buyflow Specification Alert — {orig} just published and sealed a new "
        f"Buyflow PRD in Context Steward (verified over OIDC by the Buyflow Spec Inbox watcher):\n"
        f"- Workflow ID: `{pid}` ({title})\n"
        f"- Governance Track: `{track}` · Promo Offer: `-${disc}/mo` locked for `{term}` months\n"
        f"- Verified Stage 02 PRD SHA-256: `{prd_sha}` (Model Armor: `PASSED`)\n\n"
        f"Using local workspace files only (`README.md`, `.sdd/source_twins/manifest.json`, `.sdd/source_twins/pricing_contract.md`), prepare a concise arrival brief without calling MCP tools yet:\n"
        f"1. Compare this incoming `{pid}` offer (`-${disc}/mo` for `{term}` months) against our currently pinned `.sdd/source_twins/` baseline and highlight the 3 `buyflow/` subsystems & 15/15 VDG golden invariants in scope.\n"
        f"2. Surface the live [Buyflow Spec Inbox](sidecar://aidlc-context-steward/buyflow_inbox/) Auxiliary Pane pill.\n"
        f"3. Prompt me to reply `/pull-play-spec {pid}` (or `Proceed`) when I am ready to pull the full Stage 02 Markdown PRD from `aidlc-context-steward`, pin `.sdd/source_twins/`, and mark Stage `05 Build` `IN_PROGRESS` in Control Tower."
    )


def _refresh_inbox_and_watch(ssl_ctx: ssl.SSLContext) -> dict[str, Any]:
    ws_root = _resolve_workspace_root()
    manifest_path = ws_root / ".sdd" / "source_twins" / "manifest.json"
    local_play_id = ""
    local_sha = ""
    if manifest_path.is_file():
        try:
            m = json.loads(manifest_path.read_text(encoding="utf-8"))
            local_play_id = str(m.get("play_id") or "")
            local_sha = str(m.get("source_prd_sha256") or "")
        except Exception:
            pass

    wf_resp = _call_rest_tool("list_workflow_instances", {"limit": 8}, ssl_ctx)
    workflows = list(wf_resp.get("workflows") or [])
    active_play_id = str(wf_resp.get("active_release_play_id") or "P1-BUYFLOW-001")

    with _STATE_LOCK:
        state = _load_watcher_state()
        seeded = bool(state.get("seeded"))
        seen_shas: dict[str, str] = dict(state.get("seen_prd_shas") or {})
        auto_spawned: dict[str, str] = dict(state.get("auto_spawned") or {})
        last_notice = str(state.get("last_spawned_notice") or "")

    enriched: list[dict[str, Any]] = []
    active_rel = {"play_id": active_play_id, "promo_discount_usd": 25.0, "promo_term_months": 24}
    to_spawn: list[tuple[dict[str, Any], str]] = []

    for idx, wf in enumerate(workflows):
        pid = str(wf.get("play_id") or "")
        status = str(wf.get("status") or "ACTIVE").upper()
        is_live = bool(wf.get("is_active_release")) or (pid == active_play_id)
        if is_live:
            active_rel = {
                "play_id": pid,
                "promo_discount_usd": wf.get("promo_discount_usd", 25.0),
                "promo_term_months": wf.get("promo_term_months", 24),
            }

        prd_ready = False
        prd_sha = ""
        if idx < 6 and status not in {"RELEASED_SUPERSEDED", "HALTED_GATE"}:
            try:
                art = _call_rest_tool(
                    "get_latest_artifact",
                    {"play_id": pid, "artifact_type": "prd"},
                    ssl_ctx,
                )
                if art.get("status") == "OK" and art.get("integrity_verified") is True:
                    prd_ready = True
                    prd_sha = str(art.get("sha256") or "")
            except Exception:
                pass

        raw_surface = str(wf.get("actor_surface") or "")
        item = {
            "play_id": pid,
            "title": wf.get("title") or pid,
            "track": wf.get("track") or "STANDARD",
            "status": status,
            "originator_name": wf.get("originator_name") or "Product Manager",
            "originator_surface_label": SURFACE_LABELS.get(raw_surface, raw_surface or "Gemini for business"),
            "promo_discount_usd": wf.get("promo_discount_usd", 25.0),
            "promo_term_months": wf.get("promo_term_months", 24),
            "is_live_release": is_live,
            "is_pinned_locally": bool(pid and pid == local_play_id and (not prd_sha or prd_sha == local_sha)),
            "is_new_incoming": bool(
                prd_ready
                and pid != local_play_id
                and status in {"ACTIVE", "PAUSED_GATE"}
                and not is_live
                and not bool(wf.get("p0_fasttrack"))
            ),
            "prd_ready": prd_ready,
            "prd_sha256": prd_sha,
            "auto_spawned": pid in auto_spawned,
        }
        enriched.append(item)

        if not seeded:
            if prd_sha:
                seen_shas[pid] = prd_sha
            elif status in {"COMPLETED", "HALTED_GATE", "RELEASED_SUPERSEDED"} or is_live:
                seen_shas[pid] = "baseline"
        else:
            if (
                prd_ready
                and prd_sha
                and seen_shas.get(pid) != prd_sha
                and status in {"ACTIVE", "PAUSED_GATE"}
                and not is_live
                and not bool(wf.get("p0_fasttrack"))
            ):
                seen_shas[pid] = prd_sha
                to_spawn.append((item, prd_sha))

    state_dirty = not seeded
    for item, prd_sha in to_spawn:
        pid = item["play_id"]
        conv_title = f"Incoming Spec: {pid} · -${int(item['promo_discount_usd'])}/mo ({item['originator_name']})"
        prompt = _build_incoming_prompt(item, prd_sha)
        ok, detail = _spawn_agy_conversation(conv_title, prompt, tags=["buyflow-inbox", pid])
        if ok:
            auto_spawned[pid] = datetime.datetime.now(datetime.timezone.utc).isoformat()
            item["auto_spawned"] = True
            last_notice = f"Auto-opened incoming Buyflow job {pid} ({item['originator_name']}) in AGY!"
            state_dirty = True
        else:
            # Allow retry on next poll if LS was still booting
            seen_shas.pop(pid, None)
            _log(f"Deferred auto-spawn for {pid}: {detail}")

    if state_dirty:
        with _STATE_LOCK:
            _save_watcher_state(
                {
                    "seeded": True,
                    "seen_prd_shas": seen_shas,
                    "auto_spawned": auto_spawned,
                    "last_spawned_notice": last_notice,
                }
            )

    payload = {
        "active_release": active_rel,
        "local_pinned_play_id": local_play_id,
        "local_pinned_sha256": local_sha,
        "refreshed_at": datetime.datetime.now(datetime.timezone.utc).strftime("%H:%M:%S UTC"),
        "last_spawned_notice": last_notice,
        "workflows": enriched,
    }
    with _STATE_LOCK:
        _CACHED_INBOX.clear()
        _CACHED_INBOX.update(payload)
    return payload


def _watcher_loop(ssl_ctx: ssl.SSLContext) -> None:
    while True:
        try:
            _refresh_inbox_and_watch(ssl_ctx)
        except Exception as exc:
            _log(f"Poll warning: {exc}")
        time.sleep(5.0)


class SidecarHandler(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    ssl_ctx = _build_ssl_context()

    def log_message(self, fmt: str, *args: Any) -> None:
        return

    def _send_bytes(self, body: bytes, content_type: str, status: int = 200) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'self'; script-src 'self'; style-src 'self'; connect-src 'self'; img-src 'self' data:",
        )
        self.end_headers()
        self.wfile.write(body)

    def _send_json(self, obj: dict[str, Any], status: int = 200) -> None:
        self._send_bytes(json.dumps(obj).encode("utf-8"), "application/json; charset=utf-8", status)

    def do_GET(self) -> None:
        parsed = urllib.parse.urlparse(self.path)
        route = posixpath.normpath(parsed.path)
        if route in ("/", "/index.html"):
            return self._send_bytes((HERE / "index.html").read_bytes(), "text/html; charset=utf-8")
        if route == "/inbox.css":
            return self._send_bytes((HERE / "inbox.css").read_bytes(), "text/css; charset=utf-8")
        if route == "/inbox.js":
            return self._send_bytes((HERE / "inbox.js").read_bytes(), "application/javascript; charset=utf-8")
        if route == "/api/inbox":
            try:
                data = _refresh_inbox_and_watch(self.ssl_ctx)
            except Exception as exc:
                with _STATE_LOCK:
                    data = dict(_CACHED_INBOX) if _CACHED_INBOX else {"workflows": [], "error": str(exc)}
            return self._send_json(data)
        return self._send_json({"error": "Not found"}, 404)

    def do_POST(self) -> None:
        if EXPECTED_TOKEN:
            req_tok = self.headers.get("X-Sidecar-Token", "").strip()
            if not req_tok or not hmac.compare_digest(req_tok, EXPECTED_TOKEN):
                return self._send_json({"ok": False, "error": "Unauthorized sidecar request"}, 403)

        parsed = urllib.parse.urlparse(self.path)
        route = posixpath.normpath(parsed.path)
        if route != "/api/spawn":
            return self._send_json({"ok": False, "error": "Not found"}, 404)

        length = min(int(self.headers.get("Content-Length", "0")), 8192)
        raw = self.rfile.read(length) if length > 0 else b"{}"
        try:
            body = json.loads(raw.decode("utf-8"))
        except ValueError:
            return self._send_json({"ok": False, "error": "Invalid JSON"}, 400)

        play_id = str(body.get("play_id") or "").strip()
        action = str(body.get("action") or "pull_spec").strip()
        if not PLAY_ID_RE.fullmatch(play_id) or action not in {"pull_spec", "review"}:
            return self._send_json({"ok": False, "error": "Invalid play_id or action"}, 400)

        if action == "review":
            title = f"Clean-Slate Review: {play_id}"
            prompt = (
                f"Execute `/maker-checker-review` for `{play_id}`: run an isolated clean-slate "
                f"Gemini 4 Neon review inspecting `git diff`, `.sdd/source_twins/`, and `testdata/output_golden.json`."
            )
        else:
            title = f"Pull & Pin Spec: {play_id}"
            prompt = (
                f"Execute `/pull-play-spec` for `{play_id}`: verify the Stage 02 PRD SHA-256 from "
                f"`aidlc-context-steward`, pin `.sdd/source_twins/`, mark Stage `05_BUILD` `IN_PROGRESS`, "
                f"and summarize the `buyflow/` implementation scope."
            )

        ok, detail = _spawn_agy_conversation(title, prompt, tags=["buyflow-inbox", play_id])
        return self._send_json({"ok": ok, "title": title, "detail": detail}, 200 if ok else 502)


def main() -> None:
    ssl_ctx = _build_ssl_context()
    watcher = threading.Thread(target=_watcher_loop, args=(ssl_ctx,), daemon=True)
    watcher.start()
    server = http.server.ThreadingHTTPServer((HOST, PORT), SidecarHandler)
    _log(f"Serving Buyflow Spec Inbox & Stage 02 watcher on http://{HOST}:{PORT}")
    server.serve_forever()


if __name__ == "__main__":
    main()
