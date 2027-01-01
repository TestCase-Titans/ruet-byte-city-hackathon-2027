"""Events that report back on our work: action results, caller updates, watched transfers and
lapsed freezes. Each updates state and asks the engine to run again."""

from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.audit.steps import add_doubt, record_step
from app.city.client import CityError
from app.contract import ActionState, EventKind
from app.files.pdf import read_pdf
from app.jobs.dispatch import HandlerContext, handles
from app.jobs.queue import enqueue_advance, flag_retrace
from app.llm.client import get_llm
from app.log import get_logger
from app.models import (
    Action,
    Case,
    CaseMessage,
    Evidence,
    Freeze,
    LedgerEntry,
    Rule,
    Run,
    RunDocument,
    Theft,
    Transfer,
)
from app.policy.rules import library, replacement_rules
from app.runs.identity import parse_city_time

log = get_logger(__name__)


def _temp_minutes(bank: str, basis: str | None) -> int:
    for rule in library().for_action(bank, "REQUEST_FREEZE"):
        if rule.doc_id == basis and rule.temp_minutes:
            return rule.temp_minutes
    return 20


async def _store_evidence(
    session: AsyncSession,
    run: Run,
    case_uid,
    evidence_id: str,
    kind: str,
    message_id: str | None = None,
    summary: str | None = None,
    payload: dict | None = None,
) -> None:
    await session.execute(
        insert(Evidence)
        .values(
            run_uid=run.run_uid,
            evidence_id=evidence_id,
            kind=kind,
            case_uid=case_uid,
            message_id=message_id,
            summary=summary,
            payload=payload,
        )
        .on_conflict_do_nothing(index_elements=[Evidence.run_uid, Evidence.evidence_id])
    )


async def _check_report(
    context: HandlerContext, session: AsyncSession, run: Run, case_uid, attachment: dict
) -> dict:
    """Does a police report name this theft? Its transfer ids or amounts must match the records
    (plan 6.6). A report we cannot read still counts, with a doubt; a mismatch does not count."""
    theft = await session.scalar(select(Theft).where(Theft.case_uid == case_uid))
    if theft is None or not attachment.get("url"):
        return {"check": "UNREAD"}
    try:
        content = await context.clients.for_source(run.source_id).get_bytes(
            attachment["url"], run_id=run.city_run_id
        )
        facts = await read_pdf(content, get_llm(), session, run.run_uid, case_uid)
    except (CityError, ValueError, KeyError):
        return {"check": "UNREAD"}
    if facts.source == "NONE" or not (facts.transfer_ids or facts.amounts):
        return {"check": "UNREAD"}
    amounts = {theft.stolen, theft.claimed or 0}
    for ref in theft.seed_refs:
        tx = await session.get(Transfer, (run.run_uid, ref))
        if tx is not None:
            amounts.add(tx.amount)
    named = set(facts.transfer_ids) & set(theft.seed_refs)
    same_amount = {a for a in facts.amounts if any(abs(a - b) <= 1 for b in amounts if b)}
    check = "MATCH" if (named or same_amount) else "MISMATCH"
    return {
        "check": check,
        "transfers": sorted(named),
        "amounts": sorted(same_amount),
        "read_by": facts.source,
    }


async def _store_files(
    context: HandlerContext,
    session: AsyncSession,
    run: Run,
    case_uid,
    attachments: list[dict],
    *,
    police_report: bool,
    message_id: str | None = None,
) -> None:
    for attachment in attachments:
        payload = None
        if police_report:
            payload = await _check_report(context, session, run, case_uid, attachment)
            if payload["check"] == "MISMATCH":
                await add_doubt(
                    session,
                    case_uid,
                    f"The police report {attachment['id']} names none of this theft's transfers "
                    "or amounts: not used as evidence",
                    "HIGH",
                )
            elif payload["check"] == "UNREAD":
                await add_doubt(
                    session,
                    case_uid,
                    f"The police report {attachment['id']} could not be read to check it",
                    "MEDIUM",
                )
        await _store_evidence(
            session,
            run,
            case_uid,
            attachment["id"],
            "F",
            message_id=message_id,
            summary=attachment.get("name"),
            payload=payload,
        )


async def _upsert_freeze(session, run, ledger: LedgerEntry, case_uid, at_city) -> None:
    row = await session.get(Freeze, (run.run_uid, ledger.freeze_id))
    if row is None:
        row = Freeze(
            run_uid=run.run_uid,
            freeze_id=ledger.freeze_id,
            account_id=ledger.account_id,
            amount=ledger.amount,
            kind=ledger.kind or "",
            basis=ledger.basis,
            status="ACTIVE",
            case_uid=case_uid,
            ledger_uid=ledger.ledger_uid,
            accepted_at_city=at_city,
        )
        session.add(row)
    row.kind = ledger.kind or row.kind
    row.status = "ACTIVE"
    row.expires_at_city = ledger.expires_at_city
    row.updated_at = datetime.now(UTC)


