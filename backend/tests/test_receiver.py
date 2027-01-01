"""The event API and run identity (plan R3, risks R2, R3b, R4, S5)."""

from sqlalchemy import func, select

from app.db import session_scope
from app.models import Event, Run
from tests.conftest import AUTH


def bank_joined(n: int, bank: str, token: str, run_id: str = "R-1") -> dict:
    return {
        "run_id": run_id,
        "n": n,
        "kind": "BANK_JOINED",
        "at": "2027-01-01T22:50:00+06:00",
        "bank": bank,
        "name": bank,
        "token": token,
    }


def message(n: int, run_id: str = "R-1") -> dict:
    return {
        "run_id": run_id,
        "n": n,
        "kind": "MESSAGE",
        "at": "2027-01-01T23:10:00+06:00",
        "id": f"MSG-{n}",
        "bank": "BCB",
        "customer": {"id": "C-1", "name": "A", "accounts": []},
        "text": "help",
        "transfer_ref": None,
        "attachments": [],
    }


async def count_events() -> int:
    async with session_scope() as session:
        return await session.scalar(select(func.count()).select_from(Event))


async def runs() -> list[Run]:
    async with session_scope() as session:
        return list(await session.scalars(select(Run).order_by(Run.created_at)))


async def test_S5_wrong_key_is_refused_and_nothing_is_stored(client):
    response = await client.post(
        "/events", json=message(1), headers={"Authorization": "Bearer nope"}
    )
    assert response.status_code == 401
    assert await count_events() == 0


async def test_connection_check_is_answered_but_not_stored(client):
    check = {"run_id": "R-0", "n": 0, "kind": "CONNECTION_CHECK", "at": "2027-01-01T10:00:00+06:00"}
    response = await client.post("/events", json=check, headers=AUTH)
    assert response.status_code == 200
    assert await runs() == []


async def test_R2_the_same_event_twice_is_stored_once(client):
    for _ in range(2):
        assert (await client.post("/events", json=message(1), headers=AUTH)).status_code == 200
    assert await count_events() == 1


async def test_R3_catch_up_starts_after_the_last_contiguous_event(client):
    for n in [*range(1, 11), 12]:
        await client.post("/events", json=message(n), headers=AUTH)
    (run,) = await runs()
    assert run.contiguous_n == 10  # event 11 is missing, so 12 does not count yet
    await client.post("/events", json=message(11), headers=AUTH)
    (run,) = await runs()
    assert run.contiguous_n == 12


async def test_R3b_a_new_run_reusing_R1_gets_its_own_identity(client):
    await client.post("/events", json=bank_joined(1, "BCB", "token-a"), headers=AUTH)
    await client.post("/events", json=message(2), headers=AUTH)
    # A new Test Runner container starts again at R-1, with a new token.
    await client.post("/events", json=bank_joined(1, "BCB", "token-b"), headers=AUTH)
    await client.post("/events", json=message(2), headers=AUTH)
    old, new = await runs()
    assert old.state == "SUPERSEDED"
    assert new.state == "OPEN"
    assert await count_events() == 4  # nothing of the new run was dropped as a duplicate


async def test_R3b_a_repeated_bank_joined_keeps_the_same_run(client):
    for _ in range(2):
        await client.post("/events", json=bank_joined(1, "BCB", "token-a"), headers=AUTH)
    assert len(await runs()) == 1


async def test_invalid_json_is_refused(client):
    response = await client.post("/events", content=b"{not json", headers=AUTH)
    assert response.status_code == 400
