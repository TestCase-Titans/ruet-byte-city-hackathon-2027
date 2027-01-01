"""The background worker: processes stored events in order and catches up after gaps or restarts.

Events of one run are handled in `n` order. A missing `n` holds later events back for at most
`max_gap_wait_seconds`; the catch-up loop usually fills the gap first (plan R3).
"""

import asyncio
import contextlib
from datetime import UTC, datetime, timedelta

from sqlalchemy import and_, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.city.client import BankTimeout, BankUnavailable, CityClients, CityRequestError
from app.config import get_settings
from app.contract import EventKind, RunState
from app.db import session_scope
from app.jobs.dispatch import HandlerContext, handler_for
from app.log import get_logger
from app.models import Event, Run, RunBank
from app.runs.identity import ingest_event, mark_run_ended, parse_city_time
from app.runs.lifecycle import connect_bank

log = get_logger(__name__)

MAX_ATTEMPTS = 5


class Worker:
    def __init__(self, clients: CityClients) -> None:
        self._clients = clients
        self._context = HandlerContext(clients=clients)
        self._settings = get_settings()
        self._stopping = asyncio.Event()

    async def run_forever(self) -> None:
        await asyncio.gather(self._event_loop(), self._catch_up_loop())

    def stop(self) -> None:
        self._stopping.set()

    # --- processing stored events ------------------------------------------------------

    async def _event_loop(self) -> None:
        while not self._stopping.is_set():
            try:
                handled = await self.process_pending_events()
            except Exception:
                log.exception("event_loop_error")
                handled = 0
            if handled == 0:
                await asyncio.sleep(self._settings.worker_poll_seconds)

    async def process_pending_events(self, limit: int = 50) -> int:
        handled = 0
        for _ in range(limit):
            if not await self._process_one():
                break
            handled += 1
        return handled

    async def _process_one(self) -> bool:
        gap_deadline = datetime.now(UTC) - timedelta(seconds=self._settings.max_gap_wait_seconds)
        async with session_scope() as session:
            row = (
                await session.execute(
                    select(Event, Run)
                    .join(Run, Run.run_uid == Event.run_uid)
                    .where(
                        Event.processed_at.is_(None),
                        Event.attempts < MAX_ATTEMPTS,
                        or_(Event.n <= Run.contiguous_n, Event.received_at < gap_deadline),
                    )
                    .order_by(Event.n, Event.received_at)
                    .limit(1)
                    .with_for_update(of=Event, skip_locked=True)
                )
            ).first()
            if row is None:
                return False
            event, run = row
            await self._handle(session, event, run)
            return True

    async def _handle(self, session: AsyncSession, event: Event, run: Run) -> None:
        handler = handler_for(event.kind)
        if handler is None:
            event.processed_at = datetime.now(UTC)
            event.error = "no handler"
            return
        try:
            async with session.begin_nested():
                await handler(self._context, session, run, event.payload)
        except Exception as exc:  # a failing handler must not stop the loop
            event.attempts += 1
            event.error = f"{type(exc).__name__}: {exc}"[:500]
            if event.attempts >= MAX_ATTEMPTS:
                event.processed_at = datetime.now(UTC)
            log.warning(
                "event_failed",
                run=run.city_run_id,
                n=event.n,
                kind=event.kind,
                attempts=event.attempts,
                error=event.error,
            )
            return
        event.processed_at = datetime.now(UTC)
        event.error = None

    # --- catch-up from the city's inbox ------------------------------------------------

    async def _catch_up_loop(self) -> None:
        while not self._stopping.is_set():
            try:
                await self.catch_up_once()
            except Exception:
                log.exception("catch_up_error")
            with contextlib.suppress(TimeoutError):
                await asyncio.wait_for(
                    self._stopping.wait(), timeout=self._settings.catch_up_every_seconds
                )

    async def catch_up_once(self) -> None:
        async with session_scope() as session:
            runs = list(await session.scalars(select(Run).where(Run.state == RunState.OPEN)))
        for run in runs:
            await self._catch_up_run(run)

    async def _catch_up_run(self, run: Run) -> None:
        try:
            client = self._clients.for_source(run.source_id)
        except KeyError:
            return
        try:
            inbox = await client.get(
                f"/v1/runs/{run.city_run_id}/inbox", run_id=run.city_run_id, params={"after": 0}
            )
            status = await client.get(f"/v1/runs/{run.city_run_id}", run_id=run.city_run_id)
        except CityRequestError as exc:
            if exc.error == "RUN_NOT_FOUND":
                async with session_scope() as session:
                    await mark_run_ended(session, run.run_uid)
            return
        except (BankUnavailable, BankTimeout):
            return

        added = 0
        for event in inbox.get("events", []):
            # Earlier events are already stored; BANK_JOINED is re-checked so that a new run
            # reusing this run id is noticed by its different tokens.
            if event.get("n", 0) <= run.contiguous_n and event.get("kind") != EventKind.BANK_JOINED:
                continue
            async with session_scope() as session:
                result = await ingest_event(session, run.source_id, event, via="INBOX")
                added += int(result.stored)
        if added:
            log.info("caught_up", run=run.city_run_id, events=added)

        async with session_scope() as session:
            fresh = await session.get(Run, run.run_uid)
            if fresh is None or fresh.state != RunState.OPEN:
                return
            fresh.status_city = status.get("status", fresh.status_city)
            at_city = parse_city_time(status.get("at"))
            if at_city is not None:
                fresh.clock_city_at = at_city
                fresh.clock_real_at = datetime.now(UTC)
            if fresh.status_city == "JOINING":
                await self._retry_unconnected_banks(session, fresh)

    async def _retry_unconnected_banks(self, session: AsyncSession, run: Run) -> None:
        banks = await session.scalars(
            select(RunBank).where(
                and_(
                    RunBank.run_uid == run.run_uid,
                    RunBank.connected_at.is_(None),
                    RunBank.connect_error.is_(None),
                )
            )
        )
        for bank in banks:
            await connect_bank(self._context, run, bank)
