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
"""FastAPI + FastMCP Streamable HTTP application for aidlc-mcp-server."""

from __future__ import annotations

import contextlib
import hmac
import logging
import os
from collections.abc import AsyncIterator
from typing import Any, Callable

from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.responses import JSONResponse
from fastmcp import FastMCP
from pydantic import BaseModel, Field

from aidlc_mcp import tools
from aidlc_mcp.config import (
    get_settings,
    reset_offline_override,
    set_offline_override,
)

logger = logging.getLogger(__name__)

# Strict HTTP Security Headers per SPEC.md §1.2
SECURITY_HEADERS: dict[str, str] = {
    "Content-Security-Policy": (
        "default-src 'self'; script-src 'self'; style-src 'self'; "
        "img-src 'self' data:; connect-src 'self'; font-src 'self'; "
        "frame-ancestors 'none'; base-uri 'self'; form-action 'self'"
    ),
    "X-Frame-Options": "DENY",
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
    "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
    "Cache-Control": "no-store",
}

# ---------------------------------------------------------------------------
# FastMCP Server Definition (All 6 Shared AI-DLC Tools)
# ---------------------------------------------------------------------------

mcp = FastMCP(
    name="aidlc-mcp-server",
    instructions=(
        "Shared AI-DLC Stage 00 MCP Server connecting Gemini for business, "
        "Google Antigravity, and Stage 00 Control Tower over GCS Context Steward, "
        "Firestore, BigQuery telemetry, Pub/Sub, and Model Armor."
    ),
    version="1.0.0",
)


@mcp.tool()
def publish_artifact(
    play_id: str,
    stage: str,
    artifact_type: str,
    markdown_content: str,
    author_role: str,
    actor_surface: str = "GEMINI_ENTERPRISE",
    agent_name: str = "Spec Writer",
) -> dict[str, Any]:
    """Scan Markdown via Model Armor, upload to versioned GCS, and emit telemetry."""
    return tools.publish_artifact(
        play_id=play_id,
        stage=stage,
        artifact_type=artifact_type,
        markdown_content=markdown_content,
        author_role=author_role,
        actor_surface=actor_surface,
        agent_name=agent_name,
    )


@mcp.tool()
def get_latest_artifact(play_id: str, artifact_type: str) -> dict[str, Any]:
    """Fetch canonical Markdown artifact from GCS Context Steward and verify SHA-256."""
    return tools.get_latest_artifact(play_id=play_id, artifact_type=artifact_type)


@mcp.tool()
def request_gate_approval(
    play_id: str,
    gate_code: str,
    blast_radius: str,
    summary: str,
    owner_role: str = "",
) -> dict[str, Any]:
    """Request Tier 1 (LOW auto-pass), Tier 2 (MEDIUM SLA), or Tier 3 (HIGH pause) gate."""
    return tools.request_gate_approval(
        play_id=play_id,
        gate_code=gate_code,
        blast_radius=blast_radius,
        summary=summary,
        owner_role=owner_role,
    )


@mcp.tool()
def approve_gate(
    play_id: str,
    gate_code: str,
    approver_name: str,
    decision: str,
    notes: str = "",
) -> dict[str, Any]:
    """Approve or reject a governance gate with split dual sign-off enforcement."""
    return tools.approve_gate(
        play_id=play_id,
        gate_code=gate_code,
        approver_name=approver_name,
        decision=decision,
        notes=notes,
    )


@mcp.tool()
def evaluate_and_promote_agent(
    agent_name: str,
    shadow_score: float,
    human_baseline_match: float,
    stage: str = "05_BUILD",
    rework_required: bool = False,
    policy_violation: bool = False,
    exec_approver: str = "",
) -> dict[str, Any]:
    """Record an eval run and enforce SHADOW -> ASSIST -> ACT promotion thresholds."""
    return tools.evaluate_and_promote_agent(
        agent_name=agent_name,
        shadow_score=shadow_score,
        human_baseline_match=human_baseline_match,
        stage=stage,
        rework_required=rework_required,
        policy_violation=policy_violation,
        exec_approver=exec_approver,
    )


@mcp.tool()
def trigger_backloop_or_p0(
    play_id: str,
    mode: str,
    reason: str,
    spawn_child_workflow: bool = False,
) -> dict[str, Any]:
    """Trigger Verify->Build 2-retry circuit breaker or Guardrail Watch P0 Hotfix."""
    return tools.trigger_backloop_or_p0(
        play_id=play_id,
        mode=mode,
        reason=reason,
        spawn_child_workflow=spawn_child_workflow,
    )


