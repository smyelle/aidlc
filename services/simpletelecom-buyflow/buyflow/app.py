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

"""FastAPI application for SimpleTelecom Buyflow checkout microservice."""

from __future__ import annotations

import asyncio
import logging
import re
import secrets
import threading
import time
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, field_validator

from buyflow.config import load_settings, validate_safe_identifier
from buyflow.pricing import calculate_quote, get_catalog
from buyflow.telemetry import TelemetryStore, mask_email

logger = logging.getLogger(__name__)

STATIC_DIR = Path(__file__).resolve().parent / "static"

STRICT_CSP = (
    "default-src 'self'; "
    "script-src 'self'; "
    "style-src 'self'; "
    "img-src 'self' data:; "
    "connect-src 'self'; "
    "font-src 'self'; "
    "frame-ancestors 'none'; "
    "base-uri 'self'; "
    "form-action 'self'"
)

_LOCAL_EMAIL_RE = re.compile(r"^[A-Za-z0-9._%+-]+$")
_DOMAIN_LABEL_RE = re.compile(r"^[A-Za-z0-9](?:[A-Za-z0-9-]*[A-Za-z0-9])?$")
_TLD_RE = re.compile(r"^[A-Za-z]{2,}$")
_CONTROL_CHAR_RE = re.compile(r"[\x00-\x1f\x7f]")


def _validate_email_strict(raw_email: str) -> str:
  """Validate email format rejecting consecutive dots, edge dots, whitespace, and control chars."""
  if not isinstance(raw_email, str) or _CONTROL_CHAR_RE.search(raw_email):
    raise ValueError(
        "Please provide a valid email address (e.g., alex@simpletelecom.com)."
    )
  email = raw_email.strip()
  if not email or len(email) > 150 or any(ch.isspace() for ch in email):
    raise ValueError(
        "Please provide a valid email address (e.g., alex@simpletelecom.com)."
    )
  parts = email.split("@")
  if len(parts) != 2:
    raise ValueError(
        "Please provide a valid email address (e.g., alex@simpletelecom.com)."
    )
  local, domain = parts
  if (
      not local
      or len(local) > 64
      or local.startswith(".")
      or local.endswith(".")
      or ".." in local
      or not _LOCAL_EMAIL_RE.match(local)
  ):
    raise ValueError(
        "Please provide a valid email address (e.g., alex@simpletelecom.com)."
    )
  if (
      not domain
      or len(domain) > 253
      or domain.startswith(".")
      or domain.endswith(".")
      or ".." in domain
  ):
    raise ValueError(
        "Please provide a valid email address (e.g., alex@simpletelecom.com)."
    )
  labels = domain.split(".")
  if len(labels) < 2 or not _TLD_RE.match(labels[-1]):
    raise ValueError(
        "Please provide a valid email address (e.g., alex@simpletelecom.com)."
    )
  for label in labels:
    if not label or len(label) > 63 or not _DOMAIN_LABEL_RE.match(label):
      raise ValueError(
          "Please provide a valid email address (e.g., alex@simpletelecom.com)."
      )
  return email


class QuoteRequest(BaseModel):
  """Request payload for deterministic checkout pricing quote."""

  plan_id: str = Field(..., min_length=1, max_length=64)
  bundle_mobile: bool = False
  autopay_enabled: bool = False


class CheckoutRequest(BaseModel):
  """Request payload for submitting a synthetic SimpleTelecom checkout order."""

  customer_name: str = Field(..., min_length=2, max_length=100)
  customer_email: str = Field(..., min_length=5, max_length=150)
  plan_id: str = Field(..., min_length=1, max_length=64)
  bundle_mobile: bool = False
  autopay_enabled: bool = False
  play_id: str = Field(default="P1-BUYFLOW-001", min_length=1, max_length=64)

  @field_validator("customer_email")
  @classmethod
  def check_customer_email(cls, value: str) -> str:
    return _validate_email_strict(value)


class ToggleVerifyFailureRequest(BaseModel):
  """Request payload to toggle simulated Verify->Build failure mode."""

  enabled: bool


def _is_request_offline(request: Request, default_offline: bool) -> bool:
  header_val = request.headers.get("X-Aidlc-Offline", "").strip().lower()
  query_val = request.query_params.get("offline", "").strip().lower()
  if header_val in {"1", "true", "yes"} or query_val in {"1", "true", "yes"}:
    return True
  return default_offline


def _validate_checkout_fields(payload: CheckoutRequest) -> tuple[str, str, str]:
  name = payload.customer_name.strip()
  if len(name) < 2 or _CONTROL_CHAR_RE.search(name):
    raise HTTPException(
        status_code=400,
        detail="Customer name must be at least 2 printable characters.",
    )
  try:
    email = _validate_email_strict(payload.customer_email)
  except ValueError as exc:
    raise HTTPException(status_code=422, detail=str(exc)) from exc
  try:
    play_id = validate_safe_identifier(payload.play_id, "play_id")
  except ValueError as exc:
    raise HTTPException(status_code=400, detail=str(exc)) from exc
  return name, email, play_id


