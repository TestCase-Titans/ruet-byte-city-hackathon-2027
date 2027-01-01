"""Store each city event once, under our own run identity (plan R3).

`run_id` repeats: a new Test Runner container starts again at `R-1`, and the Evaluator has its
own `R-1`. So a run is keyed by our `run_uid`, and `(source_id, city_run_id)` points to at most
one OPEN run. A `BANK_JOINED` whose token differs from the one we hold for that bank means a new
run reused the id: the old run becomes SUPERSEDED.
"""

import hashlib
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime

from sqlalchemy import select, text, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.contract import EventKind, RunState
from app.guard.redact import strip_one_time_code
from app.models import Event, Run, RunBank


class InvalidEvent(ValueError):
    """The body is not a city event we can store."""


@dataclass(frozen=True)
class IngestResult:
    run_uid: uuid.UUID
    n: int
    stored: bool  # False when the event was a duplicate


def sha256(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def parse_city_time(value: object) -> datetime | None:
    if not isinstance(value, str):
        return None
    try:
        return datetime.fromisoformat(value)
    except ValueError:
        return None


def validate_event(event: object) -> tuple[str, int, str]:
    if not isinstance(event, dict):
        raise InvalidEvent("An event must be a JSON object")
    run_id, n, kind = event.get("run_id"), event.get("n"), event.get("kind")
    if not isinstance(run_id, str) or not run_id:
        raise InvalidEvent("Missing run_id")
    if not isinstance(n, int) or isinstance(n, bool) or n < 0:
        raise InvalidEvent("Missing or invalid n")
    if not isinstance(kind, str) or not kind:
        raise InvalidEvent("Missing kind")
    return run_id, n, kind


async def ingest_event(
    session: AsyncSession, source_id: str, event: dict, *, via: str = "PUSH"
) -> IngestResult:
    """Attach the event to its run and store it once. Runs inside the caller's transaction."""
    run_id, n, kind = validate_event(event)
    # Serialise work on one city run id, so four BANK_JOINED events arriving together
    # cannot create four runs.
    await session.execute(
        text("SELECT pg_advisory_xact_lock(hashtext(:key))"), {"key": f"{source_id}:{run_id}"}
    )
    run = await _resolve_run(session, source_id, run_id, kind, event)

    stored = await _insert_event(session, run, n, kind, event, via)
    if kind == EventKind.BANK_JOINED:
        await _remember_bank(session, run, n, event)
    _advance_clock(run, parse_city_time(event.get("at")))
    if stored:
        run.contiguous_n = await _contiguous_n(session, run)
    return IngestResult(run.run_uid, n, stored)


async def _resolve_run(
    session: AsyncSession, source_id: str, run_id: str, kind: str, event: dict
) -> Run:
    open_run = await session.scalar(
        select(Run).where(
            Run.source_id == source_id, Run.city_run_id == run_id, Run.state == RunState.OPEN
        )
    )
    if open_run is not None and kind == EventKind.BANK_JOINED:
        known = await session.get(RunBank, (open_run.run_uid, event.get("bank")))
        if known is not None and known.token_sha256 != sha256(str(event.get("token"))):
            open_run.state = RunState.SUPERSEDED
            await session.flush()
            open_run = None
    if open_run is not None:
        return open_run
    if kind != EventKind.BANK_JOINED:
        # A late event for a run that already ended stays with that run.
        latest = await session.scalar(
            select(Run)
            .where(Run.source_id == source_id, Run.city_run_id == run_id)
            .order_by(Run.created_at.desc())
            .limit(1)
        )
        if latest is not None:
            return latest
    run = Run(source_id=source_id, city_run_id=run_id, state=RunState.OPEN, contiguous_n=0)
    session.add(run)
    await session.flush()
    return run


async def _insert_event(
    session: AsyncSession, run: Run, n: int, kind: str, event: dict, via: str
) -> bool:
    statement = (
        insert(Event)
        .values(
            run_uid=run.run_uid,
            n=n,
            kind=kind,
            at_city=parse_city_time(event.get("at")),
            via=via,
            payload=strip_one_time_code(event),
        )
        .on_conflict_do_nothing(index_elements=[Event.run_uid, Event.n])
        .returning(Event.n)
    )
    return (await session.execute(statement)).first() is not None


async def _remember_bank(session: AsyncSession, run: Run, n: int, event: dict) -> None:
    token = str(event.get("token", ""))
    statement = (
        insert(RunBank)
        .values(
            run_uid=run.run_uid,
            bank=str(event.get("bank")),
            token=token,
            token_sha256=sha256(token),
            joined_n=n,
        )
        .on_conflict_do_nothing(index_elements=[RunBank.run_uid, RunBank.bank])
    )
    await session.execute(statement)


def _advance_clock(run: Run, at_city: datetime | None) -> None:
    if at_city is None:
        return
    if run.clock_city_at is None or at_city > run.clock_city_at:
        run.clock_city_at = at_city
        run.clock_real_at = datetime.now(UTC)


async def _contiguous_n(session: AsyncSession, run: Run) -> int:
    """Largest k such that events 1..k are all stored (catch-up starts after it)."""
    numbers = await session.scalars(
        select(Event.n)
        .where(Event.run_uid == run.run_uid, Event.n > run.contiguous_n)
        .order_by(Event.n)
    )
    k = run.contiguous_n
    for number in numbers:
        if number != k + 1:
            break
        k = number
    return k


async def mark_run_ended(session: AsyncSession, run_uid: uuid.UUID) -> None:
    await session.execute(
        update(Run)
        .where(Run.run_uid == run_uid, Run.state == RunState.OPEN)
        .values(state=RunState.ENDED, status_city="ENDED")
    )
