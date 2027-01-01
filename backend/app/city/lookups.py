"""Look things up in the city (instant), keep a copy, and register the account-check evidence."""

from datetime import datetime

from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.city.client import CityClient, CityRequestError
from app.guard.redact import redact_value
from app.models import AccountSnapshot, Evidence, Run, Transfer
from app.runs.identity import parse_city_time
from app.tracing.model import AccountView, Tx


async def get_transfer(
    session: AsyncSession, client: CityClient, run: Run, ref: str
) -> dict | None:
    try:
        data = await client.get(
            f"/v1/runs/{run.city_run_id}/transfers/{ref}", run_id=run.city_run_id
        )
    except CityRequestError as exc:
        if exc.status == 404:
            return None
        raise
    await _store_transfer(session, run, data)
    return data


async def _store_transfer(session: AsyncSession, run: Run, data: dict) -> None:
    at_city = parse_city_time(data.get("at"))
    if at_city is None:
        return
    await session.execute(
        insert(Transfer)
        .values(
            run_uid=run.run_uid,
            ref=data["ref"],
            at_city=at_city,
            amount=int(data["amount"]),
            from_account=data.get("from_account"),
            to_account=data.get("to_account"),
            from_bank=data.get("from_bank"),
            to_bank=data.get("to_bank"),
            memo=data.get("memo"),
        )
        .on_conflict_do_nothing(index_elements=[Transfer.run_uid, Transfer.ref])
    )


async def get_account_view(
    session: AsyncSession,
    client: CityClient,
    run: Run,
    account_id: str,
    *,
    case_uid=None,
    now_city: datetime | None = None,
) -> AccountView | None:
    """Account record plus its transfers, as the tracer and scores need them."""
    try:
        account = await client.get(
            f"/v1/runs/{run.city_run_id}/accounts/{account_id}", run_id=run.city_run_id
        )
        listing = await client.get(
            f"/v1/runs/{run.city_run_id}/accounts/{account_id}/transfers", run_id=run.city_run_id
        )
    except CityRequestError as exc:
        if exc.status in (403, 404):
            return None
        raise
    session.add(
        AccountSnapshot(
            run_uid=run.run_uid,
            account_id=account_id,
            bank=account.get("bank", ""),
            view=account.get("view", "FULL"),
            payload=redact_value(account),  # the phone is never kept (private logs)
            fetched_at_city=now_city,
        )
    )
    # An account counts as checked once we have looked it up in this run (API reference §6).
    await session.execute(
        insert(Evidence)
        .values(
            run_uid=run.run_uid,
            evidence_id=account_id,
            kind="ACCOUNT",
            case_uid=case_uid,
            summary="account looked up",
        )
        .on_conflict_do_nothing(index_elements=[Evidence.run_uid, Evidence.evidence_id])
    )
    transfers = []
    for item in listing.get("transfers", []):
        at_city = parse_city_time(item.get("at"))
        if at_city is None:
            continue
        transfers.append(
            Tx(
                ref=item["ref"],
                at=at_city,
                dir=item["dir"],
                amount=int(item["amount"]),
                other=item.get("other"),
                other_bank=item.get("other_bank"),
                memo=item.get("memo") or "",
                dealt_before=item.get("dealt_before"),
            )
        )
    # The city lists newest first; ties keep the city's order, reversed.
    transfers.reverse()
    transfers.sort(key=lambda tx: tx.at)
    freezes = account.get("freezes") or account.get("own_freezes") or []
    frozen = sum(
        int(freeze.get("amount", 0))
        for freeze in freezes
        if freeze.get("status") in ("STARTING", "ACTIVE", "UNDER_REVIEW")
    )
    return AccountView(
        account_id=account_id,
        bank=account.get("bank", ""),
        view=account.get("view", "FULL"),
        type=account.get("type", ""),
        opened=account.get("opened", ""),
        monthly=account.get("monthly", []),
        transfers=transfers,
        balance=account.get("balance"),
        frozen=frozen,
        customer_id=account.get("customer_id"),
        owner=account.get("owner"),
        phone=account.get("phone"),
        sim_changed=account.get("sim_changed"),
        freezes=list(freezes),
    )
