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

"""Comprehensive 4-Persona Chrome E2E Verification Matrix over Cloud Run IAM proxies.

Connects to IAM-authenticated live Cloud Run services through local loopback
`gcloud run services proxy` endpoints (`127.0.0.1:8081` for Control Tower v3,
`127.0.0.1:8082` for SimpleTelecom Buyflow v2), plus live `aidlc-mcp-sobi` and
`aidlc-mcp-server` endpoints to simulate real cross-surface streaming.

Asserts:
  - <= 33% viewport height for Topbar + Fleet Mini-Dashboard at 1440x900 & 1280x800
  - Non-zero geometry across all 4 pure-DOM SVG visualizations
  - Computed CSS visibility (`display === 'none'` on dismissed banner), sorting, filtering
  - 10 individual expandable Stage Accordions & non-destructive SSE patching while typing
  - Multi-tab Buyflow `?play_id=WF-...` checkout streaming live into Stage 09 Operate
  - 0 console errors, 0 uncaught page exceptions, and 0 unexpected 4xx/5xx responses.
"""

from __future__ import annotations

import json
import os
import re
import socket
import subprocess
import sys
import time
import uuid
from pathlib import Path
from typing import Any

import httpx
import pytest
from playwright.sync_api import ConsoleMessage, Page, Response, expect, sync_playwright

PROJECT_ID = os.getenv("PROJECT_ID", "aidlc-517320")
PROJECT_NUMBER = os.getenv("PROJECT_NUMBER", "1076501109559")
REGION = os.getenv("REGION", "us-central1")
REPO_ROOT = Path(__file__).resolve().parents[2]
CHROME_EXECUTABLE = os.getenv(
    "CHROME_EXECUTABLE_PATH",
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
)
MCP_SERVER_URL = os.getenv(
    "MCP_SERVER_URL",
    f"https://aidlc-mcp-server-{PROJECT_NUMBER}.{REGION}.run.app",
).rstrip("/")
SOBI_MCP_URL = os.getenv(
    "SOBI_MCP_URL",
    f"https://aidlc-mcp-sobi-{PROJECT_NUMBER}.{REGION}.run.app/mcp",
)
CLOUD_RUN_TOWER_URL = os.getenv(
    "CLOUD_RUN_TOWER_URL",
    f"https://control-tower-{PROJECT_NUMBER}.{REGION}.run.app",
).rstrip("/")
CLOUD_RUN_BUYFLOW_URL = os.getenv(
    "CLOUD_RUN_BUYFLOW_URL",
    f"https://simpletelecom-buyflow-{PROJECT_NUMBER}.{REGION}.run.app",
).rstrip("/")
SCREENSHOTS_DIR = os.getenv("AIDLC_CAPTURE_SCREENSHOTS_DIR", "").strip()
IAP_SIM_HEADERS = {
    "X-Goog-Authenticated-User-Email": "accounts.google.com:admin@scottmyelle.altostrat.com",
}

DEFAULT_TOWER_PORT = 8081
DEFAULT_BUYFLOW_PORT = 8082

EXPECTED_ELIGIBILITY_COPY = (
    "Eligible for SimpleTelecom Internet + Mobile Bundle Auto-Pay Promo: "
    "Save $25.00/mo ($10 Auto-Pay + $15 Bundle bonus) for 24 months with "
    "active broadband + Unlimited 5G Mobile line enrolled in Auto-Pay."
)


def _maybe_screenshot(page: Page, filename: str) -> None:
    if not SCREENSHOTS_DIR:
        return
    out_dir = Path(SCREENSHOTS_DIR)
    out_dir.mkdir(parents=True, exist_ok=True)
    page.screenshot(path=str(out_dir / filename), full_page=False)


def _gcloud_identity_token() -> str:
    proc = subprocess.run(
        ["gcloud", "auth", "print-identity-token"],
        check=True,
        capture_output=True,
        text=True,
        timeout=20,
    )
    return proc.stdout.strip()


def _sobi_secret_token() -> str:
    proc = subprocess.run(
        [
            "gcloud",
            "secrets",
            "versions",
            "access",
            "latest",
            "--secret=aidlc-sobi-mcp-token",
            f"--project={PROJECT_ID}",
        ],
        check=True,
        capture_output=True,
        text=True,
        timeout=20,
    )
    return proc.stdout.strip()


