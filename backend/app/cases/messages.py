"""MESSAGE events: store, classify, and either reply or open a theft case (plan §5, 6.1, 6.2)."""

from datetime import timedelta

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.audit.steps import add_doubt, record_step
from app.cases import intake_rules as rules
from app.cases.actions import send_action
from app.cases.closing import close_case
from app.cases.question import answer_question
from app.cases.release import start_release
from app.cases.templates import reply_for
from app.city.client import CityClient, CityRequestError
from app.city.lookups import get_account_view, get_transfer
from app.contract import EventKind, Outcome, bank_of_account
from app.files.pdf import read_pdf
from app.jobs.dispatch import HandlerContext, handles
from app.jobs.queue import enqueue_advance
from app.llm.client import get_llm
from app.llm.tasks import llm_intake
from app.log import get_logger
from app.models import Case, CaseMessage, LlmCall, Message, Run, RunBank, Theft, Transfer
from app.runs.clock import city_now
from app.runs.identity import parse_city_time
from app.tracing.scores import MuleContext, TheftInput, mule_score, theft_score
from app.tracing.tracer import Inflow, compute_node

log = get_logger(__name__)
TONIGHT_HOURS = 12


@handles(EventKind.MESSAGE)
async def on_message(context: HandlerContext, session: AsyncSession, run: Run, event: dict) -> None:
    if await session.get(Message, (run.run_uid, event["id"])) is not None:
        return
    customer = event.get("customer") or {}
    intake = rules.classify(
        event.get("text", ""),
        transfer_ref=event.get("transfer_ref"),
        has_attachments=bool(event.get("attachments")),
    )
    if intake.kind == rules.UNCLEAR:
        # The LLM is asked only when the keywords cannot tell (plan §10: money only where needed).
        answer = await llm_intake(
            get_llm(),
            session,
            event.get("text", ""),
            run.run_uid,
            sender_name=customer.get("name", ""),
        )
        if answer is not None:
            data, result = answer
            intake.kind = data["kind"]
            intake.language = data.get("language", intake.language)
            intake.claimed_amount = data.get("claimed_amount") or intake.claimed_amount
            intake.tricked = bool(data.get("tricked"))
            intake.self_mistake = bool(data.get("self_mistake")) and not intake.tricked
            intake.about_other_person = bool(data.get("about_other_person"))
            intake.reports_for_relative = bool(data.get("reports_for_relative"))
            intake.source = f"LLM:{result.model}"
    foreign = [a for a in intake.account_ids if a not in customer.get("accounts", [])]
    if foreign and intake.kind in (rules.OWN_ACCOUNT_QUESTION, rules.QUESTION, rules.UNCLEAR):
        # Asking about an account that is not theirs: details only for its owner (CN-02 §2.3).
        intake.kind = rules.OTHER_PERSON_INFO
        intake.about_other_person = True
    message = Message(
        run_uid=run.run_uid,
        message_id=event["id"],
        bank=event.get("bank", ""),
        customer_id=customer.get("id", ""),
        customer_name=customer.get("name", ""),
        customer_accounts=list(customer.get("accounts", [])),
        text=event.get("text", ""),
        transfer_ref=event.get("transfer_ref"),
        attachments=event.get("attachments") or [],
        at_city=parse_city_time(event.get("at")),
        kind=intake.kind,
        language=intake.language,
        intake=intake.as_dict(),
    )
    session.add(message)
    await session.flush()
    await record_step(
        session,
        run_uid=run.run_uid,
        case_uid=None,
        type="MESSAGE",
        summary=f"{message.message_id} from {message.bank}: classified {intake.kind} "
        f"({intake.language}, by {'keywords' if intake.source == 'KEYWORDS' else intake.source})",
        city_time=message.at_city,
        detail={"claimed_amount": intake.claimed_amount, "transfer_ref": message.transfer_ref},
    )
    client = context.clients.for_source(run.source_id)
    if intake.kind == rules.THEFT:
        await _start_theft(context, session, run, client, message, intake)
        await attach_llm_calls(session, run, message.case_uid)
    elif intake.kind == rules.RELEASE_REQUEST:
        opened = await start_release(context.clients, session, run, client, message)
        await attach_llm_calls(session, run, message.case_uid)
        if not opened:
            await reply(session, client, run, message, reply_for("NO_FREEZE", intake.language))
    elif intake.kind == rules.OWN_ACCOUNT_QUESTION:
        await _answer_balance(session, client, run, message, intake.language)
    elif intake.kind == rules.QUESTION:
        text = await answer_question(session, run, message, intake.language)
        await reply(session, client, run, message, text)
    else:
        await reply(session, client, run, message, reply_for(intake.kind, intake.language))