@handles(EventKind.ACTION_RESULT)
async def on_action_result(
    context: HandlerContext, session: AsyncSession, run: Run, event: dict
) -> None:
    action = await session.scalar(
        select(Action).where(
            Action.run_uid == run.run_uid, Action.city_action_id == event.get("action_id")
        )
    )
    if action is None:
        log.warning("result_for_unknown_action", action_id=event.get("action_id"))
        return
    result = event.get("result") or {}
    at_city = parse_city_time(event.get("at"))
    action.result = result
    action.state = ActionState.DONE
    action.done_at = datetime.now(UTC)
    case = await session.get(Case, action.case_uid) if action.case_uid else None
    ledger = await session.scalar(
        select(LedgerEntry).where(LedgerEntry.action_uid == action.action_uid)
    )
    status = result.get("status")
    summary = f"{action.type} result: {status or 'done'}"

    if action.type == "REQUEST_FREEZE" and ledger is not None:
        if status == "ACCEPTED":
            ledger.freeze_id = result.get("freeze_id")
            ledger.kind = result.get("kind")
            if ledger.kind == "TEMPORARY":
                ledger.state = "ACTIVE_TEMP"
                if at_city is not None:
                    minutes = _temp_minutes(ledger.bank, ledger.basis)
                    ledger.expires_at_city = at_city + timedelta(minutes=minutes)
                if result.get("renewed"):
                    ledger.renewals += 1
            else:
                ledger.state = "ACTIVE_PERM"
                ledger.expires_at_city = None
            await _upsert_freeze(session, run, ledger, action.case_uid, at_city)
            summary = (
                f"Freeze {ledger.freeze_id} ACCEPTED, {ledger.kind}, "
                f"{ledger.amount:,} Tk at {ledger.account_id}"
            )
        elif ledger.state != "ACTIVE_TEMP":  # a refused renewal leaves the freeze as it was
            ledger.state = "REJECTED"
            reason = result.get("reason")
            summary = f"Freeze at {ledger.account_id} REJECTED: {reason}"
            if case is not None:
                await add_doubt(
                    session,
                    case.case_uid,
                    f"{ledger.bank} refused a freeze at {ledger.account_id}: {reason}",
                    "HIGH",
                )
                if reason == "INSUFFICIENT_BALANCE":
                    await flag_retrace(session, case.case_uid)
    elif action.type == "CONFIRM_FREEZE" and ledger is not None:
        if status == "ACCEPTED":
            ledger.state = "ACTIVE_PERM"
            ledger.kind = "PERMANENT"
            ledger.basis = action.body.get("basis", ledger.basis)
            await _upsert_freeze(session, run, ledger, action.case_uid, at_city)
            summary = f"Freeze {ledger.freeze_id} confirmed: now PERMANENT"
        else:
            reason = result.get("reason")
            if reason == "FREEZE_ENDED":
                ledger.state = "LAPSED"
            else:  # back to where it was: temporary, or permanent under review
                ledger.state = "UNDER_REVIEW" if ledger.kind == "PERMANENT" else "ACTIVE_TEMP"
            summary = f"Confirmation of {ledger.freeze_id} REJECTED: {reason}"
            if case is not None:
                await add_doubt(session, case.case_uid, summary, "HIGH")
    elif action.type == "ASK_CALLER" and case is not None:
        if status == "AVAILABLE" and result.get("evidence_id"):
            await _store_evidence(
                session,
                run,
                case.case_uid,
                result["evidence_id"],
                "ST",
                summary=(result.get("text") or "")[:300],
            )
            await _store_files(
                context,
                session,
                run,
                case.case_uid,
                result.get("attachments") or [],
                police_report=action.body.get("info") == "POLICE_REPORT",
            )
        summary = f"Caller answer ({action.body.get('info')}): {status}"
    elif action.type == "ESCALATE" and case is not None:
        if status == "APPROVED":
            await _store_evidence(
                session,
                run,
                case.case_uid,
                result["evidence_id"],
                "AP",
                payload={"account_id": result.get("account_id"), "amount": result.get("amount")},
            )
        else:
            await add_doubt(
                session, case.case_uid, f"Approval refused: {result.get('reason')}", "HIGH"
            )
    elif action.type == "LIST_REQUESTS" and case is not None:
        summary = await _reconcile_uncertain(session, run, case, result, at_city)

    if case is not None:
        await record_step(
            session,
            run_uid=run.run_uid,
            case_uid=case.case_uid,
            type="RESULT",
            summary=summary,
            city_time=at_city,
            result=status,
            detail={"action": action.type, "result": result},
        )
        await enqueue_advance(session, run.run_uid, case.case_uid)


