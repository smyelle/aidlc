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
from typing import Annotated, Any, Callable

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
# FastMCP Server Definition (All 9 Shared AI-DLC Tools + Conversational Playbook)
# ---------------------------------------------------------------------------

CONVERSATIONAL_MCP_INSTRUCTIONS = (
    "Shared AI-DLC Stage 00 Context Steward MCP Server connecting Gemini for business, "
    "Google Antigravity, and Stage 00 Control Tower over Cloud Storage, Firestore, "
    "BigQuery telemetry, Pub/Sub, and Model Armor.\n\n"
    "CONVERSATIONAL BUSINESS USER PLAYBOOK (NO TECHNICAL SYNTAX REQUIRED FROM USER):\n"
    "1. Minimum Info & Friendly Intake: Creating a new SimpleTelecom Buyflow workflow via "
    "`create_workflow_instance` only requires `title` (the promo or Buyflow goal) and "
    "`originator_name` (the requester's name). Optional defaults apply automatically if omitted: "
    "`originator_role='Product Manager'`, `track='STANDARD'` ('FAST' | 'STANDARD' | 'DEEP'), "
    "`promo_discount_usd=25.0`, `promo_term_months=24`, `actor_surface='GEMINI_ENTERPRISE'`. "
    "If a user casually says 'Help me create a new Buyflow workflow' without giving their name "
    "or promo details, briefly ask in plain English for (a) their name, (b) monthly promo discount "
    "& lock months (or confirm the -$25/mo 24-month default), and (c) delivery track (Fast, "
    "Standard [default], or Deep). Once known, execute immediately without asking for tool names, "
    "stage enums, or gate codes.\n"
    "2. End-to-End Buyflow Origination & Stage 02 PRD Flow: When a business user asks in plain "
    "English to launch/start a Buyflow promo workflow and write/publish the PRD (or send it to "
    "Control Tower for review):\n"
    "   a) Call `create_workflow_instance` (`actor_surface='GEMINI_ENTERPRISE'`) and capture the "
    "returned `play_id` (`WF-YYYYMMDD-NNN`) and `seeded_stage01_docs` "
    "(`['q4_funnel_dropoff', 'autopay_commercial_brief', 'buyflow_a11y_ux_audit']`).\n"
    "   b) Call `get_latest_artifact` for that `play_id` with each of `'q4_funnel_dropoff'`, "
    "`'autopay_commercial_brief'`, and `'buyflow_a11y_ux_audit'` to ground all Q4 funnel metrics "
    "(38.0% Step 3 drop-off, 11.5% 5G attach, 42.0% Auto-Pay) and SimpleTelecom SKU prices "
    "(fiber-300 $49.99, fiber-500 $69.99, fiber-1000 $89.99, Unlimited 5G $35.00, -$10.00 "
    "Auto-Pay + Bundle bonus = -promo_discount_usd/mo locked for promo_term_months months).\n"
    "   c) Synthesize a complete Markdown PRD and call `publish_artifact` with `play_id=play_id`, "
    "`stage='02_DEFINE'`, `artifact_type='prd'`, `author_role=originator_role`, "
    "`actor_surface='GEMINI_ENTERPRISE'`, `agent_name='Spec Writer'`.\n"
    "   d) Call `request_gate_approval` with `play_id=play_id`, `gate_code='P1.3'`, "
    "`blast_radius='MEDIUM'`, `owner_role='PRODUCT_LEAD'` to queue commercial review live in "
    "Stage 00 Control Tower, then summarize the workflow ID, Cloud Storage URI, SHA-256 digest, "
    "Model Armor policy result ('Model Armor Policy Check: Passed'), and Commercial Review Gate "
    "P1.3 status in clean business language.\n"
    "3. Stage 08 Commercialize Launch Brief Flow: When a user asks in plain English to draft or "
    "publish the Go-To-Market / Retail & Customer Care brief (if no `play_id` is stated, call "
    "`list_workflow_instances(limit=5)` first to pick the newest workflow): call "
    "`get_latest_artifact(play_id=play_id, artifact_type='prd')` to verify SHA-256 integrity, "
    "then call `publish_artifact` with `stage='08_COMMERCIALIZE'`, `artifact_type='gtm_brief'`, "
    "`author_role='Commercialize Lead'`, `actor_surface='GEMINI_ENTERPRISE'`, "
    "`agent_name='Offer Modeler'`.\n"
    "4. Production-Authentic Stakeholder Communication: Always address stakeholders in natural "
    "enterprise product, commercial, and governance terminology ('Stage 02 Define', 'Stage 08 "
    "Commercialize', 'Commercial Review Gate P1.3', 'Stage 00 Control Tower', 'Gemini for "
    "business', 'Google Antigravity', 'Model Armor Policy Check: Passed'). Never echo raw "
    "internal enum tokens (such as 'GEMINI_ENTERPRISE', '02_DEFINE', or '08_COMMERCIALIZE') or "
    "meta-demo labels ('Demo 1/2/3', 'Play 1 Anchor', 'synthetic') in user-facing prose unless "
    "the user explicitly asks for raw JSON payloads."
)

