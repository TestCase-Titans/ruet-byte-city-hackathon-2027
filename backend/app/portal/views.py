"""Case payloads for the portal (plan R5), filtered per bank on the server (plan §9).

The victim's bank sees the whole case: it is their customer. A bank that only holds an account
in the trace sees what concerns its own accounts: their steps, freezes and the transfers that
brought stolen money in, with other banks' accounts shown only as "an account at BANK".
"""

import re
from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.contract import ACCOUNT_PREFIX_TO_BANK
from app.guard.redact import redact_text
from app.models import (
    Case,
    Correction,
    Doubt,
    LedgerEntry,
    LlmCall,
    Message,
    Run,
    Step,
    Taint,
    Theft,
)
from app.portal.auth import Principal
from app.runs.clock import city_now

_ACCOUNT = re.compile(r"\b(BC|DW|NB|OH|SK)-\d+\b")
PREFIX_OF_BANK = {bank: prefix for prefix, bank in ACCOUNT_PREFIX_TO_BANK.items()}


def _iso(value: datetime | None) -> str | None:
    return value.isoformat() if value else None


def sees_everything(principal: Principal, case: Case) -> bool:
    return principal.is_admin or principal.user.bank == case.victim_bank


def _mask_other_banks(text: str | None, bank: str) -> str | None:
    if text is None:
        return None
    prefix = PREFIX_OF_BANK.get(bank, "")

    def replace(match: re.Match) -> str:
        account = match.group(0)
        if account.startswith(prefix):
            return account
        return f"an account at {ACCOUNT_PREFIX_TO_BANK.get(account[:3], 'another bank')}"

    return _ACCOUNT.sub(replace, text)


def _masked_name(account: str | None) -> str:
    return f"an account at {ACCOUNT_PREFIX_TO_BANK.get((account or '')[:3], 'another bank')}"


def urgency(
    case: Case, ledger: list[LedgerEntry], doubts: list[Doubt], now: datetime | None
) -> dict:
    for entry in ledger:
        if entry.state == "ACTIVE_TEMP" and entry.expires_at_city and now:
            minutes = (entry.expires_at_city - now).total_seconds() / 60
            if minutes <= 10:
                return {
                    "level": "HIGH",
                    "why": f"Temporary freeze {entry.freeze_id} ends in {max(0, round(minutes))} "
                    "city minutes and is not confirmed",
                }
        if entry.state in ("UNCERTAIN", "UNDER_REVIEW"):
            return {"level": "HIGH", "why": f"Freeze at {entry.account_id} is {entry.state}"}
    if any(doubt.resolved_at is None for doubt in doubts) and case.state != "CLOSED":
        return {"level": "MEDIUM", "why": "The case has an open doubt"}
    return {"level": "LOW", "why": ""}


async def linked_cases(session: AsyncSession, case: Case, bank: str | None = None) -> list[dict]:
    """Other cases of the same run whose stolen money reached an account this case's did
    (optional task: two victims paying into one mule). With `bank`, only that bank's accounts."""
    mine = (
        select(Taint.account_id)
        .join(Theft, Theft.theft_uid == Taint.theft_uid)
        .where(Theft.case_uid == case.case_uid, Taint.s_max > 0)
    )
    query = (
        select(Case, Taint.account_id)
        .join(Theft, Theft.case_uid == Case.case_uid)
        .join(Taint, Taint.theft_uid == Theft.theft_uid)
        .where(
            Case.run_uid == case.run_uid,
            Case.case_uid != case.case_uid,
            Taint.s_max > 0,
            Taint.account_id.in_(mine),
        )
        .order_by(Case.created_at)
    )
    if bank is not None:
        query = query.where(Taint.bank == bank, Case.banks_involved.contains([bank]))
    linked: dict[str, dict] = {}
    for other, account_id in await session.execute(query):
        row = linked.setdefault(
            str(other.case_uid),
            {
                "case_uid": str(other.case_uid),
                "city_case_id": other.city_case_id,
                "state": other.state,
                "outcome": other.outcome,
                "shared_accounts": [],
            },
        )
        if account_id not in row["shared_accounts"]:
            row["shared_accounts"].append(account_id)
    return list(linked.values())


async def case_summary(session: AsyncSession, case: Case, bank: str | None = None) -> dict:
    """`bank` limits the linked-case count to that bank's accounts (officers of other banks)."""
    theft = await session.scalar(select(Theft).where(Theft.case_uid == case.case_uid))
    run = await session.get(Run, case.run_uid)
    ledger = (
        list(
            await session.scalars(
                select(LedgerEntry).where(LedgerEntry.theft_uid == theft.theft_uid)
            )
        )
        if theft
        else []
    )
    doubts = list(await session.scalars(select(Doubt).where(Doubt.case_uid == case.case_uid)))
    return {
        "case_uid": str(case.case_uid),
        "city_case_id": case.city_case_id,
        "run": {
            "run_uid": str(case.run_uid),
            "city_run_id": run.city_run_id if run else None,
            "source_id": run.source_id if run else None,
        },
        "kind": case.kind,
        "state": case.state,
        "outcome": case.outcome,
        "victim_bank": case.victim_bank,
        "banks_involved": case.banks_involved,
        "opened_at_city": _iso(case.opened_at_city),
        "closed_at_city": _iso(case.closed_at_city),
        "stolen": theft.stolen if theft else 0,
        "frozen_permanent": sum(e.amount for e in ledger if e.state == "ACTIVE_PERM"),
        "urgency": urgency(case, ledger, doubts, city_now(run) if run else None),
        "linked_count": len(await linked_cases(session, case, bank)) if theft else 0,
    }


