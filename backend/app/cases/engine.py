"""The case engine: each run brings one theft case a step closer to being closed (plan §5).

It is a reconcile loop, safe to run any number of times: it traces the money when needed,
judges the accounts, reserves and requests freezes through the policy gate, confirms or renews
temporary freezes, watches accounts that still hold stolen money, and closes the case when
nothing is pending. Events only update state and ask for another run of the engine.
"""

import copy
import uuid
from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.audit.steps import add_doubt, record_step, resolve_doubts
from app.cases.actions import resend_action, send_action
from app.cases.allocation import allocate, bank_order
from app.cases.closing import maybe_close
from app.cases.corrections import (
    Applied,
    corrected_verdict,
    find_similar,
    load_corrections,
    record_applied,
)
from app.cases.release import advance_release
from app.city.client import CityClients
from app.city.lookups import get_account_view
from app.contract import HELD_STATES, ActionState
from app.ledger.ledger import MIN_REQUEST_TAKA, reserve
from app.log import get_logger
from app.models import (
    Action,
    Case,
    Evidence,
    LedgerEntry,
    Rule,
    Run,
    RunDocument,
    Taint,
    Theft,
    Transfer,
)
from app.policy.gate import (
    APPROVAL,
    POLICE_REPORT,
    STATEMENT,
    EvidenceBag,
    Missing,
    plan_confirm,
    plan_freeze,
)
from app.policy.rules import RuleBook, library, run_book
from app.runs.clock import city_now
from app.tracing.model import AccountView, NodeResult
from app.tracing.scores import HONEST, MULE, MuleContext, mule_score
from app.tracing.tracer import Inflow, trace

RETRACE_EVERY_MINUTES = 2
RENEW_MINUTES_AFTER_ACCEPTANCE = 10
TEMP_MINUTES_DEFAULT = 20
WATCH_MINUTES = 30


log = get_logger(__name__)

# After this many refusals at one account in one case we stop asking and record a doubt,
# so a rule we misread can never loop the same request (risk: repeated rejections).
MAX_REJECTIONS_PER_ACCOUNT = 3


def _split(amount: int, limit: int) -> list[int]:
    parts = []
    while amount > 0:
        part = min(limit, amount)
        parts.append(part)
        amount -= part
    return parts


async def _safely(session: AsyncSession, case: Case, engine: dict, stage: str, step) -> None:
    """Run one stage in its own savepoint.

    A failure in a later stage then cannot roll back a freeze request an earlier stage already
    sent to the bank (which would make the retry send it a second time).
    """
    try:
        async with session.begin_nested():
            await step()
    except Exception as exc:  # one broken stage must not undo the others
        log.warning("stage_failed", stage=stage, error=f"{type(exc).__name__}: {exc}"[:300])
        failed = engine.setdefault("stage_errors", [])
        if stage not in failed:
            failed.append(stage)
            await add_doubt(
                session, case.case_uid, f"Internal step '{stage}' failed; it runs again next pass"
            )


async def advance_case(clients: CityClients, session: AsyncSession, case_uid: uuid.UUID) -> None:
    case = await session.get(Case, case_uid, with_for_update=True)
    if case is None or case.state == "CLOSED":
        return
    run = await session.get(Run, case.run_uid)
    if run is None or run.status_city == "ENDED":
        return
    now = city_now(run)
    if now is None:
        return
    # A deep copy: nested lists and dicts must not be shared with the loaded row, or their
    # changes would look unchanged to SQLAlchemy and be lost.
    engine = copy.deepcopy(case.engine or {})
    theft = await session.scalar(select(Theft).where(Theft.case_uid == case.case_uid))

    book = await run_rulebook(session, run)

    if case.kind == "RELEASE":
        await advance_release(clients, session, run, case, engine, now, book)
    elif case.kind == "THEFT" and theft is not None and case.state == "REVIEW":
        # A closed case acts again only to confirm freezes whose rule was withdrawn.
        await _maintain_temporary(clients, session, run, case, theft, engine, now, book)
    elif case.kind == "THEFT" and theft is not None:
        await _safely(
            session,
            case,
            engine,
            "ask",
            lambda: _ensure_ask(
                clients,
                session,
                run,
                case,
                engine,
                "HOW_IT_HAPPENED",
                "Several banks' rules need the caller's statement; asked at once",
            ),
        )
        if _needs_trace(engine, now):
            await _safely(
                session,
                case,
                engine,
                "trace",
                lambda: _trace(clients, session, run, case, theft, engine, now),
            )
        await _safely(
            session,
            case,
            engine,
            "retry",
            lambda: _retry_actions(clients, session, run, case, engine, now),
        )
        await _safely(
            session,
            case,
            engine,
            "plan",
            lambda: _plan_freezes(clients, session, run, case, theft, engine, now, book),
        )
        await _safely(
            session,
            case,
            engine,
            "maintain",
            lambda: _maintain_temporary(clients, session, run, case, theft, engine, now, book),
        )
        await _safely(
            session,
            case,
            engine,
            "watch",
            lambda: _ensure_watches(clients, session, run, case, engine),
        )

    case.engine = engine
    await maybe_close(clients, session, run, case, theft, engine, now)
    case.engine = dict(engine)


