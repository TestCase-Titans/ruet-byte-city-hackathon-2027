"""Reserve freeze amounts so that the total held never exceeds what was stolen (plan 6.5).

Caps, inside one transaction with row locks on the theft and a per-account advisory lock:
- per theft: `stolen` minus everything already held for it;
- per theft and account: the account's `s_max` for that theft minus what is held there;
- per account: its free balance minus what all thefts have asked for there but the city does not
  list as a freeze yet (RESERVED, REQUESTED, UNCERTAIN). The free balance already has every
  freeze the city lists taken out, ours included, so those are not taken out twice.
Held means RESERVED, REQUESTED, UNCERTAIN, ACTIVE_TEMP, CONFIRMING, ACTIVE_PERM or UNDER_REVIEW.
"""

import uuid

from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.contract import HELD_STATES, FreezeState
from app.models import LedgerEntry, Theft

MIN_REQUEST_TAKA = 500

# Our rows the city does not list as freezes yet, so the free balance still includes them.
NOT_YET_AT_CITY = frozenset({"RESERVED", FreezeState.REQUESTED, FreezeState.UNCERTAIN})


async def _held(session: AsyncSession, *conditions, states=HELD_STATES) -> int:
    total = await session.scalar(
        select(func.coalesce(func.sum(LedgerEntry.amount), 0)).where(
            LedgerEntry.state.in_(list(states)), *conditions
        )
    )
    return int(total or 0)


async def reserve(
    session: AsyncSession,
    *,
    theft: Theft,
    account_id: str,
    bank: str,
    wanted: int,
    s_max: int,
    free_balance: int | None,
) -> LedgerEntry | None:
    """Reserve up to `wanted` Taka for a freeze; None when the caps leave too little."""
    await session.execute(select(Theft).where(Theft.theft_uid == theft.theft_uid).with_for_update())
    await session.execute(
        text("SELECT pg_advisory_xact_lock(hashtext(:key))"),
        {"key": f"ledger:{theft.run_uid}:{account_id}"},
    )
    held_theft = await _held(session, LedgerEntry.theft_uid == theft.theft_uid)
    held_here = await _held(
        session, LedgerEntry.theft_uid == theft.theft_uid, LedgerEntry.account_id == account_id
    )
    pending_account = await _held(
        session,
        LedgerEntry.run_uid == theft.run_uid,
        LedgerEntry.account_id == account_id,
        states=NOT_YET_AT_CITY,
    )
    caps = [wanted, theft.stolen - held_theft, s_max - held_here]
    if free_balance is not None:
        caps.append(free_balance - pending_account)
    amount = min(caps)
    if amount < MIN_REQUEST_TAKA:
        return None
    entry = LedgerEntry(
        ledger_uid=uuid.uuid4(),
        run_uid=theft.run_uid,
        theft_uid=theft.theft_uid,
        account_id=account_id,
        bank=bank,
        amount=amount,
        state="RESERVED",
    )
    session.add(entry)
    await session.flush()
    return entry


async def held_for_theft(session: AsyncSession, theft_uid: uuid.UUID) -> int:
    return await _held(session, LedgerEntry.theft_uid == theft_uid)


async def frozen_permanently(session: AsyncSession, theft_uid: uuid.UUID) -> int:
    """Money frozen for good for one theft. Each freeze counts once, even if a renewal and a
    lapse raced and left two rows with the same freeze_id."""
    rows = await session.execute(
        select(LedgerEntry.freeze_id, func.max(LedgerEntry.amount))
        .where(LedgerEntry.theft_uid == theft_uid, LedgerEntry.state == "ACTIVE_PERM")
        .group_by(LedgerEntry.freeze_id)
    )
    return sum(int(amount or 0) for _, amount in rows.all())