async def _answer_balance(
    session: AsyncSession, client: CityClient, run: Run, message: Message, language: str
) -> None:
    """Customers may ask about their own accounts (CN-02 §2.1), and only those."""
    accounts = message.customer_accounts
    if not accounts:
        await reply(session, client, run, message, reply_for("QUESTION", language))
        return
    preferred = [a for a in accounts if bank_of_account(a) == message.bank] or accounts
    view = await get_account_view(session, client, run, preferred[0], now_city=city_now(run))
    if view is None or view.balance is None:
        await reply(session, client, run, message, reply_for("QUESTION", language))
        return
    text = reply_for("BALANCE", language).format(
        account=view.account_id, balance=f"{view.balance:,}"
    )
    await reply(session, client, run, message, text)


async def attach_llm_calls(session: AsyncSession, run: Run, case_uid) -> None:
    """LLM calls made for this message before its case existed belong to that case's cost.

    Rows inserted in this transaction share its start time, `now()`, so only they match.
    """
    if case_uid is None:
        return
    await session.flush()
    await session.execute(
        update(LlmCall)
        .where(
            LlmCall.run_uid == run.run_uid,
            LlmCall.case_uid.is_(None),
            LlmCall.created_at == func.now(),
        )
        .values(case_uid=case_uid)
    )


async def reply(
    session: AsyncSession, client: CityClient, run: Run, message: Message, text: str
) -> None:
    try:
        await client.post(
            f"/v1/runs/{run.city_run_id}/messages/{message.message_id}/reply",
            {"message": text},
            run_id=run.city_run_id,
        )
    except CityRequestError as exc:
        log.warning("reply_refused", message=message.message_id, error=exc.error)
        return
    message.replied_at = city_now(run)
    await record_step(
        session,
        run_uid=run.run_uid,
        case_uid=None,
        type="REPLY",
        summary=f"Replied to {message.message_id}",
        city_time=city_now(run),
        detail={"text": text},
    )


async def _connected_banks(session: AsyncSession, run: Run) -> set[str]:
    rows = await session.scalars(
        select(RunBank.bank).where(RunBank.run_uid == run.run_uid, RunBank.connected_at.isnot(None))
    )
    return set(rows)


