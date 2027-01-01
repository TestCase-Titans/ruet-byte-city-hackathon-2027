"""Event handler registry. Each module registers the event kinds it handles with `@handles`."""

from collections.abc import Awaitable, Callable
from dataclasses import dataclass

from sqlalchemy.ext.asyncio import AsyncSession

from app.city.client import CityClients
from app.models import Run


@dataclass(frozen=True)
class HandlerContext:
    clients: CityClients


Handler = Callable[[HandlerContext, AsyncSession, Run, dict], Awaitable[None]]

_HANDLERS: dict[str, Handler] = {}


def handles(kind: str) -> Callable[[Handler], Handler]:
    def register(handler: Handler) -> Handler:
        if kind in _HANDLERS:
            raise RuntimeError(f"Two handlers registered for {kind}")
        _HANDLERS[kind] = handler
        return handler

    return register


def handler_for(kind: str) -> Handler | None:
    return _HANDLERS.get(kind)
