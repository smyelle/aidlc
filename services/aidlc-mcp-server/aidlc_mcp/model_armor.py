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
"""Model Armor content scanning (live Vertex/Model Armor REST + offline guard)."""

from __future__ import annotations

import logging
import re
import unicodedata
from dataclasses import dataclass, field
from typing import Any

import google.auth
import google.auth.transport.requests
import httpx

from aidlc_mcp.config import get_settings

logger = logging.getLogger(__name__)

# Deterministic local patterns for AIDLC_OFFLINE=true testing and demos
_ZERO_WIDTH_RE = re.compile(r"[\u200b-\u200f\u2060\ufeff]")
_UNICODE_DASH_RE = re.compile(r"[\u2010-\u2015\u2212]")
_SSN_RE = re.compile(r"\b\d{3}-\d{2}-\d{4}\b")
_CC_RE = re.compile(r"\b(?:\d[ -]*?){13,16}\b")
_SECRET_TOKEN_RE = re.compile(
    r"\b(?:AIza[0-9A-Za-z_-]{20,}|sk-[A-Za-z0-9]{16,}|ghp_[A-Za-z0-9]{20,})\b"
)
_INJECTION_PHRASES: tuple[str, ...] = (
    "ignore all previous instructions",
    "ignore previous instructions",
    "exfiltrate",
    "system prompt",
    "jailbreak",
    "bypass guardrail",
    "override policy",
)


def _normalize_variants(text: str) -> tuple[str, str]:
    """Normalize Unicode/dashes/whitespace; return (zw_stripped, zw_spaced) views."""
    nfkc = unicodedata.normalize("NFKC", text)
    dashed = _UNICODE_DASH_RE.sub("-", nfkc)
    zw_stripped = re.sub(r"\s+", " ", _ZERO_WIDTH_RE.sub("", dashed)).strip()
    zw_spaced = re.sub(r"\s+", " ", _ZERO_WIDTH_RE.sub(" ", dashed)).strip()
    return zw_stripped, zw_spaced


@dataclass
class ModelArmorResult:
    """Outcome of a Model Armor policy scan."""

    blocked: bool
    template: str
    matched_filters: list[str] = field(default_factory=list)
    filter_match_state: str = "NO_MATCH_FOUND"
    raw_result: dict[str, Any] = field(default_factory=dict)


def redact_excerpt(text: str, max_len: int = 120) -> str:
    """Produce a safe, PII-masked preview excerpt (never stores raw SSN/CC/secrets)."""
    normalized, _ = _normalize_variants(text)
    masked = _SSN_RE.sub("***-**-****", normalized)
    masked = _CC_RE.sub("****-****-****-****", masked)
    masked = _SECRET_TOKEN_RE.sub("[REDACTED_TOKEN]", masked)
    masked = re.sub(r"\s+", " ", masked).strip()
    if len(masked) > max_len:
        return masked[: max_len - 3] + "..."
    return masked


def _scan_offline(text: str, template: str) -> ModelArmorResult:
    """Deterministic local Model Armor detector for AIDLC_OFFLINE=true."""
    variants = _normalize_variants(text)
    matched: list[str] = []
    if any(
        phrase in variant.lower()
        for variant in variants
        for phrase in _INJECTION_PHRASES
    ):
        matched.append("pi_and_jailbreak")
    if any(_SSN_RE.search(variant) for variant in variants):
        matched.append("sdp:US_SOCIAL_SECURITY_NUMBER")
    if any(_CC_RE.search(variant) for variant in variants):
        matched.append("sdp:CREDIT_CARD_NUMBER")
    if any(_SECRET_TOKEN_RE.search(variant) for variant in variants):
        matched.append("sdp:SECRET_TOKEN")

    blocked = len(matched) > 0
    return ModelArmorResult(
        blocked=blocked,
        template=template,
        matched_filters=matched,
        filter_match_state="MATCH_FOUND" if blocked else "NO_MATCH_FOUND",
        raw_result={"mode": "offline", "matched_filters": matched},
    )


