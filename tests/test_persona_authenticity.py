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

"""Cross-surface Persona Authenticity regression suite (Business, Governance, Developer & Storefront).

Fails closed if fourth-wall consulting/demo/synthetic phrases, raw visible internal enums,
non-existent CLI syntax, or monorepo artifacts leak into production persona surfaces.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

REPO_ROOT = Path(__file__).resolve().parent.parent

BANNED_FOURTH_WALL_PHRASES: tuple[str, ...] = (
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
    "agy skill run",
)


def _strip_select_option_values(html: str) -> str:
    """Strip HTML attribute values so visible text assertions ignore wire enum values."""
    return re.sub(r'\s(?:value|id|for|name|data-[a-z0-9_-]+)="[^"]*"', "", html)


def test_governance_surface_control_tower_production_authenticity(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("AIDLC_OFFLINE", "true")
    monkeypatch.setenv("AIDLC_OFFLINE_DIR", str(tmp_path))

    tower_src = str(REPO_ROOT / "services" / "control-tower")
    if tower_src not in sys.path:
        sys.path.insert(0, tower_src)
    from control_tower.app import app as tower_app

    with TestClient(tower_app) as client:
        resp = client.get("/")
        assert resp.status_code == 200
        html = resp.text

    for phrase in BANNED_FOURTH_WALL_PHRASES:
        assert phrase.lower() not in html.lower(), (
            f"Control Tower index.html leaked fourth-wall phrase: {phrase!r}"
        )

    visible_html = _strip_select_option_values(html)
    assert "GEMINI_ENTERPRISE" not in visible_html, (
        "Control Tower rendered raw GEMINI_ENTERPRISE enum instead of 'Gemini for business'"
    )
    assert "Gemini for business" in visible_html
    assert "Google Antigravity" in visible_html
    assert 'id="security-compliance-modal"' in html
    assert 'id="policy-enforcement-grid"' in html
    assert 'id="presenter-controls-popover"' in html
    assert 'class="presenter-popover hidden"' in html

    app_js = (
        REPO_ROOT / "services" / "control-tower" / "control_tower" / "static" / "app.js"
    ).read_text(encoding="utf-8")
    for phrase in BANNED_FOURTH_WALL_PHRASES:
        assert phrase.lower() not in app_js.lower(), (
            f"Control Tower app.js leaked fourth-wall phrase: {phrase!r}"
        )
    assert "SURFACE_DISPLAY_LABELS" in app_js
    assert "sre-drill-box" in app_js


def test_customer_storefront_buyflow_production_authenticity(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("AIDLC_OFFLINE", "true")
    monkeypatch.setenv("AIDLC_OFFLINE_DIR", str(tmp_path))

    buyflow_src = str(REPO_ROOT / "services" / "simpletelecom-buyflow")
    if buyflow_src not in sys.path:
        sys.path.insert(0, buyflow_src)
    from buyflow.app import create_app

    with TestClient(create_app()) as client:
        resp = client.get("/")
        assert resp.status_code == 200
        html = resp.text

    for phrase in BANNED_FOURTH_WALL_PHRASES:
        assert phrase.lower() not in html.lower(), (
            f"Buyflow index.html leaked fourth-wall phrase: {phrase!r}"
        )

    assert "Symmetrical Fiber" in html
    assert "No Annual Contract" in html
    assert "Included With Every SimpleTelecom Plan" in html
    assert 'id="buyflow-presenter-drawer"' in html
    assert 'class="presenter-drawer is-hidden"' in html

    buyflow_js = (
        REPO_ROOT / "services" / "simpletelecom-buyflow" / "buyflow" / "static" / "buyflow.js"
    ).read_text(encoding="utf-8")
    for phrase in BANNED_FOURTH_WALL_PHRASES:
        assert phrase.lower() not in buyflow_js.lower(), (
            f"Buyflow buyflow.js leaked fourth-wall phrase: {phrase!r}"
        )


def test_business_user_grounding_docs_and_mcp_instructions_authenticity() -> None:
    docs_dir = REPO_ROOT / "scenarios" / "docs"
    doc_files = sorted(docs_dir.glob("*.md"))
    assert len(doc_files) == 3

    for doc_path in doc_files:
        text = doc_path.read_text(encoding="utf-8")
        for phrase in (
            "Synthetic Reference",
            "AI-DLC Demo",
            "synthetic traffic",
            "synthetic clickstream",
            "during demos",
        ):
            assert phrase.lower() not in text.lower(), (
                f"{doc_path.name} leaked fourth-wall phrase: {phrase!r}"
            )
        assert "SimpleTelecom Internal" in text

    mcp_app_py = (
        REPO_ROOT / "services" / "aidlc-mcp-server" / "aidlc_mcp" / "app.py"
    ).read_text(encoding="utf-8")
    assert "Production-Authentic Stakeholder Communication" in mcp_app_py


def test_developer_persona_isolated_workspace_and_skills_portability(
    tmp_path: Path,
) -> None:
    # Verify Source Twins & Skills have zero fourth-wall synthetic headers or hardcoded user paths
    for twin_name in ("intent.md", "pricing_contract.md"):
        twin_text = (REPO_ROOT / ".sdd" / "source_twins" / twin_name).read_text(encoding="utf-8")
        assert "synthetic" not in twin_text.lower(), (
            f".sdd/source_twins/{twin_name} still contains 'synthetic'"
        )
        assert "services/simpletelecom-buyflow" not in twin_text

    for skill_file in sorted((REPO_ROOT / ".agents" / "skills").glob("*/SKILL.md")):
        skill_text = skill_file.read_text(encoding="utf-8")
        assert "/Users/scottmyelle/dev/aidlc" not in skill_text, (
            f"{skill_file} contains hardcoded developer host path"
        )
        assert "agy skill run" not in skill_text.lower()
        assert "Simulate Verify" not in skill_text

    # Stage standalone developer workspace into an isolated temp directory and verify layout + tests
    staged_ws = tmp_path / "simpletelecom-buyflow"
    launcher = REPO_ROOT / "scripts" / "launch_developer_persona.sh"
    assert launcher.is_file()
    launcher_text = launcher.read_text(encoding="utf-8")
    assert "/Applications/Antigravity.app/Contents/MacOS/Antigravity" in launcher_text
    assert "--cli" in launcher_text
    assert "Antigravity IDE.app" not in launcher_text
    assert "antigravity-ide" not in launcher_text

    env = dict(os.environ)
    env["AIDLC_DEV_WORKSPACE"] = str(staged_ws)
    env["AIDLC_PERSONA_CACHE_DIR"] = str(tmp_path / "persona-cache")
    proc = subprocess.run(
        ["bash", str(launcher), "--stage-only"],
        env=env,
        capture_output=True,
        text=True,
        timeout=30,
        check=True,
    )
    assert "Staged standalone developer workspace" in proc.stdout

    # Only microservice files allowed — zero monorepo Control Tower, docs, or video scripts
    top_entries = {p.name for p in staged_ws.iterdir()}
    expected_entries = {
        ".git",
        ".gitignore",
        ".agents",
        ".sdd",
        ".vscode",
        "Dockerfile",
        "README.md",
        "buyflow",
        "requirements.txt",
        "testdata",
        "tests",
    }
    assert top_entries == expected_entries, (
        f"Unexpected files in standalone developer workspace: {top_entries ^ expected_entries}"
    )

    plugin_dir = staged_ws / ".agents" / "plugins" / "aidlc-context-steward"
    mcp_cfg_raw = (plugin_dir / "mcp_config.json").read_text(encoding="utf-8")
    assert "/Users/" not in mcp_cfg_raw, "mcp_config.json leaked host /Users/ path"
    assert "demo-workspaces" not in mcp_cfg_raw
    mcp_cfg = json.loads(mcp_cfg_raw)
    bridge_arg = mcp_cfg["mcpServers"]["mcp"]["args"][0].replace("${PLUGIN_ROOT}/", "")
    assert (plugin_dir / bridge_arg).is_file()

    # Verify MCP App bundle + Buyflow Spec Inbox Sidecar watcher ship cleanly with zero host leaks
    assert (plugin_dir / "assets" / "inbox_mcp_app.html.gz").is_file()
    assert (plugin_dir / "assets" / "logo.svg").is_file()
    bridge_py = (plugin_dir / "scripts" / "mcp_oidc_bridge.py").read_text(encoding="utf-8")
    assert "open_buyflow_inbox" in bridge_py
    assert "ui://context-steward/inbox.html" in bridge_py
    assert "/Users/" not in bridge_py

    sidecar_dir = plugin_dir / "sidecars" / "buyflow_inbox"
    for sc_file in ("sidecar.json", "sidecar.py", "index.html", "inbox.css", "inbox.js"):
        sc_path = sidecar_dir / sc_file
        assert sc_path.is_file(), f"Missing Buyflow Spec Inbox sidecar file: {sc_file}"
        sc_text = sc_path.read_text(encoding="utf-8")
        assert "/Users/" not in sc_text, f"{sc_file} leaked host /Users/ path"
        for phrase in BANNED_FOURTH_WALL_PHRASES:
            assert phrase.lower() not in sc_text.lower(), (
                f"{sc_file} leaked fourth-wall phrase: {phrase!r}"
            )

    vscode_settings = (staged_ws / ".vscode" / "settings.json").read_text(encoding="utf-8")
    assert "/Users/" not in vscode_settings, ".vscode/settings.json leaked host /Users/ path"

    readme_text = (staged_ws / "README.md").read_text(encoding="utf-8")
    for phrase in BANNED_FOURTH_WALL_PHRASES:
        assert phrase.lower() not in readme_text.lower()
    assert "Developer Scope of Work" in readme_text
    assert "/pull-play-spec" in readme_text
    assert "/maker-checker-review" in readme_text
    assert "/p0-hotfix-fasttrack" in readme_text
    assert (staged_ws / ".sdd" / "README.md").is_file()

    # Run VDG Golden Provenance suite directly from the standalone workspace root!
    offline_tmp = tmp_path / "offline-vdg"
    offline_tmp.mkdir()
    vdg_run = subprocess.run(
        [sys.executable, "-m", "pytest", "-q", "tests/test_vdg_golden.py"],
        cwd=str(staged_ws),
        env={
            **os.environ,
            "PYTHONPATH": str(staged_ws),
            "AIDLC_OFFLINE": "true",
            "AIDLC_OFFLINE_DIR": str(offline_tmp),
        },
        capture_output=True,
        text=True,
        timeout=30,
        check=True,
    )
    assert "passed" in vdg_run.stdout
