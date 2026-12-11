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

"""Interactive browser E2E tests via Playwright + local Chrome over Cloud Run proxies.

Connects to IAM-authenticated live Cloud Run services through local loopback
`gcloud run services proxy` endpoints (`127.0.0.1:8081` for Control Tower,
`127.0.0.1:8082` for SimpleTelecom Buyflow). If `CONTROL_TOWER_PROXY_URL` and
`BUYFLOW_PROXY_URL` are not pre-configured, automatically spawns and cleans up
both proxies with guaranteed teardown so zero background proxy processes remain.

Asserts 0 console errors, 0 uncaught page errors, and 0 unexpected 4xx/5xx
network responses across both web applications.
"""

from __future__ import annotations

import os
import re
import subprocess
import time
from typing import Any

import httpx
import pytest
from playwright.sync_api import ConsoleMessage, Page, Response, expect, sync_playwright

PROJECT_ID = os.getenv("PROJECT_ID", "aidlc-517320")
REGION = os.getenv("REGION", "us-central1")
CHROME_EXECUTABLE = os.getenv(
    "CHROME_EXECUTABLE_PATH",
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
)

DEFAULT_TOWER_PORT = 8081
DEFAULT_BUYFLOW_PORT = 8082

EXPECTED_ELIGIBILITY_COPY = (
    "Eligible for SimpleTelecom Internet + Mobile Bundle Auto-Pay Promo: "
    "Save $25.00/mo ($10 Auto-Pay + $15 Bundle bonus) for 24 months with "
    "active broadband + Unlimited 5G Mobile line enrolled in Auto-Pay."
)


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


@pytest.fixture(scope="module")
def proxy_urls() -> dict[str, str]:
    """Ensure local IAM-authenticated loopback proxies are active and cleaned up."""
    env_tower = os.getenv("CONTROL_TOWER_PROXY_URL", "").strip().rstrip("/")
    env_buyflow = os.getenv("BUYFLOW_PROXY_URL", "").strip().rstrip("/")

    tower_url = env_tower or f"http://127.0.0.1:{DEFAULT_TOWER_PORT}"
    buyflow_url = env_buyflow or f"http://127.0.0.1:{DEFAULT_BUYFLOW_PORT}"

    spawned: list[subprocess.Popen[bytes]] = []
    try:
        if not env_tower and not _is_healthy(tower_url):
            p_tower = subprocess.Popen(
                [
                    "gcloud",
                    "run",
                    "services",
                    "proxy",
                    "control-tower",
                    f"--project={PROJECT_ID}",
                    f"--region={REGION}",
                    f"--port={DEFAULT_TOWER_PORT}",
                ],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.PIPE,
            )
            spawned.append(p_tower)
            _wait_for_health(tower_url, p_tower)
        else:
            _wait_for_health(tower_url, None, timeout_s=15.0)

        if not env_buyflow and not _is_healthy(buyflow_url):
            p_buyflow = subprocess.Popen(
                [
                    "gcloud",
                    "run",
                    "services",
                    "proxy",
                    "simpletelecom-buyflow",
                    f"--project={PROJECT_ID}",
                    f"--region={REGION}",
                    f"--port={DEFAULT_BUYFLOW_PORT}",
                ],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.PIPE,
            )
            spawned.append(p_buyflow)
            _wait_for_health(buyflow_url, p_buyflow)
        else:
            _wait_for_health(buyflow_url, None, timeout_s=15.0)

        yield {"control_tower": tower_url, "buyflow": buyflow_url}
    finally:
        # Leave live Play 1 baseline cleanly restored before tearing down proxies
        try:
            if _is_healthy(tower_url):
                httpx.post(f"{tower_url}/api/demo/reset", timeout=20.0)
        except Exception:
            pass
        for proc in spawned:
            _terminate_proc(proc)


def _attach_page_monitors(page: Page) -> dict[str, list[str]]:
    """Capture console errors, uncaught page exceptions, and 4xx/5xx responses."""
    diagnostics: dict[str, list[str]] = {
        "console_errors": [],
        "page_errors": [],
        "http_errors": [],
    }

    def _on_console(msg: ConsoleMessage) -> None:
        if msg.type == "error":
            diagnostics["console_errors"].append(msg.text)

    def _on_pageerror(err: Any) -> None:
        diagnostics["page_errors"].append(str(err))

    def _on_response(resp: Response) -> None:
        if resp.status >= 400:
            diagnostics["http_errors"].append(f"{resp.status} {resp.request.method} {resp.url}")

    page.on("console", _on_console)
    page.on("pageerror", _on_pageerror)
    page.on("response", _on_response)
    return diagnostics