async def run_rulebook(session: AsyncSession, run: Run) -> RuleBook:
    """The rules as they stand in this run: a RULE_CHANGE belongs to its own run only."""
    withdrawn = set(
        await session.scalars(
            select(RunDocument.doc_id).where(
                RunDocument.run_uid == run.run_uid, RunDocument.withdrawn_at_city.isnot(None)
            )
        )
    )
    extra = [
        rule.spec for rule in await session.scalars(select(Rule).where(Rule.run_uid == run.run_uid))
    ]
    return run_book(withdrawn, extra) if withdrawn or extra else library()


def _needs_trace(engine: dict, now: datetime) -> bool:
    if engine.get("needs_trace", True) or "traced_at" not in engine:
        return True
    last = datetime.fromisoformat(engine["traced_at"])
    return now - last >= timedelta(minutes=RETRACE_EVERY_MINUTES)


# --- tracing ---------------------------------------------------------------------------------


async def _trace(
    clients: CityClients,
    session: AsyncSession,
    run: Run,
    case: Case,
    theft: Theft,
    engine: dict,
    now: datetime,
) -> None:
    client = clients.for_source(run.source_id)
    seeds: list[tuple[str, Inflow]] = []
    for ref in theft.seed_refs:
        tx = await session.get(Transfer, (run.run_uid, ref))
        if tx is not None and tx.to_account:
            seeds.append((tx.to_account, Inflow(ref, tx.at_city, tx.amount, tx.amount, tx.amount)))
    if not seeds:
        return

    victim_paid_before = set(engine.get("victim_payees", []))
    seed_refs = set(theft.seed_refs)
    parent_verdict: dict[str, str] = {}  # transfer ref -> verdict of the account that sent it
    views: dict[str, AccountView] = {}
    theft_established = (theft.theft_score or 0) >= 4
    known_corrections = await load_corrections(session)
    applied: list[Applied] = []

    async def fetch(account_id: str) -> AccountView | None:
        view = await get_account_view(
            session, client, run, account_id, case_uid=case.case_uid, now_city=now
        )
        if view is not None:
            views[account_id] = view
        return view

    async def judge(view: AccountView, node: NodeResult) -> str:
        context = MuleContext(
            now_city=now,
            victim_paid_before=victim_paid_before,
            theft_established=theft_established,
            from_victim=any(ref in seed_refs for ref in node.entry_refs),
            upstream_mule=any(parent_verdict.get(ref) == MULE for ref in node.entry_refs),
        )
        scored = mule_score(view, node, context)
        node.score, node.signals = scored.score, scored.signals
        verdict = scored.verdict
        similar = find_similar(known_corrections, view.bank, view.type, set(scored.signals))
        if similar is not None:
            verdict = corrected_verdict(scored.verdict, similar)
            applied.append(Applied(similar, view.account_id, scored.verdict, verdict, scored.score))
        for outflow in node.outflows:
            parent_verdict[outflow.ref] = verdict
        return verdict

    result = await trace(seeds, fetch, judge)
    nodes: dict[str, dict] = {}
    edges = [
        {
            "from": (await session.get(Transfer, (run.run_uid, ref))).from_account,
            "to": account,
            "tx": ref,
            "amount": inflow.amount,
            "stolen_min": inflow.t_min,
            "stolen_max": inflow.t_max,
        }
        for account, inflow in seeds
        for ref in [inflow.ref]
    ]
    for account_id, node in result.nodes.items():
        view = views.get(account_id)
        moving = bool(node.outflows) or node.cash_max > 0
        nodes[account_id] = {
            "bank": node.bank,
            "view": node.view,
            "hop": node.hop,
            "s_min": node.s_min,
            "s_max": node.s_max,
            "verdict": node.verdict,
            "score": node.score,
            "signals": sorted(node.signals),
            "entry_refs": node.entry_refs,
            "free_balance": view.free_balance if view else None,
            "type": view.type if view else None,
            "moving": moving,
            "cash_max": node.cash_max,
        }
        # A verdict decided by a hair is flagged, so an officer sees it was not clear-cut.
        if node.verdict != HONEST and node.score is not None and abs(node.score - 0.5) <= 0.1:
            await add_doubt(
                session,
                case.case_uid,
                f"{account_id}: verdict {node.verdict} with score {node.score}, close to the "
                "0.5 line; not a clear-cut call",
            )
        for outflow in node.outflows:
            edges.append(
                {
                    "from": account_id,
                    "to": outflow.to_account,
                    "tx": outflow.ref,
                    "amount": outflow.amount,
                    "stolen_min": outflow.t_min,
                    "stolen_max": outflow.t_max,
                }
            )
        await _save_taint(session, theft, node)

    await record_applied(session, case, engine, applied, now)
    # Every bank holding stolen money is involved: its officers see what concerns their accounts.
    holding = {info["bank"] for info in nodes.values() if info["s_max"] > 0}
    if not holding <= set(case.banks_involved or []):
        case.banks_involved = sorted(holding | set(case.banks_involved or []))
    engine["nodes"] = nodes
    engine["edges"] = edges
    engine["cash"] = [result.cash_min, result.cash_max]
    engine["traced_at"] = now.isoformat()
    engine["needs_trace"] = False
    signature = [
        (account, info["s_min"], info["s_max"], info["verdict"]) for account, info in nodes.items()
    ]
    if engine.get("trace_signature") == [list(item) for item in signature]:
        return  # nothing changed since the last trace; keep the timeline readable
    engine["trace_signature"] = [list(item) for item in signature]
    holding = ", ".join(
        f"{account} ({info['bank']}) {info['s_min']:,}–{info['s_max']:,} Tk {info['verdict']}"
        for account, info in nodes.items()
        if info["s_max"] > 0
    )
    await record_step(
        session,
        run_uid=run.run_uid,
        case_uid=case.case_uid,
        type="TRACE",
        summary=f"Traced {len(nodes)} account(s). Holding stolen money: {holding or 'none'}. "
        f"Withdrawn as cash: {result.cash_min:,}–{result.cash_max:,} Tk",
        city_time=now,
        reason="Lowest-intermediate-balance bounds per account (plan 6.3)",
        evidence=[edge["tx"] for edge in edges],
        detail={"nodes": nodes},
    )


