import asyncio
import contextlib
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from app.core.config import settings
from app.core.database import engine
from app.core.errors import add_error_handlers
from app.core.events import EventHub
from app.core.logging import configure_logging
from app.core.middleware import request_id_middleware
from app.routers import (
    ai_runs,
    analytics,
    auth,
    conversations,
    health,
    live,
    orders,
    organization,
    store_settings,
    webhooks,
)

STATIC_DIR = Path(__file__).parent.parent / "static"  # product pictures


@asynccontextmanager
async def lifespan(app: FastAPI):
    hub = EventHub()
    app.state.events = hub
    listener = asyncio.create_task(hub.listen())
    with contextlib.suppress(TimeoutError):  # start anyway; it keeps trying to connect
        await asyncio.wait_for(hub.listening.wait(), timeout=5)
    yield
    listener.cancel()
    await engine.dispose()


def create_app() -> FastAPI:
    configure_logging(settings.log_level, json=settings.log_json)

    app = FastAPI(title=settings.app_name, lifespan=lifespan)
    add_error_handlers(app)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,  # the session cookie
        allow_methods=["*"],
        allow_headers=["*"],
        expose_headers=["X-Request-ID"],
    )
    app.middleware("http")(request_id_middleware)
    app.include_router(health.router)
    app.include_router(auth.router)
    app.include_router(organization.router)
    app.include_router(store_settings.router)
    app.include_router(conversations.router)
    app.include_router(ai_runs.router)
    app.include_router(orders.router)
    app.include_router(analytics.router)
    app.include_router(webhooks.router)
    app.include_router(live.router)
    app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")
    return app


app = create_app()
