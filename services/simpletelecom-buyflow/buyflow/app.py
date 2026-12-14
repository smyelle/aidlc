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

from buyflow.config import (
    load_settings,
    resolve_gcp_credentials,
    validate_safe_identifier,
)
from buyflow.iap_auth import evaluate_request_iap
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
  promo_discount_usd: float | None = Field(default=None, ge=0.0, le=100.0)
  promo_term_months: int | None = Field(default=None, ge=1, le=60)


class CheckoutRequest(BaseModel):
  """Request payload for submitting a synthetic SimpleTelecom checkout order."""

  customer_name: str = Field(..., min_length=2, max_length=100)
  customer_email: str = Field(..., min_length=5, max_length=150)
  plan_id: str = Field(..., min_length=1, max_length=64)
  bundle_mobile: bool = False
  autopay_enabled: bool = False
  play_id: str = Field(default="P1-BUYFLOW-001", min_length=1, max_length=64)
  promo_discount_usd: float | None = Field(default=None, ge=0.0, le=100.0)
  promo_term_months: int | None = Field(default=None, ge=1, le=60)

  @field_validator("customer_email")
  @classmethod
  def check_customer_email(cls, value: str) -> str:
    return _validate_email_strict(value)


_RELEASE_CACHE_LOCK = threading.Lock()
_RELEASE_CACHE: dict[str, tuple[float, dict[str, Any]]] = {}
_RELEASE_CACHE_TTL_SECONDS = 5.0


def _decode_firestore_val(val_obj: dict[str, Any]) -> Any:
  """Decode a single Firestore REST v1 Value union object into native Python."""
  if "stringValue" in val_obj:
    return val_obj["stringValue"]
  if "integerValue" in val_obj:
    return int(val_obj["integerValue"])
  if "doubleValue" in val_obj:
    return float(val_obj["doubleValue"])
  if "booleanValue" in val_obj:
    return bool(val_obj["booleanValue"])
  if "nullValue" in val_obj:
    return None
  if "mapValue" in val_obj:
    fields = val_obj["mapValue"].get("fields", {})
    return {k: _decode_firestore_val(v) for k, v in fields.items()}
  if "arrayValue" in val_obj:
    vals = val_obj["arrayValue"].get("values", [])
    return [_decode_firestore_val(v) for v in vals]
  return None


def _fetch_firestore_doc_rest(
    project_id: str, collection_name: str, doc_id: str
) -> dict[str, Any] | None:
  """Read a single Firestore document over HTTPS REST using ADC (zero gRPC bloat)."""
  import google.auth  # pylint: disable=import-outside-toplevel
  import google.auth.transport.requests  # pylint: disable=import-outside-toplevel
  import httpx  # pylint: disable=import-outside-toplevel

  creds = resolve_gcp_credentials(project_id)
  if creds is None:
    creds, _ = google.auth.default(
        scopes=["https://www.googleapis.com/auth/cloud-platform"]
    )
    creds.refresh(google.auth.transport.requests.Request())
  url = (
      f"https://firestore.googleapis.com/v1/projects/{project_id}/"
      f"databases/(default)/documents/{collection_name}/{doc_id}"
  )
  with httpx.Client(timeout=4.0) as client:
    resp = client.get(url, headers={"Authorization": f"Bearer {creds.token}"})
    if resp.status_code == 404:
      return None
    resp.raise_for_status()
    raw = resp.json()
  fields = raw.get("fields", {})
  return {k: _decode_firestore_val(v) for k, v in fields.items()}


