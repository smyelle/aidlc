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

"""End-to-end 4K UHD & 1080p AI-DLC 4-Persona Executive Demo Video Generator.

Orchestrates:
  1. Cloud TTS `en-US-Chirp3-HD-Charon` broadcast narration + `.vtt`/`.srt` captions.
  2. Live 4-persona capture at 4K UHD (`3840x2160`) across Stage 00 Control Tower,
     Gemini for business (`Gemini agent`), Google Antigravity (`aidlc-mcp-server`
     + live 15/15 VDG `pytest`), and SimpleTelecom Buyflow v2, including 50/50
     live split-screen proofs, Google bookend cards, and the 4-column architecture.
  3. Native Apple Silicon `AVFoundation` hardware encoding (`video_compositor.swift`)
     for both the 4K UHD Drive master and the `<50 MB` 1080p GitHub edition.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import uuid
from pathlib import Path
from typing import Any

import httpx
from playwright.sync_api import Locator, Page, expect, sync_playwright

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "scripts"))

from html_stage_templates import (  # noqa: E402
    render_antigravity_ide_html,
    render_architecture_swimlane_html,
    render_bookend_html,
    render_gemini_enterprise_html,
    render_split_screen_html,
)
from narration_script import (  # noqa: E402
    DEFAULT_VOICE_NAME,
    synthesize_narration,
    synthesize_teaser_narration,
)

CHROME_EXECUTABLE = os.getenv(
    "CHROME_EXECUTABLE_PATH",
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
)
IAP_VIDEO_HEADERS = {
    "X-Goog-Authenticated-User-Email": "accounts.google.com:architect@simpletelecom.com",
}


def _gcloud_env() -> dict[str, str]:
    env = dict(os.environ)
    existing = env.get("CLOUDSDK_METRICS_ENVIRONMENT", "").strip()
    env["CLOUDSDK_METRICS_ENVIRONMENT"] = f"{existing} datacloud.antigravity".strip()
    return env


def _run_gcloud(args: list[str]) -> str:
    proc = subprocess.run(
        ["gcloud", "--quiet", *args],
        check=True,
        capture_output=True,
        text=True,
        env=_gcloud_env(),
        timeout=25,
    )
    return proc.stdout.strip()


def _resolve_project_number(project_id: str) -> str:
    env_num = os.getenv("PROJECT_NUMBER", "").strip()
    if env_num:
        return env_num
    return _run_gcloud(["projects", "describe", project_id, "--format=value(projectNumber)"])


def _pick_free_port(preferred: int) -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        try:
            sock.bind(("127.0.0.1", preferred))
            return preferred
        except OSError:
            sock.bind(("127.0.0.1", 0))
            return int(sock.getsockname()[1])


def _wait_healthy(base_url: str, proc: subprocess.Popen[bytes], timeout_s: float = 45.0) -> None:
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        if proc.poll() is not None:
            err = proc.stderr.read().decode("utf-8", errors="replace") if proc.stderr else ""
            raise RuntimeError(f"Service at {base_url} exited early (rc={proc.returncode}): {err}")
        try:
            r = httpx.get(f"{base_url}/health", timeout=2.5)
            if r.status_code == 200:
                return
        except Exception:
            pass
        time.sleep(0.4)
    raise TimeoutError(f"Timed out waiting for {base_url}/health")


def _terminate_proc(proc: subprocess.Popen[bytes]) -> None:
    if proc.poll() is not None:
        return
    try:
        proc.terminate()
        proc.wait(timeout=5)
    except Exception:
        try:
            proc.kill()
            proc.wait(timeout=3)
        except Exception:
            pass


def _call_sobi_mcp(sobi_url: str, sobi_key: str, tool_name: str, arguments: dict[str, Any]) -> dict[str, Any]:
    resp = httpx.post(
        sobi_url,
        headers={
            "Authorization": f"Bearer {sobi_key}",
            "Content-Type": "application/json",
            "Accept": "application/json, text/event-stream",
        },
        json={
            "jsonrpc": "2.0",
            "id": 1,
            "method": "tools/call",
            "params": {"name": tool_name, "arguments": arguments},
        },
        timeout=45.0,
    )
    resp.raise_for_status()
    text = resp.text.strip()
    if text.startswith("event:") or "data: " in text:
        data_lines = [ln[6:] for ln in text.splitlines() if ln.startswith("data: ")]
        rpc = json.loads(data_lines[-1])
    else:
        rpc = resp.json()
    content_items = rpc.get("result", {}).get("content", [])
    if not content_items:
        raise RuntimeError(f"Unexpected MCP response for {tool_name}: {rpc}")
    return json.loads(content_items[0]["text"])


def _norm_full(loc: Locator, pad_px: float = 6.0) -> tuple[tuple[float, float], tuple[float, float, float, float]]:
    """Return normalized center (cx, cy) and rect (x, y, w, h) on a 1920x1080 full-bleed page."""
    box = loc.bounding_box()
    if not box:
        return (0.50, 0.50), (0.20, 0.20, 0.60, 0.15)
    x = max(0.0, box["x"] - pad_px)
    y = max(0.0, box["y"] - pad_px)
    w = min(1920.0 - x, box["width"] + pad_px * 2.0)
    h = min(1080.0 - y, box["height"] + pad_px * 2.0)
    cx = (box["x"] + box["width"] * 0.5) / 1920.0
    cy = (box["y"] + box["height"] * 0.5) / 1080.0
    return (round(cx, 4), round(cy, 4)), (
        round(x / 1920.0, 4),
        round(y / 1080.0, 4),
        round(w / 1920.0, 4),
        round(h / 1080.0, 4),
    )


def _norm_split(
    loc: Locator, *, side: str, pad_px: float = 6.0
) -> tuple[tuple[float, float], tuple[float, float, float, float]]:
    """Map a 1280x1392 split-pane locator into normalized 1920x1080 composite coordinates."""
    box = loc.bounding_box()
    if not box:
        cx_def = 0.25 if side == "left" else 0.75
        return (cx_def, 0.52), (cx_def - 0.18, 0.25, 0.36, 0.16)
    sx = 959.0 / 1280.0
    sy = 1044.0 / 1392.0
    offset_x = 0.0 if side == "left" else 961.0
    offset_y = 36.0

    bx = offset_x + box["x"] * sx
    by = offset_y + box["y"] * sy
    bw = box["width"] * sx
    bh = box["height"] * sy

    x = max(0.0, bx - pad_px)
    y = max(36.0, by - pad_px)
    w = min(1920.0 - x, bw + pad_px * 2.0)
    h = min(1080.0 - y, bh + pad_px * 2.0)
    cx = (bx + bw * 0.5) / 1920.0
    cy = (by + bh * 0.5) / 1080.0
    return (round(cx, 4), round(cy, 4)), (
        round(x / 1920.0, 4),
        round(y / 1080.0, 4),
        round(w / 1920.0, 4),
        round(h / 1080.0, 4),
    )


def _make_cursor(
    enabled: bool,
    prev_pos: tuple[float, float],
    target_pos: tuple[float, float],
    *,
    click: bool = True,
    move_start: float = 0.30,
    move_dur: float = 1.15,
) -> dict[str, Any]:
    return {
        "enabled": enabled,
        "from_x": round(prev_pos[0], 4),
        "from_y": round(prev_pos[1], 4),
        "to_x": round(target_pos[0], 4),
        "to_y": round(target_pos[1], 4),
        "move_start_offset": move_start,
        "move_duration": move_dur,
        "click_at_offset": round(move_start + move_dur, 4) if (enabled and click) else -1.0,
    }


def _make_highlight(
    enabled: bool,
    rect: tuple[float, float, float, float],
    *,
    start_offset: float = 2.05,
    duration: float = 0.70,
) -> dict[str, Any]:
    return {
        "enabled": enabled,
        "x": rect[0],
        "y": rect[1],
        "w": rect[2],
        "h": rect[3],
        "start_offset": start_offset,
        "duration": duration,
    }


def _run_real_vdg_pytest() -> str:
    buyflow_dir = REPO_ROOT / "services" / "simpletelecom-buyflow"
    with tempfile.TemporaryDirectory(prefix="aidlc_vdg_vid_") as tmp_dir:
        env = dict(os.environ)
        env["PYTHONPATH"] = str(buyflow_dir)
        env["AIDLC_OFFLINE"] = "true"
        env["AIDLC_OFFLINE_DIR"] = tmp_dir
        proc = subprocess.run(
            [
                sys.executable,
                "-m",
                "pytest",
                "-v",
                "tests/test_vdg_golden.py",
            ],
            cwd=buyflow_dir,
            env=env,
            check=True,
            capture_output=True,
            text=True,
            timeout=45,
        )
    lines = [ln for ln in proc.stdout.splitlines() if ln.strip()]
    header = "$ pytest -v tests/test_vdg_golden.py"
    # Keep last 18 test/summary lines so all 15 vectors + '15 passed' fit cleanly in terminal pane
    selected = [ln for ln in lines if "::" in ln or "passed" in ln]
    return "\n".join([header, *selected[-16:]])


def _assert_timeline_bounds(
    timeline: dict[str, Any],
    *,
    label: str,
    min_total_sec: float,
    max_total_sec: float,
) -> None:
    """Verify total duration and ensure every beat fits its switch and highlight animations."""
    total_dur = float(timeline["total_duration_sec"])
    if not (min_total_sec <= total_dur <= max_total_sec):
        raise RuntimeError(
            f"{label} duration {total_dur:.2f}s outside bounds [{min_total_sec:.1f}s, {max_total_sec:.1f}s]"
        )
    for seg in timeline["segments"]:
        seg_dur = float(seg["end_sec"]) - float(seg["start_sec"])
        req_dur = float(seg["switch_offset_sec"]) + 0.45
        hl = seg["highlight"]
        if hl.get("enabled"):
            req_dur = max(req_dur, float(hl["start_offset"]) + float(hl["duration"]) + 0.35)
        if seg_dur < req_dur:
            raise RuntimeError(
                f"{label} beat {seg['beat_id']} duration {seg_dur:.2f}s < required animation window {req_dur:.2f}s"
            )


def capture_all_scenes_and_build_timeline(
    build_dir: Path,
    audio_manifest: dict[str, Any],
    project_id: str,
    region: str = "us-central1",
    teaser_audio_manifest: dict[str, Any] | None = None,
) -> tuple[Path, Path | None]:
    """Drive all 4 live persona surfaces at 4K UHD and write `visual_timeline.json`."""
    frames_dir = build_dir / "frames_4k"
    tmpl_dir = build_dir / "templates"
    frames_dir.mkdir(parents=True, exist_ok=True)
    tmpl_dir.mkdir(parents=True, exist_ok=True)

    project_number = _resolve_project_number(project_id)
    mcp_server_url = os.getenv(
        "MCP_SERVER_URL",
        f"https://aidlc-mcp-server-{project_number}.{region}.run.app",
    ).rstrip("/")
    sobi_mcp_url = os.getenv(
        "SOBI_MCP_URL",
        f"https://aidlc-mcp-sobi-{project_number}.{region}.run.app/mcp",
    )
    sobi_key = _run_gcloud(
        [
            "secrets",
            "versions",
            "access",
            "latest",
            "--secret=aidlc-sobi-mcp-token",
            f"--project={project_id}",
        ]
    )
    id_token = _run_gcloud(["auth", "print-identity-token"])
    mcp_headers = {
        "Authorization": f"Bearer {id_token}",
        "Content-Type": "application/json",
    }

    tower_port = _pick_free_port(18081)
    buyflow_port = _pick_free_port(18082)
    tower_url = f"http://127.0.0.1:{tower_port}"
    buyflow_url = f"http://127.0.0.1:{buyflow_port}"
    ephem_suffix = f"ephem-video-{uuid.uuid4().hex[:8]}"

    svc_env = dict(os.environ)
    svc_env.update(
        {
            "PROJECT_ID": project_id,
            "REGION": region,
            "VERTEX_LOCATION": "global",
            "CLAUDE_REGION": "global",
            "ARTIFACT_BUCKET": f"{project_id}-aidlc-artifacts",
            "BQ_DATASET": "aidlc_telemetry",
            "MODEL_ARMOR_TEMPLATE": "aidlc-policy-guard",
            "MCP_SERVER_URL": mcp_server_url,
            "BUYFLOW_URL": buyflow_url,
            "AIDLC_OFFLINE": "false",
            "AIDLC_USE_GCLOUD_CLI_AUTH": "true",
            "IAP_ENFORCE_JWT": "false",
            "PUBSUB_PULL_ENABLED": "true",
            "PUBSUB_SUBSCRIPTION_SUFFIX": ephem_suffix,
        }
    )

    spawned: list[subprocess.Popen[bytes]] = []
    beats_by_id = {b["beat_id"]: b for b in audio_manifest["beats"]}
    visual_specs: dict[str, dict[str, Any]] = {}
    cursor_pos = (0.50, 0.54)

    try:
        p_buyflow = subprocess.Popen(
            [
                sys.executable,
                "-m",
                "uvicorn",
                "buyflow.app:create_app",
                "--factory",
                "--host=127.0.0.1",
                f"--port={buyflow_port}",
                "--log-level=warning",
            ],
            env=dict(svc_env, PYTHONPATH=str(REPO_ROOT / "services" / "simpletelecom-buyflow")),
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
        )
        spawned.append(p_buyflow)
        _wait_healthy(buyflow_url, p_buyflow)

        p_tower = subprocess.Popen(
            [
                sys.executable,
                "-m",
                "uvicorn",
                "control_tower.app:app",
                "--host=127.0.0.1",
                f"--port={tower_port}",
                "--log-level=warning",
            ],
            env=dict(svc_env, PYTHONPATH=str(REPO_ROOT / "services" / "control-tower")),
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
        )
        spawned.append(p_tower)
        _wait_healthy(tower_url, p_tower)

        # Clean baseline reset before recording
        httpx.post(
            f"{tower_url}/api/demo/hard-reset",
            json={"confirm": "HARD_RESET"},
            timeout=30.0,
        ).raise_for_status()

        pytest_txt = _run_real_vdg_pytest()

        with sync_playwright() as p:
            browser = p.chromium.launch(executable_path=CHROME_EXECUTABLE, headless=True)

            # Context 1: Full-bleed 4K UHD (1920x1080 @ 2x -> 3840x2160)
            ctx_full = browser.new_context(
                viewport={"width": 1920, "height": 1080},
                device_scale_factor=2,
                extra_http_headers=IAP_VIDEO_HEADERS,
            )
            # Context 2: Split-screen pane capture (1280x1392 @ 1.5x -> 1920x2088)
            ctx_pane = browser.new_context(
                viewport={"width": 1280, "height": 1392},
                device_scale_factor=1.5,
                extra_http_headers=IAP_VIDEO_HEADERS,
            )

            stage_page = ctx_full.new_page()
            tower_full = ctx_full.new_page()
            tower_pane = ctx_pane.new_page()
            left_pane = ctx_pane.new_page()
            buyflow_pane = ctx_pane.new_page()

            def _shot_html_full(html_path: Path, png_name: str, hl_selector: str | None = None) -> tuple[Path, tuple[float, float, float, float]]:
                stage_page.goto(html_path.resolve().as_uri(), wait_until="load")
                stage_page.wait_for_timeout(120)
                out_png = frames_dir / png_name
                stage_page.screenshot(path=str(out_png), full_page=False)
                rect = (0.15, 0.78, 0.70, 0.08)
                if hl_selector:
                    _, rect = _norm_full(stage_page.locator(hl_selector), pad_px=10.0)
                return out_png, rect

            def _compose_split(
                left_png: Path,
                right_png: Path,
                out_name: str,
                left_label: str,
                right_label: str,
                sync_badge: str,
            ) -> Path:
                comp_html = render_split_screen_html(
                    tmpl_dir / f"{out_name}.html",
                    left_png=left_png,
                    right_png=right_png,
                    left_label=left_label,
                    right_label=right_label,
                    sync_badge=sync_badge,
                )
                stage_page.goto(comp_html.resolve().as_uri(), wait_until="load")
                stage_page.wait_for_timeout(80)
                out_png = frames_dir / f"{out_name}.png"
                stage_page.screenshot(path=str(out_png), full_page=False)
                return out_png

            # ==============================================================
            # SCENE 0: Opening Executive Bookends (b01, b02)
            # ==============================================================
            b01_html = render_bookend_html(tmpl_dir / "b01.html", mode="intro", highlight_capabilities=False)
            b01_png, _ = _shot_html_full(b01_html, "b01_bookend.png")
            visual_specs["b01_intro_hook"] = {
                "before": b01_png,
                "after": b01_png,
                "switch": 1.0,
                "cursor": _make_cursor(False, cursor_pos, cursor_pos),
                "highlight": _make_highlight(False, (0, 0, 0, 0)),
                "pill_pos": "bottom_right",
            }

            b02_after_html = render_bookend_html(
                tmpl_dir / "b02_after.html",
                mode="intro",
                highlight_capabilities=True,
                completed_chapters=0,
                active_chapter=0,
            )
            b02_after_png, b02_hl = _shot_html_full(b02_after_html, "b02_bookend_lit.png", "#chapter-bar")
            visual_specs["b02_intro_roadmap"] = {
                "before": b01_png,
                "after": b02_after_png,
                "switch": 1.4,
                "cursor": _make_cursor(False, cursor_pos, cursor_pos),
                "highlight": _make_highlight(True, b02_hl, start_offset=2.1, duration=0.85),
                "pill_pos": "bottom_right",
            }

            # ==============================================================
            # SCENE 1: Stage 00 Control Tower Full-Bleed 4K (b03, b04, b05)
            # ==============================================================
            tower_full.goto(tower_url, wait_until="domcontentloaded", timeout=30000)
            expect(tower_full.get_by_test_id("sse-status-badge")).to_have_text(
                "SSE: Live Connected", timeout=20000
            )
            expect(tower_full.locator("tr.workflow-row")).to_have_count(4, timeout=15000)
            tower_full.wait_for_timeout(350)

            # b03: IAP badge + 4-SVG Fleet Mini-Dashboard
            b03_png = frames_dir / "b03_tower_fleet.png"
            tower_full.screenshot(path=str(b03_png))
            iap_pos, _ = _norm_full(tower_full.get_by_test_id("iap-identity-badge"))
            _, mini_rect = _norm_full(tower_full.get_by_test_id("fleet-mini-dashboard"), pad_px=8.0)
            visual_specs["b03_tower_iap_fleet"] = {
                "before": b03_png,
                "after": b03_png,
                "switch": 1.4,
                "cursor": _make_cursor(True, cursor_pos, iap_pos, click=False),
                "highlight": _make_highlight(True, mini_rect, start_offset=1.9),
                "pill_pos": "bottom_right",
            }
            cursor_pos = iap_pos

            # b04: Filter HALTED_GATE -> Clear Filters -> 4-row portfolio highlight
            filt_pos, _ = _norm_full(tower_full.get_by_test_id("filter-status"))
            tower_full.get_by_test_id("filter-status").select_option("HALTED_GATE")
            expect(tower_full.locator("tr.workflow-row")).to_have_count(1)
            tower_full.wait_for_timeout(200)
            b04_filtered_png = frames_dir / "b04_filtered.png"
            tower_full.screenshot(path=str(b04_filtered_png))

            tower_full.get_by_test_id("clear-filters-btn").click()
            expect(tower_full.locator("tr.workflow-row")).to_have_count(4)
            tower_full.wait_for_timeout(200)
            b04_all_png = frames_dir / "b04_all_rows.png"
            tower_full.screenshot(path=str(b04_all_png))
            _, tbl_rect = _norm_full(tower_full.locator("table").first, pad_px=6.0)
            visual_specs["b04_tower_table_scale"] = {
                "before": b04_filtered_png,
                "after": b04_all_png,
                "switch": 1.65,
                "cursor": _make_cursor(True, cursor_pos, filt_pos),
                "highlight": _make_highlight(True, tbl_rect, start_offset=2.3),
                "pill_pos": "bottom_right",
            }
            cursor_pos = filt_pos

            # b05: Open L1-L4 Runtime Security Posture & VDG Provenance Modal
            mvp_btn_pos, _ = _norm_full(tower_full.get_by_test_id("open-security-compliance-btn"))
            tower_full.get_by_test_id("open-security-compliance-btn").click()
            expect(tower_full.get_by_test_id("security-compliance-modal")).to_be_visible()
            tower_full.wait_for_timeout(250)
            b05_modal_png = frames_dir / "b05_l1_l4_modal.png"
            tower_full.screenshot(path=str(b05_modal_png))
            _, sec_grid_rect = _norm_full(
                tower_full.get_by_test_id("security-layers-grid"), pad_px=8.0
            )
            tower_full.get_by_test_id("close-security-compliance-btn").click()
            tower_full.wait_for_timeout(200)
            visual_specs["b05_tower_four_layer"] = {
                "before": b04_all_png,
                "after": b05_modal_png,
                "switch": 1.55,
                "cursor": _make_cursor(True, cursor_pos, mvp_btn_pos),
                "highlight": _make_highlight(True, sec_grid_rect, start_offset=2.2),
                "pill_pos": "bottom_right",
            }
            cursor_pos = mvp_btn_pos

            # ==============================================================
            # SCENE 2: 50/50 Split Proof #1 — Gemini for business <-> Control Tower (b06..b09)
            # ==============================================================
            tower_pane.goto(tower_url, wait_until="domcontentloaded", timeout=30000)
            expect(tower_pane.get_by_test_id("sse-status-badge")).to_have_text(
                "SSE: Live Connected", timeout=20000
            )
            tower_pane.wait_for_timeout(300)

            ge_staged_html = render_gemini_enterprise_html(
                tmpl_dir / "ge_staged.html",
                phase="prompt_staged",
                wf_id="PENDING",
                artifact_uri="",
                sha256_hex="",
            )
            left_pane.goto(ge_staged_html.resolve().as_uri(), wait_until="load")
            left_pane.wait_for_timeout(120)
            ge_send_pos, _ = _norm_split(left_pane.locator("#ge-send-btn"), side="left")
            _, ge_staged_rect = _norm_split(left_pane.locator("#ge-staged-box"), side="left", pad_px=8.0)

            b06_left = frames_dir / "b06_left.png"
            b06_right = frames_dir / "b06_right.png"
            left_pane.screenshot(path=str(b06_left))
            tower_pane.screenshot(path=str(b06_right))
            b06_comp = _compose_split(
                b06_left,
                b06_right,
                "b06_split_staged",
                "PERSONA 1 · GEMINI FOR BUSINESS (MAYA CHEN · PRODUCT MANAGER)",
                "PERSONA 2 · STAGE 00 CONTROL TOWER (LISTENING LIVE)",
                "SHARED PROJECT MEMORY",
            )
            visual_specs["b06_split1_pm_grounding"] = {
                "before": b06_comp,
                "after": b06_comp,
                "switch": 1.2,
                "cursor": _make_cursor(True, cursor_pos, ge_send_pos, click=False),
                "highlight": _make_highlight(True, ge_staged_rect, start_offset=1.9),
                "pill_pos": "bottom_right",
            }
            cursor_pos = ge_send_pos

            # Live MCP calls via aidlc-mcp-sobi!
            created = _call_sobi_mcp(
                sobi_mcp_url,
                sobi_key,
                "create_workflow_instance",
                {
                    "title": "SimpleTelecom Q1 $30 Fiber + 5G Loyalty Promo",
                    "originator_name": "Maya Chen",
                    "originator_role": "Product Manager",
                    "actor_surface": "GEMINI_ENTERPRISE",
                    "track": "STANDARD",
                    "promo_discount_usd": 30.0,
                    "promo_term_months": 18,
                },
            )
            wf_id = created["play_id"]

            prd_markdown = (
                f"# {wf_id} PRD: SimpleTelecom Q1 $30 Fiber + 5G Loyalty Promo\n\n"
                "## 1. Problem Statement & Grounded Q4 Funnel Baseline\n"
                "- Step 3 Checkout Drop-Off: **38.0%** | Mobile Attach: **11.5%** | Auto-Pay: **42.0%**.\n\n"
                "## 2. Commercial Offer & SKU Pricing Truth Table (18-Month Lock)\n"
                "- `fiber-300` ($49.99) | `fiber-500` ($69.99) | `fiber-1000` ($89.99) + `Unlimited 5G` ($35.00)\n"
                "- **Total Bundle Savings:** **-$30.00/mo** (-$10.00 Paperless Auto-Pay + -$20.00 5G Bundle bonus) for **18 months**.\n"
                "- `fiber-500` + `Unlimited 5G` + `Auto-Pay` = **$74.99/mo**.\n\n"
                "## 3. Security, Accessibility & Stage 09 Guardrails\n"
                "- Strict zero-inline CSP (`default-src 'self'`), WCAG 2.1 AA, quote latency < 400ms, >15% conversion drop P0 trigger.\n"
            )
            pub_res = _call_sobi_mcp(
                sobi_mcp_url,
                sobi_key,
                "publish_artifact",
                {
                    "play_id": wf_id,
                    "stage": "02_DEFINE",
                    "artifact_type": "prd",
                    "markdown_content": prd_markdown,
                    "author_role": "Product Manager",
                    "actor_surface": "GEMINI_ENTERPRISE",
                    "agent_name": "Spec Writer",
                },
            )
            prd_uri = pub_res.get("artifact_uri", f"gs://{project_id}-aidlc-artifacts/{wf_id}/02_DEFINE/prd_v1.md")
            prd_sha = pub_res["sha256"]

            # Wait for live SSE arrival on tower_pane without reloading!
            expect(tower_pane.get_by_test_id(f"workflow-row-{wf_id}")).to_be_visible(timeout=25000)
            tower_pane.wait_for_timeout(300)

            ge_pub_html = render_gemini_enterprise_html(
                tmpl_dir / "ge_pub.html",
                phase="mcp_publish",
                wf_id=wf_id,
                artifact_uri=prd_uri,
                sha256_hex=prd_sha,
            )
            left_pane.goto(ge_pub_html.resolve().as_uri(), wait_until="load")
            left_pane.wait_for_timeout(100)
            _, ge_trace_rect = _norm_split(left_pane.locator("#ge-mcp-trace"), side="left", pad_px=6.0)

            b07_left = frames_dir / "b07_left.png"
            b07_right = frames_dir / "b07_right.png"
            left_pane.screenshot(path=str(b07_left))
            tower_pane.screenshot(path=str(b07_right))
            b07_comp = _compose_split(
                b07_left,
                b07_right,
                "b07_split_published",
                "PERSONA 1 · GEMINI FOR BUSINESS (APPROVED PLAN PUBLISHED ✓)",
                f"PERSONA 2 · STAGE 00 CONTROL TOWER ({wf_id} STREAMED LIVE)",
                "SEALED & STREAMED LIVE",
            )
            visual_specs["b07_split1_create_publish"] = {
                "before": b06_comp,
                "after": b07_comp,
                "switch": 1.45,
                "cursor": _make_cursor(True, cursor_pos, ge_send_pos),
                "highlight": _make_highlight(True, ge_trace_rect, start_offset=2.1),
                "pill_pos": "bottom_right",
            }

            # b08: Open Tier 2 Gate P1.3 via live Gemini agent MCP -> right pane SSE banner + Row #1
            _call_sobi_mcp(
                sobi_mcp_url,
                sobi_key,
                "request_gate_approval",
                {
                    "play_id": wf_id,
                    "gate_code": "P1.3",
                    "blast_radius": "MEDIUM",
                    "owner_role": "PRODUCT_LEAD",
                    "summary": "Approve Q1 -$30/mo (18m) Fiber + 5G Loyalty Promo PRD",
                },
            )
            tower_pane.wait_for_timeout(1200)

            ge_done_html = render_gemini_enterprise_html(
                tmpl_dir / "ge_done.html",
                phase="gate_opened",
                wf_id=wf_id,
                artifact_uri=prd_uri,
                sha256_hex=prd_sha,
            )
            left_pane.goto(ge_done_html.resolve().as_uri(), wait_until="load")
            left_pane.wait_for_timeout(100)

            b08_left = frames_dir / "b08_left.png"
            b08_right = frames_dir / "b08_right.png"
            left_pane.screenshot(path=str(b08_left))
            tower_pane.screenshot(path=str(b08_right))
            row1_pos, row1_rect = _norm_split(
                tower_pane.get_by_test_id(f"workflow-row-{wf_id}"), side="right", pad_px=8.0
            )
            b08_comp = _compose_split(
                b08_left,
                b08_right,
                "b08_split_gate_sse",
                f"PERSONA 1 · GEMINI FOR BUSINESS ({wf_id} · COMMERCIAL SIGN-OFF QUEUED)",
                f"PERSONA 2 · STAGE 00 CONTROL TOWER (ROW #1: {wf_id})",
                "ZERO COPY-PASTE · <1s SYNC",
            )
            visual_specs["b08_split1_sse_arrival"] = {
                "before": b07_comp,
                "after": b08_comp,
                "switch": 1.25,
                "cursor": _make_cursor(True, cursor_pos, row1_pos, click=False),
                "highlight": _make_highlight(True, row1_rect, start_offset=1.95),
                "pill_pos": "bottom_left",
            }
            cursor_pos = row1_pos

            # b09: Expand wf_id row & all 10 stage accordions on Right pane -> inspect SHA-256 PRD
            tower_pane.get_by_test_id(f"workflow-row-{wf_id}").click()
            expect(tower_pane.get_by_test_id(f"workflow-detail-{wf_id}")).to_be_visible(timeout=15000)
            tower_pane.get_by_test_id(f"expand-all-stages-{wf_id}").click()
            expect(tower_pane.get_by_test_id(f"stage-acc-body-{wf_id}-02_DEFINE")).to_be_visible(
                timeout=10000
            )
            tower_pane.get_by_test_id(f"stage-accordion-{wf_id}-02_DEFINE").scroll_into_view_if_needed()
            tower_pane.wait_for_timeout(250)

            b09_right = frames_dir / "b09_right_expanded.png"
            tower_pane.screenshot(path=str(b09_right))
            _, md_rect = _norm_split(
                tower_pane.get_by_test_id(f"stage-acc-body-{wf_id}-02_DEFINE"),
                side="right",
                pad_px=6.0,
            )
            b09_comp = _compose_split(
                b08_left,
                b09_right,
                "b09_split_10_stages",
                f"PERSONA 1 · GEMINI FOR BUSINESS (FINGERPRINT: {prd_sha[:12]}...)",
                f"PERSONA 2 · STAGE 02 DEFINE APPROVED PLAN (MATCH: {prd_sha[:12]}...)",
                "DIGITAL FINGERPRINT VERIFIED",
            )
            visual_specs["b09_split1_expand_prd"] = {
                "before": b08_comp,
                "after": b09_comp,
                "switch": 1.45,
                "cursor": _make_cursor(True, cursor_pos, row1_pos),
                "highlight": _make_highlight(True, md_rect, start_offset=2.1),
                "pill_pos": "bottom_left",
            }

            # ==============================================================
            # SCENE 3: Governance Steward Full-Bleed 4K (b10..b13)
            # ==============================================================
            tower_full.reload(wait_until="domcontentloaded", timeout=30000)
            expect(tower_full.get_by_test_id("sse-status-badge")).to_have_text(
                "SSE: Live Connected", timeout=20000
            )
            tower_full.get_by_test_id(f"workflow-row-{wf_id}").click()
            expect(tower_full.get_by_test_id(f"workflow-detail-{wf_id}")).to_be_visible(timeout=15000)
            tower_full.get_by_test_id(f"expand-all-stages-{wf_id}").click()
            tower_full.get_by_test_id(f"stage-accordion-{wf_id}-02_DEFINE").scroll_into_view_if_needed()
            tower_full.wait_for_timeout(250)

            b10_before = frames_dir / "b10_p13_before.png"
            tower_full.screenshot(path=str(b10_before))
            p13_btn = tower_full.get_by_test_id(f"gate-approve-{wf_id}-P1.3")
            p13_pos, _ = _norm_full(p13_btn)
            p13_btn.click()
            expect(tower_full.get_by_test_id("action-banner")).to_contain_text("P1.3", timeout=20000)
            tower_full.wait_for_timeout(250)
            b10_after = frames_dir / "b10_p13_after.png"
            tower_full.screenshot(path=str(b10_after))
            _, b10_hl = _norm_full(
                tower_full.get_by_test_id(f"stage-acc-body-{wf_id}-02_DEFINE"), pad_px=6.0
            )
            visual_specs["b10_gov_p13_approve"] = {
                "before": b10_before,
                "after": b10_after,
                "switch": 1.50,
                "cursor": _make_cursor(True, cursor_pos, p13_pos),
                "highlight": _make_highlight(True, b10_hl, start_offset=2.15),
                "pill_pos": "bottom_right",
            }
            cursor_pos = p13_pos

            # b11: Open Fleet Controls drawer -> Right-Sized Track selector
            tower_full.evaluate("() => window.scrollTo(0, 0)")
            tower_full.wait_for_timeout(150)
            b11_before = frames_dir / "b11_drawer_closed.png"
            tower_full.screenshot(path=str(b11_before))
            drawer_btn_pos, _ = _norm_full(tower_full.get_by_test_id("open-fleet-drawer-btn"))
            tower_full.get_by_test_id("open-fleet-drawer-btn").click()
            expect(tower_full.get_by_test_id("fleet-controls-drawer")).to_be_visible()
            tower_full.get_by_test_id("track-btn-DEEP").click()
            expect(tower_full.get_by_test_id("track-summary-text")).to_contain_text(
                "3 sync pauses", timeout=15000
            )
            tower_full.wait_for_timeout(200)
            b11_after = frames_dir / "b11_tracks_deep.png"
            tower_full.screenshot(path=str(b11_after))
            _, track_rect = _norm_full(tower_full.get_by_test_id("track-selector"), pad_px=10.0)
            tower_full.get_by_test_id("track-btn-STANDARD").click()
            tower_full.wait_for_timeout(150)
            visual_specs["b11_gov_tracks_drawer"] = {
                "before": b11_before,
                "after": b11_after,
                "switch": 1.45,
                "cursor": _make_cursor(True, cursor_pos, drawer_btn_pos),
                "highlight": _make_highlight(True, track_rect, start_offset=2.1),
                "pill_pos": "bottom_left",
            }
            cursor_pos = drawer_btn_pos

            # b12: Model Garden toggle -> Claude Sonnet 5.5 (global) & back to Gemini 4
            b12_before = frames_dir / "b12_gemini_selected.png"
            tower_full.screenshot(path=str(b12_before))
            claude_pos, _ = _norm_full(tower_full.get_by_test_id("toggle-claude-btn"))
            tower_full.get_by_test_id("toggle-claude-btn").click()
            expect(tower_full.get_by_test_id("model-garden-status")).to_contain_text(
                "gemini-4-carbon", timeout=30000
            )
            tower_full.wait_for_timeout(250)
            b12_after = frames_dir / "b12_claude_toggled.png"
            tower_full.screenshot(path=str(b12_after))
            _, mg_rect = _norm_full(tower_full.get_by_test_id("model-garden-status"), pad_px=8.0)
            tower_full.get_by_test_id("toggle-gemini-btn").click()
            expect(tower_full.get_by_test_id("active-model-badge")).to_have_text(
                "gemini-4-neon", timeout=30000
            )
            visual_specs["b12_gov_model_garden"] = {
                "before": b12_before,
                "after": b12_after,
                "switch": 1.50,
                "cursor": _make_cursor(True, cursor_pos, claude_pos),
                "highlight": _make_highlight(True, mg_rect, start_offset=2.15),
                "pill_pos": "bottom_left",
            }
            cursor_pos = claude_pos

            # b13: Live Model Armor PII/Injection Block
            b13_before = frames_dir / "b13_armor_before.png"
            tower_full.screenshot(path=str(b13_before))
            armor_btn = tower_full.get_by_test_id("test-model-armor-block-btn")
            armor_pos, _ = _norm_full(armor_btn)
            armor_btn.click()
            expect(tower_full.get_by_test_id("model-armor-feed")).to_contain_text(
                "BLOCKED", timeout=30000
            )
            tower_full.wait_for_timeout(250)
            b13_after = frames_dir / "b13_armor_blocked.png"
            tower_full.screenshot(path=str(b13_after))
            _, armor_rect = _norm_full(tower_full.get_by_test_id("model-armor-feed"), pad_px=8.0)
            tower_full.get_by_test_id("close-fleet-drawer-btn").click()
            tower_full.wait_for_timeout(150)
            visual_specs["b13_gov_model_armor"] = {
                "before": b13_before,
                "after": b13_after,
                "switch": 1.50,
                "cursor": _make_cursor(True, cursor_pos, armor_pos),
                "highlight": _make_highlight(True, armor_rect, start_offset=2.15),
                "pill_pos": "bottom_left",
            }
            cursor_pos = armor_pos

            # ==============================================================
            # SCENE 4: 50/50 Split Proof #2 — Google Antigravity <-> Control Tower (b14..b17)
            # ==============================================================
            tower_pane.reload(wait_until="domcontentloaded", timeout=30000)
            expect(tower_pane.get_by_test_id("sse-status-badge")).to_have_text(
                "SSE: Live Connected", timeout=20000
            )
            tower_pane.get_by_test_id(f"workflow-row-{wf_id}").click()
            expect(tower_pane.get_by_test_id(f"workflow-detail-{wf_id}")).to_be_visible(timeout=15000)
            tower_pane.get_by_test_id(f"expand-all-stages-{wf_id}").click()
            tower_pane.get_by_test_id(f"stage-accordion-{wf_id}-04_ARCHITECT").scroll_into_view_if_needed()
            tower_pane.wait_for_timeout(250)

            # b14: /pull-play-spec in Google Antigravity
            agy_pull_html = render_antigravity_ide_html(
                tmpl_dir / "agy_pull.html",
                mode="pull_spec",
                wf_id=wf_id,
                prd_sha256=prd_sha,
            )
            left_pane.goto(agy_pull_html.resolve().as_uri(), wait_until="load")
            left_pane.wait_for_timeout(100)
            agy_term_pos, agy_term_rect = _norm_split(
                left_pane.locator("#agy-terminal"), side="left", pad_px=6.0
            )
            b14_left = frames_dir / "b14_left_pull.png"
            b14_right = frames_dir / "b14_right_s04.png"
            left_pane.screenshot(path=str(b14_left))
            tower_pane.screenshot(path=str(b14_right))
            b14_comp = _compose_split(
                b14_left,
                b14_right,
                "b14_split_pull_spec",
                "PERSONA 3 · GOOGLE ANTIGRAVITY (APPROVED PLAN PULLED)",
                f"PERSONA 2 · STAGE 00 CONTROL TOWER ({wf_id} · STAGES 04–06)",
                "EXACT BUSINESS RULES SYNCED",
            )
            visual_specs["b14_split2_pull_spec"] = {
                "before": b14_comp,
                "after": b14_comp,
                "switch": 1.2,
                "cursor": _make_cursor(True, cursor_pos, agy_term_pos, click=False),
                "highlight": _make_highlight(True, agy_term_rect, start_offset=1.85),
                "pill_pos": "bottom_right",
            }
            cursor_pos = agy_term_pos

            # b15: Non-destructive SSE while typing in Stage 04 + Stage 05 Build COMPLETED
            arch_inp = tower_pane.get_by_test_id(f"cfg-{wf_id}-04_ARCHITECT-architecture_notes")
            arch_inp.fill("Zero-trust review note preserved intact across live SSE")
            tower_pane.wait_for_timeout(150)
            b15_right_before = frames_dir / "b15_right_before.png"
            tower_pane.screenshot(path=str(b15_right_before))
            b15_before_comp = _compose_split(
                b14_left,
                b15_right_before,
                "b15_split_before_sse",
                "PERSONA 3 · GOOGLE ANTIGRAVITY (STAGE 05 BUILD)",
                "PERSONA 2 · STAGE 04 ARCHITECT (ACTIVE REVIEWER EDITING)",
                "CONCURRENT EDITING",
            )

            # Live MCP call updating Stage 05 Build -> COMPLETED
            r_build = httpx.post(
                f"{mcp_server_url}/api/tools/update_stage_config",
                headers=mcp_headers,
                json={
                    "play_id": wf_id,
                    "stage": "05_BUILD",
                    "actor_name": "Devon Patel",
                    "actor_role": "Staff Engineer",
                    "actor_surface": "ANTIGRAVITY",
                    "config_updates": {
                        "target_service": "simpletelecom-buyflow",
                        "target_version": "v2",
                        "commit_ref": "main-sdd-verified",
                    },
                    "status_override": "COMPLETED",
                },
                timeout=30.0,
            )
            r_build.raise_for_status()
            expect(tower_pane.get_by_test_id(f"stage-acc-btn-{wf_id}-05_BUILD")).to_contain_text(
                "COMPLETED", timeout=20000
            )
            tower_pane.wait_for_timeout(250)

            agy_build_html = render_antigravity_ide_html(
                tmpl_dir / "agy_build.html",
                mode="build_sse",
                wf_id=wf_id,
                prd_sha256=prd_sha,
            )
            left_pane.goto(agy_build_html.resolve().as_uri(), wait_until="load")
            left_pane.wait_for_timeout(100)

            b15_left_after = frames_dir / "b15_left_after.png"
            b15_right_after = frames_dir / "b15_right_after.png"
            left_pane.screenshot(path=str(b15_left_after))
            tower_pane.screenshot(path=str(b15_right_after))
            s05_pos, s05_rect = _norm_split(
                tower_pane.get_by_test_id(f"stage-acc-btn-{wf_id}-05_BUILD"),
                side="right",
                pad_px=8.0,
            )
            b15_after_comp = _compose_split(
                b15_left_after,
                b15_right_after,
                "b15_split_after_sse",
                "PERSONA 3 · GOOGLE ANTIGRAVITY (STAGE 05 BUILD COMPLETED)",
                "PERSONA 2 · STAGE 05 GREEN + ACTIVE STAGE 04 NOTES INTACT",
                "LIVE SYNC · EDITS PRESERVED",
            )
            tower_pane.get_by_test_id(f"save-cfg-btn-{wf_id}-04_ARCHITECT").click()
            tower_pane.wait_for_timeout(200)
            visual_specs["b15_split2_nondestructive_sse"] = {
                "before": b15_before_comp,
                "after": b15_after_comp,
                "switch": 1.45,
                "cursor": _make_cursor(True, cursor_pos, s05_pos, click=False),
                "highlight": _make_highlight(True, s05_rect, start_offset=2.0),
                "pill_pos": "bottom_left",
            }
            cursor_pos = s05_pos

            # b16: Elephant-Goldfish Zero-Context Maker-Checker Audit
            agy_gf_html = render_antigravity_ide_html(
                tmpl_dir / "agy_goldfish.html",
                mode="goldfish_review",
                wf_id=wf_id,
                prd_sha256=prd_sha,
            )
            left_pane.goto(agy_gf_html.resolve().as_uri(), wait_until="load")
            left_pane.wait_for_timeout(100)
            gf_pos, gf_rect = _norm_split(left_pane.locator("#agy-editor"), side="left", pad_px=6.0)
            b16_left = frames_dir / "b16_left_goldfish.png"
            left_pane.screenshot(path=str(b16_left))
            b16_comp = _compose_split(
                b16_left,
                b15_right_after,
                "b16_split_goldfish",
                "PERSONA 3 · INDEPENDENT CLEAN-SLATE AI CODE REVIEW",
                f"PERSONA 2 · STAGE 00 CONTROL TOWER ({wf_id} · AUDIT PASSED)",
                "AI NEVER GRADES ITSELF",
            )
            visual_specs["b16_split2_goldfish_review"] = {
                "before": b15_after_comp,
                "after": b16_comp,
                "switch": 1.25,
                "cursor": _make_cursor(True, cursor_pos, gf_pos, click=False),
                "highlight": _make_highlight(True, gf_rect, start_offset=1.95),
                "pill_pos": "bottom_right",
            }
            cursor_pos = gf_pos

            # b17: 15/15 VDG Golden Provenance pytest
            httpx.post(
                f"{mcp_server_url}/api/tools/update_stage_config",
                headers=mcp_headers,
                json={
                    "play_id": wf_id,
                    "stage": "06_VERIFY",
                    "actor_name": "Antigravity Verifier",
                    "actor_role": "Staff Engineer",
                    "actor_surface": "ANTIGRAVITY",
                    "config_updates": {
                        "vdg_golden_cases_passed": "15/15",
                        "goldfish_review_status": "PASSED",
                        "reviewer_session_id": "goldfish-zero-ctx",
                    },
                    "status_override": "COMPLETED",
                },
                timeout=30.0,
            ).raise_for_status()
            expect(tower_pane.get_by_test_id(f"stage-acc-btn-{wf_id}-06_VERIFY")).to_contain_text(
                "COMPLETED", timeout=20000
            )
            tower_pane.wait_for_timeout(200)

            agy_vdg_html = render_antigravity_ide_html(
                tmpl_dir / "agy_vdg.html",
                mode="vdg_pytest",
                wf_id=wf_id,
                prd_sha256=prd_sha,
                pytest_output=pytest_txt,
            )
            left_pane.goto(agy_vdg_html.resolve().as_uri(), wait_until="load")
            left_pane.wait_for_timeout(100)
            vdg_pos, vdg_rect = _norm_split(left_pane.locator("#agy-terminal"), side="left", pad_px=6.0)
            b17_left = frames_dir / "b17_left_vdg.png"
            b17_right = frames_dir / "b17_right_s06.png"
            left_pane.screenshot(path=str(b17_left))
            tower_pane.screenshot(path=str(b17_right))
            b17_comp = _compose_split(
                b17_left,
                b17_right,
                "b17_split_vdg_15_passed",
                "PERSONA 3 · HUMAN-LOCKED PRICING SUITE (15 / 15 PASSED)",
                f"PERSONA 2 · STAGE 06 VERIFY COMPLETED ({wf_id})",
                "15 / 15 LOCKED CHECKS PASS",
            )
            visual_specs["b17_split2_vdg_goldens"] = {
                "before": b16_comp,
                "after": b17_comp,
                "switch": 1.30,
                "cursor": _make_cursor(True, cursor_pos, vdg_pos, click=False),
                "highlight": _make_highlight(True, vdg_rect, start_offset=1.95),
                "pill_pos": "bottom_right",
            }
            cursor_pos = vdg_pos

            # ==============================================================
            # SCENE 5: Circuit Breaker, Eval Sentinel & Tier 3 Release (b18..b21)
            # ==============================================================
            tower_full.reload(wait_until="domcontentloaded", timeout=30000)
            expect(tower_full.get_by_test_id("sse-status-badge")).to_have_text(
                "SSE: Live Connected", timeout=20000
            )
            tower_full.get_by_test_id(f"workflow-row-{wf_id}").click()
            expect(tower_full.get_by_test_id(f"workflow-detail-{wf_id}")).to_be_visible(timeout=15000)
            tower_full.get_by_test_id(f"expand-all-stages-{wf_id}").click()

            # b18: Verify -> Build 2-Retry Circuit Breaker -> Trip P1.CB -> Recover cleanly
            tower_full.get_by_test_id(f"stage-accordion-{wf_id}-06_VERIFY").scroll_into_view_if_needed()
            tower_full.wait_for_timeout(150)
            verify_drill_det = tower_full.get_by_test_id(f"sre-drill-verify-{wf_id}")
            if not verify_drill_det.evaluate("el => el.open"):
                verify_drill_det.locator("summary").click()
                tower_full.wait_for_timeout(150)
            vfail_btn = tower_full.get_by_test_id(f"verify-fail-btn-{wf_id}")
            vfail_btn.click()
            expect(tower_full.get_by_test_id("action-banner")).to_contain_text(
                "retry #1/2", timeout=20000
            )
            vfail_btn.click()
            expect(tower_full.get_by_test_id("action-banner")).to_contain_text(
                "retry #2/2", timeout=20000
            )
            tower_full.wait_for_timeout(200)
            b18_before = frames_dir / "b18_retry2_before.png"
            tower_full.screenshot(path=str(b18_before))

            vfail_pos, _ = _norm_full(vfail_btn)
            vfail_btn.click()
            expect(tower_full.get_by_test_id("action-banner")).to_contain_text("P1.CB", timeout=20000)
            tower_full.wait_for_timeout(250)
            b18_after = frames_dir / "b18_tripped_p1cb.png"
            tower_full.screenshot(path=str(b18_after))
            _, cb_rect = _norm_full(
                tower_full.get_by_test_id(f"stage-acc-body-{wf_id}-06_VERIFY"), pad_px=6.0
            )

            # Approve P1.CB immediately so wf_id recovers cleanly for Stage 07 Release!
            pcb_approve = tower_full.get_by_test_id(f"gate-approve-{wf_id}-P1.CB")
            expect(pcb_approve).to_be_visible(timeout=15000)
            pcb_approve.click()
            expect(pcb_approve).to_be_hidden(timeout=20000)
            tower_full.wait_for_timeout(300)
            visual_specs["b18_rel_circuit_breaker"] = {
                "before": b18_before,
                "after": b18_after,
                "switch": 1.50,
                "cursor": _make_cursor(True, cursor_pos, vfail_pos),
                "highlight": _make_highlight(True, cb_rect, start_offset=2.15),
                "pill_pos": "bottom_right",
            }
            cursor_pos = vfail_pos

            # b19: Eval Sentinel SHADOW -> ASSIST (Spec Writer) & ASSIST -> ACT (Offer Modeler)
            tower_full.evaluate("() => window.scrollTo(0, 0)")
            tower_full.get_by_test_id("open-fleet-drawer-btn").click()
            expect(tower_full.get_by_test_id("fleet-controls-drawer")).to_be_visible()
            tower_full.get_by_test_id("eval-panel").scroll_into_view_if_needed()
            tower_full.wait_for_timeout(200)
            b19_before = frames_dir / "b19_eval_before.png"
            tower_full.screenshot(path=str(b19_before))

            run_eval_btn = tower_full.get_by_test_id("run-eval-batch-btn")
            eval_pos, _ = _norm_full(run_eval_btn)

            tower_full.get_by_test_id("eval-agent-select").select_option("Spec Writer")
            tower_full.get_by_test_id("eval-runs-select").select_option("5")
            run_eval_btn.click()
            tower_full.wait_for_timeout(500)
            expect(run_eval_btn).to_be_enabled(timeout=210000)
            expect(tower_full.get_by_test_id("eval-progress-step")).to_contain_text(
                "Batch complete", timeout=210000
            )

            tower_full.get_by_test_id("eval-agent-select").select_option("Offer Modeler")
            tower_full.get_by_test_id("eval-runs-select").select_option("2")
            tower_full.get_by_test_id("exec-approver-input").fill("Jordan Rivera, VP Eng")
            run_eval_btn.click()
            tower_full.wait_for_timeout(500)
            expect(run_eval_btn).to_be_enabled(timeout=210000)
            expect(tower_full.get_by_test_id("eval-progress-step")).to_contain_text(
                "Batch complete", timeout=210000
            )
            tower_full.wait_for_timeout(300)

            b19_after = frames_dir / "b19_eval_graduated.png"
            tower_full.screenshot(path=str(b19_after))
            _, eval_grid_rect = _norm_full(tower_full.get_by_test_id("eval-agents-grid"), pad_px=8.0)
            tower_full.get_by_test_id("close-fleet-drawer-btn").click()
            tower_full.wait_for_timeout(150)
            visual_specs["b19_rel_eval_sentinel"] = {
                "before": b19_before,
                "after": b19_after,
                "switch": 1.55,
                "cursor": _make_cursor(True, cursor_pos, eval_pos),
                "highlight": _make_highlight(True, eval_grid_rect, start_offset=2.2),
                "pill_pos": "bottom_left",
            }
            cursor_pos = eval_pos

            # b20: Tier 3 Split Dual Sign-Off (P1.6_PM -> 1/2 Still Paused -> P1.6_ARCH -> 2/2 Released)
            tower_full.get_by_test_id(f"stage-accordion-{wf_id}-04_ARCHITECT").scroll_into_view_if_needed()
            tower_full.wait_for_timeout(200)
            tower_full.get_by_test_id(f"gate-approve-{wf_id}-P1.6_PM").click()
            expect(tower_full.get_by_test_id(f"dual-lock-banner-{wf_id}")).to_contain_text(
                "1/2 Approved", timeout=20000
            )
            tower_full.wait_for_timeout(200)
            b20_before = frames_dir / "b20_dual_1of2_paused.png"
            tower_full.screenshot(path=str(b20_before))

            arch_gate_btn = tower_full.get_by_test_id(f"gate-approve-{wf_id}-P1.6_ARCH")
            arch_gate_pos, _ = _norm_full(arch_gate_btn)
            arch_gate_btn.click()
            expect(tower_full.get_by_test_id(f"dual-lock-banner-{wf_id}")).to_contain_text(
                "2/2 Released", timeout=20000
            )
            tower_full.wait_for_timeout(200)
            b20_after = frames_dir / "b20_dual_2of2_released.png"
            tower_full.screenshot(path=str(b20_after))
            _, dual_rect = _norm_full(
                tower_full.get_by_test_id(f"dual-lock-banner-{wf_id}"), pad_px=10.0
            )
            visual_specs["b20_rel_tier3_dual_lock"] = {
                "before": b20_before,
                "after": b20_after,
                "switch": 1.55,
                "cursor": _make_cursor(True, cursor_pos, arch_gate_pos),
                "highlight": _make_highlight(True, dual_rect, start_offset=2.2),
                "pill_pos": "bottom_right",
            }
            cursor_pos = arch_gate_pos

            # b21: Stage 07 Governed Release Promotion (CHG-2026-4410)
            tower_full.get_by_test_id(f"stage-accordion-{wf_id}-07_RELEASE").scroll_into_view_if_needed()
            tower_full.wait_for_timeout(200)
            tower_full.get_by_test_id(f"release-ticket-{wf_id}").fill("CHG-2026-4410")
            tower_full.wait_for_timeout(150)
            b21_before = frames_dir / "b21_stage07_ready.png"
            tower_full.screenshot(path=str(b21_before))

            prom_btn = tower_full.get_by_test_id(f"promote-release-btn-{wf_id}")
            prom_pos, _ = _norm_full(prom_btn)
            prom_btn.click()
            expect(tower_full.get_by_test_id("play-id-badge")).to_contain_text(
                f"{wf_id} · CHG-2026-4410", timeout=25000
            )
            tower_full.wait_for_timeout(250)
            b21_after = frames_dir / "b21_stage07_promoted.png"
            tower_full.screenshot(path=str(b21_after))
            _, rel_rect = _norm_full(tower_full.get_by_test_id("play-id-badge"), pad_px=12.0)
            visual_specs["b21_rel_stage07_promote"] = {
                "before": b21_before,
                "after": b21_after,
                "switch": 1.50,
                "cursor": _make_cursor(True, cursor_pos, prom_pos),
                "highlight": _make_highlight(True, rel_rect, start_offset=2.15),
                "pill_pos": "bottom_right",
            }
            cursor_pos = prom_pos

            # ==============================================================
            # SCENE 6: 50/50 Split Proof #3 — Buyflow v2 <-> Stage 09 & P0 Hotfix (b22..b24)
            # ==============================================================
            tower_pane.reload(wait_until="domcontentloaded", timeout=30000)
            expect(tower_pane.get_by_test_id("sse-status-badge")).to_have_text(
                "SSE: Live Connected", timeout=20000
            )
            tower_pane.get_by_test_id(f"workflow-row-{wf_id}").click()
            expect(tower_pane.get_by_test_id(f"workflow-detail-{wf_id}")).to_be_visible(timeout=15000)
            tower_pane.get_by_test_id(f"expand-all-stages-{wf_id}").click()
            tower_pane.get_by_test_id(f"stage-accordion-{wf_id}-09_OPERATE").scroll_into_view_if_needed()
            tower_pane.wait_for_timeout(250)

            buyflow_pane.goto(f"{buyflow_url}/?play_id={wf_id}", wait_until="domcontentloaded", timeout=30000)
            expect(buyflow_pane.get_by_test_id("addons-savings-tag")).to_contain_text(
                "Save up to $30/mo", timeout=15000
            )
            buyflow_pane.wait_for_timeout(200)

            b22_left_before = frames_dir / "b22_bf_before.png"
            b22_right_s09 = frames_dir / "b22_right_s09.png"
            buyflow_pane.screenshot(path=str(b22_left_before))
            tower_pane.screenshot(path=str(b22_right_s09))
            b22_before_comp = _compose_split(
                b22_left_before,
                b22_right_s09,
                "b22_split_bf_initial",
                f"PERSONA 4 · SIMPLETELECOM BUYFLOW V2 ({wf_id} · -$30/MO)",
                f"PERSONA 2 · CONTROL TOWER STAGE 09 OPERATE ({wf_id})",
                "GOVERNED ACTIVE RELEASE",
            )

            ap_pos, _ = _norm_split(buyflow_pane.get_by_test_id("autopay-card"), side="left")
            buyflow_pane.get_by_test_id("bundle-mobile-card").click()
            buyflow_pane.get_by_test_id("autopay-card").click()
            expect(buyflow_pane.get_by_test_id("quote-monthly-total")).to_have_text(
                "$74.99", timeout=15000
            )
            buyflow_pane.wait_for_timeout(200)
            b22_left_after = frames_dir / "b22_bf_quoted.png"
            buyflow_pane.screenshot(path=str(b22_left_after))
            _, quote_rect = _norm_split(
                buyflow_pane.get_by_test_id("quote-monthly-total"), side="left", pad_px=16.0
            )
            b22_after_comp = _compose_split(
                b22_left_after,
                b22_right_s09,
                "b22_split_bf_quoted",
                "PERSONA 4 · SIMPLETELECOM BUYFLOW V2 (-$30.00/MO · $74.99 TOTAL)",
                f"PERSONA 2 · CONTROL TOWER STAGE 09 OPERATE ({wf_id})",
                "DYNAMIC PROMO QUOTE",
            )
            visual_specs["b22_split3_buyflow_quote"] = {
                "before": b22_before_comp,
                "after": b22_after_comp,
                "switch": 1.45,
                "cursor": _make_cursor(True, cursor_pos, ap_pos),
                "highlight": _make_highlight(True, quote_rect, start_offset=2.1),
                "pill_pos": "bottom_right",
            }
            cursor_pos = ap_pos

            # b23: Fill customer details & Submit Order -> Live ST-* order in Stage 09 via SSE
            buyflow_pane.get_by_test_id("customer-name").fill("Alex Rivera")
            buyflow_pane.get_by_test_id("customer-email").fill("alex.rivera@simpletelecom.com")
            buyflow_pane.wait_for_timeout(150)
            b23_left_prefill = frames_dir / "b23_bf_prefill.png"
            buyflow_pane.screenshot(path=str(b23_left_prefill))
            b23_before_comp = _compose_split(
                b23_left_prefill,
                b22_right_s09,
                "b23_split_bf_prefill",
                "PERSONA 4 · SIMPLETELECOM BUYFLOW V2 (ALEX RIVERA CHECKOUT)",
                f"PERSONA 2 · CONTROL TOWER STAGE 09 OPERATE ({wf_id})",
                "READY TO CHECKOUT",
            )

            sub_btn = buyflow_pane.get_by_test_id("submit-checkout-btn")
            sub_pos, _ = _norm_split(sub_btn, side="left")
            sub_btn.click()
            expect(buyflow_pane.get_by_test_id("order-confirmation")).to_be_visible(timeout=20000)
            order_id = buyflow_pane.get_by_test_id("confirmation-order-id").inner_text().strip()

            # Wait for live SSE arrival in Stage 09 Operate on Right pane!
            orders_tbl = tower_pane.get_by_test_id(f"stage09-orders-table-{wf_id}")
            expect(orders_tbl).to_contain_text(order_id, timeout=25000)
            tower_pane.get_by_test_id(f"stage-accordion-{wf_id}-09_OPERATE").scroll_into_view_if_needed()
            tower_pane.wait_for_timeout(250)

            b23_left_conf = frames_dir / "b23_bf_confirmed.png"
            b23_right_s09 = frames_dir / "b23_right_order_sse.png"
            buyflow_pane.screenshot(path=str(b23_left_conf))
            tower_pane.screenshot(path=str(b23_right_s09))
            _, ord_rect = _norm_split(orders_tbl, side="right", pad_px=8.0)
            b23_after_comp = _compose_split(
                b23_left_conf,
                b23_right_s09,
                "b23_split_order_streamed",
                f"PERSONA 4 · CUSTOMER ORDER CONFIRMED ({order_id})",
                f"PERSONA 2 · STAGE 09 LIVE REVENUE ATTRIBUTION ({order_id})",
                "LIVE ORDER -> LEADERSHIP VIEW",
            )
            visual_specs["b23_split3_checkout_sse"] = {
                "before": b23_before_comp,
                "after": b23_after_comp,
                "switch": 1.50,
                "cursor": _make_cursor(True, cursor_pos, sub_pos),
                "highlight": _make_highlight(True, ord_rect, start_offset=2.15),
                "pill_pos": "bottom_left",
            }
            cursor_pos = sub_pos

            # b24: Simulate Guardrail Watch Breach (P0 Hotfix) -> Linked Child WF-* Row
            p0_drill_det = tower_pane.get_by_test_id(f"sre-drill-p0-{wf_id}")
            if not p0_drill_det.evaluate("el => el.open"):
                p0_drill_det.locator("summary").click()
                tower_pane.wait_for_timeout(150)
            tower_pane.get_by_test_id(f"p0-spawn-child-{wf_id}").check()
            p0_btn = tower_pane.get_by_test_id(f"trigger-p0-btn-{wf_id}")
            p0_pos, _ = _norm_split(p0_btn, side="right")
            p0_btn.click()
            expect(tower_pane.get_by_test_id("action-banner")).to_contain_text(
                "SKIPPED_P0", timeout=25000
            )
            tower_pane.evaluate("() => window.scrollTo(0, 0)")
            tower_pane.wait_for_timeout(300)
            b24_right_p0 = frames_dir / "b24_right_p0_child.png"
            tower_pane.screenshot(path=str(b24_right_p0))
            _, p0_row_rect = _norm_split(
                tower_pane.locator("tr.workflow-row").first, side="right", pad_px=8.0
            )
            b24_after_comp = _compose_split(
                b23_left_conf,
                b24_right_p0,
                "b24_split_p0_hotfix",
                f"PERSONA 4 · STOREFRONT CONVERSION WATCH ({order_id})",
                "PERSONA 2 · LINKED EMERGENCY HOTFIX (-> STAGE 05 BUILD)",
                "12.5M EMERGENCY FAST-TRACK",
            )
            visual_specs["b24_split3_p0_hotfix"] = {
                "before": b23_after_comp,
                "after": b24_after_comp,
                "switch": 1.55,
                "cursor": _make_cursor(True, cursor_pos, p0_pos),
                "highlight": _make_highlight(True, p0_row_rect, start_offset=2.2),
                "pill_pos": "bottom_left",
            }
            cursor_pos = p0_pos

            # ==============================================================
            # SCENE 7: Security Enforcement Matrix -> 4-Column Architecture -> Closing Bookend (b25, b26)
            # ==============================================================
            tower_full.reload(wait_until="domcontentloaded", timeout=30000)
            expect(tower_full.get_by_test_id("sse-status-badge")).to_have_text(
                "SSE: Live Connected", timeout=20000
            )
            tower_full.get_by_test_id("open-security-compliance-btn").click()
            expect(tower_full.get_by_test_id("security-compliance-modal")).to_be_visible()
            tower_full.get_by_test_id("policy-enforcement-grid").scroll_into_view_if_needed()
            tower_full.wait_for_timeout(250)
            b25_mvp_png = frames_dir / "b25_security_enforcement_modal.png"
            tower_full.screenshot(path=str(b25_mvp_png))
            tower_full.get_by_test_id("close-security-compliance-btn").click()

            arch_html = render_architecture_swimlane_html(tmpl_dir / "arch_swimlane.html")
            b25_arch_png, arch_rect = _shot_html_full(
                arch_html, "b25_arch_swimlane.png", "#arch-swimlanes"
            )
            visual_specs["b25_arch_and_mvp"] = {
                "before": b25_mvp_png,
                "after": b25_arch_png,
                "switch": 5.2,
                "cursor": _make_cursor(False, cursor_pos, cursor_pos),
                "highlight": _make_highlight(True, arch_rect, start_offset=6.0, duration=0.9),
                "pill_pos": "bottom_right",
            }

            outro_html = render_bookend_html(
                tmpl_dir / "b26_outro.html",
                mode="outro",
                highlight_capabilities=True,
                completed_chapters=5,
            )
            b26_png, outro_chap_rect = _shot_html_full(
                outro_html, "b26_outro_bookend.png", "#chapter-bar"
            )
            visual_specs["b26_outro_bookend"] = {
                "before": b26_png,
                "after": b26_png,
                "switch": 1.0,
                "cursor": _make_cursor(False, cursor_pos, cursor_pos),
                "highlight": _make_highlight(True, outro_chap_rect, start_offset=1.8, duration=0.9),
                "pill_pos": "bottom_right",
            }

            # Dedicated 4K bookend cards for the 2-3 minute Pre-Meeting Teaser
            t01_intro_html = render_bookend_html(
                tmpl_dir / "t01_intro.html",
                mode="teaser_intro",
                highlight_capabilities=True,
                completed_chapters=0,
                active_chapter=0,
            )
            t01_png, t01_chap_rect = _shot_html_full(
                t01_intro_html, "t01_teaser_intro.png", "#chapter-bar"
            )
            t09_outro_html = render_bookend_html(
                tmpl_dir / "t09_outro.html",
                mode="teaser_outro",
                highlight_capabilities=True,
                completed_chapters=4,
            )
            t09_png, t09_chap_rect = _shot_html_full(
                t09_outro_html, "t09_teaser_outro.png", "#chapter-bar"
            )

            teaser_visual_specs: dict[str, dict[str, Any]] = {
                "t01_teaser_hook": {
                    "before": t01_png,
                    "after": t01_png,
                    "switch": 1.1,
                    "cursor": _make_cursor(False, (0.50, 0.54), (0.50, 0.54)),
                    "highlight": _make_highlight(True, t01_chap_rect, start_offset=1.9, duration=0.85),
                    "pill_pos": "bottom_right",
                },
                "t02_tower_command": {
                    "before": b03_png,
                    "after": b05_modal_png,
                    "switch": 5.2,
                    "cursor": _make_cursor(True, (0.50, 0.54), mvp_btn_pos, move_start=3.9, move_dur=1.15),
                    "highlight": _make_highlight(True, sec_grid_rect, start_offset=5.9, duration=0.80),
                    "pill_pos": "bottom_right",
                },
                "t03_split1_pm_to_tower": {
                    "before": b06_comp,
                    "after": b08_comp,
                    "switch": 1.50,
                    "cursor": _make_cursor(True, mvp_btn_pos, ge_send_pos),
                    "highlight": _make_highlight(True, row1_rect, start_offset=2.2),
                    "pill_pos": "bottom_left",
                },
                "t04_security_and_tracks": {
                    "before": b11_after,
                    "after": b13_after,
                    "switch": 4.8,
                    "cursor": _make_cursor(True, ge_send_pos, armor_pos, move_start=3.5, move_dur=1.15),
                    "highlight": _make_highlight(True, armor_rect, start_offset=5.5, duration=0.80),
                    "pill_pos": "bottom_left",
                },
                "t05_split2_agy_cleanroom": {
                    "before": b14_comp,
                    "after": b16_comp,
                    "switch": 4.6,
                    "cursor": _make_cursor(True, armor_pos, gf_pos, click=False, move_start=3.3, move_dur=1.15),
                    "highlight": _make_highlight(True, gf_rect, start_offset=5.2, duration=0.80),
                    "pill_pos": "bottom_right",
                },
                "t06_split2_locked_pricing": {
                    "before": b16_comp,
                    "after": b17_comp,
                    "switch": 1.45,
                    "cursor": _make_cursor(True, gf_pos, vdg_pos, click=False),
                    "highlight": _make_highlight(True, vdg_rect, start_offset=2.1),
                    "pill_pos": "bottom_right",
                },
                "t07_dual_lock_release": {
                    "before": b19_after,
                    "after": b20_after,
                    "switch": 4.8,
                    "cursor": _make_cursor(True, vdg_pos, arch_gate_pos, move_start=3.5, move_dur=1.15),
                    "highlight": _make_highlight(True, dual_rect, start_offset=5.5, duration=0.80),
                    "pill_pos": "bottom_right",
                },
                "t08_split3_live_buyflow": {
                    "before": b22_after_comp,
                    "after": b23_after_comp,
                    "switch": 1.50,
                    "cursor": _make_cursor(True, arch_gate_pos, sub_pos),
                    "highlight": _make_highlight(True, ord_rect, start_offset=2.2),
                    "pill_pos": "bottom_left",
                },
                "t09_mvp_live_session_cta": {
                    "before": b25_arch_png,
                    "after": t09_png,
                    "switch": 5.6,
                    "cursor": _make_cursor(False, sub_pos, sub_pos),
                    "highlight": _make_highlight(True, t09_chap_rect, start_offset=6.4, duration=0.90),
                    "pill_pos": "bottom_right",
                },
            }

            ctx_pane.close()
            ctx_full.close()
            browser.close()

    finally:
        try:
            httpx.post(
                f"{tower_url}/api/demo/hard-reset",
                json={"confirm": "HARD_RESET"},
                timeout=25.0,
            )
        except Exception:
            pass
        for proc in spawned:
            _terminate_proc(proc)

    # Assemble visual_timeline.json locking every beat to exact Chirp3-HD timestamps
    segments: list[dict[str, Any]] = []
    beats_list = audio_manifest["beats"]
    for idx, beat in enumerate(beats_list):
        bid = beat["beat_id"]
        spec = visual_specs[bid]
        seg_start = 0.0 if idx == 0 else beats_list[idx - 1]["segment_end_sec"]
        seg_end = (
            audio_manifest["total_duration_sec"]
            if idx == len(beats_list) - 1
            else beat["segment_end_sec"]
        )
        segments.append(
            {
                "beat_id": bid,
                "scene_index": beat["scene_index"],
                "start_sec": round(seg_start, 4),
                "end_sec": round(seg_end, 4),
                "frame_before_path": str(spec["before"]),
                "frame_after_path": str(spec["after"]),
                "switch_offset_sec": spec["switch"],
                "cursor": spec["cursor"],
                "highlight": spec["highlight"],
                "persona_badge": beat["persona_label"],
                "pill_tag": beat["pill_tag"],
                "pill_title": beat["pill_title"],
                "pill_subtitle": beat["pill_subtitle"],
                "pill_position": spec["pill_pos"],
            }
        )

    visual_timeline = {
        "fps": 30,
        "total_duration_sec": audio_manifest["total_duration_sec"],
        "audio_m4a_path": audio_manifest["master_m4a_path"],
        "segments": segments,
    }
    _assert_timeline_bounds(
        visual_timeline, label="Full Walkthrough", min_total_sec=470.0, max_total_sec=590.0
    )
    timeline_path = build_dir / "visual_timeline.json"
    timeline_path.write_text(json.dumps(visual_timeline, indent=2), encoding="utf-8")

    teaser_timeline_path: Path | None = None
    if teaser_audio_manifest is not None:
        t_segments: list[dict[str, Any]] = []
        t_beats = teaser_audio_manifest["beats"]
        for idx, beat in enumerate(t_beats):
            bid = beat["beat_id"]
            spec = teaser_visual_specs[bid]
            seg_start = 0.0 if idx == 0 else t_beats[idx - 1]["segment_end_sec"]
            seg_end = (
                teaser_audio_manifest["total_duration_sec"]
                if idx == len(t_beats) - 1
                else beat["segment_end_sec"]
            )
            t_segments.append(
                {
                    "beat_id": bid,
                    "scene_index": beat["scene_index"],
                    "start_sec": round(seg_start, 4),
                    "end_sec": round(seg_end, 4),
                    "frame_before_path": str(spec["before"]),
                    "frame_after_path": str(spec["after"]),
                    "switch_offset_sec": spec["switch"],
                    "cursor": spec["cursor"],
                    "highlight": spec["highlight"],
                    "persona_badge": beat["persona_label"],
                    "pill_tag": beat["pill_tag"],
                    "pill_title": beat["pill_title"],
                    "pill_subtitle": beat["pill_subtitle"],
                    "pill_position": spec["pill_pos"],
                }
            )
        teaser_timeline = {
            "fps": 30,
            "total_duration_sec": teaser_audio_manifest["total_duration_sec"],
            "audio_m4a_path": teaser_audio_manifest["master_m4a_path"],
            "segments": t_segments,
        }
        _assert_timeline_bounds(
            teaser_timeline, label="Executive Teaser", min_total_sec=120.0, max_total_sec=180.0
        )
        teaser_timeline_path = build_dir / "visual_timeline_teaser.json"
        teaser_timeline_path.write_text(json.dumps(teaser_timeline, indent=2), encoding="utf-8")

    return timeline_path, teaser_timeline_path


def render_mp4_editions(
    build_dir: Path,
    timeline_path: Path,
    output_4k: Path,
    output_1080p: Path,
    *,
    vtt_src: Path | None = None,
    srt_src: Path | None = None,
    bitrate_1080p_bps: int = 520000,
) -> dict[str, Any]:
    """Run `video_compositor.swift` via Apple-signed `/usr/bin/swift` for 4K and 1080p."""
    swift_src = REPO_ROOT / "scripts" / "video_compositor.swift"

    output_4k.parent.mkdir(parents=True, exist_ok=True)
    output_1080p.parent.mkdir(parents=True, exist_ok=True)

    # 1. 4K UHD Master (3840x2160 @ 30fps, 18 Mbps target)
    res_4k = subprocess.run(
        [
            "/usr/bin/swift",
            "-O",
            str(swift_src),
            str(timeline_path),
            str(output_4k),
            "3840",
            "2160",
            "18000000",
        ],
        check=True,
        capture_output=True,
        text=True,
        timeout=900,
    )

    # 2. 1080p GitHub Repo / Share Edition (1920x1080 @ 30fps)
    res_1080 = subprocess.run(
        [
            "/usr/bin/swift",
            "-O",
            str(swift_src),
            str(timeline_path),
            str(output_1080p),
            "1920",
            "1080",
            str(bitrate_1080p_bps),
        ],
        check=True,
        capture_output=True,
        text=True,
        timeout=600,
    )

    # Copy soft-caption sidecars (.vtt and .srt) alongside both editions
    eff_vtt = vtt_src if vtt_src is not None else (build_dir / "captions.vtt")
    eff_srt = srt_src if srt_src is not None else (build_dir / "captions.srt")
    for mp4_target in (output_4k, output_1080p):
        shutil.copy2(eff_vtt, mp4_target.with_suffix(".vtt"))
        shutil.copy2(eff_srt, mp4_target.with_suffix(".srt"))

    return {
        "master_4k": json.loads(res_4k.stdout.strip().splitlines()[-1]),
        "github_1080p": json.loads(res_1080.stdout.strip().splitlines()[-1]),
    }


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Generate 4K UHD and 1080p AI-DLC Full Walkthrough & Pre-Meeting Teaser Videos."
    )
    parser.add_argument(
        "--build-dir",
        required=True,
        type=Path,
        help="Scratch build directory for cached TTS audio, 4K frames, and compositor binary.",
    )
    parser.add_argument(
        "--output-4k",
        required=True,
        type=Path,
        help="Output path for the 4K UHD (3840x2160) Google Drive full master MP4.",
    )
    parser.add_argument(
        "--output-1080p",
        default=REPO_ROOT / "product-documentation" / "05_AI_DLC_4_Persona_Executive_Demo_1080p.mp4",
        type=Path,
        help="Output path for the <50 MB 1080p GitHub repository full walkthrough MP4.",
    )
    parser.add_argument(
        "--output-teaser-4k",
        default=None,
        type=Path,
        help="Output path for the 4K UHD (3840x2160) Pre-Meeting Teaser MP4 (defaults inside build-dir).",
    )
    parser.add_argument(
        "--output-teaser-1080p",
        default=REPO_ROOT / "product-documentation" / "06_AI_DLC_Executive_Teaser_1080p.mp4",
        type=Path,
        help="Output path for the <15 MB 1080p Pre-Meeting Teaser MP4.",
    )
    parser.add_argument(
        "--project-id",
        default=os.getenv("PROJECT_ID", "aidlc-517320"),
        help="Google Cloud project ID.",
    )
    parser.add_argument(
        "--voice-name",
        default=DEFAULT_VOICE_NAME,
        help="Cloud TTS Chirp3-HD voice name.",
    )
    parser.add_argument(
        "--reuse-timeline",
        action="store_true",
        help="Skip browser capture and re-encode directly from existing visual_timeline*.json.",
    )
    parser.add_argument(
        "--no-cache",
        action="store_true",
        help="Force fresh Cloud TTS synthesis instead of reusing cached beat WAVs.",
    )
    args = parser.parse_args()

    build_dir = args.build_dir.resolve()
    build_dir.mkdir(parents=True, exist_ok=True)
    teaser_4k_path = (
        args.output_teaser_4k.resolve()
        if args.output_teaser_4k is not None
        else (build_dir / "AI_DLC_Executive_Teaser_4K_UHD.mp4")
    )

    audio_manifest = synthesize_narration(
        build_dir=build_dir,
        project_id=args.project_id,
        voice_name=args.voice_name,
        use_cache=not args.no_cache,
    )
    teaser_audio_manifest = synthesize_teaser_narration(
        build_dir=build_dir,
        project_id=args.project_id,
        voice_name=args.voice_name,
        use_cache=not args.no_cache,
    )

    timeline_path = build_dir / "visual_timeline.json"
    teaser_timeline_path = build_dir / "visual_timeline_teaser.json"
    if not (args.reuse_timeline and timeline_path.is_file() and teaser_timeline_path.is_file()):
        timeline_path, built_teaser_tl = capture_all_scenes_and_build_timeline(
            build_dir=build_dir,
            audio_manifest=audio_manifest,
            project_id=args.project_id,
            teaser_audio_manifest=teaser_audio_manifest,
        )
        if built_teaser_tl is not None:
            teaser_timeline_path = built_teaser_tl

    full_outputs = render_mp4_editions(
        build_dir=build_dir,
        timeline_path=timeline_path,
        output_4k=args.output_4k.resolve(),
        output_1080p=args.output_1080p.resolve(),
        vtt_src=build_dir / "captions.vtt",
        srt_src=build_dir / "captions.srt",
        bitrate_1080p_bps=520000,
    )
    teaser_outputs = render_mp4_editions(
        build_dir=build_dir,
        timeline_path=teaser_timeline_path,
        output_4k=teaser_4k_path,
        output_1080p=args.output_teaser_1080p.resolve(),
        vtt_src=build_dir / "teaser_captions.vtt",
        srt_src=build_dir / "teaser_captions.srt",
        bitrate_1080p_bps=560000,
    )
    print(
        json.dumps(
            {
                "full_duration_sec": audio_manifest["total_duration_sec"],
                "teaser_duration_sec": teaser_audio_manifest["total_duration_sec"],
                "full": full_outputs,
                "teaser": teaser_outputs,
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
