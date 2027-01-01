"""Handlers for the run's own events: banks joining, the clock starting, the run ending."""

from datetime import UTC, datetime

from sqlalchemy.ext.asyncio import AsyncSession

from app.city.client import CityRequestError
from app.contract import EventKind, RunState
from app.jobs.dispatch import HandlerContext, handles
from app.log import get_logger
from app.models import Run, RunBank
from app.runs.identity import parse_city_time

log = get_logger(__name__)


async def connect_bank(context: HandlerContext, run: Run, bank: RunBank) -> None:
    """Send the bank's token back, so the clock can start (risk R1). No LLM on this path."""
    client = context.clients.for_source(run.source_id)
    try:
        await client.post(
            f"/v1/runs/{run.city_run_id}/banks/{bank.bank}/connect",
            {"token": bank.token},
            run_id=run.city_run_id,
        )
    except CityRequestError as exc:
        # TOKEN_INVALID or RUN_FINISHED will not get better by retrying.
        bank.connect_error = exc.error
        log.warning("bank_connect_refused", run=run.city_run_id, bank=bank.bank, error=exc.error)
        return
    bank.connected_at = datetime.now(UTC)
    bank.connect_error = None
    log.info("bank_connected", run=run.city_run_id, bank=bank.bank)


@handles(EventKind.BANK_JOINED)
async def on_bank_joined(
    context: HandlerContext, session: AsyncSession, run: Run, event: dict
) -> None:
    bank = await session.get(RunBank, (run.run_uid, event["bank"]))
    if bank is not None and bank.connected_at is None:
        await connect_bank(context, run, bank)


@handles(EventKind.RUN_STARTED)
async def on_run_started(
    _context: HandlerContext, _session: AsyncSession, run: Run, event: dict
) -> None:
    run.status_city = "RUNNING"
    run.starts_at_city = parse_city_time(event.get("starts_at"))
    run.ends_at_city = parse_city_time(event.get("ends_at"))
    run.seconds_per_minute = int(event.get("seconds_per_minute") or 9)
    log.info(
        "run_started",
        run=run.city_run_id,
        ends_at=event.get("ends_at"),
        seconds_per_minute=run.seconds_per_minute,
    )


@handles(EventKind.RUN_ENDED)
async def on_run_ended(
    _context: HandlerContext, _session: AsyncSession, run: Run, _event: dict
) -> None:
    run.status_city = "ENDED"
    if run.state == RunState.OPEN:
        run.state = RunState.ENDED
    log.info("run_ended", run=run.city_run_id)
