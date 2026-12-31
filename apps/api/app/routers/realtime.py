"""Authenticated WebSocket realtime gateway with tenant-scoped pub/sub (ShravnCare)."""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime
from typing import Protocol, runtime_checkable
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, WebSocket, WebSocketDisconnect
from pydantic import BaseModel

from app.modules.identity.jwt import TokenValidationError
from app.modules.identity.router import require_auth
from app.modules.identity.schemas import AuthContext
from app.modules.identity.service import IdentityService

router = APIRouter(tags=["realtime"])

_TENANT_CHANNEL_ROLES = frozenset(
    {
        "institution_admin",
        "hospital_group_admin",
        "platform_finance",
        "platform_ops",
        "master_admin",
    }
)
_PUBLISH_ALLOWED_ROLES = frozenset({"master_admin", "platform_ops", "institution_admin", "system"})
_TENANT_TOPICS = frozenset({"care_ops", "emergency", "billing", "alerts"})
_PRACTITIONER_TOPICS = frozenset({"visits", "escalations"})


@runtime_checkable
class RealtimePubSub(Protocol):
    async def publish(self, channel: str, payload: dict[str, object]) -> None: ...
    async def subscribe(self, channel: str) -> asyncio.Queue[dict[str, object]]: ...
    async def unsubscribe(self, channel: str, queue: asyncio.Queue[dict[str, object]]) -> None: ...


class InMemoryRealtimePubSub:
    """Deterministic bounded in-memory pub/sub for offline tests & single-node dev."""

    def __init__(self, max_queue_size: int = 128) -> None:
        self._max_queue_size = max_queue_size
        self._channels: dict[str, set[asyncio.Queue[dict[str, object]]]] = {}

    async def publish(self, channel: str, payload: dict[str, object]) -> None:
        subscribers = tuple(self._channels.get(channel, ()))
        for q in subscribers:
            if q.full():
                try:
                    q.get_nowait()
                except asyncio.QueueEmpty:
                    pass
            q.put_nowait(payload)

    async def subscribe(self, channel: str) -> asyncio.Queue[dict[str, object]]:
        q: asyncio.Queue[dict[str, object]] = asyncio.Queue(maxsize=self._max_queue_size)
        self._channels.setdefault(channel, set()).add(q)
        return q

    async def unsubscribe(self, channel: str, queue: asyncio.Queue[dict[str, object]]) -> None:
        subs = self._channels.get(channel)
        if subs is not None:
            subs.discard(queue)
            if not subs:
                self._channels.pop(channel, None)


class RealtimeGateway:
    """Manages authenticated WebSocket channel authorization and connection bounds."""

    def __init__(
        self,
        *,
        identity_service: IdentityService,
        pubsub: RealtimePubSub,
        max_connections_per_user: int = 5,
        max_total_connections: int = 2000,
    ) -> None:
        self._identity = identity_service
        self._pubsub = pubsub
        self._max_per_user = max_connections_per_user
        self._max_total = max_total_connections
        self._user_connections: dict[UUID, int] = {}
        self._total_connections = 0

    @property
    def active_connections(self) -> int:
        return self._total_connections

    def authenticate_token(self, token: str) -> AuthContext:
        if not token.strip():
            raise TokenValidationError("Missing access token")
        return self._identity.verify_access_token(token.strip())

    def authorize_channel(self, ctx: AuthContext, channel: str) -> bool:
        parts = channel.strip().split(":")
        if len(parts) == 3 and parts[0] == "tenant" and parts[2] in _TENANT_TOPICS:
            try:
                target_tid = UUID(parts[1])
            except ValueError:
                return False
            if not (set(ctx.roles) & _TENANT_CHANNEL_ROLES):
                return False
            return "master_admin" in ctx.roles or ctx.tenant_id == target_tid
        if len(parts) == 3 and parts[0] == "practitioner" and parts[2] in _PRACTITIONER_TOPICS:
            try:
                target_uid = UUID(parts[1])
            except ValueError:
                return False
            return ctx.user_id == target_uid or "master_admin" in ctx.roles
        return False

    def authorize_publish(self, ctx: AuthContext, channel: str) -> bool:
        if not (set(ctx.roles) & _PUBLISH_ALLOWED_ROLES):
            return False
        return self.authorize_channel(ctx, channel)

    def try_acquire(self, user_id: UUID) -> bool:
        if self._total_connections >= self._max_total:
            return False
        current = self._user_connections.get(user_id, 0)
        if current >= self._max_per_user:
            return False
        self._user_connections[user_id] = current + 1
        self._total_connections += 1
        return True

    def release(self, user_id: UUID) -> None:
        current = self._user_connections.get(user_id, 0)
        if current <= 1:
            self._user_connections.pop(user_id, None)
        else:
            self._user_connections[user_id] = current - 1
        self._total_connections = max(0, self._total_connections - 1)

    async def publish_event(self, channel: str, event_type: str, data: dict[str, object]) -> None:
        await self._pubsub.publish(
            channel,
            {
                "type": event_type,
                "channel": channel,
                "data": data,
                "as_of": datetime.now(tz=UTC).isoformat(),
            },
        )


