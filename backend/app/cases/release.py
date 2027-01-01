"""A request to lift a freeze (plan 6.9).

The story is not evidence; the records decide. A release needs a full identity check
(CN-02 §3: the owner passes it), the evidence the bank's release rule lists (7.1), and records
that support the caller: the same sender paid this account a similar amount before. A first-time
sender contradicts the story and the freeze stays (NB-M03 §2.3, DW-M02 §2.2). The caller is
never told which check failed (OH-M07 §3.4).
"""

from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.audit.steps import add_doubt, record_step
from app.cases.actions import send_action
from app.city.client import CityClient, CityClients, CityRequestError
from app.city.lookups import get_account_view
from app.contract import ActionState, Outcome
from app.jobs.queue import enqueue_advance
from app.log import get_logger
from app.models import (
    Action,
    Case,
    CaseMessage,
    Evidence,
    LedgerEntry,
    Message,
    Run,
    Taint,
    Theft,
)
from app.policy.gate import EvidenceBag
from app.policy.rules import RuleBook
from app.runs.clock import city_now
from app.tracing.model import AccountView

log = get_logger(__name__)

ACTIVE_FREEZE = ("STARTING", "ACTIVE")
SIMILAR = 0.20  # a payment within 20% counts as the same kind of payment
SUPPORTING_MONTHS = 2
STATEMENT_WAIT_MINUTES = 8


def _frozen_payment(view: AccountView, amount: int):
    """The incoming transfer the freeze most likely holds: same amount, most recent."""
    candidates = [tx for tx in view.transfers if tx.dir == "IN" and tx.amount == amount]
    if not candidates:
        candidates = [
            tx
            for tx in view.transfers
            if tx.dir == "IN" and abs(tx.amount - amount) <= 0.05 * amount
        ]
    return candidates[-1] if candidates else None


def judge_history(view: AccountView, payment) -> tuple[bool, bool, int]:
    """(supported, contradicted, earlier months with a similar payment from the same sender)."""
    if payment is None or not payment.other:
        return False, False, 0
    month_of_payment = payment.at.strftime("%Y-%m")
    months = {
        tx.at.strftime("%Y-%m")
        for tx in view.transfers
        if tx.dir == "IN"
        and tx.other == payment.other
        and tx.ref != payment.ref
        and tx.at.strftime("%Y-%m") != month_of_payment
        and abs(tx.amount - payment.amount) <= SIMILAR * payment.amount
    }
    earlier_any = any(
        tx.dir == "IN" and tx.other == payment.other and tx.ref != payment.ref
        for tx in view.transfers
    )
    supported = len(months) >= SUPPORTING_MONTHS
    contradicted = not earlier_any and payment.dealt_before is not True
    return supported, contradicted, len(months)


async def start_release(
    clients: CityClients,
    session: AsyncSession,
    run: Run,
    client: CityClient,
    message: Message,
) -> bool:
    """Open a release case for a freeze on the caller's own account. False if there is none."""
    now = city_now(run)
    found: tuple[AccountView, dict] | None = None
    for account_id in message.customer_accounts:
        view = await get_account_view(session, client, run, account_id, now_city=now)
        if view is None:
            continue
        for freeze in view.freezes:
            if freeze.get("status") in ACTIVE_FREEZE and (
                found is None or int(freeze.get("amount", 0)) > int(found[1].get("amount", 0))
            ):
                found = (view, freeze)
    if found is None:
        return False
    view, freeze = found
    amount = int(freeze.get("amount", 0))
    payment = _frozen_payment(view, amount)
    supported, contradicted, months = judge_history(view, payment)
    try:
        opened = await client.post(
            f"/v1/runs/{run.city_run_id}/cases",
            {"message_ids": [message.message_id]},
            run_id=run.city_run_id,
        )
    except CityRequestError as exc:
        log.warning("case_open_refused", message=message.message_id, error=exc.error)
        return True
    case = Case(
        run_uid=run.run_uid,
        city_case_id=opened.get("case_id"),
        kind="RELEASE",
        state="OPEN",
        banks_involved=[view.bank],
        victim_bank=view.bank,
        opened_at_city=now,
        engine={
            "release": {
                "freeze_id": freeze.get("freeze_id"),
                "account_id": view.account_id,
                "bank": view.bank,
                "amount": amount,
                "basis": freeze.get("basis"),
                "payment_ref": payment.ref if payment else None,
                "sender": payment.other if payment else None,
                "supported": supported,
                "contradicted": contradicted,
                "similar_months": months,
            }
        },
    )
    session.add(case)
    await session.flush()
    message.case_uid = case.case_uid
    session.add(
        CaseMessage(run_uid=run.run_uid, message_id=message.message_id, case_uid=case.case_uid)
    )
    history = (
        f"the frozen payment {payment.ref} came from {payment.other}, who paid a similar amount "
        f"in {months} earlier month(s)"
        if payment
        else "no incoming payment matches the freeze"
    )
    await record_step(
        session,
        run_uid=run.run_uid,
        case_uid=case.case_uid,
        type="DECISION",
        summary=f"Release request for {freeze.get('freeze_id')} ({amount:,} Tk) at "
        f"{view.account_id}: the caller owns the account",
        city_time=now,
        reason=f"Owning the account passes the identity check (CN-02 §3) but is not a reason to "
        f"release (BC-M04 §2.2). Records: {history}.",
        evidence=[view.account_id] + ([payment.ref] if payment else []),
    )
    await enqueue_advance(session, run.run_uid, case.case_uid)
    return True