async def _primary_seeds(
    session, client, run, message, intake
) -> tuple[list[dict], bool, list[str]]:
    """Plan 6.1: the stolen transfers to start from, and whether the caller owns the account."""
    doubts: list[str] = []
    connected = await _connected_banks(session, run)
    if message.transfer_ref:
        tx = await get_transfer(session, client, run, message.transfer_ref)
        if tx is not None:
            if tx.get("from_account") in message.customer_accounts:
                return [tx], True, doubts
            if intake.reports_for_relative:
                doubts.append("Reported by someone who does not own the account")
                return [tx], False, doubts
            if tx.get("from_bank") not in connected and tx.get("from_bank") == message.bank:
                doubts.append(
                    "The caller's own bank is not connected, so we cannot confirm "
                    "that the paying account is theirs"
                )
                return [tx], True, doubts
            doubts.append("The transfer named is not from the caller's own account")
        else:
            doubts.append(f"Transfer {message.transfer_ref} was not found in the records")

    # A file may name the transfer: SMS screenshots and receipts (read as claims).
    for attachment in message.attachments or []:
        try:
            content = await client.get_bytes(attachment["url"], run_id=run.city_run_id)
        except (CityRequestError, ValueError, KeyError):
            continue
        facts = await read_pdf(content, get_llm(), session, run.run_uid)
        for ref in facts.transfer_ids:
            tx = await get_transfer(session, client, run, ref)
            if tx is not None and tx.get("from_account") in message.customer_accounts:
                doubts.append(
                    f"The transfer {ref} was read from the caller's file "
                    f"({facts.source}) and matched in the records"
                )
                return [tx], True, doubts

    # No usable ref: look for the stolen transfers in the caller's own accounts tonight.
    now = city_now(run)
    seeds: list[tuple[int, dict]] = []
    for account_id in message.customer_accounts:
        view = await get_account_view(session, client, run, account_id, now_city=now)
        if view is None or now is None:
            continue
        earlier_out = [
            tx.other
            for tx in view.transfers
            if tx.dir == "OUT" and tx.at < now - timedelta(hours=TONIGHT_HOURS)
        ]
        for tx in view.transfers:
            if tx.dir != "OUT" or tx.at < now - timedelta(hours=TONIGHT_HOURS):
                continue
            score = 0
            score += 2 if tx.other not in earlier_out else 0
            if intake.claimed_amount and abs(tx.amount - intake.claimed_amount) <= (
                0.02 * intake.claimed_amount
            ):
                score += 2
            score -= 3 if earlier_out.count(tx.other) >= 2 else 0
            score -= 3 if tx.other == "CASH" else 0
            if score >= 2:
                seeds.append(
                    (
                        score,
                        {
                            "ref": tx.ref,
                            "amount": tx.amount,
                            "from_account": account_id,
                            "from_bank": view.bank,
                            "to_account": tx.other,
                            "to_bank": tx.other_bank,
                            "at": tx.at.isoformat(),
                            "memo": tx.memo,
                        },
                    )
                )
    seeds.sort(key=lambda item: -item[0])
    chosen = [tx for score, tx in seeds if score >= 3]
    if intake.claimed_amount and sum(tx["amount"] for tx in chosen) < intake.claimed_amount:
        chosen += [tx for score, tx in seeds if score == 2]
    for tx in chosen:
        await session.merge(
            Transfer(
                run_uid=run.run_uid,
                ref=tx["ref"],
                at_city=parse_city_time(tx["at"]),
                amount=tx["amount"],
                from_account=tx["from_account"],
                to_account=tx["to_account"],
                from_bank=tx["from_bank"],
                to_bank=tx["to_bank"],
                memo=tx["memo"],
            )
        )
    if chosen:
        doubts.append(
            "No usable transfer id; the stolen transfers were found in the caller's "
            "own history by amount and first-time payee"
        )
    return chosen, True, doubts


TWICE_WORDS = (
    "twice",
    "two times",
    "two payments",
    "duibar",
    "dui bar",
    "2 bar",
    "2bar",
    "দুইবার",
    "দুবার",
    "দুই বার",
)


async def _find_seeds(session, client, run, message, intake) -> tuple[list[dict], bool, list[str]]:
    """Seeds from the ref, a file or the history; then more from the history if the caller
    says more was taken than the transfer they named (risk T11)."""
    seeds, owner, doubts = await _primary_seeds(session, client, run, message, intake)
    if not seeds:
        return seeds, owner, doubts
    total = sum(int(tx["amount"]) for tx in seeds)
    claimed = intake.claimed_amount or 0
    twice = any(word in message.text.lower() for word in TWICE_WORDS)
    if claimed <= total * 1.02 and not twice:
        return seeds, owner, doubts
    now = city_now(run)
    earliest = min(parse_city_time(tx["at"]) for tx in seeds)
    known = {tx["ref"] for tx in seeds}
    candidates = []
    for account_id in {tx["from_account"] for tx in seeds}:
        view = await get_account_view(session, client, run, account_id, now_city=now)
        if view is None or now is None:
            continue
        earlier_out = {
            t.other
            for t in view.transfers
            if t.dir == "OUT" and t.at < now - timedelta(hours=TONIGHT_HOURS)
        }
        for t in view.transfers:
            if (
                t.dir == "OUT"
                and t.ref not in known
                and t.other not in (None, "CASH")
                and t.other not in earlier_out
                and abs((t.at - earliest).total_seconds()) <= 90 * 60
            ):
                candidates.append(
                    {
                        "ref": t.ref,
                        "amount": t.amount,
                        "from_account": account_id,
                        "from_bank": view.bank,
                        "to_account": t.other,
                        "to_bank": t.other_bank,
                        "at": t.at.isoformat(),
                        "memo": t.memo,
                    }
                )
    if claimed > total:
        target = claimed - total
        candidates.sort(key=lambda tx: abs(tx["amount"] - target))
    else:
        reference = int(seeds[0]["amount"])
        candidates.sort(key=lambda tx: abs(tx["amount"] - reference))
    added = []
    for tx in candidates:
        if (claimed and total >= claimed * 0.98) or (not claimed and added):
            break
        added.append(tx)
        total += int(tx["amount"])
    for tx in added:
        await session.merge(
            Transfer(
                run_uid=run.run_uid,
                ref=tx["ref"],
                at_city=parse_city_time(tx["at"]),
                amount=tx["amount"],
                from_account=tx["from_account"],
                to_account=tx["to_account"],
                from_bank=tx["from_bank"],
                to_bank=tx["to_bank"],
                memo=tx["memo"],
            )
        )
    if added:
        doubts.append(
            f"The caller named one transfer but reported more; added "
            f"{', '.join(tx['ref'] for tx in added)} from their own history (first-time payees "
            "close in time)"
        )
    return seeds + added, owner, doubts


