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

"""Dual-channel ('live' vs 'offline') in-process SSE event broadcaster with sequence replay."""

from __future__ import annotations

import asyncio
import json
from collections import deque
from collections.abc import AsyncIterator
from typing import Any

from control_tower.constants import utc_now_iso

VALID_CHANNELS = ("live", "offline")
HEARTBEAT_INTERVAL_SECONDS = 15.0
MAX_QUEUE_SIZE = 200
MAX_HISTORY_SIZE = 200
MAX_SEEN_EVENT_IDS = 500


class SSEBroadcaster:
    """Isolated two-channel SSE broadcaster with bounded ring-buffer cursor catch-up."""

    def __init__(self, heartbeat_seconds: float = HEARTBEAT_INTERVAL_SECONDS) -> None:
        self._channels: dict[str, set[asyncio.Queue[dict[str, Any]]]] = {
            "live": set(),
            "offline": set(),
        }
        self._seq: dict[str, int] = {
            "live": 0,
            "offline": 0,
        }
        self._history: dict[str, deque[tuple[int, dict[str, Any]]]] = {
            "live": deque(maxlen=MAX_HISTORY_SIZE),
            "offline": deque(maxlen=MAX_HISTORY_SIZE),
        }
        self._seen_event_ids: dict[str, deque[str]] = {
            "live": deque(maxlen=MAX_SEEN_EVENT_IDS),
            "offline": deque(maxlen=MAX_SEEN_EVENT_IDS),
        }
        self._heartbeat_seconds = heartbeat_seconds

    @staticmethod
    def _validate_channel(channel: str) -> str:
        if channel not in VALID_CHANNELS:
            raise ValueError(f"Unsupported SSE channel: {channel!r}")
        return channel

    def current_seq(self, channel: str) -> int:
        ch = self._validate_channel(channel)
        return self._seq[ch]

    def history_since(self, channel: str, since_seq: int) -> list[dict[str, Any]]:
        ch = self._validate_channel(channel)
        return [dict(ev) for seq, ev in self._history[ch] if seq > since_seq]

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
        """Broadcast an event strictly to subscribers on the requested channel (deduped by event_id)."""
        ch = self._validate_channel(channel)
        ev_id = str(payload.get("event_id") or "").strip()
        if ev_id:
            if ev_id in self._seen_event_ids[ch]:
                return 0
            self._seen_event_ids[ch].append(ev_id)

        seq = self._seq[ch] + 1
        self._seq[ch] = seq

        enriched = dict(payload)
        enriched["seq"] = seq
        enriched.setdefault("channel", ch)
        enriched.setdefault("received_at", utc_now_iso())
        self._history[ch].append((seq, enriched))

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
        self,
        channel: str,
        *,
        max_events: int | None = None,
        since_seq: int | None = None,
    ) -> AsyncIterator[str]:
        """Yield SSE-formatted frames for a single subscriber on `channel`."""
        ch = self._validate_channel(channel)
        queue = self.subscribe(ch)
        sent = 0
        last_emitted_seq = since_seq if since_seq is not None else self._seq[ch]
        try:
            connected_payload = {
                "status": "connected",
                "channel": ch,
                "seq": self._seq[ch],
                "timestamp": utc_now_iso(),
            }
            yield f"event: connected\ndata: {json.dumps(connected_payload)}\n\n"

            if since_seq is not None:
                for seq, past_event in list(self._history[ch]):
                    if max_events is not None and sent >= max_events:
                        return
                    if seq > last_emitted_seq:
                        last_emitted_seq = seq
                        yield (
                            f"event: aidlc_event\n"
                            f"data: {json.dumps(past_event)}\n"
                            f"id: {seq}\n\n"
                        )
                        sent += 1

            while True:
                if max_events is not None and sent >= max_events:
                    break
                try:
                    event = await asyncio.wait_for(
                        queue.get(), timeout=self._heartbeat_seconds
                    )
                    ev_seq = int(event.get("seq") or 0)
                    if since_seq is not None and ev_seq and ev_seq <= last_emitted_seq:
                        continue
                    if ev_seq > last_emitted_seq:
                        last_emitted_seq = ev_seq
                    id_line = f"\nid: {ev_seq}" if ev_seq else ""
                    yield f"event: aidlc_event\ndata: {json.dumps(event)}{id_line}\n\n"
                    sent += 1
                except asyncio.TimeoutError:
                    yield ": heartbeat\n\n"
        finally:
            self.unsubscribe(ch, queue)
