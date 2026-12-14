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

"""Outbound Cloud Pub/Sub REST Long-Poll -> SSE bridge for IAP-protected Control Tower.

When Direct Cloud Run IAP (`--iap`) is enabled on `control-tower`, external inbound
HTTP push requests to `/pubsub/*` hit Google's browser OAuth redirect (`302`).
This pure-async HTTPS REST long-polling bridge subscribes directly to all 4
`aidlc-*-events` topics over `pubsub.googleapis.com` so real-time events from
Gemini for business (Gemini agent MCP connector), Antigravity (`aidlc-mcp-server`), and
Buyflow (`simpletelecom-buyflow`) stream into Control Tower SSE in sub-second
latency with zero inbound webhook surface and zero gRPC thread overhead.
"""

from __future__ import annotations

import asyncio
import base64
import binascii
import json
import logging
import os
import time
from typing import Any
import uuid

import httpx

from control_tower.constants import PUBSUB_TOPICS, utc_now_iso
from control_tower.sse import SSEBroadcaster
from control_tower.storage import env_offline_default, get_runtime_env, resolve_gcp_credentials

logger = logging.getLogger(__name__)

MAX_PULL_PAYLOAD_BYTES = 128 * 1024
PUBSUB_API_BASE = "https://pubsub.googleapis.com/v1"


def decode_pubsub_message_bytes(
    raw_bytes: bytes,
    *,
    topic_name: str,
    message_id: str = "",
    publish_time_iso: str = "",
) -> dict[str, Any] | None:
    """Decode and normalize a raw Pub/Sub message payload for SSE broadcast."""
    if not raw_bytes or len(raw_bytes) > MAX_PULL_PAYLOAD_BYTES:
        return None
    try:
        decoded_text = raw_bytes.decode("utf-8")
        payload = json.loads(decoded_text)
    except (UnicodeDecodeError, ValueError) as exc:
        logger.warning("Ignoring malformed Pub/Sub message on %s: %s", topic_name, exc)
        return None

    if not isinstance(payload, dict):
        return None

    enriched = dict(payload)
    enriched.setdefault("topic", topic_name)
    enriched.setdefault("event_id", message_id or str(uuid.uuid4()))
    enriched.setdefault("event_ts", publish_time_iso or utc_now_iso())
    enriched["source"] = "pubsub_pull"
    return enriched


def is_pubsub_pull_enabled() -> bool:
    """Return True when background Pub/Sub REST long-polling should run."""
    if env_offline_default():
        return False
    raw = os.getenv("PUBSUB_PULL_ENABLED", "true").strip().lower()
    return raw in ("1", "true", "yes", "on")


