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

"""Dual-channel ('live' vs 'offline') in-process SSE event broadcaster."""

from __future__ import annotations

import asyncio
import json
from collections.abc import AsyncIterator
from typing import Any

from control_tower.constants import utc_now_iso

VALID_CHANNELS = ("live", "offline")
HEARTBEAT_INTERVAL_SECONDS = 15.0
MAX_QUEUE_SIZE = 200


class SSEBroadcaster:
    """Isolated two-channel SSE broadcaster preventing live/offline cross-talk."""

    def __init__(self, heartbeat_seconds: float = HEARTBEAT_INTERVAL_SECONDS) -> None:
        self._channels: dict[str, set[asyncio.Queue[dict[str, Any]]]] = {
            "live": set(),
            "offline": set(),
        }
        self._heartbeat_seconds = heartbeat_seconds

    @staticmethod
    def _validate_channel(channel: str) -> str:
        if channel not in VALID_CHANNELS:
            raise ValueError(f"Unsupported SSE channel: {channel!r}")
        return channel

    def subscribe(self, channel: str) -> asyncio.Queue[dict[str, Any]]:
        ch = self._validate_channel(channel)
        queue: asyncio.Queue[dict[str, Any]] = asyncio.Queue(maxsize=MAX_QUEUE_SIZE)
        self._channels[ch].add(queue)
        return queue

    def unsubscribe(self, channel: str, queue: asyncio.Queue[dict[str, Any]]) -> None:
        ch = self._validate_channel(channel)
        self._channels[ch].discard(queue)

    def subscriber_count(self, channel: str) -> int:
        ch = self._validate_channel(channel)
        return len(self._channels[ch])

    async def broadcast(self, channel: str, payload: dict[str, Any]) -> int:
        """Broadcast an event strictly to subscribers on the requested channel."""
        ch = self._validate_channel(channel)
        enriched = dict(payload)
        enriched.setdefault("channel", ch)
        enriched.setdefault("received_at", utc_now_iso())

        delivered = 0
        for queue in list(self._channels[ch]):
            try:
                queue.put_nowait(enriched)
                delivered += 1
            except asyncio.QueueFull:
                try:
                    queue.get_nowait()
                    queue.put_nowait(enriched)
                    delivered += 1
                except asyncio.QueueEmpty:
                    pass
        return delivered

    async def stream(
        self, channel: str, *, max_events: int | None = None
    ) -> AsyncIterator[str]:
        """Yield SSE-formatted frames for a single subscriber on `channel`."""
        ch = self._validate_channel(channel)
        queue = self.subscribe(ch)
        sent = 0
        try:
            connected_payload = {
                "status": "connected",
                "channel": ch,
                "timestamp": utc_now_iso(),
            }
            yield f"event: connected\ndata: {json.dumps(connected_payload)}\n\n"
            while True:
                if max_events is not None and sent >= max_events:
                    break
                try:
                    event = await asyncio.wait_for(
                        queue.get(), timeout=self._heartbeat_seconds
                    )
                    yield f"event: aidlc_event\ndata: {json.dumps(event)}\n\n"
                    sent += 1
                except asyncio.TimeoutError:
                    yield ": heartbeat\n\n"
        finally:
            self.unsubscribe(ch, queue)
