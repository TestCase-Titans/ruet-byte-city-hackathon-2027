"""Officer corrections (plan 6.9 item 4, optional task).

An officer marks the code's verdict on an account as wrong. The correction keeps what the code saw
then: the account's bank and type and its signal names. In later cases, a similar account whose
code verdict is `UNCLEAR` follows the officer. A clear `MULE` or `HONEST` verdict is never
overridden, and a correction never creates a basis or raises an amount (plan §8 rule 8): the
freeze still needs a recorded transfer, and the amount still comes from the trace.
"""

import uuid
from dataclasses import dataclass

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.audit.steps import add_doubt, record_step
from app.guard.redact import redact_text
from app.jobs.queue import enqueue_advance, flag_retrace
from app.models import Case, Correction, LedgerEntry, Theft
from app.tracing.scores import HONEST, MULE, UNCLEAR

NOT_A_MULE = "NOT_A_MULE"
IS_A_MULE = "IS_A_MULE"
SAYS = (NOT_A_MULE, IS_A_MULE)
SIMILARITY = 0.75  # share of signal names two accounts must have in common (Jaccard)


class CorrectionRefused(ValueError):
    """The correction does not apply to this case or says what the code already decided."""


@dataclass(frozen=True)
class KnownCorrection:
    correction_uid: str
    city_case_id: str | None
    officer_bank: str
    account_bank: str
    account_type: str
    signals: frozenset[str]
    says: str


@dataclass(frozen=True)
class Applied:
    """What a correction did to one account's verdict during a trace."""

    correction: KnownCorrection
    account_id: str
    code_verdict: str
    verdict: str
    score: float


def similarity(a: frozenset[str], b: frozenset[str]) -> float:
    if not a and not b:
        return 1.0
    return len(a & b) / len(a | b)


def find_similar(
    known: list[KnownCorrection], bank: str, account_type: str, signals: set[str]
) -> KnownCorrection | None:
    """The most similar correction for an account of this bank and type, if any."""
    best, best_score = None, 0.0
    names = frozenset(signals)
    for item in known:
        if item.account_bank != bank or item.account_type != account_type.upper():
            continue
        score = similarity(item.signals, names)
        if score >= SIMILARITY and score > best_score:
            best, best_score = item, score
    return best


def corrected_verdict(verdict: str, correction: KnownCorrection | None) -> str:
    """Only an `UNCLEAR` verdict follows a correction."""
    if correction is None or verdict != UNCLEAR:
        return verdict
    return HONEST if correction.says == NOT_A_MULE else MULE


async def load_corrections(session: AsyncSession) -> list[KnownCorrection]:
    rows = await session.execute(
        select(Correction, Case.city_case_id)
        .join(Case, Case.case_uid == Correction.case_uid)
        .where(Correction.says.in_(SAYS))
        .order_by(Correction.created_at.desc())
    )
    known = []
    for correction, city_case_id in rows:
        seen = correction.signals or {}
        known.append(
            KnownCorrection(
                correction_uid=str(correction.correction_uid),
                city_case_id=city_case_id,
                officer_bank=correction.bank,
                account_bank=seen.get("account_bank", ""),
                account_type=str(seen.get("account_type", "")).upper(),
                signals=frozenset(seen.get("signals", [])),
                says=correction.says,
            )
        )
    return known


def _said(says: str) -> str:
    return "not a mule" if says == NOT_A_MULE else "a mule"


async def record_applied(
    session: AsyncSession, case: Case, engine: dict, applied: list[Applied], now
) -> None:
    """One timeline step per correction and account, so a later similar case shows it."""
    seen = engine.setdefault("corrections_seen", [])
    for item in applied:
        key = f"{item.correction.correction_uid}:{item.account_id}:{item.verdict}"
        if key in seen:
            continue
        seen.append(key)
        where = (
            f"An officer at {item.correction.officer_bank} said a similar account "
            f"({item.correction.account_bank} {item.correction.account_type.lower()}, signals "
            f"{', '.join(sorted(item.correction.signals)) or 'none'}) in case "
            f"{item.correction.city_case_id} was {_said(item.correction.says)}."
        )
        if item.verdict != item.code_verdict:
            await session.execute(
                update(Correction)
                .where(Correction.correction_uid == uuid.UUID(item.correction.correction_uid))
                .values(applied=True)
            )
            summary = (
                f"Correction applied to {item.account_id}: {item.code_verdict} → {item.verdict}"
            )
            reason = (
                f"{where} Corrections change only UNCLEAR verdicts; a freeze still needs the "
                "recorded transfer, and its amount still comes from the trace."
            )
        else:
            summary = f"Officer correction noted for {item.account_id}, not applied"
            reason = (
                f"{where} The code's verdict is {item.code_verdict} (score {item.score}), "
                "and a correction never overrides a clear verdict."
            )
        await record_step(
            session,
            run_uid=case.run_uid,
            case_uid=case.case_uid,
            type="CORRECTION",
            summary=summary,
            city_time=now,
            reason=reason,
            evidence=[item.account_id],
        )


async def add_correction(
    session: AsyncSession,
    case: Case,
    *,
    officer_uid: uuid.UUID,
    officer_bank: str,
    account_id: str,
    says: str,
    reason: str,
    now,
) -> Correction:
    """Store an officer's correction on one account of this case and record it on the case."""
    info = (case.engine or {}).get("nodes", {}).get(account_id)
    if info is None:
        raise CorrectionRefused("That account is not in this case's trace")
    if (says == NOT_A_MULE and info["verdict"] == HONEST) or (
        says == IS_A_MULE and info["verdict"] == MULE
    ):
        raise CorrectionRefused(f"The system already judged {account_id} {info['verdict']}")
    correction = Correction(
        case_uid=case.case_uid,
        bank=officer_bank,
        officer_uid=officer_uid,
        says=says,
        reason=redact_text(reason),
        signals={
            "account_id": account_id,
            "account_bank": info["bank"],
            "account_type": info.get("type") or "",
            "signals": info.get("signals", []),
            "verdict": info["verdict"],
            "score": info.get("score"),
        },
    )
    session.add(correction)
    await session.flush()
    await record_step(
        session,
        run_uid=case.run_uid,
        case_uid=case.case_uid,
        type="CORRECTION",
        summary=f"Officer at {officer_bank} says {account_id} is {_said(says)} "
        f"(the code said {info['verdict']})",
        city_time=now,
        reason=redact_text(reason),
        evidence=[account_id],
        detail={"correction_uid": str(correction.correction_uid)},
    )
    held = await session.scalar(
        select(LedgerEntry.ledger_uid)
        .join(Theft, Theft.theft_uid == LedgerEntry.theft_uid)
        .where(
            Theft.case_uid == case.case_uid,
            LedgerEntry.account_id == account_id,
            LedgerEntry.state.in_(("ACTIVE_TEMP", "ACTIVE_PERM", "CONFIRMING")),
        )
        .limit(1)
    )
    if says == NOT_A_MULE and held is not None:
        await add_doubt(
            session,
            case.case_uid,
            f"An officer says the frozen account {account_id} is not a mule: review the freeze",
            "HIGH",
        )
    if case.state != "CLOSED":
        await flag_retrace(session, case.case_uid)
        await enqueue_advance(session, case.run_uid, case.case_uid)
    return correction