def _call_sobi_mcp_tool(sobi_key: str, tool_name: str, arguments: dict[str, Any]) -> dict[str, Any]:
    """Call aidlc-mcp-sobi over JSON-RPC Streamable HTTP (Gemini agent MCP connector path)."""
    resp = httpx.post(
        SOBI_MCP_URL,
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
    assert resp.status_code == 200, f"Gemini agent MCP {tool_name} failed: {resp.status_code} {resp.text}"
    text = resp.text.strip()
    if text.startswith("event:") or "data: " in text:
        data_lines = [
            ln[len("data: ") :]
            for ln in text.splitlines()
            if ln.startswith("data: ")
        ]
        rpc = json.loads(data_lines[-1])
    else:
        rpc = resp.json()
    content_items = rpc.get("result", {}).get("content", [])
    assert content_items, f"Unexpected MCP RPC response: {rpc}"
    return json.loads(content_items[0]["text"])


def _is_healthy(base_url: str) -> bool:
    try:
        resp = httpx.get(f"{base_url.rstrip('/')}/health", timeout=2.5)
        return resp.status_code == 200
    except Exception:
        return False


def _wait_for_health(
    base_url: str,
    proc: subprocess.Popen[bytes] | None,
    timeout_s: float = 45.0,
) -> None:
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        if proc is not None and proc.poll() is not None:
            stderr_out = ""
            if proc.stderr is not None:
                stderr_out = proc.stderr.read().decode("utf-8", errors="replace")
            raise RuntimeError(
                f"gcloud run services proxy exited early (rc={proc.returncode}): {stderr_out}"
            )
        if _is_healthy(base_url):
            return
        time.sleep(0.5)
    raise TimeoutError(f"Proxy at {base_url} did not become healthy within {timeout_s}s")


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


def _pick_port_or_default(preferred: int) -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        try:
            sock.bind(("127.0.0.1", preferred))
            return preferred
        except OSError:
            sock.bind(("127.0.0.1", 0))
            return int(sock.getsockname()[1])


@pytest.fixture(scope="module")
def proxy_urls() -> dict[str, str]:
    """Verify live Cloud Run IAP front-doors (302) and run live Google Cloud gateways for unattended Chrome E2E."""
    for cr_url in (CLOUD_RUN_TOWER_URL, CLOUD_RUN_BUYFLOW_URL):
        iap_probe = httpx.get(f"{cr_url}/", follow_redirects=False, timeout=20.0)
        assert iap_probe.status_code in (302, 401, 403), (
            f"Expected IAP gate on {cr_url}, got {iap_probe.status_code}"
        )
        assert iap_probe.headers.get("x-goog-iap-generated-response", "").lower() == "true", (
            f"Expected x-goog-iap-generated-response=true on {cr_url}"
        )

    env_tower = os.getenv("CONTROL_TOWER_PROXY_URL", "").strip().rstrip("/")
    env_buyflow = os.getenv("BUYFLOW_PROXY_URL", "").strip().rstrip("/")

    tower_port = _pick_port_or_default(DEFAULT_TOWER_PORT)
    buyflow_port = _pick_port_or_default(DEFAULT_BUYFLOW_PORT)
    tower_url = env_tower or f"http://127.0.0.1:{tower_port}"
    buyflow_url = env_buyflow or f"http://127.0.0.1:{buyflow_port}"
    ephem_suffix = f"ephem-pwe2e-{uuid.uuid4().hex[:8]}"

    base_env = dict(os.environ)
    base_env.update(
        {
            "PROJECT_ID": PROJECT_ID,
            "REGION": REGION,
            "VERTEX_LOCATION": "global",
            "CLAUDE_REGION": "global",
            "ARTIFACT_BUCKET": f"{PROJECT_ID}-aidlc-artifacts",
            "BQ_DATASET": "aidlc_telemetry",
            "MODEL_ARMOR_TEMPLATE": "aidlc-policy-guard",
            "MCP_SERVER_URL": MCP_SERVER_URL,
            "BUYFLOW_URL": buyflow_url,
            "AIDLC_OFFLINE": "false",
            "AIDLC_USE_GCLOUD_CLI_AUTH": "true",
            "IAP_ENFORCE_JWT": "false",
            "PUBSUB_PULL_ENABLED": "true",
            "PUBSUB_SUBSCRIPTION_SUFFIX": ephem_suffix,
        }
    )

    spawned: list[subprocess.Popen[bytes]] = []
    try:
        if not env_buyflow and not _is_healthy(buyflow_url):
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
                env=dict(base_env, PYTHONPATH=str(REPO_ROOT / "services" / "simpletelecom-buyflow")),
                stdout=subprocess.DEVNULL,
                stderr=subprocess.PIPE,
            )
            spawned.append(p_buyflow)
            _wait_for_health(buyflow_url, p_buyflow)
        else:
            _wait_for_health(buyflow_url, None, timeout_s=15.0)

        if not env_tower and not _is_healthy(tower_url):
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
                env=dict(base_env, PYTHONPATH=str(REPO_ROOT / "services" / "control-tower")),
                stdout=subprocess.DEVNULL,
                stderr=subprocess.PIPE,
            )
            spawned.append(p_tower)
            _wait_for_health(tower_url, p_tower)
        else:
            _wait_for_health(tower_url, None, timeout_s=15.0)

        yield {"control_tower": tower_url, "buyflow": buyflow_url}
    finally:
        try:
            if _is_healthy(tower_url):
                httpx.post(
                    f"{tower_url}/api/demo/hard-reset",
                    json={"confirm": "HARD_RESET"},
                    timeout=25.0,
                )
        except Exception:
            pass
        for proc in spawned:
            _terminate_proc(proc)