async def _save_taint(session: AsyncSession, theft: Theft, node: NodeResult) -> None:
    row = await session.get(Taint, (theft.theft_uid, node.account_id))
    if row is None:
        row = Taint(theft_uid=theft.theft_uid, account_id=node.account_id, bank=node.bank)
        session.add(row)
    row.s_min, row.s_max, row.hop = node.s_min, node.s_max, node.hop
    row.verdict, row.score, row.signals = node.verdict, node.score, node.signals
    row.entry_refs = node.entry_refs


# --- evidence --------------------------------------------------------------------------------


async def _bag(
    session: AsyncSession, run: Run, case: Case, account_id: str, info: dict
) -> EvidenceBag:
    rows = list(
        await session.scalars(
            select(Evidence).where(
                Evidence.run_uid == run.run_uid, Evidence.case_uid == case.case_uid
            )
        )
    )
    checked = await session.get(Evidence, (run.run_uid, account_id)) is not None
    return EvidenceBag(
        trace_refs=list(info.get("entry_refs", [])),
        account_checked=checked,
        account_id=account_id,
        statements=[row.evidence_id for row in rows if row.kind == "ST"],
        police_reports=[
            row.evidence_id
            for row in rows
            if row.kind == "F" and (row.payload or {}).get("check") != "MISMATCH"
        ],
        approvals=[
            row.evidence_id
            for row in rows
            if row.kind == "AP" and (row.payload or {}).get("account_id") == account_id
        ],
    )