def _assert_no_horizontal_overflow(page: Page, width: int = 390, height: int = 844) -> None:
    """Resize to mobile viewport and assert clean responsive layout with no overflow."""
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
# Demo 1: Stage 00 Control Tower Browser E2E
# ---------------------------------------------------------------------------


def test_control_tower_browser_e2e(proxy_urls: dict[str, str]) -> None:
    """Exercise all required Control Tower UI flows with 0 console/page/HTTP errors."""
    tower_url = proxy_urls["control_tower"]

    with sync_playwright() as p:
        browser = p.chromium.launch(
            executable_path=CHROME_EXECUTABLE,
            headless=True,
        )
        context = browser.new_context(viewport={"width": 1440, "height": 900})
        page = context.new_page()
        diag = _attach_page_monitors(page)

        try:
            page.goto(tower_url, wait_until="domcontentloaded", timeout=30000)

            # 1. 4-Layer Secured Agentic SDLC posture strip, Right-Sized Track & 10-stage graph
            expect(page.get_by_test_id("security-posture-strip")).to_be_visible(timeout=20000)
            for layer_id in ("L1", "L2", "L3", "L4"):
                expect(page.get_by_test_id(f"security-layer-{layer_id}")).to_be_visible(
                    timeout=15000
                )
            expect(page.get_by_test_id("l3-codemender-badge")).to_contain_text("CodeMender")
            expect(page.get_by_test_id("l3-iam-mcp-badge")).to_contain_text("IAM-Auth MCP")
            expect(page.get_by_test_id("l4-avdh-badge")).to_contain_text("AVDH")

            stage_cards = page.locator("[data-testid^='stage-card-']")
            expect(stage_cards).to_have_count(10, timeout=20000)
            expect(page.get_by_test_id("sse-status-badge")).to_have_text(
                "SSE: Live Connected", timeout=20000
            )

            # Start from deterministic clean baseline via UI button
            page.get_by_test_id("reset-demo-btn").click()
            expect(page.get_by_test_id("action-banner")).to_contain_text(
                "restored", timeout=25000
            )
            expect(page.get_by_test_id("play-track-badge")).to_have_text(
                "Track: STANDARD", timeout=15000
            )
            expect(page.get_by_test_id("p16-lock-status")).to_contain_text(
                "0/2 Approved", timeout=15000
            )

            # 1b. Right-Sized Track selector: FAST -> DEEP (AVDH mandatory) -> STANDARD
            page.get_by_test_id("track-btn-FAST").click()
            expect(page.get_by_test_id("play-track-badge")).to_have_text(
                "Track: FAST", timeout=20000
            )
            expect(page.get_by_test_id("track-summary-text")).to_contain_text(
                "0 sync pauses", timeout=15000
            )
            page.get_by_test_id("track-btn-DEEP").click()
            expect(page.get_by_test_id("play-track-badge")).to_have_text(
                "Track: DEEP", timeout=20000
            )
            expect(page.get_by_test_id("l4-avdh-badge")).to_contain_text(
                "MANDATORY_GATE", timeout=15000
            )
            page.get_by_test_id("track-btn-STANDARD").click()
            expect(page.get_by_test_id("play-track-badge")).to_have_text(
                "Track: STANDARD", timeout=20000
            )

            # 2. Tier 2 (P1.3) approval live update
            page.get_by_test_id("approve-gate-P1.3").click()
            expect(page.get_by_test_id("gate-card-P1.3")).to_contain_text(
                "APPROVED", timeout=20000
            )

            # 3. Tier 3 split dual sign-off (P1.6_PM + P1.6_ARCH)
            page.get_by_test_id("approve-gate-P1.6_PM").click()
            expect(page.get_by_test_id("p16-lock-status")).to_contain_text(
                "1/2 Approved — Still Paused", timeout=20000
            )
            expect(page.get_by_test_id("play-status-badge")).to_have_text(
                "PAUSED_GATE", timeout=20000
            )

            page.get_by_test_id("approve-gate-P1.6_ARCH").click()
            expect(page.get_by_test_id("p16-lock-status")).to_contain_text(
                "2/2 Approved — Released", timeout=20000
            )
            expect(page.get_by_test_id("play-status-badge")).to_have_text(
                "ACTIVE", timeout=20000
            )

            # 4. Streaming "Run Shadow Eval Batch" with progress stepper & elapsed timer
            page.get_by_test_id("eval-agent-select").select_option("Spec Writer")
            page.get_by_test_id("eval-runs-select").select_option("2")
            page.get_by_test_id("run-eval-batch-btn").click()

            progress_panel = page.get_by_test_id("eval-progress-panel")
            expect(progress_panel).to_be_visible(timeout=15000)
            expect(page.get_by_test_id("eval-progress-step")).to_contain_text(
                "Batch complete", timeout=90000
            )
            timer_text = page.get_by_test_id("eval-elapsed-timer").inner_text().strip()
            assert re.match(r"^\d+\.\ds$", timer_text), (
                f"Expected elapsed timer format 'X.Xs', got '{timer_text}'"
            )
            log_items = page.locator("[data-testid='eval-progress-log'] li")
            assert log_items.count() >= 3, (
                f"Expected >= 3 streaming progress log entries, got {log_items.count()}"
            )
            expect(page.get_by_test_id("eval-tier-spec_writer")).to_have_text(
                "ASSIST", timeout=20000
            )

            # 5. Model Garden toggle: Gemini 4 <-> Claude Sonnet 5.5 (and back)
            page.get_by_test_id("toggle-claude-btn").click()
            expect(page.get_by_test_id("model-garden-status")).to_contain_text(
                "claude-sonnet-5-5", timeout=30000
            )
            page.get_by_test_id("toggle-gemini-btn").click()
            expect(page.get_by_test_id("active-model-badge")).to_have_text(
                "gemini-4-neon", timeout=30000
            )

            # 6. Live Model Armor block feed entry & L3 posture count update
            page.get_by_test_id("test-model-armor-block-btn").click()
            expect(
                page.get_by_test_id("model-armor-block-item").first
            ).to_be_visible(timeout=25000)
            expect(page.get_by_test_id("model-armor-feed")).to_contain_text(
                "BLOCKED_MODEL_ARMOR", timeout=15000
            )
            expect(page.get_by_test_id("l3-model-armor-count")).to_contain_text(
                "Model Armor Blocks: 1", timeout=15000
            )

            # 7. Simulate Guardrail Watch Breach (P0 Hotfix) & L4 AVDH retest alert
            page.get_by_test_id("trigger-p0-hotfix-btn").click()
            expect(page.get_by_test_id("play-status-badge")).to_have_text(
                "P0_HOTFIX", timeout=20000
            )
            expect(page.get_by_test_id("l4-avdh-badge")).to_contain_text(
                "RETEST_REQUIRED", timeout=15000
            )
            expect(page.get_by_test_id("stage-card-05_BUILD")).to_contain_text(
                "P0 FAST-TRACK ACTIVE", timeout=15000
            )
            expect(page.get_by_test_id("incident-feed")).to_contain_text(
                "P0_HOTFIX", timeout=15000
            )

            # 8. Reset Demo State back to Play 1 baseline
            page.get_by_test_id("reset-demo-btn").click()
            expect(page.get_by_test_id("play-status-badge")).to_have_text(
                "ACTIVE", timeout=25000
            )
            expect(page.get_by_test_id("p16-lock-status")).to_contain_text(
                "0/2 Approved", timeout=15000
            )

            # 9. Discreet Offline Demo Fallback toggle (isolated offline state + clean return)
            offline_toggle = page.get_by_test_id("offline-toggle")
            offline_toggle.check()
            expect(page.get_by_test_id("sse-status-badge")).to_have_text(
                "SSE: Connected (Offline)", timeout=15000
            )
            # Mutate P1.3 in offline mode and verify UI stays interactive
            page.get_by_test_id("approve-gate-P1.3").click()
            expect(page.get_by_test_id("gate-card-P1.3")).to_contain_text(
                "APPROVED", timeout=15000
            )
            # Switch back to Live GCP mode and verify live P1.3 remained untouched (PENDING)
            offline_toggle.uncheck()
            expect(page.get_by_test_id("sse-status-badge")).to_have_text(
                "SSE: Live Connected", timeout=15000
            )
            expect(page.get_by_test_id("gate-card-P1.3")).to_contain_text(
                "PENDING", timeout=15000
            )

            # 10. Responsive mobile viewport check (no horizontal overflow)
            _assert_no_horizontal_overflow(page, width=390, height=844)
        finally:
            context.close()
            browser.close()

    assert diag["console_errors"] == [], f"Control Tower console errors: {diag['console_errors']}"
    assert diag["page_errors"] == [], f"Control Tower page errors: {diag['page_errors']}"
    assert diag["http_errors"] == [], f"Control Tower unexpected HTTP errors: {diag['http_errors']}"


