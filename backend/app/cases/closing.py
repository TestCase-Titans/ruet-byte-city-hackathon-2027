"""Close a case when nothing is pending, with an outcome computed from the ledger (plan R4, 6.5).

A case whose money was not frozen can never close as RECOVERED. Temporary, requested and
under-review amounts never count as saved. An unsure case that froze nothing closes as
REJECTED, never as LOST (plan 6.2).
"""

from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.audit.steps import record_step
from app.cases.allocation import allocate
from app.cases.templates import NON_OWNER_RECEIVED, caller_message, pick
from app.city.client import CityClients, CityRequestError
from app.contract import ActionState, Outcome
from app.ledger.ledger import MIN_REQUEST_TAKA, frozen_permanently
from app.models import Action, Case, Doubt, Evidence, LedgerEntry, Message, Run, Theft

CLOSE_BEFORE_END_MINUTES = 3
OPEN_LEDGER_STATES = (
    "RESERVED",
    "REQUESTED",
    "UNCERTAIN",
    "ACTIVE_TEMP",
    "CONFIRMING",
    "UNDER_REVIEW",
)
IN_FLIGHT = (
    ActionState.SENDING,
    ActionState.SENT,
    ActionState.RETRY_WAIT,
    ActionState.UNCERTAIN,
    ActionState.ADOPTED,
)
BLOCKING_TYPES = ("REQUEST_FREEZE", "CONFIRM_FREEZE", "ESCALATE", "LIST_REQUESTS", "RELEASE_FREEZE")


def compute_outcome(frozen: int, stolen: int, theft_score: int | None) -> str:
    if stolen > 0 and frozen >= stolen:
        return Outcome.RECOVERED
    if frozen > 0:
        return Outcome.PARTIAL
    if (theft_score or 0) >= 4:
        return Outcome.LOST
    return Outcome.REJECTED


async def _ready(session: AsyncSession, case: Case, theft: Theft | None, engine: dict) -> bool:
    if theft is None or "traced_at" not in engine:
        return False
    in_flight = await session.scalar(
        select(Action.action_uid)
        .where(
            Action.case_uid == case.case_uid,
            Action.state.in_(list(IN_FLIGHT)),
            Action.type.in_(BLOCKING_TYPES),
        )
        .limit(1)
    )
    if in_flight is not None:
        return False
    open_ledger = await session.scalar(
        select(LedgerEntry.ledger_uid)
        .where(LedgerEntry.theft_uid == theft.theft_uid, LedgerEntry.state.in_(OPEN_LEDGER_STATES))
        .limit(1)
    )
    if open_ledger is not None:
        return False
    if await frozen_permanently(session, theft.theft_uid) >= theft.stolen > 0:
        return True
    # Anything still freezable that we have not asked for yet (or wait evidence for) blocks.
    targets = allocate(engine.get("nodes", {}), theft.stolen, (theft.theft_score or 0) >= 4)
    for account_id, target in targets.items():
        if target < MIN_REQUEST_TAKA:
            continue
        tried = await session.scalar(
            select(LedgerEntry.ledger_uid)
            .where(LedgerEntry.theft_uid == theft.theft_uid, LedgerEntry.account_id == account_id)
            .limit(1)
        )
        if tried is None:
            return False
    return True


async def maybe_close(
    clients: CityClients,
    session: AsyncSession,
    run: Run,
    case: Case,
    theft: Theft | None,
    engine: dict,
    now: datetime,
) -> None:
    if case.state == "CLOSED" or case.city_case_id is None:
        return
    if case.state == "REVIEW":
        reviewing = (
            await session.scalar(
                select(LedgerEntry.ledger_uid)
                .where(
                    LedgerEntry.theft_uid == theft.theft_uid,
                    LedgerEntry.state.in_(["UNDER_REVIEW", "CONFIRMING"]),
                )
                .limit(1)
            )
            if theft
            else None
        )
        if reviewing is None:
            case.state = "CLOSED"  # already closed in the city; the review is done
            await record_step(
                session,
                run_uid=run.run_uid,
                case_uid=case.case_uid,
                type="CLOSE",
                summary="Review finished: freezes confirmed under the new rule",
                city_time=now,
            )
        return
    ending = run.ends_at_city is not None and run.ends_at_city - now <= timedelta(
        minutes=CLOSE_BEFORE_END_MINUTES
    )
    if case.kind == "THEFT" and not ending and not await _ready(session, case, theft, engine):
        return
    if case.kind == "RELEASE":
        release = engine.get("release", {})
        if not release.get("outcome") and not ending:
            return
        outcome = release.get("outcome") or Outcome.RELEASE_REFUSED
        amount = int(release.get("amount", 0))
        await close_case(clients, session, run, case, None, engine, now, outcome, amount, amount)
        return
    if case.kind == "THEFT":
        frozen = await frozen_permanently(session, theft.theft_uid) if theft else 0
        stolen = theft.stolen if theft else 0
        outcome = case.outcome or compute_outcome(frozen, stolen, theft.theft_score if theft else 0)
    else:
        frozen = stolen = 0
        outcome = case.outcome or Outcome.REJECTED
    await close_case(clients, session, run, case, theft, engine, now, outcome, frozen, stolen)


