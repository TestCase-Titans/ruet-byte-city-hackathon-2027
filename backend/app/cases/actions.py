"""Send actions to the city and record them (plan R4). Every call that changes the city is an
action row first, and its `action_uid` is the `Idempotency-Key`.

- 202: SENT, with the city's `action_id` and `ready_at`.
- 503: RETRY_WAIT; it did not happen, the engine sends it again later.
- 504: UNCERTAIN; it may have happened. Never resend blindly: the engine reconciles it with
  `LIST_REQUESTS` (plan R4, "After a 504").
- other errors: FAILED, and a reservation stops counting.
"""

from datetime import UTC, datetime

from sqlalchemy.ext.asyncio import AsyncSession

from app.audit.steps import record_step
from app.city.client import BankTimeout, BankUnavailable, CityClients, CityRequestError
from app.contract import ActionState
from app.models import Action, Case, LedgerEntry, Run
from app.runs.clock import city_now
from app.runs.identity import parse_city_time


async def send_action(
    clients: CityClients,
    session: AsyncSession,
    run: Run,
    case: Case,
    action_type: str,
    body: dict,
    *,
    ledger: LedgerEntry | None = None,
    summary: str,
    reason: str | None = None,
    basis: str | None = None,
) -> Action:
    action = Action(
        run_uid=run.run_uid,
        case_uid=case.case_uid,
        type=action_type,
        body=body,
        state=ActionState.SENDING,
    )
    session.add(action)
    await session.flush()
    if ledger is not None:
        ledger.action_uid = action.action_uid
    await _post(clients, session, run, case, action, ledger)
    await record_step(
        session,
        run_uid=run.run_uid,
        case_uid=case.case_uid,
        type="ACTION",
        summary=summary,
        city_time=city_now(run),
        reason=reason,
        basis=basis,
        evidence=list(body.get("evidence", [])),
        result=action.state if action.error is None else f"{action.state}: {action.error}",
        detail={"type": action_type, "body": body, "action_id": action.city_action_id},
    )
    return action


async def resend_action(
    clients: CityClients,
    session: AsyncSession,
    run: Run,
    case: Case,
    action: Action,
    ledger: LedgerEntry | None,
) -> None:
    """Send an action again after a 503. Never used after a 504."""
    await _post(clients, session, run, case, action, ledger)


async def _post(
    clients: CityClients,
    session: AsyncSession,
    run: Run,
    case: Case,
    action: Action,
    ledger: LedgerEntry | None,
) -> None:
    client = clients.for_source(run.source_id)
    action.attempts += 1
    try:
        response = await client.post(
            f"/v1/runs/{run.city_run_id}/cases/{case.city_case_id}/actions",
            {"type": action.type, **action.body},
            run_id=run.city_run_id,
            idempotency_key=str(action.action_uid),
        )
    except BankUnavailable as exc:
        action.state = ActionState.RETRY_WAIT
        action.error = exc.error
        return
    except BankTimeout as exc:
        action.state = ActionState.UNCERTAIN
        action.error = exc.error
        if ledger is not None and ledger.state in ("RESERVED", "REQUESTED"):
            ledger.state = "UNCERTAIN"
        return
    except CityRequestError as exc:
        action.state = ActionState.FAILED
        action.error = exc.error
        action.done_at = datetime.now(UTC)
        if ledger is not None and ledger.state in ("RESERVED", "REQUESTED"):
            ledger.state = "FAILED"
        return
    action.city_action_id = response.get("action_id")
    action.ready_at_city = parse_city_time(response.get("ready_at"))
    action.state = ActionState.SENT
    action.error = None
    action.sent_at = datetime.now(UTC)
    if ledger is not None and ledger.state == "RESERVED":
        ledger.state = "REQUESTED"
    await session.flush()