# ---------------------------------------------------------------------------
# Demo 3: SimpleTelecom Buyflow Browser E2E
# ---------------------------------------------------------------------------


def test_buyflow_browser_e2e(proxy_urls: dict[str, str]) -> None:
    """Exercise all required Buyflow checkout & telemetry flows with 0 console/page/HTTP errors."""
    buyflow_url = proxy_urls["buyflow"]

    with sync_playwright() as p:
        browser = p.chromium.launch(
            executable_path=CHROME_EXECUTABLE,
            headless=True,
        )
        context = browser.new_context(viewport={"width": 1440, "height": 900})
        page = context.new_page()
        diag = _attach_page_monitors(page)

        try:
            page.goto(buyflow_url, wait_until="domcontentloaded", timeout=30000)

            expect(page.get_by_test_id("buyflow-version-badge")).to_have_text(
                "Buyflow v2", timeout=15000
            )
            expect(page.get_by_test_id("verify-health-badge")).to_have_text(
                "Verify: PASS", timeout=15000
            )

            # 1. Select Fiber 1 Gig + Unlimited 5G Mobile Bundle + Auto-Pay
            page.get_by_test_id("plan-card-fiber-1000").click()
            page.get_by_test_id("bundle-mobile-card").click()
            page.get_by_test_id("autopay-card").click()

            expect(page.get_by_test_id("bundle-mobile-toggle")).to_be_checked()
            expect(page.get_by_test_id("autopay-toggle")).to_be_checked()

            # 2. Verify live $25.00/mo Auto-Pay Bundle promo breakdown & verbatim eligibility copy
            expect(page.get_by_test_id("quote-base-price")).to_have_text("$89.99", timeout=15000)
            expect(page.get_by_test_id("quote-mobile-price")).to_have_text("$35.00")
            expect(page.get_by_test_id("quote-subtotal")).to_have_text("$124.99")
            expect(page.get_by_test_id("quote-autopay-discount")).to_have_text("-$10.00")
            expect(page.get_by_test_id("quote-bundle-discount")).to_have_text("-$15.00")
            expect(page.get_by_test_id("quote-total-discount")).to_have_text("$25.00/mo")
            expect(page.get_by_test_id("quote-monthly-total")).to_have_text("$99.99")
            expect(page.get_by_test_id("eligibility-copy")).to_have_text(
                EXPECTED_ELIGIBILITY_COPY
            )

            # 3. Submit synthetic checkout form
            page.get_by_test_id("customer-name").fill("Jordan Taylor")
            page.get_by_test_id("customer-email").fill("jordan.taylor@simpletelecom.com")
            page.get_by_test_id("submit-checkout-btn").click()

            # 4. Verify confirmation card & order details
            confirmation = page.get_by_test_id("order-confirmation")
            expect(confirmation).to_be_visible(timeout=20000)
            order_id = page.get_by_test_id("confirmation-order-id").inner_text().strip()
            assert order_id.startswith("ST-"), f"Expected ST-* order_id, got '{order_id}'"
            expect(page.get_by_test_id("confirmation-monthly-total")).to_have_text("$99.99/mo")
            expect(page.get_by_test_id("confirmation-savings")).to_contain_text("$25.00/mo")
            expect(page.get_by_test_id("confirmation-telemetry-badge")).to_contain_text(
                "CONVERSION_TELEMETRY"
            )

            # 5. Verify telemetry confirmation in UI readout & /api/telemetry API
            expect(page.get_by_test_id("telemetry-events-list")).to_contain_text(
                order_id, timeout=20000
            )
            order_count = int(page.get_by_test_id("telemetry-order-count").inner_text().strip())
            assert order_count >= 1, f"Expected telemetry order count >= 1, got {order_count}"

            telemetry_resp = httpx.get(f"{buyflow_url}/api/telemetry", timeout=15.0)
            assert telemetry_resp.status_code == 200
            telemetry_data = telemetry_resp.json()
            assert telemetry_data.get("order_count", 0) >= 1
            recent_ids = {ev.get("order_id") for ev in telemetry_data.get("recent_events", [])}
            assert order_id in recent_ids, (
                f"Confirmed order_id {order_id} missing from /api/telemetry recent_events"
            )

            # 6. Responsive mobile viewport check (no horizontal overflow)
            _assert_no_horizontal_overflow(page, width=390, height=844)
        finally:
            context.close()
            browser.close()

    assert diag["console_errors"] == [], f"Buyflow console errors: {diag['console_errors']}"
    assert diag["page_errors"] == [], f"Buyflow page errors: {diag['page_errors']}"
    assert diag["http_errors"] == [], f"Buyflow unexpected HTTP errors: {diag['http_errors']}"
