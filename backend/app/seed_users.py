"""Create the admin and approved bank officers from the environment (submission, rulebook §13).

    python -m app.seed_users

Reads `ADMIN_EMAIL`, `ADMIN_PASSWORD`, and for each bank `<BANK>_OFFICER_EMAIL` and
`<BANK>_OFFICER_PASSWORD` (for example `BCB_OFFICER_EMAIL`). Passwords are made only for the
event and never printed. Running it again updates the passwords.
"""

import asyncio
import os

from sqlalchemy import select

from app.contract import BANKS
from app.db import dispose_engine, session_scope
from app.models import BankOrg, User
from app.portal.auth import hash_password


async def _upsert(session, email: str, password: str, role: str, bank: str | None) -> None:
    user = await session.scalar(select(User).where(User.email == email.lower()))
    if user is None:
        user = User(email=email.lower(), role=role, bank=bank, password_hash="")
        session.add(user)
    user.password_hash = hash_password(password)
    user.status = "APPROVED"
    if bank:
        org = await session.get(BankOrg, bank)
        if org is None:
            session.add(BankOrg(bank=bank, status="APPROVED"))
        else:
            org.status = "APPROVED"


async def main() -> None:
    created = []
    async with session_scope() as session:
        if os.environ.get("ADMIN_EMAIL") and os.environ.get("ADMIN_PASSWORD"):
            await _upsert(
                session, os.environ["ADMIN_EMAIL"], os.environ["ADMIN_PASSWORD"], "ADMIN", None
            )
            created.append("admin")
        for bank in BANKS:
            email = os.environ.get(f"{bank}_OFFICER_EMAIL")
            password = os.environ.get(f"{bank}_OFFICER_PASSWORD")
            if email and password:
                await _upsert(session, email, password, "OFFICER", bank)
                created.append(bank)
    await dispose_engine()
    print("Seeded:", ", ".join(created) or "nothing (set ADMIN_EMAIL and ADMIN_PASSWORD)")


if __name__ == "__main__":
    asyncio.run(main())
