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
"""Component-level Dec 2026 GA/LTS Gemini platform & Model Garden router."""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass
from typing import Any

from aidlc_mcp.config import get_settings

logger = logging.getLogger(__name__)

# Dec 2026 GA/LTS Gemini platform component-level workload routing map
WORKLOAD_MODELS: dict[str, str] = {
    "orchestrator": "gemini-4-carbon",
    "coding": "gemini-4-neon",
    "fast_agent": "gemini-4-hydrogen",
    "eval_batch": "gemini-3.8-flash",
    "router": "gemini-3.5-flash-lite",
    "embedding": "gemini-embedding-001",
    "secondary": "claude-sonnet-5-5",
}

ALLOWED_MODELS: frozenset[str] = frozenset(WORKLOAD_MODELS.values())
CLAUDE_MODEL_ID = "claude-sonnet-5-5"
CLAUDE_FALLBACK_MODEL_ID = "gemini-4-neon"
MIN_OUTPUT_TOKENS = 512
CLAUDE_MAX_RETRIES = 0
CLAUDE_TIMEOUT_SECONDS = 10.0
GEMINI_TIMEOUT_MS = 15000


@dataclass
class ModelCallResult:
    """Structured result from a routed model invocation."""

    text: str
    requested_model: str
    effective_model: str
    fallback_used: bool
    fallback_reason: str
    latency_ms: int
    provider: str = "gemini"

    def to_dict(self) -> dict[str, Any]:
        """Serialize to JSON-friendly dictionary."""
        return {
            "text": self.text,
            "requested_model": self.requested_model,
            "effective_model": self.effective_model,
            "fallback_used": self.fallback_used,
            "fallback_reason": self.fallback_reason,
            "latency_ms": self.latency_ms,
            "provider": self.provider,
        }


def resolve_model_for_workload(
    workload: str = "coding", provider: str = "gemini"
) -> str:
    """Return the GA/LTS model ID for a given workload and provider."""
    norm_provider = provider.strip().lower()
    if norm_provider not in {"gemini", "claude"}:
        raise ValueError(
            f"Unsupported provider '{provider}'. Expected 'gemini' or 'claude'."
        )
    if norm_provider == "claude" and workload in {"coding", "secondary"}:
        return CLAUDE_MODEL_ID
    if workload not in WORKLOAD_MODELS:
        raise ValueError(
            f"Unknown workload '{workload}'. Expected one of: "
            f"{', '.join(sorted(WORKLOAD_MODELS))}"
        )
    return WORKLOAD_MODELS[workload]


def _invoke_gemini(
    model_id: str,
    prompt: str,
    *,
    system_instruction: str | None = None,
    max_output_tokens: int = 1024,
    offline: bool = False,
) -> str:
    """Invoke a Gemini model in Gemini platform on VERTEX_LOCATION (default: global)."""
    if model_id not in ALLOWED_MODELS or model_id == CLAUDE_MODEL_ID:
        raise ValueError(f"Model '{model_id}' is not an allowed GA/LTS Gemini model")
    effective_max_tokens = max(MIN_OUTPUT_TOKENS, int(max_output_tokens))

    if offline:
        return (
            f"[offline:{model_id}] Synthetic GA/LTS response for prompt "
            f"({len(prompt)} chars)"
        )

    settings = get_settings(explicit_offline=False)
    from google import genai
    from google.genai import types

    # CRITICAL: Always use VERTEX_LOCATION ("global"), NEVER REGION ("us-central1").
    client = genai.Client(
        vertexai=True,
        project=settings.project_id,
        location=settings.vertex_location,
        http_options=types.HttpOptions(timeout=GEMINI_TIMEOUT_MS),
    )
    config_kwargs: dict[str, Any] = {
        "max_output_tokens": effective_max_tokens,
        "temperature": 0.2,
    }
    if system_instruction:
        config_kwargs["system_instruction"] = system_instruction

    response = client.models.generate_content(
        model=model_id,
        contents=prompt,
        config=types.GenerateContentConfig(**config_kwargs),
    )
    text = getattr(response, "text", None)
    if text:
        return str(text).strip()
    return ""