async def close_case(
    clients: CityClients,
    session: AsyncSession,
    run: Run,
    case: Case,
    theft: Theft | None,
    engine: dict,
    now: datetime,
    outcome: str,
    frozen: int,
    stolen: int,
) -> None:
    first = await session.scalar(
        select(Message).where(Message.case_uid == case.case_uid).order_by(Message.at_city).limit(1)
    )
    language = (first.language if first else None) or "en"
    intake = (first.intake if first else None) or {}
    if intake.get("reporter_is_owner") is False:
        to_caller = pick(NON_OWNER_RECEIVED, language)
    else:
        to_caller = caller_message(outcome, language, frozen=frozen, stolen=stolen)
    report = await _report(session, case, theft, engine, outcome, frozen, stolen)
    evidence = await _evidence_ids(session, run, case, theft)
    client = clients.for_source(run.source_id)
    try:
        await client.post(
            f"/v1/runs/{run.city_run_id}/cases/{case.city_case_id}/close",
            {
                "outcome": outcome,
                "message_to_caller": to_caller,
                "report_to_bank": report,
                "evidence": evidence,
            },
            run_id=run.city_run_id,
        )
    except CityRequestError as exc:
        if exc.error != "CASE_CLOSED":
            await record_step(
                session,
                run_uid=run.run_uid,
                case_uid=case.case_uid,
                type="CLOSE",
                summary=f"Close refused: {exc.error}",
                city_time=now,
                result=exc.message,
            )
            return
    case.state = "CLOSED"
    case.outcome = outcome
    case.closed_at_city = now
    await record_step(
        session,
        run_uid=run.run_uid,
        case_uid=case.case_uid,
        type="CLOSE",
        summary=f"Closed as {outcome}: {frozen:,} of {stolen:,} Tk frozen permanently",
        city_time=now,
        reason=report,
        evidence=evidence,
        detail={"message_to_caller": to_caller, "closed_real": datetime.now(UTC).isoformat()},
    )


async def _report(
    session: AsyncSession,
    case: Case,
    theft: Theft | None,
    engine: dict,
    outcome: str,
    frozen: int,
    stolen: int,
) -> str:
    release = engine.get("release")
    if release:
        return (
            f"Outcome {outcome}. Request to lift freeze {release.get('freeze_id')} "
            f"({release.get('amount', 0):,} Tk) at {release.get('account_id')}. Frozen payment "
            f"{release.get('payment_ref')} from {release.get('sender')}; similar earlier payments "
            f"from the same sender in {release.get('similar_months')} month(s); first-time sender: "
            f"{release.get('contradicted')}."
        )
    lines = [f"Outcome {outcome}. Proven stolen: {stolen:,} Tk. Frozen permanently: {frozen:,} Tk."]
    if theft is not None:
        lines.append(
            f"Theft score {theft.theft_score} from transfers {', '.join(theft.seed_refs)}."
        )
    for account_id, info in engine.get("nodes", {}).items():
        lines.append(
            f"{account_id} ({info['bank']}): held {info['s_min']:,}–{info['s_max']:,} Tk, "
            f"verdict {info['verdict']}, signals {', '.join(info['signals']) or 'none'}."
        )
    cash = engine.get("cash")
    if cash and cash[1]:
        lines.append(f"Withdrawn as cash before a freeze: {cash[0]:,}–{cash[1]:,} Tk.")
    doubts = await session.scalars(select(Doubt.text).where(Doubt.case_uid == case.case_uid))
    doubt_list = list(doubts)
    if doubt_list:
        lines.append("Unsure about: " + "; ".join(doubt_list))
    return " ".join(lines)[:3900]


async def _evidence_ids(
    session: AsyncSession, run: Run, case: Case, theft: Theft | None
) -> list[str]:
    ids: list[str] = list(theft.seed_refs) if theft else []
    rows = await session.scalars(
        select(Evidence.evidence_id).where(
            Evidence.run_uid == run.run_uid,
            Evidence.case_uid == case.case_uid,
            Evidence.kind.in_(["ST", "F", "AP"]),
        )
    )
    ids.extend(rows)
    return list(dict.fromkeys(ids))