async def _reconcile_uncertain(session, run, case, result: dict, at_city) -> str:
    """Plan R4 after a 504: adopt a listed request, or declare it missing after two checks."""
    requests = result.get("requests") or []
    uncertain = await session.scalars(
        select(Action).where(
            Action.case_uid == case.case_uid,
            Action.state.in_([ActionState.UNCERTAIN, ActionState.ADOPTED]),
            Action.type == "REQUEST_FREEZE",
        )
    )
    notes = []
    for action in uncertain:
        ledger = await session.scalar(
            select(LedgerEntry).where(LedgerEntry.action_uid == action.action_uid)
        )
        match = next(
            (
                item
                for item in requests
                if item.get("account_id") == action.body.get("account_id")
                and int(item.get("amount", -1)) == int(action.body.get("amount", -2))
                and item.get("basis") == action.body.get("basis")
            ),
            None,
        )
        checks = (case.engine or {}).get("listed_for", []).count(str(action.action_uid))
        if match is not None:
            if match.get("status") == "PENDING":
                action.state = ActionState.ADOPTED
                notes.append(f"adopted pending request at {action.body.get('account_id')}")
                continue
            action.state = ActionState.DONE
            action.result = match
            if ledger is not None:
                if match.get("status") == "ACCEPTED":
                    ledger.freeze_id = match.get("freeze_id")
                    ledger.kind = match.get("kind")
                    ledger.state = "ACTIVE_TEMP" if ledger.kind == "TEMPORARY" else "ACTIVE_PERM"
                    if ledger.kind == "TEMPORARY" and at_city is not None:
                        ledger.expires_at_city = at_city + timedelta(
                            minutes=_temp_minutes(ledger.bank, ledger.basis)
                        )
                    await _upsert_freeze(session, run, ledger, case.case_uid, at_city)
                else:
                    ledger.state = "REJECTED"
            notes.append(
                f"found timed-out request at {action.body.get('account_id')}: {match.get('status')}"
            )
        elif action.state == ActionState.UNCERTAIN and checks >= 2:
            action.state = ActionState.FAILED
            action.error = "NOT_LISTED_TWICE"
            if ledger is not None:
                ledger.state = "FAILED"
            await flag_retrace(session, case.case_uid)
            notes.append(f"timed-out request at {action.body.get('account_id')} never arrived")
    return "LIST_REQUESTS: " + ("; ".join(notes) if notes else "nothing to reconcile")


@handles(EventKind.CALLER_UPDATE)
async def on_caller_update(
    context: HandlerContext, session: AsyncSession, run: Run, event: dict
) -> None:
    link = await session.get(CaseMessage, (run.run_uid, event.get("message_id")))
    if link is None:
        return
    if event.get("evidence_id"):
        await _store_evidence(
            session,
            run,
            link.case_uid,
            event["evidence_id"],
            "ST",
            message_id=event.get("message_id"),
            summary=(event.get("text") or "")[:300],
        )
    await _store_files(
        context,
        session,
        run,
        link.case_uid,
        event.get("attachments") or [],
        police_report=event.get("info") == "POLICE_REPORT",
        message_id=event.get("message_id"),
    )
    await record_step(
        session,
        run_uid=run.run_uid,
        case_uid=link.case_uid,
        type="RESULT",
        summary=f"Caller sent {event.get('info')} later",
        city_time=parse_city_time(event.get("at")),
    )
    await enqueue_advance(session, run.run_uid, link.case_uid)


@handles(EventKind.TRANSFER_SEEN)
async def on_transfer_seen(
    _context: HandlerContext, session: AsyncSession, run: Run, event: dict
) -> None:
    watch = await session.scalar(
        select(Action).where(
            Action.run_uid == run.run_uid, Action.city_action_id == event.get("action_id")
        )
    )
    if watch is None or watch.case_uid is None:
        return
    case = await session.get(Case, watch.case_uid)
    if case is None:
        return
    await flag_retrace(session, case.case_uid)
    transfer = event.get("transfer") or {}
    await record_step(
        session,
        run_uid=run.run_uid,
        case_uid=case.case_uid,
        type="RESULT",
        summary=f"Money moved on {event.get('account_id')}: {transfer.get('dir')} "
        f"{transfer.get('amount')} Tk ({transfer.get('ref')}); tracing again",
        city_time=parse_city_time(event.get("at")),
        evidence=[transfer.get("ref")],
    )
    await enqueue_advance(session, run.run_uid, case.case_uid)