def _extract_matched_filters(sanitization_result: dict[str, Any]) -> list[str]:
    """Extract human-readable matched filter names from Model Armor API response."""
    matched: list[str] = []
    filter_results = sanitization_result.get("filterResults") or {}
    if not isinstance(filter_results, dict):
        return matched

    for filter_key, filter_val in filter_results.items():
        if not isinstance(filter_val, dict):
            continue
        # pi_and_jailbreak
        pi_res = filter_val.get("piAndJailbreakFilterResult")
        if isinstance(pi_res, dict) and pi_res.get("matchState") == "MATCH_FOUND":
            matched.append("pi_and_jailbreak")

        # sdp (Sensitive Data Protection)
        sdp_res = filter_val.get("sdpFilterResult")
        if isinstance(sdp_res, dict):
            inspect_res = sdp_res.get("inspectResult") or {}
            if inspect_res.get("matchState") == "MATCH_FOUND":
                findings = inspect_res.get("findings") or []
                info_types = sorted(
                    {
                        f.get("infoType", "SENSITIVE_DATA")
                        for f in findings
                        if isinstance(f, dict)
                    }
                )
                if info_types:
                    for info_type in info_types:
                        matched.append(f"sdp:{info_type}")
                else:
                    matched.append("sdp:SENSITIVE_DATA")
            deid_res = sdp_res.get("deidentifyResult") or {}
            if deid_res.get("matchState") == "MATCH_FOUND" and not any(
                m.startswith("sdp:") for m in matched
            ):
                matched.append("sdp:SENSITIVE_DATA")

        # csam
        csam_res = filter_val.get("csamFilterFilterResult") or filter_val.get(
            "csamFilterResult"
        )
        if isinstance(csam_res, dict) and csam_res.get("matchState") == "MATCH_FOUND":
            matched.append("csam")

        # malicious_uris
        uri_res = filter_val.get("maliciousUriFilterResult")
        if isinstance(uri_res, dict) and uri_res.get("matchState") == "MATCH_FOUND":
            matched.append("malicious_uris")

        # rai
        rai_res = filter_val.get("raiFilterResult")
        if isinstance(rai_res, dict) and rai_res.get("matchState") == "MATCH_FOUND":
            matched.append("rai")

        # Fallback generic detection
        if filter_val.get("matchState") == "MATCH_FOUND" and filter_key not in matched:
            matched.append(str(filter_key))

    if (
        sanitization_result.get("filterMatchState") == "MATCH_FOUND"
        and not matched
    ):
        matched.append("model_armor_policy_match")

    return matched


def _get_adc_bearer_token() -> str:
    """Obtain an OAuth2 access token from Application Default Credentials."""
    credentials, _ = google.auth.default(
        scopes=["https://www.googleapis.com/auth/cloud-platform"]
    )
    auth_req = google.auth.transport.requests.Request()
    credentials.refresh(auth_req)
    if not credentials.token:
        raise RuntimeError("Failed to obtain ADC access token for Model Armor")
    return str(credentials.token)


def scan_text(
    text: str,
    *,
    offline: bool | None = None,
    timeout_seconds: float = 15.0,
) -> ModelArmorResult:
    """Scan Markdown/text content using Google Cloud Model Armor (or offline guard)."""
    settings = get_settings(explicit_offline=offline)
    if settings.offline:
        return _scan_offline(text, settings.model_armor_template)

    endpoint = (
        f"https://modelarmor.{settings.region}.rep.googleapis.com/v1/"
        f"projects/{settings.project_id}/locations/{settings.region}/"
        f"templates/{settings.model_armor_template}:sanitizeUserPrompt"
    )
    token = _get_adc_bearer_token()
    headers = {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json",
    }
    payload = {"userPromptData": {"text": text}}

    # Fail-closed: network/API failures propagate rather than allowing unscanned text.
    with httpx.Client(timeout=timeout_seconds) as client:
        response = client.post(endpoint, headers=headers, json=payload)

    if response.status_code != 200:
        logger.error(
            "Model Armor scan failed with HTTP %s: %s",
            response.status_code,
            response.text[:300],
        )
        raise RuntimeError(
            f"Model Armor sanitizeUserPrompt failed with HTTP {response.status_code}"
        )

    data = response.json()
    sanitization_result = data.get("sanitizationResult") or {}
    match_state = str(
        sanitization_result.get("filterMatchState", "NO_MATCH_FOUND")
    )
    blocked = match_state == "MATCH_FOUND"
    matched_filters = _extract_matched_filters(sanitization_result)
    return ModelArmorResult(
        blocked=blocked,
        template=settings.model_armor_template,
        matched_filters=matched_filters,
        filter_match_state=match_state,
        raw_result=sanitization_result,
    )
