import asyncio
import contextlib

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from app.core.config import settings
from app.core.database import SessionLocal
from app.core.exceptions import UnauthorizedError
from app.routers.dependencies import SESSION_COOKIE
from app.services.auth import AuthService

router = APIRouter(tags=["live"])
NOT_ALLOWED = 1008
LOGIN_CHECK_SECONDS = 60


@router.websocket("/live")
async def live_updates(websocket: WebSocket) -> None:
    """Sends {"type", "conversation_id"} whenever a conversation of the user's store changes."""
    origin = websocket.headers.get("Origin")
    if origin is not None and origin not in settings.cors_origins:
        await websocket.close(NOT_ALLOWED)
        return
    try:
        async with SessionLocal() as session:
            token = websocket.cookies.get(SESSION_COOKIE, "")
            user = await AuthService(session).user_of(token)
    except UnauthorizedError:
        await websocket.close(NOT_ALLOWED)
        return

    events = websocket.app.state.events
    await websocket.accept()
    events.connect(websocket, str(user.org_id))
    try:
        while True:
            # The dashboard sends nothing. This waits for close, and looks at the login again.
            with contextlib.suppress(TimeoutError):
                await asyncio.wait_for(websocket.receive_text(), LOGIN_CHECK_SECONDS)
            async with SessionLocal() as session:
                await AuthService(session).user_of(token)
    except UnauthorizedError:
        await websocket.close(NOT_ALLOWED)
    except WebSocketDisconnect:
        pass
    finally:
        events.disconnect(websocket)
