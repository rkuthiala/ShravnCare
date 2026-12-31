"""Redis 7 shared-state adapters (isolated under app/adapters/redis/ per ADR-007)."""

from __future__ import annotations

import asyncio
import contextlib
import json

from redis.asyncio import Redis
from redis.asyncio.client import PubSub

_SOCKET_CONNECT_TIMEOUT_S = 5.0
_SOCKET_TIMEOUT_S = 5.0


def _make_redis(redis_url: str) -> Redis:
    return Redis.from_url(
        redis_url,
        decode_responses=True,
        socket_connect_timeout=_SOCKET_CONNECT_TIMEOUT_S,
        socket_timeout=_SOCKET_TIMEOUT_S,
    )


class RedisRateLimiter:
    """Distributed fixed-window rate limiter shared across all ECS Fargate API tasks."""

    def __init__(self, redis_url: str, *, key_prefix: str = "av:rl:") -> None:
        self._redis: Redis = _make_redis(redis_url)
        self._prefix = key_prefix

    async def allow(self, key: str, limit: int, window_seconds: int) -> bool:
        rkey = f"{self._prefix}{key}"
        pipe = self._redis.pipeline()
        pipe.incr(rkey)
        pipe.expire(rkey, max(1, window_seconds), nx=True)
        results = await pipe.execute()
        count = int(results[0])
        return count <= limit

    async def ping(self) -> bool:
        return bool(await self._redis.ping())

    async def close(self) -> None:
        await self._redis.aclose()


class RedisJtiDenylist:
    """Distributed JWT JTI denylist shared across all API & WebSocket workers."""

    def __init__(self, redis_url: str, *, key_prefix: str = "av:jti:") -> None:
        self._redis: Redis = _make_redis(redis_url)
        self._prefix = key_prefix

    async def revoke(self, jti: str, ttl_seconds: int) -> None:
        await self._redis.set(f"{self._prefix}{jti}", "1", ex=max(1, ttl_seconds))

    async def is_revoked(self, jti: str) -> bool:
        val = await self._redis.get(f"{self._prefix}{jti}")
        return val is not None

    async def close(self) -> None:
        await self._redis.aclose()


class RedisOtpStore:
    """Distributed TTL-backed OTP challenge store shared across workers."""

    def __init__(self, redis_url: str, *, key_prefix: str = "av:otp:") -> None:
        self._redis: Redis = _make_redis(redis_url)
        self._prefix = key_prefix

    async def save_challenge(self, phone_e164: str, payload_json: str, ttl_seconds: int) -> None:
        await self._redis.set(f"{self._prefix}{phone_e164}", payload_json, ex=max(1, ttl_seconds))

    async def get_challenge(self, phone_e164: str) -> str | None:
        val = await self._redis.get(f"{self._prefix}{phone_e164}")
        return str(val) if val is not None else None

    async def delete_challenge(self, phone_e164: str) -> None:
        await self._redis.delete(
            f"{self._prefix}{phone_e164}",
            f"{self._prefix}att:{phone_e164}",
        )

    async def check_and_record_send(
        self, phone_e164: str, max_sends: int, window_seconds: int
    ) -> bool:
        rkey = f"{self._prefix}send:{phone_e164}"
        pipe = self._redis.pipeline()
        pipe.incr(rkey)
        pipe.expire(rkey, max(1, window_seconds), nx=True)
        results = await pipe.execute()
        return int(results[0]) <= max_sends

    async def increment_failed_attempts(self, request_id: str, ttl_seconds: int) -> int:
        rkey = f"{self._prefix}att:{request_id}"
        pipe = self._redis.pipeline()
        pipe.incr(rkey)
        pipe.expire(rkey, max(1, ttl_seconds), nx=True)
        results = await pipe.execute()
        return int(results[0])

    async def get_failed_attempts(self, request_id: str) -> int:
        val = await self._redis.get(f"{self._prefix}att:{request_id}")
        return int(val) if val is not None else 0

    async def close(self) -> None:
        await self._redis.aclose()


class RedisRealtimePubSub:
    """Multiplexed cross-worker Redis Pub/Sub bridge implementing RealtimePubSub."""

    def __init__(self, redis_url: str, *, channel_prefix: str = "av:ws:") -> None:
        self._redis_url = redis_url
        self._pub: Redis = _make_redis(redis_url)
        self._sub_client: Redis | None = None
        self._pubsub: PubSub | None = None
        self._prefix = channel_prefix
        self._channels: dict[str, set[asyncio.Queue[dict[str, object]]]] = {}
        self._pump_task: asyncio.Task[None] | None = None
        self._lock = asyncio.Lock()

    async def _ensure_pubsub(self) -> PubSub:
        if self._pubsub is None:
            self._sub_client = _make_redis(self._redis_url)
            self._pubsub = self._sub_client.pubsub()
        return self._pubsub

    def _ensure_pump(self) -> None:
        if self._pump_task is None or self._pump_task.done():
            self._pump_task = asyncio.create_task(self._pump())

    async def _pump(self) -> None:
        while True:
            pubsub = self._pubsub
            if pubsub is None or not self._channels:
                await asyncio.sleep(0.05)
                continue
            try:
                msg = await pubsub.get_message(ignore_subscribe_messages=True, timeout=0.5)
            except asyncio.CancelledError:
                raise
            except Exception:
                await asyncio.sleep(0.05)
                continue
            if msg is None or msg.get("type") != "message":
                await asyncio.sleep(0.02)
                continue
            full_ch = msg.get("channel")
            raw = msg.get("data")
            if not isinstance(full_ch, str) or not isinstance(raw, str):
                continue
            try:
                decoded = json.loads(raw)
            except (ValueError, TypeError):
                continue
            if not isinstance(decoded, dict):
                continue
            for q in tuple(self._channels.get(full_ch, ())):
                if q.full():
                    with contextlib.suppress(asyncio.QueueEmpty):
                        q.get_nowait()
                q.put_nowait(decoded)

    async def publish(self, channel: str, payload: dict[str, object]) -> None:
        await self._pub.publish(f"{self._prefix}{channel}", json.dumps(payload))

    async def subscribe(self, channel: str) -> asyncio.Queue[dict[str, object]]:
        q: asyncio.Queue[dict[str, object]] = asyncio.Queue(maxsize=256)
        full_channel = f"{self._prefix}{channel}"
        async with self._lock:
            pubsub = await self._ensure_pubsub()
            subs = self._channels.get(full_channel)
            if subs is None:
                await pubsub.subscribe(full_channel)
                self._channels[full_channel] = {q}
            else:
                subs.add(q)
            self._ensure_pump()
        return q

    async def unsubscribe(self, channel: str, queue: asyncio.Queue[dict[str, object]]) -> None:
        full_channel = f"{self._prefix}{channel}"
        async with self._lock:
            subs = self._channels.get(full_channel)
            if subs is not None:
                subs.discard(queue)
                if not subs:
                    self._channels.pop(full_channel, None)
                    if self._pubsub is not None:
                        with contextlib.suppress(Exception):
                            await self._pubsub.unsubscribe(full_channel)

    async def close(self) -> None:
        if self._pump_task is not None:
            self._pump_task.cancel()
            await asyncio.gather(self._pump_task, return_exceptions=True)
            self._pump_task = None
        if self._pubsub is not None:
            with contextlib.suppress(Exception):
                await self._pubsub.aclose()
            self._pubsub = None
        if self._sub_client is not None:
            with contextlib.suppress(Exception):
                await self._sub_client.aclose()
            self._sub_client = None
        self._channels.clear()
        await self._pub.aclose()