class PubSubPullBridge:
    """Async HTTPS REST long-polling subscriber fanning 4 AI-DLC topics into SSEBroadcaster."""

    def __init__(
        self,
        broadcaster: SSEBroadcaster,
        *,
        project_id: str | None = None,
        subscription_suffix: str | None = None,
    ) -> None:
        self._broadcaster = broadcaster
        self._project_id = (
            project_id
            or os.getenv("PROJECT_ID", "").strip()
            or get_runtime_env()["project_id"]
        )
        self._suffix = (
            subscription_suffix
            or os.getenv("PUBSUB_SUBSCRIPTION_SUFFIX", "tower-pull").strip()
            or "tower-pull"
        )
        self._is_ephemeral = self._suffix.startswith("ephem-")
        self._tasks: list[asyncio.Task[None]] = []
        self._ephemeral_sub_paths: list[str] = []
        self._stop_event = asyncio.Event()
        self._started = False
        self._cached_token: str = ""
        self._token_exp_mono: float = 0.0

    @property
    def is_running(self) -> bool:
        return self._started

    @property
    def subscription_suffix(self) -> str:
        return self._suffix

    def _subscription_path(self, topic_name: str) -> str:
        return f"projects/{self._project_id}/subscriptions/{topic_name}-{self._suffix}"

    def _topic_path(self, topic_name: str) -> str:
        return f"projects/{self._project_id}/topics/{topic_name}"

    def _fetch_access_token_sync(self) -> str:
        now = time.monotonic()
        if self._cached_token and now < self._token_exp_mono:
            return self._cached_token

        creds = resolve_gcp_credentials(self._project_id)
        if creds is None:
            import google.auth
            import google.auth.transport.requests

            creds, _ = google.auth.default(
                scopes=["https://www.googleapis.com/auth/cloud-platform"]
            )
            creds.refresh(google.auth.transport.requests.Request())
        token = str(creds.token or "").strip()
        if token:
            self._cached_token = token
            self._token_exp_mono = now + 240.0
        return token

    async def _auth_headers(self) -> dict[str, str]:
        tok = await asyncio.to_thread(self._fetch_access_token_sync)
        return {
            "Authorization": f"Bearer {tok}",
            "Content-Type": "application/json",
            "x-goog-user-project": self._project_id,
        }

    async def _ensure_subscription(
        self, client: httpx.AsyncClient, topic_name: str
    ) -> str:
        sub_path = self._subscription_path(topic_name)
        headers = await self._auth_headers()
        get_resp = await client.get(f"{PUBSUB_API_BASE}/{sub_path}", headers=headers)
        if get_resp.status_code == 200:
            return sub_path
        if get_resp.status_code != 404:
            get_resp.raise_for_status()

        body: dict[str, Any] = {
            "topic": self._topic_path(topic_name),
            "ackDeadlineSeconds": 30,
            "messageRetentionDuration": "600s",
        }
        if self._is_ephemeral:
            body["expirationPolicy"] = {"ttl": "86400s"}

        put_resp = await client.put(
            f"{PUBSUB_API_BASE}/{sub_path}",
            headers=headers,
            json=body,
        )
        if put_resp.status_code in (200, 409):
            if self._is_ephemeral and put_resp.status_code == 200:
                self._ephemeral_sub_paths.append(sub_path)
            return sub_path
        put_resp.raise_for_status()
        return sub_path

    async def _poll_topic_loop(self, topic_name: str, sub_path: str) -> None:
        timeout = httpx.Timeout(25.0, connect=10.0)
        async with httpx.AsyncClient(timeout=timeout) as client:
            while not self._stop_event.is_set():
                try:
                    headers = await self._auth_headers()
                    resp = await client.post(
                        f"{PUBSUB_API_BASE}/{sub_path}:pull",
                        headers=headers,
                        json={"maxMessages": 25},
                    )
                    if resp.status_code == 401:
                        self._cached_token = ""
                        await asyncio.sleep(0.5)
                        continue
                    if resp.status_code >= 400:
                        logger.warning(
                            "PubSub pull HTTP %s on %s: %s",
                            resp.status_code,
                            sub_path,
                            resp.text[:200],
                        )
                        await asyncio.sleep(1.5)
                        continue

                    received = resp.json().get("receivedMessages") or []
                    if not received:
                        continue

                    ack_ids: list[str] = []
                    for item in received:
                        ack_id = item.get("ackId")
                        if ack_id:
                            ack_ids.append(str(ack_id))
                        msg = item.get("message") or {}
                        b64_data = msg.get("data") or ""
                        if not b64_data:
                            continue
                        try:
                            raw_bytes = base64.b64decode(b64_data, validate=False)
                        except binascii.Error:
                            continue
                        event_payload = decode_pubsub_message_bytes(
                            raw_bytes,
                            topic_name=topic_name,
                            message_id=str(msg.get("messageId") or ""),
                            publish_time_iso=str(msg.get("publishTime") or ""),
                        )
                        if event_payload is not None:
                            await self._broadcaster.broadcast("live", event_payload)

                    if ack_ids:
                        await client.post(
                            f"{PUBSUB_API_BASE}/{sub_path}:acknowledge",
                            headers=headers,
                            json={"ackIds": ack_ids},
                        )
                except asyncio.CancelledError:
                    break
                except httpx.ReadTimeout:
                    # Normal when no messages arrived during the long-poll window
                    continue
                except Exception as exc:
                    if not self._stop_event.is_set():
                        logger.warning("PubSubPullBridge loop error on %s: %s", topic_name, exc)
                        await asyncio.sleep(1.0)

    async def start(self) -> None:
        """Ensure subscriptions exist and launch async long-polling tasks for all 4 topics."""
        if self._started or not is_pubsub_pull_enabled():
            return
        self._stop_event.clear()
        ready_subs: list[tuple[str, str]] = []
        async with httpx.AsyncClient(timeout=15.0) as client:
            for topic_name in PUBSUB_TOPICS.values():
                try:
                    sub_path = await self._ensure_subscription(client, topic_name)
                    ready_subs.append((topic_name, sub_path))
                except Exception as exc:
                    logger.warning(
                        "PubSubPullBridge could not initialize subscription for %s: %s",
                        topic_name,
                        exc,
                    )

        for topic_name, sub_path in ready_subs:
            task = asyncio.create_task(
                self._poll_topic_loop(topic_name, sub_path),
                name=f"pubsub-pull-{topic_name}",
            )
            self._tasks.append(task)

        self._started = len(self._tasks) > 0
        if self._started:
            logger.info(
                "PubSubPullBridge REST long-polling active on %d subscriptions (suffix=%s)",
                len(self._tasks),
                self._suffix,
            )

    async def stop(self) -> None:
        """Cancel async polling tasks and delete any ephemeral test subscriptions."""
        self._stop_event.set()
        for task in self._tasks:
            task.cancel()
        if self._tasks:
            await asyncio.gather(*self._tasks, return_exceptions=True)
        self._tasks.clear()

        if self._ephemeral_sub_paths:
            try:
                headers = await self._auth_headers()
                async with httpx.AsyncClient(timeout=10.0) as client:
                    for sub_path in self._ephemeral_sub_paths:
                        try:
                            await client.delete(
                                f"{PUBSUB_API_BASE}/{sub_path}", headers=headers
                            )
                        except Exception:
                            pass
            except Exception:
                pass
            self._ephemeral_sub_paths.clear()

        self._started = False
