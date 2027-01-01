"""Sign-in with server-side sessions in an HttpOnly cookie (plan §9).

No JWT: a session row can be revoked at once, and every request re-reads the user's and the
bank's status, so a suspended bank loses access on its next request. Passwords are hashed with
scrypt from the standard library.
"""

import hashlib
import hmac
import secrets
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from fastapi import Depends, HTTPException, Request, Response
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import get_session_factory
from app.models import BankOrg, Session, User

COOKIE = "gh_session"
SESSION_HOURS = 12
_SCRYPT = {"n": 2**14, "r": 8, "p": 1, "dklen": 32}


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.scrypt(password.encode(), salt=salt, **_SCRYPT)
    return f"scrypt${salt.hex()}${digest.hex()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        scheme, salt_hex, digest_hex = stored.split("$")
    except ValueError:
        return False
    if scheme != "scrypt":
        return False
    digest = hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt_hex), **_SCRYPT)
    return hmac.compare_digest(digest.hex(), digest_hex)


def _token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


async def db_session():
    """Use with `scope="function"`: the transaction commits before the response is sent, so a
    request right after sign-in already sees the new session."""
    async with get_session_factory()() as session, session.begin():
        yield session


async def start_session(
    session: AsyncSession, response: Response, user: User, secure: bool
) -> None:
    token = secrets.token_urlsafe(32)
    session.add(
        Session(
            token_sha256=_token_hash(token),
            user_uid=user.user_uid,
            expires_at=datetime.now(UTC) + timedelta(hours=SESSION_HOURS),
        )
    )
    response.set_cookie(
        COOKIE,
        token,
        httponly=True,
        secure=secure,
        samesite="strict",
        max_age=SESSION_HOURS * 3600,
        path="/",
    )


async def end_session(session: AsyncSession, request: Request, response: Response) -> None:
    token = request.cookies.get(COOKIE)
    if token:
        await session.execute(
            update(Session)
            .where(Session.token_sha256 == _token_hash(token))
            .values(revoked_at=datetime.now(UTC))
        )
    response.delete_cookie(COOKIE, path="/")


async def revoke_bank_sessions(session: AsyncSession, bank: str) -> None:
    users = select(User.user_uid).where(User.bank == bank)
    await session.execute(
        update(Session)
        .where(Session.user_uid.in_(users), Session.revoked_at.is_(None))
        .values(revoked_at=datetime.now(UTC))
    )


@dataclass(frozen=True)
class Principal:
    user: User
    bank_status: str | None

    @property
    def is_admin(self) -> bool:
        return self.user.role == "ADMIN"

    @property
    def is_active_officer(self) -> bool:
        return (
            self.user.role == "OFFICER"
            and self.user.status == "APPROVED"
            and self.bank_status == "APPROVED"
        )


async def current_principal(
    request: Request, session: AsyncSession = Depends(db_session, scope="function")
) -> Principal:
    token = request.cookies.get(COOKIE)
    if not token:
        raise HTTPException(401, "Sign in first")
    row = await session.get(Session, _token_hash(token))
    if row is None or row.revoked_at is not None or row.expires_at < datetime.now(UTC):
        raise HTTPException(401, "Your session has ended")
    user = await session.get(User, row.user_uid)
    if user is None:
        raise HTTPException(401, "Unknown user")
    bank_status = None
    if user.bank:
        org = await session.get(BankOrg, user.bank)
        bank_status = org.status if org else "PENDING"
    return Principal(user, bank_status)


async def require_admin(principal: Principal = Depends(current_principal)) -> Principal:
    if not principal.is_admin:
        raise HTTPException(403, "Admins only")
    return principal


async def require_viewer(principal: Principal = Depends(current_principal)) -> Principal:
    """An admin, or an officer whose account and bank are both approved."""
    if principal.is_admin or principal.is_active_officer:
        return principal
    if principal.bank_status == "SUSPENDED":
        raise HTTPException(403, "Your bank's access is suspended")
    raise HTTPException(403, "Waiting for approval")