class PublishEventRequest(BaseModel):
    channel: str
    event_type: str
    data: dict[str, str | int | bool | None] = {}


@router.post("/v1/realtime/publish")
async def publish_realtime_event(
    body: PublishEventRequest,
    request: Request,
    ctx: AuthContext = Depends(require_auth),  # noqa: B008
) -> dict[str, object]:
    gw: RealtimeGateway = request.app.state.realtime_gateway
    if not gw.authorize_publish(ctx, body.channel):
        raise HTTPException(status_code=403, detail="Not authorized to publish on channel")
    await gw.publish_event(body.channel, body.event_type, dict(body.data))
    return {"published": True, "channel": body.channel, "event_type": body.event_type}


@router.websocket("/v1/realtime/ws")
async def realtime_websocket(websocket: WebSocket) -> None:
    gw: RealtimeGateway = websocket.app.state.realtime_gateway
    raw_channels = websocket.query_params.get("channels", "")
    channels = [c.strip() for c in raw_channels.split(",") if c.strip()]
    if not channels:
        await websocket.close(code=4400)
        return
    await websocket.accept()
    try:
        first = await asyncio.wait_for(websocket.receive_json(), timeout=5.0)
    except (TimeoutError, WebSocketDisconnect, ValueError):
        await websocket.close(code=4401)
        return
    if (
        not isinstance(first, dict)
        or first.get("type") != "auth"
        or not isinstance(first.get("token"), str)
    ):
        await websocket.close(code=4401)
        return
    try:
        ctx = gw.authenticate_token(first["token"])
    except TokenValidationError:
        await websocket.close(code=4401)
        return
    if await websocket.app.state.jti_denylist.is_revoked(ctx.jti):
        await websocket.close(code=4401)
        return
    if not all(gw.authorize_channel(ctx, ch) for ch in channels):
        await websocket.close(code=4403)
        return
    if not gw.try_acquire(ctx.user_id):
        await websocket.close(code=4429)
        return

    queues: list[tuple[str, asyncio.Queue[dict[str, object]]]] = []
    try:
        for ch in channels:
            q = await gw._pubsub.subscribe(ch)
            queues.append((ch, q))
        await websocket.send_json(
            {"type": "connected", "channels": channels, "as_of": datetime.now(tz=UTC).isoformat()}
        )
        while True:
            msg = await websocket.receive_json()
            if isinstance(msg, dict) and msg.get("type") == "ping":
                await websocket.send_json(
                    {"type": "pong", "as_of": datetime.now(tz=UTC).isoformat()}
                )
    except WebSocketDisconnect:
        pass
    finally:
        for ch, q in queues:
            await gw._pubsub.unsubscribe(ch, q)
        gw.release(ctx.user_id)