def resolve_release_context(
    *, project_id: str, requested_play_id: str = "", offline: bool = False
) -> dict[str, Any]:
  """Resolve governed promo parameters from ?play_id= canary or active_release."""
  safe_play = ""
  if requested_play_id and requested_play_id.strip():
    safe_play = validate_safe_identifier(requested_play_id.strip(), "play_id")

  baseline = {
      "play_id": safe_play or "P1-BUYFLOW-001",
      "title": "SimpleTelecom Internet + Mobile Bundle Auto-Pay Promo",
      "track": "STANDARD",
      "promo_discount_usd": 25.0,
      "promo_term_months": 24,
      "canary_pct": 100,
      "change_ticket_id": "CHG-2026-4100",
      "release_status": "CANARY_PREVIEW" if safe_play else "LIVE",
      "canary_preview": bool(safe_play),
      "mode": "offline" if offline else "live",
  }
  if offline:
    return baseline

  cache_key = f"{project_id}::{safe_play or '__ACTIVE__'}"
  now_mono = time.monotonic()
  with _RELEASE_CACHE_LOCK:
    cached = _RELEASE_CACHE.get(cache_key)
    if cached and (now_mono - cached[0]) < _RELEASE_CACHE_TTL_SECONDS:
      return dict(cached[1])

  resolved = dict(baseline)
  try:
    if safe_play:
      pdoc = _fetch_firestore_doc_rest(project_id, "plays", safe_play)
      if pdoc:
        stages = pdoc.get("stages") or {}
        def_cfg = (stages.get("02_DEFINE") or {}).get("config") or {}
        rel_cfg = (stages.get("07_RELEASE") or {}).get("config") or {}
        resolved.update(
            {
                "play_id": safe_play,
                "title": str(pdoc.get("title") or baseline["title"]),
                "track": str(pdoc.get("track") or "STANDARD"),
                "promo_discount_usd": float(
                    def_cfg.get("promo_discount_usd", 25.0)
                ),
                "promo_term_months": int(def_cfg.get("promo_term_months", 24)),
                "canary_pct": int(rel_cfg.get("canary_pct", 100)),
                "change_ticket_id": str(
                    rel_cfg.get("change_ticket_id") or "CANARY"
                ),
                "release_status": str(
                    rel_cfg.get("release_status") or "CANARY_PREVIEW"
                ),
                "canary_preview": True,
            }
        )
    else:
      rel = _fetch_firestore_doc_rest(
          project_id, "runtime_config", "active_release"
      )
      if rel and rel.get("active_play_id"):
        resolved.update(
            {
                "play_id": str(rel["active_play_id"]),
                "title": str(rel.get("title") or baseline["title"]),
                "track": str(rel.get("track") or "STANDARD"),
                "promo_discount_usd": float(
                    rel.get("promo_discount_usd", 25.0)
                ),
                "promo_term_months": int(rel.get("promo_term_months", 24)),
                "canary_pct": int(rel.get("canary_pct", 100)),
                "change_ticket_id": str(
                    rel.get("change_ticket_id") or "CHG-2026-4100"
                ),
                "release_status": str(rel.get("release_status") or "LIVE"),
                "canary_preview": False,
            }
        )
  except Exception as exc:  # pylint: disable=broad-exception-caught
    logger.warning("Release context fallback used for %r: %s", safe_play, exc)

  with _RELEASE_CACHE_LOCK:
    _RELEASE_CACHE[cache_key] = (now_mono, dict(resolved))
  return resolved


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
  # Cloud Run Direct IAP (--iap --no-allow-unauthenticated) + signed ES256
  # X-Goog-IAP-JWT-Assertion verification enforce defense-in-depth auth.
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

  def _apply_buyflow_security_headers(response: Any, path: str) -> Any:
    response.headers["Content-Security-Policy"] = STRICT_CSP
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["Permissions-Policy"] = (
        "camera=(), microphone=(), geolocation=()"
    )
    if path.startswith("/api/"):
      response.headers["Cache-Control"] = "no-store"
    return response

  @app.middleware("http")
  async def add_security_headers(request: Request, call_next: Any) -> Any:
    try:
      iap_ctx = evaluate_request_iap(request)
      request.state.iap_auth = iap_ctx
    except PermissionError as exc:
      denied = JSONResponse(
          status_code=401,
          content={"detail": str(exc), "iap_required": True},
      )
      return _apply_buyflow_security_headers(denied, request.url.path)

    response = await call_next(request)
    return _apply_buyflow_security_headers(response, request.url.path)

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

  @app.get("/api/auth/me")
  async def get_auth_me(request: Request) -> dict[str, Any]:
    iap_ctx = getattr(request.state, "iap_auth", None)
    if iap_ctx is not None:
      return iap_ctx.to_dict()
    return evaluate_request_iap(request).to_dict()

  @app.get("/api/plans")
  async def get_plans() -> dict[str, Any]:
    settings = load_settings()
    return get_catalog(version=settings.buyflow_version)

  @app.get("/api/release-context")
  async def get_release_context(
      request: Request, play_id: str = ""
  ) -> dict[str, Any]:
    settings = load_settings()
    offline = _is_request_offline(request, settings.offline_default)
    iap_ctx = getattr(request.state, "iap_auth", None)
    try:
      ctx = await asyncio.to_thread(
          resolve_release_context,
          project_id=settings.project_id,
          requested_play_id=play_id,
          offline=offline,
      )
      res = dict(ctx)
      res["iap_verified"] = bool(iap_ctx and iap_ctx.iap_verified)
      res["iap_email"] = str(iap_ctx.email if iap_ctx else "")
      return res
    except ValueError as exc:
      raise HTTPException(status_code=400, detail=str(exc)) from exc

  @app.post("/api/quote")
  async def post_quote(payload: QuoteRequest) -> dict[str, Any]:
    settings = load_settings()
    try:
      return calculate_quote(
          plan_id=payload.plan_id,
          bundle_mobile=payload.bundle_mobile,
          autopay_enabled=payload.autopay_enabled,
          version=settings.buyflow_version,
          promo_discount_usd=payload.promo_discount_usd,
          promo_term_months=payload.promo_term_months,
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
          promo_discount_usd=payload.promo_discount_usd,
          promo_term_months=payload.promo_term_months,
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