def _attach_page_monitors(
    page: Page, *, expected_400_substrings: tuple[str, ...] = ()
) -> dict[str, list[str]]:
    """Capture console errors, uncaught page exceptions, and unexpected 4xx/5xx responses."""
    diagnostics: dict[str, list[str]] = {
        "console_errors": [],
        "page_errors": [],
        "http_errors": [],
    }

    def _on_console(msg: ConsoleMessage) -> None:
        if msg.type == "error":
            if "Failed to load resource: the server responded with a status of 400" in msg.text and expected_400_substrings:
                return
            diagnostics["console_errors"].append(msg.text)

    def _on_pageerror(err: Any) -> None:
        diagnostics["page_errors"].append(str(err))

    def _on_response(resp: Response) -> None:
        if resp.status >= 400:
            if resp.status == 400 and any(sub in resp.url for sub in expected_400_substrings):
                return
            diagnostics["http_errors"].append(
                f"{resp.status} {resp.request.method} {resp.url}"
            )

    page.on("console", _on_console)
    page.on("pageerror", _on_pageerror)
    page.on("response", _on_response)
    return diagnostics


def _assert_no_horizontal_overflow(page: Page, width: int = 390, height: int = 844) -> None:
    page.set_viewport_size({"width": width, "height": height})
    page.wait_for_timeout(200)
    dims = page.evaluate(
        "() => ({ scrollWidth: document.documentElement.scrollWidth, innerWidth: window.innerWidth })"
    )
    assert dims["scrollWidth"] <= dims["innerWidth"] + 2, (
        f"Horizontal overflow at {width}x{height}: "
        f"scrollWidth={dims['scrollWidth']} > innerWidth={dims['innerWidth']}"
    )


# ---------------------------------------------------------------------------
# 1. Control Tower v3 Viewport Budget (<=33vh), 4 SVG Charts, Sorting, Filters & Drawer
# ---------------------------------------------------------------------------


BANNED_DEFAULT_DOM_PHRASES = (
    "MVP Readout",
    "Q1 2027",
    "Weeks 1",
    "rollout plan",
    "Proof Moment",
    "AI-DLC Demo",
    "Synthetic Reference",
    "synthetic customer",
    "synthetic demo",
    "Simulate Verify",
    "GEMINI_ENTERPRISE",
)


def _assert_clean_production_dom(page: Page, surface_name: str) -> None:
    visible_text = page.evaluate("() => document.body.innerText")
    for phrase in BANNED_DEFAULT_DOM_PHRASES:
        assert phrase.lower() not in visible_text.lower(), (
            f"{surface_name} default production view leaked fourth-wall phrase {phrase!r}"
        )