def _invoke_claude(
    prompt: str,
    *,
    system_instruction: str | None = None,
    max_output_tokens: int = 1024,
    offline: bool = False,
    simulate_claude_error: Exception | None = None,
) -> str:
    """Invoke Claude Sonnet 5.5 via AnthropicVertex on CLAUDE_REGION (global)."""
    if simulate_claude_error is not None:
        raise simulate_claude_error

    effective_max_tokens = max(MIN_OUTPUT_TOKENS, int(max_output_tokens))
    if offline:
        return (
            f"[offline:{CLAUDE_MODEL_ID}] Synthetic Model Garden response for prompt "
            f"({len(prompt)} chars)"
        )

    settings = get_settings(explicit_offline=False)
    from anthropic import AnthropicVertex

    client = AnthropicVertex(
        project_id=settings.project_id,
        region=settings.claude_region,
        max_retries=CLAUDE_MAX_RETRIES,
        timeout=CLAUDE_TIMEOUT_SECONDS,
    )
    kwargs: dict[str, Any] = {
        "model": CLAUDE_MODEL_ID,
        "max_tokens": effective_max_tokens,
        "messages": [{"role": "user", "content": prompt}],
    }
    if system_instruction:
        kwargs["system"] = system_instruction

    message = client.messages.create(**kwargs)
    parts: list[str] = []
    for block in getattr(message, "content", []) or []:
        block_text = getattr(block, "text", None)
        if block_text:
            parts.append(str(block_text))
    return "\n".join(parts).strip()


def generate_text(
    prompt: str,
    *,
    workload: str = "coding",
    provider: str = "gemini",
    requested_model: str | None = None,
    system_instruction: str | None = None,
    max_output_tokens: int = 1024,
    offline: bool | None = None,
    simulate_claude_error: Exception | None = None,
) -> ModelCallResult:
    """Route a prompt to the appropriate GA/LTS model with graceful Claude fallback."""
    settings = get_settings(explicit_offline=offline)
    start = time.perf_counter()

    if requested_model:
        if requested_model not in ALLOWED_MODELS:
            raise ValueError(
                f"Model '{requested_model}' is not an allowed Dec 2026 GA/LTS model."
            )
        target_model = requested_model
        effective_provider = (
            "claude" if target_model == CLAUDE_MODEL_ID else "gemini"
        )
    else:
        target_model = resolve_model_for_workload(workload=workload, provider=provider)
        effective_provider = (
            "claude" if target_model == CLAUDE_MODEL_ID else "gemini"
        )

    if effective_provider == "claude":
        try:
            text = _invoke_claude(
                prompt,
                system_instruction=system_instruction,
                max_output_tokens=max_output_tokens,
                offline=settings.offline,
                simulate_claude_error=simulate_claude_error,
            )
            elapsed_ms = int((time.perf_counter() - start) * 1000)
            return ModelCallResult(
                text=text,
                requested_model=CLAUDE_MODEL_ID,
                effective_model=CLAUDE_MODEL_ID,
                fallback_used=False,
                fallback_reason="",
                latency_ms=elapsed_ms,
                provider="claude",
            )
        except Exception as exc:
            reason = f"{type(exc).__name__}: {exc}"
            logger.warning(
                "Model Garden %s unavailable (%s); falling back to %s",
                CLAUDE_MODEL_ID,
                reason,
                CLAUDE_FALLBACK_MODEL_ID,
            )
            fallback_text = _invoke_gemini(
                CLAUDE_FALLBACK_MODEL_ID,
                prompt,
                system_instruction=system_instruction,
                max_output_tokens=max_output_tokens,
                offline=settings.offline,
            )
            elapsed_ms = int((time.perf_counter() - start) * 1000)
            return ModelCallResult(
                text=fallback_text,
                requested_model=CLAUDE_MODEL_ID,
                effective_model=CLAUDE_FALLBACK_MODEL_ID,
                fallback_used=True,
                fallback_reason=reason,
                latency_ms=elapsed_ms,
                provider="gemini",
            )

    text = _invoke_gemini(
        target_model,
        prompt,
        system_instruction=system_instruction,
        max_output_tokens=max_output_tokens,
        offline=settings.offline,
    )
    elapsed_ms = int((time.perf_counter() - start) * 1000)
    return ModelCallResult(
        text=text,
        requested_model=target_model,
        effective_model=target_model,
        fallback_used=False,
        fallback_reason="",
        latency_ms=elapsed_ms,
        provider="gemini",
    )


def default_runtime_model_config() -> dict[str, Any]:
    """Return baseline runtime_config/settings payload."""
    return {
        "active_provider": "gemini",
        "requested_coding_model": WORKLOAD_MODELS["coding"],
        "effective_coding_model": WORKLOAD_MODELS["coding"],
        "orchestrator_model": WORKLOAD_MODELS["orchestrator"],
        "fast_agent_model": WORKLOAD_MODELS["fast_agent"],
        "eval_batch_model": WORKLOAD_MODELS["eval_batch"],
        "router_model": WORKLOAD_MODELS["router"],
        "embedding_model": WORKLOAD_MODELS["embedding"],
        "secondary_model": WORKLOAD_MODELS["secondary"],
        "fallback_used": False,
        "fallback_reason": "",
    }
