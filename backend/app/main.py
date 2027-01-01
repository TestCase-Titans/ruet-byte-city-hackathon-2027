"""FastAPI application: event API, health check, and the background worker."""

import asyncio
import contextlib
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.cases import messages as _message_handlers  # noqa: F401  (registers handlers)
from app.cases import results as _result_handlers  # noqa: F401  (registers handlers)
from app.city.client import CityClients
from app.config import get_settings
from app.db import dispose_engine
from app.events.receiver import router as events_router
from app.jobs.worker import Worker
from app.llm.client import get_llm
from app.log import configure_logging, get_logger
from app.portal.api import router as portal_router
from app.runs import lifecycle as _run_handlers  # noqa: F401  (registers handlers)

log = get_logger(__name__)


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    settings = get_settings()
    configure_logging(settings.log_level)
    clients = CityClients()
    worker = Worker(clients)
    task = asyncio.create_task(worker.run_forever(), name="worker")
    log.info("backend_started", sources=[s.source_id for s in settings.city_sources()])
    try:
        yield
    finally:
        worker.stop()
        task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await task
        await clients.close()
        await get_llm().close()
        await dispose_engine()


def create_app() -> FastAPI:
    app = FastAPI(
        title="Golden Hour", docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifespan
    )
    app.include_router(events_router)
    app.include_router(portal_router)

    @app.get("/health")
    async def health() -> dict:
        return {"ok": True}

    return app


app = create_app()