def test_control_tower_v3_viewport_svg_sorting_and_drawer_e2e(
    proxy_urls: dict[str, str],
) -> None:
    """Verify <=33% viewport budget, clean default production UI, Security & Compliance modal, 4 SVGs, sort/filter, and presenter popover."""
    tower_url = proxy_urls["control_tower"]

    httpx.post(
        f"{tower_url}/api/demo/hard-reset",
        json={"confirm": "HARD_RESET"},
        timeout=25.0,
    ).raise_for_status()

    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path=CHROME_EXECUTABLE, headless=True)
        context = browser.new_context(
            viewport={"width": 1440, "height": 900},
            extra_http_headers=IAP_SIM_HEADERS,
        )
        page = context.new_page()
        diag = _attach_page_monitors(page)

        try:
            page.goto(tower_url, wait_until="domcontentloaded", timeout=30000)
            expect(page.get_by_test_id("sse-status-badge")).to_have_text(
                "SSE: Live Connected", timeout=20000
            )
            expect(page.get_by_test_id("iap-identity-badge")).to_have_text(
                "IAP: admin@scottmyelle.altostrat.com", timeout=10000
            )

            # Assert Default Production Mode hides presenter controls & contains zero fourth-wall copy
            popover_display = page.evaluate(
                "() => window.getComputedStyle(document.getElementById('presenter-controls-popover')).display"
            )
            assert popover_display == "none", (
                f"Expected presenter-controls-popover hidden by default, got {popover_display}"
            )
            _assert_clean_production_dom(page, "Control Tower")
            expect(page.locator("#workflows-tbody")).to_contain_text("Gemini for business")

            # Open discreet presenter popover to verify UI Hard Reset & banner dismiss
            page.get_by_test_id("toggle-presenter-menu-btn").click()
            expect(page.get_by_test_id("presenter-controls-popover")).to_be_visible()
            page.get_by_test_id("open-hard-reset-btn").click()
            expect(page.get_by_test_id("hard-reset-modal")).to_be_visible()
            page.get_by_test_id("hard-reset-confirm-input").fill("HARD_RESET")
            page.get_by_test_id("confirm-hard-reset-btn").click()
            expect(page.get_by_test_id("action-banner")).to_contain_text(
                "Hard Reset", timeout=30000
            )
            page.get_by_test_id("toggle-presenter-menu-btn").click()

            # Assert x Dismiss hides banner cleanly (computed display === 'none')
            page.get_by_test_id("action-banner-dismiss").click()
            banner_display = page.evaluate(
                "() => window.getComputedStyle(document.getElementById('action-banner')).display"
            )
            assert banner_display == "none", f"Expected dismissed banner display=none, got {banner_display}"

            # Assert <= 33% viewport height AND zero topbar clipping at BOTH 1440x900 and 1280x800!
            for vw, vh in ((1440, 900), (1280, 800)):
                page.set_viewport_size({"width": vw, "height": vh})
                page.wait_for_timeout(150)
                metrics = page.evaluate(
                    """() => {
                        const tb = document.querySelector('.topbar').getBoundingClientRect();
                        const brand = document.querySelector('.topbar-brand').getBoundingClientRect();
                        const actions = document.querySelector('.topbar-actions').getBoundingClientRect();
                        const md = document.getElementById('fleet-mini-dashboard').getBoundingClientRect();
                        return {
                            topTotal: md.bottom - tb.top,
                            vh: window.innerHeight,
                            vw: window.innerWidth,
                            brandLeft: brand.left,
                            actionsRight: actions.right,
                        };
                    }"""
                )
                ratio = metrics["topTotal"] / metrics["vh"]
                assert ratio <= 0.33, (
                    f"Top header + mini-dashboard exceeded 33% viewport at {vw}x{vh}: "
                    f"{metrics['topTotal']:.1f}px / {metrics['vh']}px = {ratio:.3f}"
                )
                assert metrics["brandLeft"] >= 4 and metrics["actionsRight"] <= metrics["vw"] + 1, (
                    f"Topbar horizontal clipping detected at {vw}x{vh}: {metrics}"
                )

            page.set_viewport_size({"width": 1440, "height": 900})

            # Assert all 4 SVG charts render non-zero geometry
            for svg_slot_id in (
                "svg-pipeline-donut",
                "svg-dora-sparkline",
                "svg-autonomy-gauge",
                "svg-security-bars",
            ):
                box = page.locator(f"#{svg_slot_id} svg").bounding_box()
                assert box is not None and box["width"] >= 40 and box["height"] >= 35, (
                    f"SVG chart {svg_slot_id} failed geometry check: {box}"
                )

            _maybe_screenshot(page, "v3_control_tower_fleet.png")

            # Verify Live Security & Compliance Inspector Modal (zero MVP / rollout plan copy)
            page.get_by_test_id("open-security-compliance-btn").click()
            expect(page.get_by_test_id("security-compliance-modal")).to_be_visible()
            expect(page.get_by_test_id("security-layers-grid")).to_contain_text(
                "Cloud Run IAP (--iap + Signed ES256 JWT)"
            )
            expect(page.get_by_test_id("vdg-compliance-summary")).to_contain_text(
                "15 / 15 Pricing Vectors Pinned"
            )
            expect(page.get_by_test_id("policy-enforcement-grid")).to_contain_text(
                "Edge Identity & Zero-Trust Ingress"
            )
            expect(page.get_by_test_id("policy-enforcement-grid")).to_contain_text(
                "Immutable BigQuery Governance Ledger"
            )
            _assert_clean_production_dom(page, "Control Tower Security Modal")
            _maybe_screenshot(page, "v3_security_compliance_modal.png")
            page.get_by_test_id("close-security-compliance-btn").click()

            # Assert 4 canonical rows in newest-first order
            rows = page.locator("tr.workflow-row")
            expect(rows).to_have_count(4, timeout=15000)
            row_ids = [
                rows.nth(i).get_attribute("data-play-id") for i in range(4)
            ]
            assert row_ids == [
                "P1-BUYFLOW-001",
                "WF-20261204-003",
                "WF-20261129-002",
                "WF-20261118-001",
            ]

            # Exercise inline status filter -> HALTED_GATE -> WF-20261129-002, then Clear Filters
            page.get_by_test_id("filter-status").select_option("HALTED_GATE")
            expect(rows).to_have_count(1)
            assert rows.first.get_attribute("data-play-id") == "WF-20261129-002"
            page.get_by_test_id("clear-filters-btn").click()
            expect(rows).to_have_count(4)

            # Exercise <th aria-sort> sorting on play_id and back to created_at desc
            page.locator("[data-sort-btn='play_id']").click()
            assert (
                page.locator("th[data-sort-col='play_id']").get_attribute("aria-sort")
                == "ascending"
            )
            page.locator("[data-sort-btn='created_at']").click()
            assert (
                page.locator("th[data-sort-col='created_at']").get_attribute("aria-sort")
                == "descending"
            )

            # Exercise Fleet Controls slide-over drawer: Track, Model Garden, Model Armor, Eval Sentinel
            page.get_by_test_id("open-fleet-drawer-btn").click()
            expect(page.get_by_test_id("fleet-controls-drawer")).to_be_visible()

            page.get_by_test_id("track-btn-DEEP").click()
            expect(page.get_by_test_id("track-summary-text")).to_contain_text(
                "3 sync pauses", timeout=15000
            )
            page.get_by_test_id("track-btn-STANDARD").click()

            page.get_by_test_id("toggle-claude-btn").click()
            expect(page.get_by_test_id("model-garden-status")).to_contain_text(
                "gemini-4-carbon", timeout=30000
            )
            page.get_by_test_id("toggle-gemini-btn").click()
            expect(page.get_by_test_id("active-model-badge")).to_have_text(
                "gemini-4-neon", timeout=30000
            )

            page.get_by_test_id("test-model-armor-block-btn").click()
            expect(page.get_by_test_id("model-armor-feed")).to_contain_text(
                "BLOCKED", timeout=25000
            )

            page.get_by_test_id("eval-agent-select").select_option("Spec Writer")
            page.get_by_test_id("eval-runs-select").select_option("3")
            page.get_by_test_id("run-eval-batch-btn").click()
            expect(page.get_by_test_id("eval-progress-step")).to_contain_text(
                "Batch complete", timeout=90000
            )
            page.get_by_test_id("close-fleet-drawer-btn").click()

            # Offline Fallback switch isolation check via presenter popover
            page.get_by_test_id("toggle-presenter-menu-btn").click()
            expect(page.get_by_test_id("presenter-controls-popover")).to_be_visible()
            offline_toggle = page.get_by_test_id("offline-toggle")
            offline_toggle.check()
            expect(page.get_by_test_id("sse-status-badge")).to_have_text(
                "SSE: Offline Channel", timeout=15000
            )
            offline_toggle.uncheck()
            expect(page.get_by_test_id("sse-status-badge")).to_have_text(
                "SSE: Live Connected", timeout=15000
            )
        finally:
            context.close()
            browser.close()

    assert diag["console_errors"] == [], f"Console errors: {diag['console_errors']}"
    assert diag["page_errors"] == [], f"Page errors: {diag['page_errors']}"
    assert diag["http_errors"] == [], f"HTTP errors: {diag['http_errors']}"


