"""Live updates: small change notices, pushed to connected dashboards over WebSocket.

The worker is a separate process, so events travel through Postgres NOTIFY. Every API process
listens and passes them on to its own dashboards.
"""

import asyncio
import json

import psycopg
from fastapi import WebSocket
from loguru import logger
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings

NOTIFY_CHANNEL = "live_events"
RECONNECT_SECONDS = 1


async def publish_event(session: AsyncSession, event_type: str, **data: str) -> None:
    """Send an event when the session's transaction commits. A rollback sends nothing."""
    payload = json.dumps({"org_id": session.info["org_id"], "type": event_type, **data})
    await session.execute(select(func.pg_notify(NOTIFY_CHANNEL, payload)))


class EventHub:
    """The dashboards connected to this API process. Each gets the events of its own store."""

    def __init__(self) -> None:
        self.connections: dict[WebSocket, str] = {}  # dashboard -> org id
        self.listening = asyncio.Event()

    def connect(self, websocket: WebSocket, org_id: str) -> None:
        self.connections[websocket] = org_id

    def disconnect(self, websocket: WebSocket) -> None:
        self.connections.pop(websocket, None)

    async def listen(self) -> None:
        """Pass on events until cancelled."""
        while True:
            try:
                async with await psycopg.AsyncConnection.connect(
                    settings.postgres_url, autocommit=True
                ) as connection:
                    await connection.execute(f"LISTEN {NOTIFY_CHANNEL}")
                    # Events may have been missed. A dashboard reloads everything on reconnect.
                    await self._close_all()
                    self.listening.set()
                    async for notification in connection.notifies():
                        await self._send(json.loads(notification.payload))
            except psycopg.OperationalError as exc:
                logger.warning("Live updates lost the database: {}", exc)
            self.listening.clear()
            await asyncio.sleep(RECONNECT_SECONDS)

    async def _send(self, event: dict[str, str]) -> None:
        event_org_id = event.pop("org_id")
        for websocket, org_id in list(self.connections.items()):
            if org_id != event_org_id:
                continue
            try:
                await websocket.send_json(event)
            except Exception:
                logger.warning("Dropping a live connection that could not receive an event")
                self.disconnect(websocket)

    async def _close_all(self) -> None:
        for websocket in list(self.connections):
            self.disconnect(websocket)
            try:
                await websocket.close()
            except Exception:
                logger.debug("A live connection was already closed")
