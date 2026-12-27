"""Realtime fan-out hub.

Default mode fans out in-process to every connected WebSocket. When REDIS_URL
is set, instances publish events on a Redis channel and every instance
delivers them to its own sockets, so multiple API instances share one match
feed (G1).
"""
from __future__ import annotations

import asyncio
import json
import logging
import os

log = logging.getLogger("krikbuzz.hub")


class Hub:
    def __init__(self) -> None:
        self._subs: dict[str, set[asyncio.Queue]] = {}
        self.bus = None

    def subscribe(self, match_id: str) -> asyncio.Queue:
        queue: asyncio.Queue = asyncio.Queue()
        self._subs.setdefault(match_id, set()).add(queue)
        return queue

    def unsubscribe(self, match_id: str, queue: asyncio.Queue) -> None:
        subs = self._subs.get(match_id)
        if subs is not None:
            subs.discard(queue)
            if not subs:
                self._subs.pop(match_id, None)

    def local_deliver(self, match_id: str, payload: dict) -> None:
        subs = self._subs.get(match_id)
        if not subs:
            return
        for queue in list(subs):
            try:
                queue.put_nowait(payload)
            except Exception:  # pragma: no cover - queue is unbounded
                pass

    def connection_count(self, match_id: str | None = None) -> int:
        if match_id is not None:
            return len(self._subs.get(match_id, ()))
        return sum(len(s) for s in self._subs.values())

    async def start(self) -> None:
        url = os.environ.get("REDIS_URL", "").strip()
        if url:
            try:
                bus = RedisBus(self, url)
                await bus.start()
                self.bus = bus
                log.info("Fan-out mode: Redis pub/sub (%s)", self.bus.CHANNEL)
                return
            except Exception as exc:
                log.warning("Redis unavailable (%s); using in-process fan-out", exc)
                self.bus = None
        log.info("Fan-out mode: in-process")

    async def stop(self) -> None:
        if self.bus is not None:
            await self.bus.stop()
            self.bus = None

    async def publish(self, match_id: str, payload: dict) -> None:
        if self.bus is not None:
            try:
                await self.bus.publish(match_id, payload)
                return
            except Exception as exc:
                log.warning("Redis publish failed (%s); falling back to local delivery", exc)
        self.local_deliver(match_id, payload)


class RedisBus:
    CHANNEL = "krikbuzz:events"

    def __init__(self, hub: Hub, url: str) -> None:
        self.hub = hub
        self.url = url
        self.redis = None
        self.pubsub = None
        self.task: asyncio.Task | None = None

    async def start(self) -> None:
        import redis.asyncio as aioredis  # optional dependency

        self.redis = aioredis.from_url(self.url, decode_responses=True)
        await self.redis.ping()
        self.pubsub = self.redis.pubsub()
        await self.pubsub.subscribe(self.CHANNEL)
        self.task = asyncio.create_task(self._listen())

    async def _listen(self) -> None:
        try:
            async for message in self.pubsub.listen():
                if message.get("type") != "message":
                    continue
                try:
                    data = json.loads(message["data"])
                    self.hub.local_deliver(data["matchId"], data["payload"])
                except Exception:
                    log.exception("Bad Redis message")
        except asyncio.CancelledError:
            raise
        except Exception:
            log.exception("Redis listener stopped")

    async def publish(self, match_id: str, payload: dict) -> None:
        await self.redis.publish(
            self.CHANNEL,
            json.dumps({"matchId": match_id, "payload": payload}, separators=(",", ":")),
        )

    async def stop(self) -> None:
        if self.task is not None:
            self.task.cancel()
            try:
                await self.task
            except asyncio.CancelledError:
                pass
            except Exception:
                pass
        if self.pubsub is not None:
            try:
                await self.pubsub.close()
            except Exception:
                pass
        if self.redis is not None:
            try:
                await self.redis.aclose()
            except Exception:
                pass