@handles(EventKind.FREEZE_LAPSED)
async def on_freeze_lapsed(
    _context: HandlerContext, session: AsyncSession, run: Run, event: dict
) -> None:
    ledger = await session.scalar(
        select(LedgerEntry).where(
            LedgerEntry.run_uid == run.run_uid, LedgerEntry.freeze_id == event.get("freeze_id")
        )
    )
    if ledger is None:
        return
    ledger.state = "LAPSED"
    freeze = await session.get(Freeze, (run.run_uid, ledger.freeze_id))
    if freeze is not None:
        freeze.status = "LAPSED"
    action = await session.get(Action, ledger.action_uid) if ledger.action_uid else None
    if action is None or action.case_uid is None:
        return
    case = await session.get(Case, action.case_uid)
    await flag_retrace(session, case.case_uid)
    await add_doubt(
        session,
        case.case_uid,
        f"Temporary freeze {ledger.freeze_id} lapsed before it was confirmed",
        "HIGH",
    )
    await record_step(
        session,
        run_uid=run.run_uid,
        case_uid=case.case_uid,
        type="RESULT",
        summary=f"Freeze {ledger.freeze_id} LAPSED ({ledger.amount:,} Tk); "
        "checking what is still there",
        city_time=parse_city_time(event.get("at")),
    )
    await enqueue_advance(session, run.run_uid, case.case_uid)


@handles(EventKind.RULE_CHANGE)
async def on_rule_change(
    _context: HandlerContext, session: AsyncSession, run: Run, event: dict
) -> None:
    """A bank withdrew a rule in this run only (plan 7.4). Freezes under it must be confirmed
    again under the new document; a closed case accepts actions while it has such a freeze."""
    withdrawn = event.get("withdrawn")
    document = event.get("document") or {}
    new_id = document.get("id")
    at_city = parse_city_time(event.get("at"))
    if withdrawn:
        await session.merge(
            RunDocument(
                run_uid=run.run_uid,
                doc_id=withdrawn,
                withdrawn_at_city=at_city,
                from_rule_change_n=event["n"],
            )
        )
    if new_id:
        await session.merge(
            RunDocument(
                run_uid=run.run_uid, doc_id=new_id, payload=document, from_rule_change_n=event["n"]
            )
        )
        for spec in replacement_rules(withdrawn or "", new_id):
            session.add(
                Rule(
                    run_uid=run.run_uid,
                    doc_id=new_id,
                    bank=spec["bank"],
                    applies_to=spec["applies_to"],
                    spec=spec,
                    quote=spec["quote"],
                    parsed_by="FALLBACK",
                    confidence=0.3,
                )
            )
    touched = set()
    for item in event.get("freezes_under_review") or []:
        freeze_id = item if isinstance(item, str) else (item or {}).get("freeze_id")
        ledger = await session.scalar(
            select(LedgerEntry).where(
                LedgerEntry.run_uid == run.run_uid, LedgerEntry.freeze_id == freeze_id
            )
        )
        if ledger is None:
            continue
        ledger.state = "UNDER_REVIEW"
        freeze = await session.get(Freeze, (run.run_uid, freeze_id))
        if freeze is not None:
            freeze.status = "UNDER_REVIEW"
            if freeze.case_uid:
                touched.add(freeze.case_uid)
    bank = event.get("bank")
    open_cases = await session.scalars(
        select(Case).where(Case.run_uid == run.run_uid, Case.state != "CLOSED")
    )
    touched |= {case.case_uid for case in open_cases if bank in (case.banks_involved or [])}
    for case_uid in touched:
        case = await session.get(Case, case_uid)
        if case.state == "CLOSED":
            case.state = "REVIEW"  # acts again only to confirm its freezes under review
        await add_doubt(
            session,
            case_uid,
            f"{bank} withdrew {withdrawn} tonight; "
            f"its freezes must be confirmed again under {new_id}",
            "HIGH",
        )
        await record_step(
            session,
            run_uid=run.run_uid,
            case_uid=case_uid,
            type="RESULT",
            summary=f"RULE_CHANGE at {bank}: {withdrawn} withdrawn, {new_id} in force",
            city_time=at_city,
            basis=new_id,
        )
        await enqueue_advance(session, run.run_uid, case_uid)