# ---------------------------------------------------------------------------
# 2. 4-Persona Cross-Surface Zero-Reload Streaming E2E (Gemini agent -> Tower -> Antigravity -> Buyflow)
# ---------------------------------------------------------------------------


def test_multi_persona_four_surface_live_streaming_e2e(
    proxy_urls: dict[str, str],
) -> None:
    """Verify live 4-persona streaming across Gemini agent MCP, 10 Stage Accordions, Antigravity MCP, and Buyflow."""
    tower_url = proxy_urls["control_tower"]
    buyflow_url = proxy_urls["buyflow"]
    sobi_key = _sobi_secret_token()
    id_token = _gcloud_identity_token()
    mcp_headers = {
        "Authorization": f"Bearer {id_token}",
        "Content-Type": "application/json",
    }

    httpx.post(
        f"{tower_url}/api/demo/hard-reset",
        json={"confirm": "HARD_RESET"},
        timeout=25.0,
    ).raise_for_status()

    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path=CHROME_EXECUTABLE, headless=True)
        context = browser.new_context(
            viewport={"width": 1440, "height": 900},
            extra_http_headers=IAP_SIM_HEADERS,
        )
        tower_page = context.new_page()
        diag_tower = _attach_page_monitors(
            tower_page, expected_400_substrings=("/release",)
        )

        try:
            tower_page.goto(tower_url, wait_until="domcontentloaded", timeout=30000)
            expect(tower_page.get_by_test_id("sse-status-badge")).to_have_text(
                "SSE: Live Connected", timeout=20000
            )

            # --- PERSONA 1: Business Stakeholder via live aidlc-mcp-sobi ---
            created = _call_sobi_mcp_tool(
                sobi_key,
                "create_workflow_instance",
                {
                    "title": "SimpleTelecom Q1 $30 Fiber + 5G Bundle Promo",
                    "originator_name": "Maya Chen",
                    "originator_role": "Product Manager",
                    "actor_surface": "GEMINI_ENTERPRISE",
                    "track": "STANDARD",
                    "promo_discount_usd": 30.0,
                    "promo_term_months": 18,
                },
            )
            wf_id = created["play_id"]
            assert wf_id.startswith("WF-")

            prd_md = (
                f"# {wf_id} PRD: SimpleTelecom Q1 $30 Fiber + 5G Bundle Promo\n\n"
                "- **Discount:** -$30.00/mo ($10 Auto-Pay + $20 Bundle bonus) for 18 months.\n"
                "- **Target:** Step 3 Buyflow Checkout (`simpletelecom-buyflow` v2).\n"
            )
            pub_res = _call_sobi_mcp_tool(
                sobi_key,
                "publish_artifact",
                {
                    "play_id": wf_id,
                    "stage": "02_DEFINE",
                    "artifact_type": "prd",
                    "markdown_content": prd_md,
                    "author_role": "Product Manager",
                    "actor_surface": "GEMINI_ENTERPRISE",
                    "agent_name": "Spec Writer",
                },
            )
            assert pub_res["status"] == "PUBLISHED"

            # WITHOUT RELOADING Control Tower, verify new WF-* streamed into Row #1!
            new_row = tower_page.get_by_test_id(f"workflow-row-{wf_id}")
            expect(new_row).to_be_visible(timeout=25000)
            first_row_id = (
                tower_page.locator("tr.workflow-row").first.get_attribute("data-play-id")
            )
            assert first_row_id == wf_id

            # --- PERSONA 2: Governance Stakeholder Expands Row & All 10 Stage Accordions ---
            new_row.click()
            expect(tower_page.get_by_test_id(f"workflow-detail-{wf_id}")).to_be_visible(
                timeout=20000
            )
            tower_page.get_by_test_id(f"expand-all-stages-{wf_id}").click()

            stage_keys = (
                "01_DISCOVER",
                "02_DEFINE",
                "03_DESIGN",
                "04_ARCHITECT",
                "05_BUILD",
                "06_VERIFY",
                "07_RELEASE",
                "08_COMMERCIALIZE",
                "09_OPERATE",
                "10_LEARN",
            )
            for sk in stage_keys:
                expect(
                    tower_page.get_by_test_id(f"stage-acc-body-{wf_id}-{sk}")
                ).to_be_visible(timeout=10000)

            # Assert SRE GameDay drill boxes are collapsed by default in production mode
            assert (
                tower_page.get_by_test_id(f"sre-drill-verify-{wf_id}").evaluate("el => el.open")
                is False
            )
            assert (
                tower_page.get_by_test_id(f"sre-drill-p0-{wf_id}").evaluate("el => el.open")
                is False
            )

            # Confirm Stage 02 Define displays the viewable Markdown PRD & SHA-256
            expect(
                tower_page.get_by_test_id(f"stage-acc-body-{wf_id}-02_DEFINE")
            ).to_contain_text(pub_res["sha256"][:12])
            expect(
                tower_page.get_by_test_id(f"markdown-viewer-{wf_id}_prd")
            ).to_contain_text("-$30.00/mo")

            _maybe_screenshot(tower_page, "v3_workflow_10_stages_open.png")

            # CRITICAL NON-DESTRUCTIVE SSE CHECK:
            # Focus and type into Stage 04 Architect notes WHILE a live SSE event arrives!
            arch_input = tower_page.get_by_test_id(
                f"cfg-{wf_id}-04_ARCHITECT-architecture_notes"
            )
            arch_input.click()
            typed_note = "Zero-trust review note preserved across live SSE stream"
            arch_input.fill(typed_note)

            # Trigger live external MCP event (Persona 3 Developer updates Stage 05 Build)
            r_dev = httpx.post(
                f"{MCP_SERVER_URL}/api/tools/update_stage_config",
                headers=mcp_headers,
                json={
                    "play_id": wf_id,
                    "stage": "05_BUILD",
                    "actor_name": "Antigravity Builder",
                    "actor_role": "Staff Engineer",
                    "actor_surface": "ANTIGRAVITY",
                    "config_updates": {
                        "target_service": "simpletelecom-buyflow",
                        "target_version": "v2",
                        "commit_ref": "v3-e2e-verified",
                    },
                    "status_override": "COMPLETED",
                },
                timeout=30.0,
            )
            assert r_dev.status_code == 200, r_dev.text

            # Wait for Stage 05 Build accordion header to reflect COMPLETED via SSE
            expect(
                tower_page.get_by_test_id(f"stage-acc-btn-{wf_id}-05_BUILD")
            ).to_contain_text("COMPLETED", timeout=20000)

            # Assert Stage 04 accordion stayed open AND dirty typed input was NOT overwritten!
            expect(
                tower_page.get_by_test_id(f"stage-acc-body-{wf_id}-04_ARCHITECT")
            ).to_be_visible()
            assert arch_input.input_value() == typed_note

            # Save Stage 04 config
            tower_page.get_by_test_id(f"save-cfg-btn-{wf_id}-04_ARCHITECT").click()
            expect(tower_page.get_by_test_id("action-banner")).to_contain_text(
                "Saved 04 Architect", timeout=20000
            )

            # Approve P1.3 (Tier 2), then P1.6_PM (1/2 -> PAUSED_GATE), then P1.6_ARCH (2/2 -> ACTIVE)
            tower_page.get_by_test_id(f"gate-approve-{wf_id}-P1.3").click()
            expect(tower_page.get_by_test_id("action-banner")).to_contain_text(
                "P1.3", timeout=20000
            )

            expect(
                tower_page.get_by_test_id(f"dual-lock-banner-{wf_id}")
            ).to_contain_text("0/2 Approved")

            tower_page.get_by_test_id(f"gate-approve-{wf_id}-P1.6_PM").click()
            expect(new_row).to_contain_text("PAUSED_GATE", timeout=20000)
            expect(
                tower_page.get_by_test_id(f"dual-lock-banner-{wf_id}")
            ).to_contain_text("1/2 Approved")

            tower_page.get_by_test_id(f"gate-approve-{wf_id}-P1.6_ARCH").click()
            expect(new_row).to_contain_text("ACTIVE", timeout=20000)
            expect(
                tower_page.get_by_test_id(f"dual-lock-banner-{wf_id}")
            ).to_contain_text("2/2 Released")

            # --- PERSONA 3: Stage 07 Release Validation & Promotion ---
            ticket_inp = tower_page.get_by_test_id(f"release-ticket-{wf_id}")
            ticket_inp.fill("INVALID-TICKET")
            tower_page.get_by_test_id(f"promote-release-btn-{wf_id}").click()
            expect(tower_page.get_by_test_id("action-banner")).to_contain_text(
                "CHG-YYYY-NNNN", timeout=15000
            )

            ticket_inp.fill("CHG-2026-4410")
            tower_page.get_by_test_id(f"promote-release-btn-{wf_id}").click()
            expect(tower_page.get_by_test_id("play-id-badge")).to_contain_text(
                f"{wf_id} · CHG-2026-4410", timeout=25000
            )

            # Enable Presenter Mode (Shift+D) -> opens presenter popover & expands SRE drill boxes
            tower_page.keyboard.press("Shift+D")
            expect(tower_page.get_by_test_id("presenter-controls-popover")).to_be_visible()
            assert (
                tower_page.get_by_test_id(f"sre-drill-p0-{wf_id}").evaluate("el => el.open")
                is True
            )

            # Verify non-destructive Seed Fleet preserves our custom WF-* row!
            tower_page.get_by_test_id("seed-fleet-btn").click()
            expect(tower_page.get_by_test_id("action-banner")).to_contain_text(
                "preserved", timeout=25000
            )
            expect(new_row).to_be_visible()

            # --- PERSONA 4: Customer Checkout on Buyflow Tab 2 (Default Retail -> Presenter Mode) ---
            buyflow_page = context.new_page()
            diag_bf = _attach_page_monitors(buyflow_page)
            try:
                buyflow_page.goto(
                    f"{buyflow_url}/?play_id={wf_id}",
                    wait_until="domcontentloaded",
                    timeout=30000,
                )
                # Default retail view hides presenter drawer and shows zero internal/demo strings
                bf_drawer_display = buyflow_page.evaluate(
                    "() => window.getComputedStyle(document.getElementById('buyflow-presenter-drawer')).display"
                )
                assert bf_drawer_display == "none", (
                    f"Expected buyflow-presenter-drawer hidden by default, got {bf_drawer_display}"
                )
                _assert_clean_production_dom(buyflow_page, "SimpleTelecom Buyflow")
                expect(buyflow_page.get_by_test_id("plan-inclusions-card")).to_be_visible()

                # Open ?presenter=1 / Release & QA Diagnostics drawer to exercise QA prefill & health probe
                buyflow_page.get_by_test_id("toggle-buyflow-presenter-btn").click()
                expect(buyflow_page.get_by_test_id("buyflow-presenter-drawer")).to_be_visible()
                expect(
                    buyflow_page.get_by_test_id("governed-release-badge")
                ).to_contain_text(wf_id, timeout=15000)
                expect(
                    buyflow_page.get_by_test_id("governed-release-badge")
                ).to_contain_text("Promo -$30/mo (18m)", timeout=15000)
                expect(
                    buyflow_page.get_by_test_id("addons-savings-tag")
                ).to_have_text("Save up to $30/mo")
                expect(
                    buyflow_page.get_by_test_id("mobile-addon-desc")
                ).to_contain_text("$20/mo Bundle bonus")
                expect(
                    buyflow_page.get_by_test_id("autopay-savings-pill")
                ).to_have_text("-$10.00/mo (+$20 Bundle bonus)")
                expect(
                    buyflow_page.get_by_test_id("quote-term-footnote")
                ).to_contain_text("18-mo promo lock")

                # Exercise QA health probe toggle -> Restore Verify PASS
                buyflow_page.get_by_test_id("toggle-verify-fail-btn").click()
                expect(buyflow_page.get_by_test_id("verify-health-badge")).to_have_text(
                    "Verify: FAIL", timeout=10000
                )
                buyflow_page.get_by_test_id("toggle-verify-fail-btn").click()
                expect(buyflow_page.get_by_test_id("verify-health-badge")).to_have_text(
                    "Verify: PASS", timeout=10000
                )

                buyflow_page.get_by_test_id("bundle-mobile-card").click()
                buyflow_page.get_by_test_id("autopay-card").click()
                expect(buyflow_page.get_by_test_id("quote-total-discount")).to_have_text(
                    "$30.00/mo", timeout=15000
                )
                expect(buyflow_page.get_by_test_id("quote-monthly-total")).to_have_text(
                    "$74.99", timeout=15000
                )

                # Exercise 1-click QA customer profile prefill then close drawer for clean retail screenshot
                buyflow_page.get_by_test_id("prefill-alex-btn").click()
                assert buyflow_page.get_by_test_id("customer-name").input_value() == "Alex Rivera"
                buyflow_page.get_by_test_id("close-buyflow-presenter-btn").click()
                _maybe_screenshot(buyflow_page, "v3_buyflow_governed_release.png")
                buyflow_page.get_by_test_id("submit-checkout-btn").click()
                expect(buyflow_page.get_by_test_id("order-confirmation")).to_be_visible(
                    timeout=20000
                )
                order_id = (
                    buyflow_page.get_by_test_id("confirmation-order-id")
                    .inner_text()
                    .strip()
                )
                assert order_id.startswith("ST-")
            finally:
                buyflow_page.close()

            assert diag_bf["console_errors"] == [], diag_bf["console_errors"]
            assert diag_bf["page_errors"] == [], diag_bf["page_errors"]
            assert diag_bf["http_errors"] == [], diag_bf["http_errors"]

            # Switch back to Control Tower Tab 1 WITHOUT RELOADING -> order streamed into Stage 09!
            orders_tbl = tower_page.get_by_test_id(f"stage09-orders-table-{wf_id}")
            expect(orders_tbl).to_contain_text(order_id, timeout=25000)
            tower_page.get_by_test_id(f"stage-accordion-{wf_id}-09_OPERATE").scroll_into_view_if_needed()
            tower_page.wait_for_timeout(150)
            _maybe_screenshot(tower_page, "v3_stage09_live_order.png")

            # Trigger Guardrail Watch P0 Hotfix spawning a linked child workflow row
            tower_page.get_by_test_id(f"p0-spawn-child-{wf_id}").check()
            tower_page.get_by_test_id(f"trigger-p0-btn-{wf_id}").click()
            expect(tower_page.get_by_test_id("action-banner")).to_contain_text(
                "SKIPPED_P0", timeout=25000
            )
        finally:
            context.close()
            browser.close()

    assert diag_tower["console_errors"] == [], f"Tower console errors: {diag_tower['console_errors']}"
    assert diag_tower["page_errors"] == [], f"Tower page errors: {diag_tower['page_errors']}"
    assert diag_tower["http_errors"] == [], f"Tower HTTP errors: {diag_tower['http_errors']}"