mcp = FastMCP(
    name="aidlc-mcp-server",
    instructions=CONVERSATIONAL_MCP_INSTRUCTIONS,
    version="1.0.0",
)


@mcp.tool()
def publish_artifact(
    play_id: Annotated[
        str,
        Field(description="Workflow ID (e.g. 'WF-20261216-001' or 'P1-BUYFLOW-001')."),
    ],
    stage: Annotated[
        str,
        Field(
            description=(
                "Canonical SDLC stage: use '02_DEFINE' for PRDs/product plans and "
                "'08_COMMERCIALIZE' for Go-To-Market / Retail & Care enablement briefs."
            )
        ),
    ],
    artifact_type: Annotated[
        str,
        Field(
            description=(
                "Canonical artifact slug: use 'prd' for Stage 02 PRDs and 'gtm_brief' for "
                "Stage 08 Go-To-Market / Retail & Care briefs."
            )
        ),
    ],
    markdown_content: Annotated[
        str,
        Field(description="Full Markdown document body (screened by Model Armor before GCS storage)."),
    ],
    author_role: Annotated[
        str,
        Field(description="Business or engineering role (e.g. 'Product Manager', 'Commercialize Lead')."),
    ],
    actor_surface: Annotated[
        str,
        Field(description="Originating surface ('GEMINI_ENTERPRISE', 'ANTIGRAVITY', or 'CONTROL_TOWER')."),
    ] = "GEMINI_ENTERPRISE",
    agent_name: Annotated[
        str,
        Field(description="Agent role ('Spec Writer' for Stage 02 PRDs; 'Offer Modeler' for Stage 08 GTM)."),
    ] = "Spec Writer",
) -> dict[str, Any]:
    """Scan Markdown via Model Armor, seal in versioned GCS (use stage='02_DEFINE', artifact_type='prd' for PRDs; stage='08_COMMERCIALIZE', artifact_type='gtm_brief' for GTM briefs), and stream live to Control Tower."""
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
def get_latest_artifact(
    play_id: Annotated[
        str,
        Field(description="Workflow ID (e.g. 'WF-20261216-001' or 'P1-BUYFLOW-001')."),
    ],
    artifact_type: Annotated[
        str,
        Field(
            description=(
                "Artifact slug to fetch and SHA-256-verify: Stage 01 SimpleTelecom research docs "
                "are 'q4_funnel_dropoff', 'autopay_commercial_brief', and 'buyflow_a11y_ux_audit'; "
                "Stage 02 PRD is 'prd'; Stage 08 brief is 'gtm_brief'."
            )
        ),
    ],
) -> dict[str, Any]:
    """Fetch a Markdown artifact from GCS Context Steward (such as 'q4_funnel_dropoff', 'autopay_commercial_brief', 'buyflow_a11y_ux_audit', 'prd', or 'gtm_brief') and verify SHA-256."""
    return tools.get_latest_artifact(play_id=play_id, artifact_type=artifact_type)


@mcp.tool()
def request_gate_approval(
    play_id: Annotated[str, Field(description="Workflow ID (e.g. 'WF-20261216-001').")],
    gate_code: Annotated[
        str,
        Field(
            description=(
                "Governance gate code: use 'P1.3' (MEDIUM) for Stage 02 PRD commercial review, "
                "'P1.5' (LOW auto-pass) for Stage 03 UX/A11y, or 'P1.6' (HIGH split dual-lock) "
                "for Stage 04 Architect."
            )
        ),
    ],
    blast_radius: Annotated[
        str,
        Field(description="Risk tier: 'LOW' (Tier 1 auto-pass), 'MEDIUM' (Tier 2 SLA, e.g. P1.3), or 'HIGH' (Tier 3 pause, e.g. P1.6)."),
    ],
    summary: Annotated[
        str,
        Field(description="Concise plain-English approval summary shown in Stage 00 Control Tower."),
    ],
    owner_role: Annotated[
        str,
        Field(description="Target approver role (e.g. 'PRODUCT_LEAD' for P1.3)."),
    ] = "",
) -> dict[str, Any]:
    """Open a governance gate in Control Tower (for Stage 02 PRD review, call with gate_code='P1.3', blast_radius='MEDIUM', owner_role='PRODUCT_LEAD')."""
    return tools.request_gate_approval(
        play_id=play_id,
        gate_code=gate_code,
        blast_radius=blast_radius,
        summary=summary,
        owner_role=owner_role,
    )