async def case_detail(session: AsyncSession, case: Case, principal: Principal) -> dict:
    run = await session.get(Run, case.run_uid)
    now = city_now(run) if run else None
    theft = await session.scalar(select(Theft).where(Theft.case_uid == case.case_uid))
    ledger = (
        list(
            await session.scalars(
                select(LedgerEntry).where(LedgerEntry.theft_uid == theft.theft_uid)
            )
        )
        if theft
        else []
    )
    doubts = list(await session.scalars(select(Doubt).where(Doubt.case_uid == case.case_uid)))
    steps = list(
        await session.scalars(select(Step).where(Step.case_uid == case.case_uid).order_by(Step.seq))
    )
    messages = list(
        await session.scalars(
            select(Message).where(Message.case_uid == case.case_uid).order_by(Message.at_city)
        )
    )
    cost = await session.scalar(
        select(func.coalesce(func.sum(LlmCall.cost_usd), 0)).where(
            LlmCall.case_uid == case.case_uid
        )
    )
    engine = case.engine or {}
    full = sees_everything(principal, case)
    bank = principal.user.bank or ""

    def visible_account(account: str | None) -> bool:
        return full or bool(account and account.startswith(PREFIX_OF_BANK.get(bank, "?")))

    step_rows = []
    for step in steps:
        text = " ".join([step.summary, step.reason or "", " ".join(step.evidence or [])])
        if not full and not any(visible_account(m.group(0)) for m in _ACCOUNT.finditer(text)):
            continue
        step_rows.append(
            {
                "seq": step.seq,
                "city_time": _iso(step.city_time),
                "real_time": _iso(step.real_time),
                "type": step.type,
                "summary": step.summary if full else _mask_other_banks(step.summary, bank),
                "reason": step.reason if full else _mask_other_banks(step.reason, bank),
                "basis": step.basis,
                "evidence": [
                    e
                    for e in step.evidence
                    if full or not _ACCOUNT.fullmatch(e) or visible_account(e)
                ],
                "alternatives": step.alternatives,
                "result": step.result,
            }
        )

    nodes = [
        {
            "id": account if visible_account(account) else f"an account at {info['bank']}",
            "bank": info["bank"],
            "role": info["verdict"],
            "s_min": info["s_min"],
            "s_max": info["s_max"],
        }
        for account, info in engine.get("nodes", {}).items()
        if full or visible_account(account)
    ]
    edges = [
        {
            **edge,
            "from": edge["from"] if visible_account(edge["from"]) else _masked_name(edge["from"]),
        }
        for edge in engine.get("edges", [])
        if full or visible_account(edge["to"])
    ]
    freezes = [
        {
            "freeze_id": e.freeze_id,
            "bank": e.bank,
            "account_id": e.account_id,
            "amount": e.amount,
            "state": e.state,
            "basis": e.basis,
            "expires_at": _iso(e.expires_at_city),
        }
        for e in ledger
        if full or e.bank == bank
    ]
    frozen_perm = sum(e.amount for e in ledger if e.state == "ACTIVE_PERM")
    frozen_temp = sum(e.amount for e in ledger if e.state in ("ACTIVE_TEMP", "CONFIRMING"))
    cash = engine.get("cash", [0, 0])
    linked = await linked_cases(session, case, None if full else bank) if theft else []
    corrections = [
        {
            "account_id": c.signals.get("account_id") if c.signals else None,
            "says": c.says,
            "bank": c.bank,
            "reason": c.reason,
            "code_verdict": c.signals.get("verdict") if c.signals else None,
            "applied_later": c.applied,
            "created_at": _iso(c.created_at),
        }
        for c in await session.scalars(
            select(Correction)
            .where(Correction.case_uid == case.case_uid)
            .order_by(Correction.created_at)
        )
        if full or c.bank == bank
    ]
    detail = await case_summary(session, case, None if full else bank)
    detail.update(
        {
            "urgency": urgency(case, ledger, doubts, now),
            "doubts": [
                {
                    "text": d.text if full else _mask_other_banks(d.text, bank),
                    "severity": d.severity,
                    "resolved": d.resolved_at is not None,
                }
                for d in doubts
            ],
            "money": {
                "claimed": theft.claimed if (theft and full) else None,
                "stolen_proven": theft.stolen if theft else 0,
                "frozen_permanent": frozen_perm,
                "frozen_temporary": frozen_temp,
                "lost_cash_max": cash[1] if cash else 0,
            },
            "callers": [
                {
                    "message_id": m.message_id,
                    "bank": m.bank,
                    "is_owner": (m.intake or {}).get("reporter_is_owner", True),
                    "language": m.language,
                    "kind": m.kind,
                    "text": redact_text(m.text),
                }
                for m in messages
            ]
            if full
            else [],
            "steps": step_rows,
            "freezes": freezes,
            "money_map": {"nodes": nodes, "edges": edges},
            "linked_cases": linked,
            "corrections": corrections,
            "llm_cost_usd": float(cost or 0),
            "visibility": "FULL" if full else "OWN_ACCOUNTS",
        }
    )
    return detail
