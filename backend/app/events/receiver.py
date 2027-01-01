"""`POST /events`: check the key, store the event once, answer `200` at once (risk R4).

No outgoing call and no LLM happen here. The worker does the work afterwards.
"""

import hmac
import json

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

from app.config import CitySource, get_settings
from app.contract import EventKind
from app.db import session_scope
from app.log import get_logger
from app.runs.identity import InvalidEvent, ingest_event

router = APIRouter()
log = get_logger(__name__)


def match_source(authorization: str | None) -> CitySource | None:
    """Find the city source whose key is in the bearer header, in constant time (risk S5)."""
    if not authorization or not authorization.lower().startswith("bearer "):
        return None
    presented = authorization[7:].strip().encode()
    found = None
    for source in get_settings().city_sources():
        if hmac.compare_digest(presented, source.key.encode()):
            found = source
    return found


def _error(status: int, error: str, message: str) -> JSONResponse:
    return JSONResponse(status_code=status, content={"error": error, "message": message})


@router.post("/events")
async def receive_event(request: Request) -> JSONResponse:
    settings = get_settings()
    declared = request.headers.get("content-length")
    if declared and declared.isdigit() and int(declared) > settings.max_event_bytes:
        return _error(413, "BODY_TOO_LARGE", "The event is larger than we accept.")

    source = match_source(request.headers.get("authorization"))
    if source is None:
        log.warning("event_rejected_wrong_key")
        return _error(401, "WRONG_KEY", "Unknown key.")

    raw = await request.body()
    if len(raw) > settings.max_event_bytes:
        return _error(413, "BODY_TOO_LARGE", "The event is larger than we accept.")
    try:
        event = json.loads(raw)
    except ValueError:
        return _error(400, "INVALID_JSON", "The body is not valid JSON.")

    if isinstance(event, dict) and event.get("kind") == EventKind.CONNECTION_CHECK:
        log.info("connection_check", source=source.source_id)
        return JSONResponse({"ok": True})

    try:
        async with session_scope() as session:
            result = await ingest_event(session, source.source_id, event)
    except InvalidEvent as exc:
        return _error(400, "INVALID_EVENT", str(exc))

    log.info(
        "event_received",
        source=source.source_id,
        run=event.get("run_id"),
        n=result.n,
        kind=event.get("kind"),
        duplicate=not result.stored,
    )
    return JSONResponse({"ok": True})