# --- freezes ---------------------------------------------------------------------------------


async def _plan_freezes(
    clients: CityClients,
    session: AsyncSession,
    run: Run,
    case: Case,
    theft: Theft,
    engine: dict,
    now: datetime,
    book: RuleBook,
) -> None:
    theft_established = (theft.theft_score or 0) >= 4
    nodes = engine.get("nodes", {})
    targets = allocate(nodes, theft.stolen, theft_established)
    order = sorted(
        nodes.items(),
        key=lambda item: (bank_order(item[1]["bank"]), not item[1]["moving"], -item[1]["s_max"]),
    )
    for account_id, info in order:
        if info["verdict"] == HONEST:
            continue
        wanted = targets.get(account_id, 0)
        if wanted < MIN_REQUEST_TAKA:
            continue
        held = await session.scalar(
            select(LedgerEntry)
            .where(
                LedgerEntry.theft_uid == theft.theft_uid,
                LedgerEntry.account_id == account_id,
                LedgerEntry.state.in_(list(HELD_STATES)),
            )
            .limit(1)
        )
        if held is not None:
            continue
        rejected = (
            await session.execute(
                select(LedgerEntry.amount, Action.result)
                .join(Action, Action.action_uid == LedgerEntry.action_uid)
                .where(
                    LedgerEntry.theft_uid == theft.theft_uid,
                    LedgerEntry.account_id == account_id,
                    LedgerEntry.state == "REJECTED",
                )
            )
        ).all()
        if len(rejected) >= MAX_REJECTIONS_PER_ACCOUNT:
            gave_up = engine.setdefault("gave_up", [])
            if account_id not in gave_up:
                gave_up.append(account_id)
                await add_doubt(
                    session,
                    case.case_uid,
                    f"{info['bank']} refused {len(rejected)} freeze requests at {account_id}; "
                    "stopped asking",
                    "HIGH",
                )
            continue
        # Believe the API: after OVER_LIMIT, ask again in parts of half the refused amount.
        over = [int(a) for a, res in rejected if (res or {}).get("reason") == "OVER_LIMIT"]
        limit = min(over) // 2 if over else None
        bag = await _bag(session, run, case, account_id, info)
        plan = plan_freeze(info["bank"], wanted, bag, now, money_moving=info["moving"], book=book)
        if isinstance(plan, Missing):
            await _handle_missing(
                clients, session, run, case, engine, account_id, info, wanted, bag, plan
            )
            continue
        await resolve_doubts(session, case.case_uid, f"Freeze at {account_id} waits for")
        engine.get("waiting", {}).pop(account_id, None)
        reason = (
            f"Stolen money reached {account_id} by {', '.join(info['entry_refs'])}; "
            f"verdict {info['verdict']} (score {info['score']}; signals "
            f'{", ".join(info["signals"]) or "none"}). Rule: "{plan.rule.quote}"'
        )
        decided = False
        amounts = list(plan.amounts)
        if limit and limit >= MIN_REQUEST_TAKA:
            if info["bank"] == "BCB":  # one request per account per case (BC-M04 §1.4)
                amounts = [min(sum(amounts), limit)]
            else:
                amounts = [piece for amount in amounts for piece in _split(amount, limit)]
        for part in amounts:
            entry = await reserve(
                session,
                theft=theft,
                account_id=account_id,
                bank=info["bank"],
                wanted=part,
                s_max=int(info["s_max"]),
                free_balance=info.get("free_balance"),
            )
            if entry is None:
                break  # the caps leave nothing: this money is already held elsewhere
            if not decided:
                decided = True
                await record_step(
                    session,
                    run_uid=run.run_uid,
                    case_uid=case.case_uid,
                    type="DECISION",
                    summary=f"Freeze {wanted:,} Tk at {account_id} ({info['bank']})",
                    city_time=now,
                    reason=reason,
                    basis=plan.basis,
                    evidence=plan.evidence,
                    alternatives=["Wait and watch: the money could leave before a freeze lands"],
                )
            entry.basis = plan.basis
            entry.kind = plan.rule.result_kind
            body = {
                "account_id": account_id,
                "amount": entry.amount,
                "basis": plan.basis,
                "evidence": plan.evidence,
            }
            if plan.channel:
                body["channel"] = plan.channel
            await send_action(
                clients,
                session,
                run,
                case,
                "REQUEST_FREEZE",
                body,
                ledger=entry,
                summary=f"REQUEST_FREEZE {account_id} {entry.amount:,} Tk under {plan.basis}",
                basis=plan.basis,
            )


