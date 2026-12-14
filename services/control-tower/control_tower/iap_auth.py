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

"""Identity-Aware Proxy (IAP) signed header JWT verification for Stage 00 Control Tower."""

from __future__ import annotations

from dataclasses import dataclass
import logging
import os
from typing import Any

from fastapi import Request
from google.auth.transport import requests as google_requests
from google.oauth2 import id_token

logger = logging.getLogger(__name__)

IAP_ISSUER = "https://cloud.google.com/iap"
IAP_CERTS_URL = "https://www.gstatic.com/iap/verify/public_key"
DEFAULT_CONTROL_TOWER_AUDIENCE = (
    "/projects/1076501109559/locations/us-central1/services/control-tower"
)


@dataclass(frozen=True)
class IAPAuthResult:
    """Resolved IAP authentication context for an incoming HTTP request."""

    iap_enabled: bool
    iap_enforced: bool
    iap_verified: bool
    email: str
    sub: str
    expected_audience: str
    auth_mode: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "iap_enabled": self.iap_enabled,
            "iap_enforced": self.iap_enforced,
            "iap_verified": self.iap_verified,
            "email": self.email,
            "sub": self.sub,
            "expected_audience": self.expected_audience,
            "auth_mode": self.auth_mode,
        }


def strip_iap_prefix(raw_value: str) -> str:
    """Strip Google IAP identity source prefix such as 'accounts.google.com:'."""
    cleaned = (raw_value or "").strip()
    if ":" in cleaned:
        prefix, remainder = cleaned.split(":", 1)
        if prefix.endswith("google.com") or prefix in ("securetoken.google.com", "iap"):
            return remainder.strip()
    return cleaned


def is_iap_enforced() -> bool:
    """Return True when strict cryptographic X-Goog-IAP-JWT-Assertion verification is enabled."""
    raw = os.getenv("IAP_ENFORCE_JWT", "false").strip().lower()
    return raw in ("1", "true", "yes", "on")


def get_expected_iap_audience() -> str:
    """Return the expected Cloud Run IAP JWT audience claim."""
    return (
        os.getenv("IAP_EXPECTED_AUDIENCE", DEFAULT_CONTROL_TOWER_AUDIENCE).strip()
        or DEFAULT_CONTROL_TOWER_AUDIENCE
    )


def verify_iap_jwt(
    token: str,
    expected_audience: str,
    *,
    certs_url: str = IAP_CERTS_URL,
) -> dict[str, Any]:
    """Cryptographically verify an ES256 X-Goog-IAP-JWT-Assertion header token."""
    raw_tok = (token or "").strip()
    if not raw_tok:
        raise ValueError("Empty X-Goog-IAP-JWT-Assertion token")
    claims = id_token.verify_token(
        raw_tok,
        google_requests.Request(),
        audience=expected_audience,
        certs_url=certs_url,
    )
    if claims.get("iss") != IAP_ISSUER:
        raise ValueError(f"Unexpected IAP JWT issuer: {claims.get('iss')!r}")
    return dict(claims)


def _is_internal_container_probe(request: Request) -> bool:
    """Allow internal Cloud Run container startup/liveness probes on loopback without X-Forwarded-For."""
    if request.url.path not in ("/health", "/healthz"):
        return False
    if request.headers.get("x-forwarded-for"):
        return False
    client_host = request.client.host if request.client else ""
    return client_host in ("127.0.0.1", "::1")


def evaluate_request_iap(request: Request) -> IAPAuthResult:
    """Evaluate and enforce IAP authentication for an incoming FastAPI request.

    Raises PermissionError if IAP_ENFORCE_JWT=true and the request lacks a valid
    cryptographically signed X-Goog-IAP-JWT-Assertion token, or if a malformed
    JWT assertion is supplied.
    """
    enforced = is_iap_enforced()
    expected_aud = get_expected_iap_audience()
    on_cloud_run = bool(os.getenv("K_SERVICE", "").strip())
    iap_enabled = enforced or on_cloud_run

    jwt_assertion = request.headers.get("x-goog-iap-jwt-assertion", "").strip()
    raw_email_hdr = (
        request.headers.get("x-goog-authenticated-user-email", "").strip()
        or (os.getenv("AIDLC_SIMULATED_IAP_EMAIL", "").strip() if not enforced and not on_cloud_run else "")
    )
    raw_sub_hdr = request.headers.get("x-goog-authenticated-user-id", "").strip()

    if jwt_assertion:
        try:
            claims = verify_iap_jwt(jwt_assertion, expected_aud)
        except Exception as exc:
            logger.warning("Rejected invalid X-Goog-IAP-JWT-Assertion: %s", exc)
            raise PermissionError("Invalid X-Goog-IAP-JWT-Assertion signature or claims") from exc

        email = str(claims.get("email") or strip_iap_prefix(raw_email_hdr) or "").strip()
        sub = str(claims.get("sub") or strip_iap_prefix(raw_sub_hdr) or "").strip()
        return IAPAuthResult(
            iap_enabled=True,
            iap_enforced=enforced,
            iap_verified=True,
            email=email,
            sub=sub,
            expected_audience=expected_aud,
            auth_mode="iap_jwt",
        )

    if enforced:
        if _is_internal_container_probe(request):
            return IAPAuthResult(
                iap_enabled=True,
                iap_enforced=True,
                iap_verified=False,
                email="",
                sub="internal-probe",
                expected_audience=expected_aud,
                auth_mode="internal_probe",
            )
        raise PermissionError(
            "Missing required X-Goog-IAP-JWT-Assertion header for IAP-protected service"
        )

    if raw_email_hdr:
        return IAPAuthResult(
            iap_enabled=iap_enabled,
            iap_enforced=False,
            iap_verified=False,
            email=strip_iap_prefix(raw_email_hdr),
            sub=strip_iap_prefix(raw_sub_hdr),
            expected_audience=expected_aud,
            auth_mode="iap_header_dev",
        )

    return IAPAuthResult(
        iap_enabled=iap_enabled,
        iap_enforced=False,
        iap_verified=False,
        email="",
        sub="",
        expected_audience=expected_aud,
        auth_mode="local_dev",
    )