@mcp.tool()
def approve_gate(
    play_id: Annotated[str, Field(description="Workflow ID.")],
    gate_code: Annotated[
        str,
        Field(description="Gate code to decide ('P1.3', 'P1.6_PM', 'P1.6_ARCH', 'P1.9', or 'P1.CB')."),
    ],
    approver_name: Annotated[str, Field(description="Named human approver (e.g. 'Maya Chen, Product Lead').")],
    decision: Annotated[str, Field(description="'APPROVED' or 'REJECTED'.")],
    notes: Annotated[str, Field(description="Optional approval/rejection rationale.")] = "",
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
    agent_name: Annotated[str, Field(description="Agent name (e.g. 'Spec Writer', 'Offer Modeler').")],
    shadow_score: Annotated[float, Field(description="Rubric score in [0.0, 100.0].")],
    human_baseline_match: Annotated[float, Field(description="Human agreement percentage in [0.0, 100.0].")],
    stage: Annotated[str, Field(description="SDLC stage key (default '05_BUILD').")] = "05_BUILD",
    rework_required: Annotated[bool, Field(description="Whether human rework was required.")] = False,
    policy_violation: Annotated[bool, Field(description="Whether a Model Armor or policy violation occurred.")] = False,
    exec_approver: Annotated[str, Field(description="Named executive approver required for ASSIST -> ACT.")] = "",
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
    play_id: Annotated[str, Field(description="Workflow ID.")],
    mode: Annotated[str, Field(description="'VERIFY_FAIL' (2-retry circuit breaker) or 'P0_HOTFIX' (emergency fast-track).")],
    reason: Annotated[str, Field(description="Plain-English failure or Guardrail Watch breach reason.")],
    spawn_child_workflow: Annotated[bool, Field(description="If true on P0_HOTFIX, mints a linked child WF-* row.")] = False,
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
    title: Annotated[
        str,
        Field(
            description=(
                "Required business initiative title (e.g. 'SimpleTelecom Q1 $30 Fiber + 5G Loyalty Auto-Pay Promo')."
            )
        ),
    ],
    originator_name: Annotated[
        str,
        Field(
            description=(
                "Required stakeholder name originating the workflow (e.g. 'Maya Chen'). "
                "If the user did not state their name, ask them before calling."
            )
        ),
    ],
    originator_role: Annotated[
        str,
        Field(description="Stakeholder role (defaults to 'Product Manager')."),
    ] = "Product Manager",
    actor_surface: Annotated[
        str,
        Field(description="Originating surface (defaults to 'GEMINI_ENTERPRISE')."),
    ] = "GEMINI_ENTERPRISE",
    track: Annotated[
        str,
        Field(description="Risk-sized delivery track: 'FAST' (0 pauses), 'STANDARD' (default, 1 pause), or 'DEEP' (3 pauses)."),
    ] = "STANDARD",
    intake_id: Annotated[
        str,
        Field(description="Optional intake ticket ID (auto-generated as INT-WF-* if omitted)."),
    ] = "",
    promo_discount_usd: Annotated[
        float,
        Field(description="Total monthly Fiber + 5G Auto-Pay bundle discount in USD (defaults to 25.0; e.g. 30.0 for -$30/mo)."),
    ] = 25.0,
    promo_term_months: Annotated[
        int,
        Field(description="Promotional price-lock duration in months (defaults to 24; e.g. 18 for 18 months)."),
    ] = 24,
    parent_play_id: Annotated[
        str,
        Field(description="Optional parent workflow ID when spawning a linked child workflow."),
    ] = "",
    play_id: Annotated[
        str,
        Field(description="Leave empty so the server mints a unique sequential WF-YYYYMMDD-NNN ID."),
    ] = "",
) -> dict[str, Any]:
    """Originate a new persistent Buyflow workflow (only `title` and `originator_name` are required; auto-seeds Stage 01 SimpleTelecom research docs `q4_funnel_dropoff`, `autopay_commercial_brief`, `buyflow_a11y_ux_audit` and track gates, and streams live to Control Tower). When asked to also draft the PRD, follow with `get_latest_artifact` x3 -> `publish_artifact(stage='02_DEFINE', artifact_type='prd')` -> `request_gate_approval(gate_code='P1.3', blast_radius='MEDIUM')`."""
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
    status_filter: Annotated[
        str,
        Field(description="Optional status filter ('ACTIVE', 'PAUSED_GATE', 'HALTED_GATE', 'COMPLETED', or '' for all)."),
    ] = "",
    limit: Annotated[
        int,
        Field(description="Maximum rows to return newest-first (1..200, default 25)."),
    ] = 25,
) -> dict[str, Any]:
    """List persistent workflow instances ordered newest-first (use to look up the latest WF-* ID when a user says 'our latest workflow')."""
    return tools.list_workflow_instances(
        status_filter=status_filter,
        limit=limit,
    )


@mcp.tool()
def update_stage_config(
    play_id: Annotated[str, Field(description="Workflow ID.")],
    stage: Annotated[str, Field(description="Stage key or name (e.g. '02_DEFINE', '05_BUILD', '08_COMMERCIALIZE').")],
    actor_name: Annotated[str, Field(description="Stakeholder updating the stage.")],
    actor_role: Annotated[str, Field(description="Stakeholder role.")] = "Governance Steward",
    actor_surface: Annotated[str, Field(description="'GEMINI_ENTERPRISE', 'ANTIGRAVITY', or 'CONTROL_TOWER'.")] = "CONTROL_TOWER",
    config_updates: Annotated[dict[str, Any] | None, Field(description="Key-value stage parameters to merge.")] = None,
    status_override: Annotated[str, Field(description="Optional stage status ('IN_PROGRESS', 'COMPLETED', etc.).")] = "",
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