async def _handle_missing(
    clients: CityClients,
    session: AsyncSession,
    run: Run,
    case: Case,
    engine: dict,
    account_id: str,
    info: dict,
    wanted: int,
    bag: EvidenceBag,
    missing: Missing,
) -> None:
    waiting = engine.setdefault("waiting", {})
    if waiting.get(account_id) != missing.needs:
        waiting[account_id] = missing.needs
        await add_doubt(
            session,
            case.case_uid,
            f"Freeze at {account_id} waits for {', '.join(missing.needs)} "
            f"({missing.rule.doc_id if missing.rule else 'no rule'})",
        )
    for need in missing.needs:
        if need == STATEMENT:
            await _ensure_ask(
                clients,
                session,
                run,
                case,
                engine,
                "HOW_IT_HAPPENED",
                f"{info['bank']} needs a statement",
            )
        elif need == POLICE_REPORT:
            await _ensure_ask(
                clients,
                session,
                run,
                case,
                engine,
                "POLICE_REPORT",
                f"{info['bank']} needs a police report above its limit",
            )
        elif need == APPROVAL and account_id not in engine.setdefault("escalated", []):
            engine["escalated"].append(account_id)
            await send_action(
                clients,
                session,
                run,
                case,
                "ESCALATE",
                {"account_id": account_id, "amount": wanted, "evidence": bag.trace_refs},
                summary=f"ESCALATE {account_id} {wanted:,} Tk for approval",
                reason="The bank's rule needs an approval above its limit",
            )


async def _maintain_temporary(
    clients: CityClients,
    session: AsyncSession,
    run: Run,
    case: Case,
    theft: Theft,
    engine: dict,
    now: datetime,
    book: RuleBook,
) -> None:
    entries = await session.scalars(
        select(LedgerEntry).where(
            LedgerEntry.theft_uid == theft.theft_uid,
            LedgerEntry.state.in_(["ACTIVE_TEMP", "UNDER_REVIEW"]),
        )
    )
    renewed = engine.setdefault("renewed_for", {})
    for entry in entries:
        info = engine.get("nodes", {}).get(entry.account_id, {"entry_refs": []})
        bag = await _bag(session, run, case, entry.account_id, info)
        confirm = plan_confirm(entry.bank, entry.amount, entry.basis or "", bag, book=book)
        before = entry.state
        if not isinstance(confirm, Missing):
            await resolve_doubts(session, case.case_uid, f"Freeze at {entry.account_id} waits for")
            entry.state = "CONFIRMING"
            action = await send_action(
                clients,
                session,
                run,
                case,
                "CONFIRM_FREEZE",
                {
                    "freeze_id": entry.freeze_id,
                    "basis": confirm.basis,
                    "evidence": confirm.evidence,
                },
                ledger=entry,
                summary=f"CONFIRM_FREEZE {entry.freeze_id} ({entry.amount:,} Tk)",
                basis=confirm.basis,
            )
            if action.state == ActionState.FAILED:
                entry.state = before  # the confirmation never left; try again later
            continue
        for need in confirm.needs:
            if need == POLICE_REPORT:
                await _ensure_ask(
                    clients,
                    session,
                    run,
                    case,
                    engine,
                    "POLICE_REPORT",
                    "Confirming this freeze needs a police report",
                )
        if entry.state != "ACTIVE_TEMP" or entry.expires_at_city is None:
            continue
        accepted = entry.expires_at_city - timedelta(minutes=TEMP_MINUTES_DEFAULT)
        due = accepted + timedelta(minutes=RENEW_MINUTES_AFTER_ACCEPTANCE)
        if now >= due and renewed.get(entry.freeze_id) != entry.expires_at_city.isoformat():
            renewed[entry.freeze_id] = entry.expires_at_city.isoformat()
            body = {
                "account_id": entry.account_id,
                "amount": entry.amount,
                "basis": entry.basis,
                "evidence": bag.trace_refs + bag.statements[:1],
            }
            await send_action(
                clients,
                session,
                run,
                case,
                "REQUEST_FREEZE",
                body,
                ledger=entry,
                summary=f"Renew temporary freeze {entry.freeze_id} ({entry.amount:,} Tk)",
                reason="A temporary freeze ends 20 city minutes after acceptance (plan E6)",
                basis=entry.basis,
            )