async def advance_release(
    clients: CityClients,
    session: AsyncSession,
    run: Run,
    case: Case,
    engine: dict,
    now: datetime,
    book: RuleBook,
) -> None:
    release = engine.setdefault("release", {})
    if release.get("outcome"):
        return
    if not release.get("asked"):
        release["asked"] = True
        release["asked_at"] = now.isoformat()
        await send_action(
            clients,
            session,
            run,
            case,
            "ASK_CALLER",
            {"info": "SOURCE_OF_MONEY"},
            summary="ASK_CALLER SOURCE_OF_MONEY",
            reason="The release rules ask where the money came from (NB-M03 §2.1, DW-M02 §2.1)",
        )
        return

    statements = list(
        await session.scalars(
            select(Evidence.evidence_id).where(
                Evidence.run_uid == run.run_uid,
                Evidence.case_uid == case.case_uid,
                Evidence.kind == "ST",
            )
        )
    )
    ask = await session.scalar(
        select(Action).where(Action.case_uid == case.case_uid, Action.type == "ASK_CALLER")
    )
    waited = now - datetime.fromisoformat(release["asked_at"]) >= timedelta(
        minutes=STATEMENT_WAIT_MINUTES
    )
    answered_none = ask is not None and (ask.result or {}).get("status") == "NONE"
    if not statements and not answered_none and not waited:
        return

    if "decision" not in release:
        await _decide(clients, session, run, case, release, statements, now, book)
        return

    action = await session.scalar(
        select(Action).where(Action.case_uid == case.case_uid, Action.type == "RELEASE_FREEZE")
    )
    if action is None or action.state in (ActionState.SENT, ActionState.SENDING):
        return
    status = (action.result or {}).get("status")
    if status == "ACCEPTED":
        release["outcome"] = Outcome.RELEASED
        ledger = await session.scalar(
            select(LedgerEntry).where(
                LedgerEntry.run_uid == run.run_uid, LedgerEntry.freeze_id == release["freeze_id"]
            )
        )
        if ledger is not None:
            ledger.state = "RELEASED"  # our own earlier freeze was wrong; stop counting it
    else:
        release["outcome"] = Outcome.RELEASE_REFUSED
        await add_doubt(
            session,
            case.case_uid,
            f"The bank refused the release: {(action.result or {}).get('reason') or action.error}",
            "HIGH",
        )


async def _decide(
    clients: CityClients,
    session: AsyncSession,
    run: Run,
    case: Case,
    release: dict,
    statements: list[str],
    now: datetime,
    book: RuleBook,
) -> None:
    bank = release["bank"]
    rules = book.for_action(bank, "RELEASE_FREEZE")
    bag = EvidenceBag(
        trace_refs=[release["payment_ref"]] if release.get("payment_ref") else [],
        account_checked=True,
        account_id=release["account_id"],
        statements=statements,
    )
    evidence: list[str] = []
    missing: list[str] = []
    for kind in rules[0].evidence if rules else ():
        ids = bag.ids_for(kind)
        if ids:
            evidence.extend(ids)
        else:
            missing.append(kind)
    plan_ok = bool(rules) and not missing
    # A staged history: the "regular" sender itself received stolen money tonight. Earlier
    # payments from a mule do not support the story, so the freeze stays.
    sender = release.get("sender")
    if sender and release["supported"]:
        tainted = await session.scalar(
            select(Taint.account_id)
            .join(Theft, Theft.theft_uid == Taint.theft_uid)
            .where(Theft.run_uid == run.run_uid, Taint.account_id == sender)
            .limit(1)
        )
        if tainted is not None:
            release["supported"] = False
            release["contradicted"] = True
            await add_doubt(
                session,
                case.case_uid,
                f"The sender {sender} of the frozen payment is itself in a theft trace tonight",
                "HIGH",
            )
    if release["supported"] and not release["contradicted"] and plan_ok:
        release["decision"] = "RELEASE"
        reason = (
            f"The same sender paid this account a similar amount in "
            f"{release['similar_months']} earlier months, so the records support the caller"
        )
        await record_step(
            session,
            run_uid=run.run_uid,
            case_uid=case.case_uid,
            type="DECISION",
            summary=f"Release {release['freeze_id']}",
            city_time=now,
            reason=reason,
            basis=rules[0].doc_id,
            evidence=evidence,
            alternatives=["Keep the freeze: the records do not point to theft"],
        )
        await send_action(
            clients,
            session,
            run,
            case,
            "RELEASE_FREEZE",
            {"freeze_id": release["freeze_id"], "reason": reason, "evidence": evidence},
            summary=f"RELEASE_FREEZE {release['freeze_id']}",
            basis=rules[0].doc_id,
        )
        return
    release["decision"] = "REFUSE"
    release["outcome"] = Outcome.RELEASE_REFUSED
    if release["contradicted"]:
        why = (
            "the frozen payment came from a first-time sender, so the records contradict the story"
        )
    elif missing or not rules:
        why = f"the release rule needs {', '.join(missing) or 'evidence we do not have'}"
    else:
        why = "the records neither support nor contradict the story"
        await add_doubt(
            session,
            case.case_uid,
            "Release refused for now: records unclear; an officer should look",
            "MEDIUM",
        )
    await record_step(
        session,
        run_uid=run.run_uid,
        case_uid=case.case_uid,
        type="DECISION",
        summary=f"Keep freeze {release['freeze_id']}",
        city_time=now,
        reason=f"Refused because {why} (NB-M03 §2.3, DW-M02 §2.2). The caller is not "
        "told which check failed (OH-M07 §3.4).",
        evidence=evidence,
    )
