"""The job table: durable work items that survive a restart (plan §8, `jobs`)."""

import uuid

from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Job

ADVANCE_CASE = "advance_case"


async def enqueue_advance(session: AsyncSession, run_uid: uuid.UUID, case_uid: uuid.UUID) -> None:
    """Ask the engine to run for this case, unless a run is already waiting."""
    pending = await session.scalar(
        select(Job.job_uid)
        .where(Job.case_uid == case_uid, Job.kind == ADVANCE_CASE, Job.done_at.is_(None))
        .limit(1)
    )
    if pending is None:
        session.add(Job(run_uid=run_uid, case_uid=case_uid, kind=ADVANCE_CASE, payload={}))
        await session.flush()


async def flag_retrace(session: AsyncSession, case_uid: uuid.UUID) -> None:
    """Mark a case for a fresh trace with an atomic JSONB merge, so an event handler never
    overwrites what the engine wrote at the same time."""
    await session.execute(
        text(
            "UPDATE cases SET engine = engine || '{\"needs_trace\": true}'::jsonb "
            "WHERE case_uid = :case_uid"
        ),
        {"case_uid": case_uid},
    )