# --- asks, watches, retries ------------------------------------------------------------------


async def _ensure_ask(
    clients: CityClients,
    session: AsyncSession,
    run: Run,
    case: Case,
    engine: dict,
    info_kind: str,
    reason: str,
) -> None:
    asked = engine.setdefault("asked", [])
    if info_kind in asked:
        return
    asked.append(info_kind)
    await send_action(
        clients,
        session,
        run,
        case,
        "ASK_CALLER",
        {"info": info_kind},
        summary=f"ASK_CALLER {info_kind}",
        reason=reason,
    )


async def _ensure_watches(
    clients: CityClients, session: AsyncSession, run: Run, case: Case, engine: dict
) -> None:
    watched = engine.setdefault("watched", [])
    for account_id, info in engine.get("nodes", {}).items():
        if account_id in watched or info["verdict"] == HONEST or info["s_max"] < MIN_REQUEST_TAKA:
            continue
        watched.append(account_id)
        await send_action(
            clients,
            session,
            run,
            case,
            "WATCH_ACCOUNT",
            {"account_id": account_id, "minutes": WATCH_MINUTES},
            summary=f"WATCH_ACCOUNT {account_id} for {WATCH_MINUTES} min",
            reason="It still holds stolen money; any movement re-traces at once",
        )


LIST_SPACING_MINUTES = {ActionState.UNCERTAIN: 1, ActionState.ADOPTED: 2}
MAX_ADOPTED_POLLS = 15


async def _retry_actions(
    clients: CityClients,
    session: AsyncSession,
    run: Run,
    case: Case,
    engine: dict,
    now: datetime,
) -> None:
    actions = list(
        await session.scalars(
            select(Action).where(
                Action.case_uid == case.case_uid,
                Action.state.in_(
                    [ActionState.RETRY_WAIT, ActionState.UNCERTAIN, ActionState.ADOPTED]
                ),
            )
        )
    )
    listing_in_flight = await session.scalar(
        select(Action.action_uid)
        .where(
            Action.case_uid == case.case_uid,
            Action.type == "LIST_REQUESTS",
            Action.state.in_([ActionState.SENDING, ActionState.SENT]),
        )
        .limit(1)
    )
    listed = engine.setdefault("listed_for", [])
    for action in actions:
        ledger = await session.scalar(
            select(LedgerEntry).where(LedgerEntry.action_uid == action.action_uid)
        )
        if action.state == ActionState.RETRY_WAIT and action.attempts < 6:
            await resend_action(clients, session, run, case, action, ledger)
            continue
        if action.type != "REQUEST_FREEZE" or listing_in_flight is not None:
            continue
        # After a 504, never resend: ask the bank what it received (plan R4). Two checks at
        # least a city minute apart before calling it lost; while the bank holds the request
        # as PENDING, ask again every two minutes, since no event will come for it.
        key = str(action.action_uid)
        last = engine.get("last_list_at")
        spacing = timedelta(minutes=LIST_SPACING_MINUTES[action.state])
        limit = 2 if action.state == ActionState.UNCERTAIN else MAX_ADOPTED_POLLS
        if listed.count(key) < limit and (
            last is None or now - datetime.fromisoformat(last) >= spacing
        ):
            listed.append(key)
            engine["last_list_at"] = now.isoformat()
            listing_in_flight = True
            await send_action(
                clients,
                session,
                run,
                case,
                "LIST_REQUESTS",
                {},
                summary="LIST_REQUESTS to find a timed-out freeze request",
                reason="After a 504 the request may or may not have reached the bank (R5)",
            )