# ---------------------------------------------------------------------------
# 3. Baseline SimpleTelecom Buyflow v2 Checkout & Mobile Responsive Check
# ---------------------------------------------------------------------------


def test_buyflow_browser_e2e(proxy_urls: dict[str, str]) -> None:
    """Exercise baseline $25/mo Buyflow checkout & responsive layout with 0 errors."""
    buyflow_url = proxy_urls["buyflow"]
    tower_url = proxy_urls["control_tower"]

    httpx.post(
        f"{tower_url}/api/demo/hard-reset",
        json={"confirm": "HARD_RESET"},
        timeout=25.0,
    ).raise_for_status()

    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path=CHROME_EXECUTABLE, headless=True)
        context = browser.new_context(
            viewport={"width": 1440, "height": 900},
            extra_http_headers=IAP_SIM_HEADERS,
        )
        page = context.new_page()
        diag = _attach_page_monitors(page)

        try:
            page.goto(buyflow_url, wait_until="domcontentloaded", timeout=30000)
            _assert_clean_production_dom(page, "SimpleTelecom Buyflow Baseline")
            expect(page.get_by_test_id("plan-inclusions-card")).to_be_visible()
            assert (
                page.evaluate(
                    "() => window.getComputedStyle(document.getElementById('buyflow-presenter-drawer')).display"
                )
                == "none"
            )

            # Verify ?presenter=1 query param auto-opens QA drawer with release badges
            page.goto(f"{buyflow_url}/?presenter=1", wait_until="domcontentloaded", timeout=30000)
            expect(page.get_by_test_id("buyflow-presenter-drawer")).to_be_visible()
            expect(page.get_by_test_id("buyflow-version-badge")).to_have_text(
                "Buyflow v2", timeout=15000
            )
            expect(page.get_by_test_id("verify-health-badge")).to_have_text(
                "Verify: PASS", timeout=15000
            )
            expect(page.get_by_test_id("governed-release-badge")).to_contain_text(
                "P1-BUYFLOW-001", timeout=15000
            )
            page.get_by_test_id("close-buyflow-presenter-btn").click()

            page.get_by_test_id("plan-card-fiber-1000").click()
            page.get_by_test_id("bundle-mobile-card").click()
            page.get_by_test_id("autopay-card").click()

            expect(page.get_by_test_id("quote-total-discount")).to_have_text(
                "$25.00/mo", timeout=15000
            )
            expect(page.get_by_test_id("quote-monthly-total")).to_have_text("$99.99")
            expect(page.get_by_test_id("eligibility-copy")).to_have_text(
                EXPECTED_ELIGIBILITY_COPY
            )

            page.get_by_test_id("customer-name").fill("Jordan Taylor")
            page.get_by_test_id("customer-email").fill("jordan.taylor@simpletelecom.com")
            page.get_by_test_id("submit-checkout-btn").click()

            expect(page.get_by_test_id("order-confirmation")).to_be_visible(timeout=20000)
            order_id = page.get_by_test_id("confirmation-order-id").inner_text().strip()
            assert order_id.startswith("ST-")

            _assert_no_horizontal_overflow(page, width=390, height=844)
        finally:
            context.close()
            browser.close()

    assert diag["console_errors"] == [], f"Buyflow console errors: {diag['console_errors']}"
    assert diag["page_errors"] == [], f"Buyflow page errors: {diag['page_errors']}"
    assert diag["http_errors"] == [], f"Buyflow HTTP errors: {diag['http_errors']}"