@mcp.tool()
def create_workflow_instance(
    title: str,
    originator_name: str,
    originator_role: str = "Product Manager",
    actor_surface: str = "GEMINI_ENTERPRISE",
    track: str = "STANDARD",
    intake_id: str = "",
    promo_discount_usd: float = 25.0,
    promo_term_months: int = 24,
    parent_play_id: str = "",
    play_id: str = "",
) -> dict[str, Any]:
    """Create a persistent AI-DLC workflow instance with unique WF-YYYYMMDD-NNN ID."""
    return tools.create_workflow_instance(
        title=title,
        originator_name=originator_name,
        originator_role=originator_role,
        actor_surface=actor_surface,
        track=track,
        intake_id=intake_id,
        promo_discount_usd=promo_discount_usd,
        promo_term_months=promo_term_months,
        parent_play_id=parent_play_id,
        play_id=play_id,
    )


@mcp.tool()
def list_workflow_instances(
    status_filter: str = "",
    limit: int = 25,
) -> dict[str, Any]:
    """List persistent workflow instances ordered newest-first."""
    return tools.list_workflow_instances(
        status_filter=status_filter,
        limit=limit,
    )


@mcp.tool()
def update_stage_config(
    play_id: str,
    stage: str,
    actor_name: str,
    actor_role: str = "Governance Steward",
    actor_surface: str = "CONTROL_TOWER",
    config_updates: dict[str, Any] | None = None,
    status_override: str = "",
) -> dict[str, Any]:
    """Validate and persist stakeholder stage configuration and emit live telemetry."""
    return tools.update_stage_config(
        play_id=play_id,
        stage=stage,
        actor_name=actor_name,
        actor_role=actor_role,
        actor_surface=actor_surface,
        config_updates=config_updates,
        status_override=status_override,
    )


TOOL_REGISTRY: dict[str, Callable[..., dict[str, Any]]] = {
    "publish_artifact": tools.publish_artifact,
    "get_latest_artifact": tools.get_latest_artifact,
    "request_gate_approval": tools.request_gate_approval,
    "approve_gate": tools.approve_gate,
    "evaluate_and_promote_agent": tools.evaluate_and_promote_agent,
    "trigger_backloop_or_p0": tools.trigger_backloop_or_p0,
    "create_workflow_instance": tools.create_workflow_instance,
    "list_workflow_instances": tools.list_workflow_instances,
    "update_stage_config": tools.update_stage_config,
}

# Build stateless FastMCP ASGI sub-app at /mcp (no 307 redirects, no /mcp/mcp)
mcp_app = mcp.http_app(path="/mcp", stateless_http=True, json_response=True)


def _prewarm_live_clients() -> None:
    """Pre-import heavy Google Cloud and AI SDKs during Cloud Run startup CPU boost."""
    if get_settings().offline:
        return
    try:
        from anthropic import AnthropicVertex  # noqa: F401
        from google import genai  # noqa: F401

        from aidlc_mcp.storage import get_backend

        get_backend(explicit_offline=False)
    except Exception:
        logger.warning("Live client prewarm skipped during startup", exc_info=True)


@contextlib.asynccontextmanager
async def _combined_lifespan(application: FastAPI) -> AsyncIterator[None]:
    _prewarm_live_clients()
    async with mcp_app.lifespan(application):
        yield


app = FastAPI(
    title="AI-DLC Shared MCP Server",
    version="1.0.0",
    lifespan=_combined_lifespan,
)


def _extract_presented_api_key(request: Request) -> str:
    """Extract an API key or Bearer token from standard auth headers."""
    auth_header = request.headers.get("Authorization", "").strip()
    if auth_header:
        parts = auth_header.split(" ", 1)
        if len(parts) == 2 and parts[0].lower() in {"bearer", "apikey"}:
            return parts[1].strip()
        return auth_header
    for header_name in ("X-API-Key", "X-Goog-Api-Key"):
        value = request.headers.get(header_name, "").strip()
        if value:
            return value
    return ""


@app.middleware("http")
async def request_context_and_security_headers(
    request: Request, call_next: Callable[[Request], Any]
) -> Response:
    """Enforce optional Agent Identity API-key auth, offline floor, and security headers."""
    required_key = os.environ.get("SOBI_MCP_API_KEY", "").strip()
    if required_key:
        presented = _extract_presented_api_key(request)
        if not presented or not hmac.compare_digest(presented, required_key):
            logger.warning(
                "Rejected unauthenticated request to %s (header_names=%s)",
                request.url.path,
                sorted(request.headers.keys()),
            )
            response = JSONResponse(
                content={"detail": "Unauthorized"},
                status_code=401,
            )
            for header_name, header_val in SECURITY_HEADERS.items():
                response.headers[header_name] = header_val
            return response

    # Offline floor: X-Aidlc-Offline: true may opt a live process into offline mode,
    # but a header MUST NEVER force an AIDLC_OFFLINE=true process into live Google Cloud mode.
    offline_hdr = request.headers.get("X-Aidlc-Offline", "").strip().lower()
    token = None
    if offline_hdr in {"1", "true", "yes", "on"}:
        token = set_offline_override(True)
    try:
        response: Response = await call_next(request)
    finally:
        if token is not None:
            reset_offline_override(token)

    for header_name, header_val in SECURITY_HEADERS.items():
        response.headers[header_name] = header_val
    return response


