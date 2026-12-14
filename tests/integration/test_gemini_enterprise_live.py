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

"""Live Demo 2 verification tests for Gemini for business, Gemini agent, RAG, and Agent Registry."""

from __future__ import annotations

import json
import os
import subprocess
from typing import Any

import httpx
import pytest

PROJECT_ID = os.getenv("PROJECT_ID", "aidlc-517320")
PROJECT_NUMBER = os.getenv("PROJECT_NUMBER", "1076501109559")
EXPECTED_ENGINE = "global-gemini-enterprise"
EXPECTED_KNOWLEDGE_DS = "simpletelecom-play1-knowledge"
EXPECTED_MCP_DS = "aidlc-mcp-server-collection_mcp_data"
EXPECTED_CONNECTOR_BASE_TOOLS = {
    "publish_artifact",
    "get_latest_artifact",
    "request_gate_approval",
    "approve_gate",
    "evaluate_and_promote_agent",
    "trigger_backloop_or_p0",
}
EXPECTED_TOOLS = EXPECTED_CONNECTOR_BASE_TOOLS | {
    "create_workflow_instance",
    "list_workflow_instances",
    "update_stage_config",
}
SOBI_MCP_URL = os.getenv(
    "SOBI_MCP_URL",
    "https://aidlc-mcp-sobi-1076501109559.us-central1.run.app/mcp",
)


def _gcloud_access_token() -> str:
    proc = subprocess.run(
        ["gcloud", "auth", "print-access-token"],
        check=True,
        capture_output=True,
        text=True,
    )
    return proc.stdout.strip()


def _headers() -> dict[str, str]:
    return {
        "Authorization": f"Bearer {_gcloud_access_token()}",
        "Content-Type": "application/json",
        "X-Goog-User-Project": PROJECT_ID,
    }


def test_gemini_enterprise_sobi_engine_and_license_active() -> None:
    """Verify Gemini for business app, license assignment, and both attached data stores."""
    with httpx.Client(timeout=30.0) as client:
        eng_resp = client.get(
            f"https://discoveryengine.googleapis.com/v1alpha/projects/{PROJECT_ID}/locations/global/"
            f"collections/default_collection/engines/{EXPECTED_ENGINE}",
            headers=_headers(),
        )
        assert eng_resp.status_code == 200, eng_resp.text
        eng = eng_resp.json()
        assert eng.get("features", {}).get("sobi") == "FEATURE_STATE_ON"
        assert eng.get("features", {}).get("skills") == "FEATURE_STATE_ON"
        ds_ids = set(eng.get("dataStoreIds", []))
        assert EXPECTED_KNOWLEDGE_DS in ds_ids
        assert EXPECTED_MCP_DS in ds_ids

        lic_resp = client.get(
            f"https://discoveryengine.googleapis.com/v1/projects/{PROJECT_ID}/locations/global/"
            "userStores/default_user_store/userLicenses",
            headers=_headers(),
        )
        assert lic_resp.status_code == 200, lic_resp.text
        licenses = lic_resp.json().get("userLicenses", [])
        assigned = [
            u
            for u in licenses
            if u.get("licenseAssignmentState") == "ASSIGNED"
            and "internal_gemini_ent_plus" in u.get("licenseConfig", "")
        ]
        assert assigned, f"Expected ASSIGNED internal_gemini_ent_plus license, got: {licenses}"


def test_sobi_extension_bindings_and_drs_restored() -> None:
    """Confirm all 6 Gemini agent Service Extension bindings exist and temporary DRS overrides are deleted."""
    proc = subprocess.run(
        [
            "gcloud",
            "beta",
            "service-extensions",
            "extension-bindings",
            "list",
            f"--project={PROJECT_ID}",
            "--location=global",
            "--format=json",
        ],
        check=True,
        capture_output=True,
        text=True,
    )
    bindings = json.loads(proc.stdout)
    names = {b["name"].split("/")[-1] for b in bindings}
    expected_bindings = {
        "sobi-iap",
        "sobi-hodor",
        "sobi-access-broker",
        "sobi-hitl",
        "sobi-model-armor",
        "sobi-model-armor-ingress",
    }
    assert expected_bindings.issubset(names), (
        f"Missing Gemini agent extension bindings: {expected_bindings - names}"
    )

    # Confirm temporary project-level DRS overrides were removed (inherited org policy restored)
    for constraint in (
        "iam.allowedPolicyMemberDomains",
        "iam.managed.allowedPolicyMembers",
    ):
        chk = subprocess.run(
            [
                "gcloud",
                "org-policies",
                "describe",
                constraint,
                f"--project={PROJECT_ID}",
            ],
            capture_output=True,
            text=True,
        )
        assert chk.returncode != 0, (
            f"Temporary project-level DRS override {constraint} should be deleted after Gemini agent setup"
        )