def create_app(telemetry_store: TelemetryStore | None = None) -> FastAPI:
  """Create and configure the SimpleTelecom Buyflow FastAPI application."""
  # TODO(security): Cloud Run IAM (--no-allow-unauthenticated) enforces
  # authentication at the ingress boundary; local interactive demos connect via
  # gcloud run services proxy over 127.0.0.1.
  app = FastAPI(
      title="SimpleTelecom Buyflow",
      version="2.0.0",
      docs_url=None,
      redoc_url=None,
      openapi_url=None,
  )

  store = telemetry_store or TelemetryStore()
  verify_lock = threading.Lock()
  verify_state: dict[str, bool | None] = {"runtime_override": None}

  app.state.telemetry_store = store
  app.state.verify_state = verify_state

  def _effective_verify_fail() -> tuple[bool, bool, bool | None]:
    settings = load_settings()
    with verify_lock:
      override = verify_state["runtime_override"]
    effective = override if override is not None else settings.force_verify_fail_env
    return effective, settings.force_verify_fail_env, override

  @app.middleware("http")
  async def add_security_headers(request: Request, call_next: Any) -> Any:
    response = await call_next(request)
    response.headers["Content-Security-Policy"] = STRICT_CSP
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["Permissions-Policy"] = (
        "camera=(), microphone=(), geolocation=()"
    )
    if request.url.path.startswith("/api/"):
      response.headers["Cache-Control"] = "no-store"
    return response

  app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

  @app.get("/", include_in_schema=False)
  async def serve_checkout_ui() -> FileResponse:
    return FileResponse(
        path=str(STATIC_DIR / "index.html"),
        media_type="text/html; charset=utf-8",
    )

  @app.get("/favicon.ico", include_in_schema=False)
  async def serve_favicon() -> FileResponse:
    return FileResponse(
        path=str(STATIC_DIR / "favicon.svg"),
        media_type="image/svg+xml",
    )

  @app.get("/health")
  @app.get("/healthz")
  async def healthz() -> dict[str, Any]:
    settings = load_settings()
    verify_fail, _, _ = _effective_verify_fail()
    return {
        "status": "ok",
        "service": "simpletelecom-buyflow",
        "version": settings.buyflow_version,
        "verify_fail_mode": verify_fail,
    }

  @app.get("/api/plans")
  async def get_plans() -> dict[str, Any]:
    settings = load_settings()
    return get_catalog(version=settings.buyflow_version)

  @app.post("/api/quote")
  async def post_quote(payload: QuoteRequest) -> dict[str, Any]:
    settings = load_settings()
    try:
      return calculate_quote(
          plan_id=payload.plan_id,
          bundle_mobile=payload.bundle_mobile,
          autopay_enabled=payload.autopay_enabled,
          version=settings.buyflow_version,
      )
    except ValueError as exc:
      raise HTTPException(status_code=400, detail=str(exc)) from exc

  @app.post("/api/checkout")
  async def post_checkout(
      payload: CheckoutRequest, request: Request
  ) -> dict[str, Any]:
    started = time.perf_counter()
    settings = load_settings()
    customer_name, customer_email, play_id = _validate_checkout_fields(payload)

    try:
      quote = calculate_quote(
          plan_id=payload.plan_id,
          bundle_mobile=payload.bundle_mobile,
          autopay_enabled=payload.autopay_enabled,
          version=settings.buyflow_version,
      )
    except ValueError as exc:
      raise HTTPException(status_code=400, detail=str(exc)) from exc

    order_id = f"ST-{secrets.token_hex(4).upper()}"
    latency_ms = max(1, int((time.perf_counter() - started) * 1000))
    offline = _is_request_offline(request, settings.offline_default)

    try:
      emission = await asyncio.to_thread(
          store.emit_conversion,
          settings=settings,
          play_id=play_id,
          order_id=order_id,
          quote=quote,
          customer_email=customer_email,
          latency_ms=latency_ms,
          offline=offline,
      )
    except Exception as exc:  # pylint: disable=broad-exception-caught
      logger.exception("Conversion telemetry emission failed for %s", order_id)
      raise HTTPException(
          status_code=500,
          detail="Order processing encountered a telemetry persistence error.",
      ) from exc

    return {
        "status": "CONFIRMED",
        "order_id": order_id,
        "play_id": play_id,
        "version": settings.buyflow_version,
        "customer_name": customer_name,
        "customer_email_masked": mask_email(customer_email),
        "quote": quote,
        "telemetry_emitted": emission["telemetry_emitted"],
        "telemetry_event_id": emission["telemetry_event_id"],
        "telemetry_mode": emission["mode"],
    }

  @app.get("/api/telemetry")
  async def get_telemetry(request: Request, limit: int = 25) -> dict[str, Any]:
    settings = load_settings()
    offline = _is_request_offline(request, settings.offline_default)
    return await asyncio.to_thread(
        store.get_telemetry_summary,
        settings=settings,
        offline=offline,
        limit=limit,
    )

  @app.get("/api/verify/status")
  async def get_verify_status() -> dict[str, Any]:
    settings = load_settings()
    verify_fail, env_forced, runtime_override = _effective_verify_fail()
    return {
        "verify_fail_mode": verify_fail,
        "env_forced": env_forced,
        "runtime_override": runtime_override,
        "version": settings.buyflow_version,
    }

  @app.post("/api/verify/toggle-failure")
  async def post_toggle_verify_failure(
      payload: ToggleVerifyFailureRequest,
  ) -> dict[str, Any]:
    settings = load_settings()
    with verify_lock:
      verify_state["runtime_override"] = bool(payload.enabled)
    verify_fail, env_forced, runtime_override = _effective_verify_fail()
    return {
        "verify_fail_mode": verify_fail,
        "env_forced": env_forced,
        "runtime_override": runtime_override,
        "version": settings.buyflow_version,
    }

  @app.get("/api/verify/check")
  async def get_verify_check() -> JSONResponse:
    settings = load_settings()
    verify_fail, _, _ = _effective_verify_fail()
    if verify_fail:
      return JSONResponse(
          status_code=503,
          content={
              "status": "VERIFY_FAIL",
              "reason": "Simulated promo calculation regression",
              "version": settings.buyflow_version,
          },
      )
    return JSONResponse(
        status_code=200,
        content={
            "status": "VERIFY_PASS",
            "version": settings.buyflow_version,
        },
    )

  return app


app = create_app()
