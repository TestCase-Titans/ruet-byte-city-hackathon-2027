"""`record_step`: the one way any part of the system writes to a case's timeline."""

import uuid
from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.guard.redact import redact_value
from app.models import Doubt, Step


async def record_step(
    session: AsyncSession,
    *,
    run_uid: uuid.UUID,
    case_uid: uuid.UUID | None,
    type: str,
    summary: str,
    city_time: datetime | None = None,
    reason: str | None = None,
    basis: str | None = None,
    evidence: list[str] | None = None,
    alternatives: list[str] | None = None,
    doubts: list[str] | None = None,
    result: str | None = None,
    detail: dict | None = None,
) -> Step:
    seq = 0
    if case_uid is not None:
        seq = (
            int(
                await session.scalar(
                    select(func.coalesce(func.max(Step.seq), 0)).where(Step.case_uid == case_uid)
                )
                or 0
            )
            + 1
        )
    step = Step(
        run_uid=run_uid,
        case_uid=case_uid,
        seq=seq,
        city_time=city_time,
        type=type,
        summary=redact_value(summary),
        reason=redact_value(reason) if reason else None,
        basis=basis,
        evidence=evidence or [],
        alternatives=alternatives,
        doubts=doubts,
        result=result,
        detail=redact_value(detail) if detail else None,
    )
    session.add(step)
    await session.flush()
    return step


async def add_doubt(
    session: AsyncSession, case_uid: uuid.UUID, text: str, severity: str = "MEDIUM"
) -> None:
    existing = await session.scalar(
        select(Doubt).where(
            Doubt.case_uid == case_uid, Doubt.text == text, Doubt.resolved_at.is_(None)
        )
    )
    if existing is None:
        session.add(Doubt(case_uid=case_uid, text=text, severity=severity))
        await session.flush()


async def resolve_doubts(session: AsyncSession, case_uid: uuid.UUID, prefix: str) -> None:
    """Close doubts that no longer hold, for example a freeze that no longer waits."""
    rows = await session.scalars(
        select(Doubt).where(
            Doubt.case_uid == case_uid,
            Doubt.resolved_at.is_(None),
            Doubt.text.startswith(prefix),
        )
    )
    for doubt in rows:
        doubt.resolved_at = func.now()