# ---------------------------------------------------------------------------
# FastAPI Routes (Registered BEFORE Mounting FastMCP at "/")
# ---------------------------------------------------------------------------


class ModelConfigRequest(BaseModel):
    """Request body for POST /api/config/model."""

    provider: str = Field(..., description="Target provider: 'gemini' or 'claude'")
    probe: bool = Field(
        default=True,
        description="Whether to run a live model health probe with fallback.",
    )
    play_id: str = Field(default="P1-BUYFLOW-001")


class PromoteAgentRequest(BaseModel):
    """Request body for non-mutating POST /api/evals/promote."""

    agent_name: str = Field(..., min_length=1)
    exec_approver: str = Field(default="")
    play_id: str = Field(default="P1-BUYFLOW-001")


@app.get("/healthz")
@app.get("/health")
def healthz() -> dict[str, Any]:
    """Liveness and configuration health check (/health works on Cloud Run GFE)."""
    settings = get_settings()
    return {
        "status": "ok",
        "service": "aidlc-mcp-server",
        "offline": settings.offline,
        "project_id": settings.project_id,
    }


@app.post("/api/tools/{tool_name}")
def invoke_tool_rest(tool_name: str, payload: dict[str, Any]) -> JSONResponse:
    """Thin JSON proxy invoking the exact same Python handlers as FastMCP tools."""
    handler = TOOL_REGISTRY.get(tool_name)
    if handler is None:
        raise HTTPException(
            status_code=404, detail=f"Unknown MCP tool '{tool_name}'"
        )
    if not isinstance(payload, dict):
        raise HTTPException(status_code=400, detail="Payload must be a JSON object")
    if "backend" in payload:
        raise HTTPException(status_code=400, detail="Parameter 'backend' is reserved")

    try:
        result = handler(**payload)
    except (TypeError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except Exception as exc:
        logger.exception("MCP tool '%s' failed unexpectedly", tool_name)
        raise HTTPException(
            status_code=500, detail="Internal tool execution error"
        ) from exc

    status_code = 404 if result.get("status") == "NOT_FOUND" else 200
    return JSONResponse(content=result, status_code=status_code)


@app.post("/api/evals/promote")
def promote_agent_rest(body: PromoteAgentRequest) -> JSONResponse:
    """Evaluate stored agent metrics and promote without adding a fake eval run."""
    try:
        result = tools.promote_agent_if_eligible(
            agent_name=body.agent_name,
            exec_approver=body.exec_approver,
            play_id=body.play_id,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    status_code = 404 if result.get("status") == "NOT_FOUND" else 200
    return JSONResponse(content=result, status_code=status_code)


class PromoteReleaseRequest(BaseModel):
    """Request body for POST /api/workflows/release."""

    play_id: str = Field(..., min_length=1)
    change_ticket_id: str = Field(..., min_length=1)
    canary_pct: int = Field(default=100)
    released_by: str = Field(default="Release Steward")
    notes: str = Field(default="")


@app.post("/api/workflows/release")
def promote_workflow_release_rest(body: PromoteReleaseRequest) -> JSONResponse:
    """Promote a workflow at Stage 07 Release into runtime_config/active_release."""
    try:
        result = tools.promote_workflow_release(
            play_id=body.play_id,
            change_ticket_id=body.change_ticket_id,
            canary_pct=body.canary_pct,
            released_by=body.released_by,
            notes=body.notes,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return JSONResponse(content=result, status_code=200)


@app.get("/api/config/model")
def get_model_config_rest() -> dict[str, Any]:
    """Read active Model Garden configuration."""
    return tools.get_model_config()


@app.post("/api/config/model")
def set_model_config_rest(body: ModelConfigRequest) -> dict[str, Any]:
    """Switch active Model Garden provider with graceful fallback."""
    try:
        return tools.set_model_config(
            provider=body.provider,
            probe=body.probe,
            play_id=body.play_id,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


# Mount FastMCP Streamable HTTP sub-app LAST at "/" so "/mcp" resolves cleanly.
app.mount("/", mcp_app)
