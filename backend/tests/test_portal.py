"""Portal permissions (plan §9, risks P4 and P6): the server decides who sees what."""

import uuid

import httpx
import pytest

from app.db import session_scope
from app.main import create_app
from app.models import BankOrg, Case, Run, User
from app.portal.auth import hash_password

PASSWORD = "correct-horse-battery"


async def make_user(email: str, role: str, bank: str | None, status: str = "APPROVED") -> None:
    async with session_scope() as session:
        session.add(
            User(
                email=email,
                password_hash=hash_password(PASSWORD),
                role=role,
                bank=bank,
                status=status,
            )
        )
        if bank and await session.get(BankOrg, bank) is None:
            session.add(BankOrg(bank=bank, status="APPROVED"))


async def make_case(banks: list[str], victim_bank: str) -> uuid.UUID:
    async with session_scope() as session:
        run = Run(source_id="primary", city_run_id="R-9", state="OPEN", contiguous_n=0)
        session.add(run)
        await session.flush()
        case = Case(
            run_uid=run.run_uid,
            city_case_id="K-1",
            kind="THEFT",
            state="OPEN",
            banks_involved=banks,
            victim_bank=victim_bank,
            engine={},
        )
        session.add(case)
        await session.flush()
        return case.case_uid


@pytest.fixture
def new_client():
    def factory() -> httpx.AsyncClient:
        transport = httpx.ASGITransport(app=create_app())
        return httpx.AsyncClient(transport=transport, base_url="http://test")

    return factory


async def login(client: httpx.AsyncClient, email: str) -> httpx.Response:
    return await client.post("/api/auth/login", json={"email": email, "password": PASSWORD})


async def test_an_officer_sees_only_cases_of_their_bank(new_client):
    await make_user("bcb@example.com", "OFFICER", "BCB")
    await make_user("ohb@example.com", "OFFICER", "OHB")
    case_uid = await make_case(["BCB", "NEON"], "BCB")
    async with new_client() as bcb, new_client() as ohb:
        assert (await login(bcb, "bcb@example.com")).status_code == 200
        assert (await login(ohb, "ohb@example.com")).status_code == 200
        assert (await bcb.get(f"/api/cases/{case_uid}")).status_code == 200
        assert (await ohb.get(f"/api/cases/{case_uid}")).status_code == 404
        assert await ohb.get("/api/cases") is not None
        assert (await ohb.get("/api/cases")).json() == []


async def test_P6_a_new_sign_up_for_an_approved_bank_waits_for_the_admin(new_client):
    await make_user("bcb@example.com", "OFFICER", "BCB")
    async with new_client() as client:
        response = await client.post(
            "/api/auth/signup",
            json={"email": "intruder@example.com", "password": PASSWORD, "bank": "BCB"},
        )
        assert response.status_code == 201
        await login(client, "intruder@example.com")
        assert (await client.get("/api/cases")).status_code == 403


async def test_P4_suspending_a_bank_cuts_off_its_open_session(new_client):
    await make_user("admin@example.com", "ADMIN", None)
    await make_user("neon@example.com", "OFFICER", "NEON")
    async with new_client() as admin, new_client() as neon:
        await login(admin, "admin@example.com")
        await login(neon, "neon@example.com")
        assert (await neon.get("/api/cases")).status_code == 200
        assert (await admin.post("/api/admin/banks/NEON/suspend")).status_code == 200
        assert (await neon.get("/api/cases")).status_code == 401


async def test_only_the_admin_reaches_admin_endpoints(new_client):
    await make_user("bcb@example.com", "OFFICER", "BCB")
    async with new_client() as client:
        await login(client, "bcb@example.com")
        assert (await client.get("/api/admin/overview")).status_code == 403


async def test_wrong_password_is_refused(new_client):
    await make_user("bcb@example.com", "OFFICER", "BCB")
    async with new_client() as client:
        response = await client.post(
            "/api/auth/login", json={"email": "bcb@example.com", "password": "not-the-password"}
        )
        assert response.status_code == 401


async def test_a_request_right_after_sign_in_sees_the_session(new_client):
    """The sign-in transaction commits before the response is sent."""
    await make_user("fast@example.com", "ADMIN", None)
    async with new_client() as client:
        assert (await login(client, "fast@example.com")).status_code == 200
        assert (await client.get("/api/me")).status_code == 200