def test_mcp_connector_and_agent_registry_tools_active() -> None:
    """Verify custom_mcp DataConnector is ACTIVE, Agent Registry has all 9 tools, and aidlc-mcp-sobi enforces token auth."""
    with httpx.Client(timeout=30.0) as client:
        conn_resp = client.get(
            f"https://discoveryengine.googleapis.com/v1alpha/projects/{PROJECT_ID}/locations/global/"
            "collections/aidlc-mcp-server-collection/dataConnector",
            headers=_headers(),
        )
        assert conn_resp.status_code == 200, conn_resp.text
        conn = conn_resp.json()
        assert conn.get("state") == "ACTIVE"
        enabled = set(conn.get("bapConfig", {}).get("enabledActions", []))
        assert EXPECTED_CONNECTOR_BASE_TOOLS.issubset(enabled), (
            f"Missing enabled MCP actions: {EXPECTED_CONNECTOR_BASE_TOOLS - enabled}"
        )

    proc = subprocess.run(
        [
            "gcloud",
            "agent-registry",
            "services",
            "list",
            f"--project={PROJECT_ID}",
            "--location=global",
            "--format=json",
        ],
        check=True,
        capture_output=True,
        text=True,
    )
    services = json.loads(proc.stdout)
    by_name = {s["name"].split("/")[-1]: s for s in services}
    for svc_id in ("aidlc-mcp-server", "aidlc-mcp-sobi"):
        assert svc_id in by_name, f"Missing Agent Registry service {svc_id}"
        spec_tools = {
            t["name"]
            for t in by_name[svc_id]
            .get("mcpServerSpec", {})
            .get("content", {})
            .get("tools", [])
        }
        assert EXPECTED_TOOLS == spec_tools, (
            f"Agent Registry {svc_id} tools mismatch: expected {EXPECTED_TOOLS}, got {spec_tools}"
        )

    # Verify aidlc-mcp-sobi rejects unauthenticated calls (401) and serves all 9 tools with Secret Manager key
    sec_proc = subprocess.run(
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
    )
    sobi_key = sec_proc.stdout.strip()
    rpc_body = {"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}}
    with httpx.Client(timeout=30.0) as client:
        unauth = client.post(SOBI_MCP_URL, json=rpc_body)
        assert unauth.status_code == 401, f"Expected 401 on unauth sobi MCP, got {unauth.status_code}"

        authed = client.post(
            SOBI_MCP_URL,
            headers={
                "Authorization": f"Bearer {sobi_key}",
                "Content-Type": "application/json",
                "Accept": "application/json, text/event-stream",
            },
            json=rpc_body,
        )
        assert authed.status_code == 200, authed.text
        for tool_name in EXPECTED_TOOLS:
            assert tool_name in authed.text, f"Missing {tool_name} in live aidlc-mcp-sobi tools/list"


def test_play1_knowledge_datastore_search_and_live_stream_assist() -> None:
    """Verify 3/3 SimpleTelecom docs are searchable and live :streamAssist grounds answers accurately."""
    with httpx.Client(timeout=120.0) as client:
        search_resp = client.post(
            f"https://discoveryengine.googleapis.com/v1/projects/{PROJECT_ID}/locations/global/"
            f"collections/default_collection/dataStores/{EXPECTED_KNOWLEDGE_DS}/"
            "servingConfigs/default_search:search",
            headers=_headers(),
            json={
                "query": "SimpleTelecom Buyflow Step 3 drop-off Auto-Pay Bundle promo savings",
                "pageSize": 5,
            },
        )
        assert search_resp.status_code == 200, search_resp.text
        results = search_resp.json().get("results", [])
        links = {
            r.get("document", {}).get("derivedStructData", {}).get("link", "")
            for r in results
        }
        assert len(results) == 3, f"Expected 3 indexed docs, got {len(results)}: {links}"
        assert any("simpletelecom_q4_funnel_dropoff.md" in link for link in links)
        assert any("simpletelecom_autopay_commercial_brief.md" in link for link in links)
        assert any("simpletelecom_buyflow_a11y_ux_audit.md" in link for link in links)

        assist_resp = client.post(
            f"https://discoveryengine.googleapis.com/v1alpha/projects/{PROJECT_ID}/locations/global/"
            f"collections/default_collection/engines/{EXPECTED_ENGINE}/"
            "assistants/default_assistant:streamAssist",
            headers=_headers(),
            json={
                "query": {
                    "text": (
                        "From our SimpleTelecom Play 1 knowledge documents, state the exact "
                        "Q4 2026 Buyflow Step 3 drop-off percentage and the exact Internet + Mobile "
                        "Bundle Auto-Pay monthly savings in dollars."
                    )
                },
                "toolsSpec": {
                    "vertexAiSearchSpec": {
                        "dataStoreSpecs": [
                            {
                                "dataStore": (
                                    f"projects/{PROJECT_NUMBER}/locations/global/"
                                    f"collections/default_collection/dataStores/{EXPECTED_KNOWLEDGE_DS}"
                                )
                            }
                        ]
                    }
                },
            },
        )
        assert assist_resp.status_code == 200, assist_resp.text
        chunks: list[dict[str, Any]] = assist_resp.json()
        assert chunks, "Empty streamAssist response"
        assert chunks[-1].get("answer", {}).get("state") == "SUCCEEDED"

        answer_text = "".join(
            r.get("groundedContent", {}).get("content", {}).get("text", "")
            for c in chunks
            for r in c.get("answer", {}).get("replies", [])
            if not r.get("groundedContent", {}).get("content", {}).get("thought")
        )
        assert "38" in answer_text, f"Expected 38% Step 3 drop-off in answer: {answer_text[:400]}"
        assert "25" in answer_text, f"Expected $25/mo Bundle Auto-Pay savings in answer: {answer_text[:400]}"