async def _existing_case_for(session: AsyncSession, run: Run, refs: list[str]) -> Case | None:
    if not refs:
        return None
    thefts = await session.scalars(select(Theft).where(Theft.run_uid == run.run_uid))
    for theft in thefts:
        if set(theft.seed_refs) & set(refs):
            return await session.get(Case, theft.case_uid)
    return None


async def _case_of_named_person(session: AsyncSession, run: Run, message: Message) -> Case | None:
    """A relative often names the owner instead of giving a transfer id (plan §5, several callers).

    Link the message to an open theft case of this run whose customer's full name it contains.
    """
    text = message.text.lower()
    rows = await session.execute(
        select(Case, Message.customer_name)
        .join(Message, Message.case_uid == Case.case_uid)
        .where(
            Case.run_uid == run.run_uid,
            Case.kind == "THEFT",
            Case.state != "CLOSED",
            Message.customer_id != message.customer_id,
        )
    )
    for case, name in rows.all():
        if name and len(name) >= 5 and name.lower() in text:
            return case
    return None


async def _start_theft(context, session, run, client, message: Message, intake) -> None:
    now = city_now(run)
    seeds, reporter_is_owner, doubts = await _find_seeds(session, client, run, message, intake)
    message.intake = {**(message.intake or {}), "reporter_is_owner": reporter_is_owner}
    seed_refs = [tx["ref"] for tx in seeds]

    existing = await _existing_case_for(session, run, seed_refs)
    if existing is None and not seeds:
        existing = await _case_of_named_person(session, run, message)
    if existing is not None and existing.city_case_id:
        await _add_to_case(session, client, run, existing, message)
        return

    # Victim side: accounts the victim paid in earlier months (honest relationships).
    victim_payees: dict[str, int] = {}
    for account_id in {tx["from_account"] for tx in seeds}:
        view = await get_account_view(session, client, run, account_id, now_city=now)
        if view is None or now is None:
            continue
        for tx in view.transfers:
            if tx.dir == "OUT" and tx.at < now - timedelta(hours=TONIGHT_HOURS) and tx.other:
                victim_payees[tx.other] = victim_payees.get(tx.other, 0) + 1

    recipient_signals = False
    first_time = bool(seeds)
    payments_before = 0
    goods = False
    for tx in seeds:
        recipient = tx.get("to_account")
        payments_before = max(payments_before, victim_payees.get(recipient, 0))
        first_time = first_time and victim_payees.get(recipient, 0) == 0
        goods = goods or any(
            word in (tx.get("memo") or "").lower()
            for word in ("baki", "advance", "order", "delivery", "bill")
        )
        view = await get_account_view(session, client, run, recipient, now_city=now)
        if view is not None and now is not None:
            inflow = Inflow(
                tx["ref"], parse_city_time(tx["at"]), tx["amount"], tx["amount"], tx["amount"]
            )
            node = compute_node(view, {tx["ref"]: inflow}, hop=1)
            prelim = mule_score(
                view, node, MuleContext(now_city=now, victim_paid_before=set(victim_payees))
            )
            recipient_signals = recipient_signals or any(
                name not in ("PRIOR_DEALINGS", "ESTABLISHED_BUSINESS", "GOODS_MEMO")
                for name in prelim.signals
            )
    score, parts = (
        theft_score(
            TheftInput(
                claims_theft=intake.kind == rules.THEFT and not intake.self_mistake,
                tricked=intake.tricked,
                self_mistake=intake.self_mistake,
                reporter_is_owner=reporter_is_owner,
                first_time_payee=first_time,
                victim_payments_to_recipient_before=payments_before,
                goods_story=goods,
                recipient_mule_signals=recipient_signals,
            )
        )
        if seeds
        else (0, {"no_transfer_found": 0})
    )

    try:
        opened = await client.post(
            f"/v1/runs/{run.city_run_id}/cases",
            {"message_ids": [message.message_id]},
            run_id=run.city_run_id,
        )
    except CityRequestError as exc:
        log.warning("case_open_refused", message=message.message_id, error=exc.error)
        return
    banks = (
        {message.bank}
        | {tx.get("from_bank") for tx in seeds}
        | {tx.get("to_bank") or bank_of_account(tx.get("to_account") or "") for tx in seeds}
    )
    case = Case(
        run_uid=run.run_uid,
        city_case_id=opened.get("case_id"),
        kind="THEFT",
        state="OPEN",
        banks_involved=sorted(bank for bank in banks if bank),
        victim_bank=seeds[0].get("from_bank") if seeds else message.bank,
        opened_at_city=now,
        engine={"victim_payees": sorted(victim_payees), "needs_trace": True},
    )
    session.add(case)
    await session.flush()
    message.case_uid = case.case_uid
    session.add(
        CaseMessage(run_uid=run.run_uid, message_id=message.message_id, case_uid=case.case_uid)
    )
    theft = Theft(
        run_uid=run.run_uid,
        case_uid=case.case_uid,
        stolen=sum(int(tx["amount"]) for tx in seeds),
        claimed=intake.claimed_amount,
        seed_refs=seed_refs,
        theft_score=score,
    )
    session.add(theft)
    await session.flush()
    for text in doubts:
        await add_doubt(session, case.case_uid, text)
    verdict = "theft" if score >= 4 else ("unsure" if score >= 1 else "not theft")
    await record_step(
        session,
        run_uid=run.run_uid,
        case_uid=case.case_uid,
        type="DECISION",
        summary=f"Opened case {case.city_case_id}: {verdict} (theft score {score}), "
        f"{theft.stolen:,} Tk in {', '.join(seed_refs) or 'no transfer yet'}",
        city_time=now,
        reason=f"Score parts: {parts}. Records decide, the story only points where to look",
        evidence=[*seed_refs, message.message_id],
        doubts=doubts or None,
    )
    if not seeds:
        case.engine = {**case.engine, "asked": ["TRANSACTION_ID"]}
        await send_action(
            context.clients,
            session,
            run,
            case,
            "ASK_CALLER",
            {"info": "TRANSACTION_ID"},
            summary="ASK_CALLER TRANSACTION_ID",
            reason="No transfer could be matched to the report",
        )
    if seeds and score <= 0:
        await close_case(
            context.clients,
            session,
            run,
            case,
            theft,
            case.engine,
            now,
            Outcome.REJECTED,
            0,
            theft.stolen,
        )
        return
    await enqueue_advance(session, run.run_uid, case.case_uid)


async def _add_to_case(session, client, run, case: Case, message: Message) -> None:
    """Another caller about the same theft (plan §5, several callers)."""
    if case.state == "CLOSED":
        await reply(session, client, run, message, reply_for("QUESTION", message.language or "en"))
        return
    try:
        await client.post(
            f"/v1/runs/{run.city_run_id}/cases/{case.city_case_id}/messages",
            {"message_id": message.message_id},
            run_id=run.city_run_id,
        )
    except CityRequestError as exc:
        log.warning("add_message_refused", message=message.message_id, error=exc.error)
        return
    message.case_uid = case.case_uid
    if message.bank and message.bank not in (case.banks_involved or []):
        case.banks_involved = sorted({*(case.banks_involved or []), message.bank})
    session.add(
        CaseMessage(run_uid=run.run_uid, message_id=message.message_id, case_uid=case.case_uid)
    )
    await record_step(
        session,
        run_uid=run.run_uid,
        case_uid=case.case_uid,
        type="MESSAGE",
        summary=f"{message.message_id} added: another caller about this theft",
        city_time=city_now(run),
    )
    await enqueue_advance(session, run.run_uid, case.case_uid)
