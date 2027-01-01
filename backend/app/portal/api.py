"""Portal endpoints under `/api` (plan §9). The server enforces every permission."""

import uuid
from datetime import UTC, datetime
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.cases.corrections import CorrectionRefused, add_correction
from app.config import get_settings
from app.contract import ACCOUNT_PREFIX_TO_BANK, BANKS
from app.documents import load_library, standing_on
from app.models import Action, BankOrg, Case, LedgerEntry, LlmCall, Notice, Run, User
from app.portal.auth import (
    Principal,
    current_principal,
    db_session,
    end_session,
    hash_password,
    require_admin,
    require_viewer,
    revoke_bank_sessions,
    start_session,
    verify_password,
)
from app.portal.views import case_detail, case_summary, sees_everything
from app.runs.clock import city_now

router = APIRouter(prefix="/api")


class Credentials(BaseModel):
    email: str = Field(min_length=3, max_length=254, pattern=r"^[^@\s]+@[^@\s]+$")
    password: str = Field(min_length=8, max_length=200)


class SignUp(Credentials):
    bank: str


class NoticeIn(BaseModel):
    text: str = Field(min_length=1, max_length=1000)
    bank: str | None = None  # admins may write for any bank


def _me(principal: Principal) -> dict:
    user = principal.user
    return {
        "user_uid": str(user.user_uid),
        "email": user.email,
        "role": user.role,
        "bank": user.bank,
        "status": user.status,
        "bank_status": principal.bank_status,
    }


# --- sign-in ---------------------------------------------------------------------------------


@router.post("/auth/signup", status_code=201)
async def signup(
    body: SignUp, session: AsyncSession = Depends(db_session, scope="function")
) -> dict:
    bank = body.bank.upper()
    if bank not in BANKS:
        raise HTTPException(400, "Unknown bank")
    if await session.scalar(select(User).where(User.email == body.email.lower())):
        raise HTTPException(409, "This email is already registered")
    if await session.get(BankOrg, bank) is None:
        session.add(BankOrg(bank=bank, status="PENDING"))
    # A new officer always waits for the admin, also when the bank is already approved (P6).
    session.add(
        User(
            email=body.email.lower(),
            password_hash=hash_password(body.password),
            role="OFFICER",
            bank=bank,
            status="PENDING",
        )
    )
    return {"status": "PENDING"}


@router.post("/auth/login")
async def login(
    body: Credentials,
    response: Response,
    session: AsyncSession = Depends(db_session, scope="function"),
) -> dict:
    user = await session.scalar(select(User).where(User.email == body.email.lower()))
    if user is None or not verify_password(body.password, user.password_hash):
        raise HTTPException(401, "Wrong email or password")
    if user.bank:
        org = await session.get(BankOrg, user.bank)
        if org is not None and org.status == "SUSPENDED":
            raise HTTPException(403, "Your bank's access is suspended")
    await start_session(session, response, user, secure=get_settings().cookie_secure)
    org = await session.get(BankOrg, user.bank) if user.bank else None
    return _me(Principal(user, org.status if org else None))


@router.post("/auth/logout")
async def logout(
    request: Request,
    response: Response,
    session: AsyncSession = Depends(db_session, scope="function"),
) -> dict:
    await end_session(session, request, response)
    return {"ok": True}


@router.get("/me")
async def me(principal: Principal = Depends(current_principal)) -> dict:
    return _me(principal)


# --- admin -----------------------------------------------------------------------------------


@router.get("/admin/banks")
async def list_banks(
    _: Principal = Depends(require_admin),
    session: AsyncSession = Depends(db_session, scope="function"),
) -> list[dict]:
    orgs = {org.bank: org for org in await session.scalars(select(BankOrg))}
    result = []
    for bank in BANKS:
        org = orgs.get(bank)
        officers = await session.scalar(
            select(func.count())
            .select_from(User)
            .where(User.bank == bank, User.status == "APPROVED")
        )
        result.append(
            {
                "bank": bank,
                "status": org.status if org else "NOT_SIGNED_UP",
                "changed_at": org.changed_at.isoformat() if org else None,
                "approved_officers": officers,
            }
        )
    return result


@router.post("/admin/banks/{bank}/{action}")
async def change_bank(
    bank: str,
    action: str,
    principal: Principal = Depends(require_admin),
    session: AsyncSession = Depends(db_session, scope="function"),
) -> dict:
    status = {"approve": "APPROVED", "suspend": "SUSPENDED", "reinstate": "APPROVED"}.get(action)
    bank = bank.upper()
    if status is None or bank not in BANKS:
        raise HTTPException(404, "Unknown bank or action")
    org = await session.get(BankOrg, bank)
    if org is None:
        org = BankOrg(bank=bank)
        session.add(org)
    org.status = status
    org.changed_at = datetime.now(UTC)
    org.changed_by = principal.user.user_uid
    if status == "SUSPENDED":
        await revoke_bank_sessions(session, bank)  # suspension closes open sessions at once
    return {"bank": bank, "status": status}


@router.get("/admin/users")
async def list_users(
    status: str | None = None,
    _: Principal = Depends(require_admin),
    session: AsyncSession = Depends(db_session, scope="function"),
) -> list[dict]:
    query = select(User).where(User.role == "OFFICER").order_by(User.created_at)
    if status:
        query = query.where(User.status == status.upper())
    return [
        {
            "user_uid": str(u.user_uid),
            "email": u.email,
            "bank": u.bank,
            "status": u.status,
            "created_at": u.created_at.isoformat(),
        }
        for u in await session.scalars(query)
    ]


@router.post("/admin/users/{user_uid}/{action}")
async def change_user(
    user_uid: uuid.UUID,
    action: str,
    principal: Principal = Depends(require_admin),
    session: AsyncSession = Depends(db_session, scope="function"),
) -> dict:
    user = await session.get(User, user_uid)
    status = {"approve": "APPROVED", "reject": "REJECTED"}.get(action)
    if user is None or status is None:
        raise HTTPException(404, "Unknown user or action")
    user.status = status
    if status == "APPROVED" and user.bank:
        org = await session.get(BankOrg, user.bank)
        if org is None or org.status == "PENDING":  # the first approved officer approves the bank
            org = org or BankOrg(bank=user.bank)
            org.status = "APPROVED"
            org.changed_by = principal.user.user_uid
            session.add(org)
    return {"user_uid": str(user.user_uid), "status": status}


@router.get("/admin/overview")
async def overview(
    _: Principal = Depends(require_admin),
    session: AsyncSession = Depends(db_session, scope="function"),
) -> dict:
    runs = list(await session.scalars(select(Run).order_by(Run.created_at.desc()).limit(10)))
    failed = list(
        await session.scalars(
            select(Action)
            .where(Action.state.in_(["FAILED", "UNCERTAIN", "RETRY_WAIT"]))
            .order_by(Action.created_at.desc())
            .limit(30)
        )
    )
    rejected = list(
        await session.scalars(
            select(LedgerEntry)
            .where(LedgerEntry.state.in_(["REJECTED", "LAPSED", "FAILED"]))
            .order_by(LedgerEntry.created_at.desc())
            .limit(30)
        )
    )
    total_cost = await session.scalar(select(func.coalesce(func.sum(LlmCall.cost_usd), 0)))
    per_bank = await session.execute(
        select(func.unnest(Case.banks_involved).label("bank"), func.count()).group_by("bank")
    )
    return {
        "runs": [
            {
                "run_uid": str(r.run_uid),
                "city_run_id": r.city_run_id,
                "source_id": r.source_id,
                "state": r.state,
                "status_city": r.status_city,
                "ends_at_city": r.ends_at_city.isoformat() if r.ends_at_city else None,
            }
            for r in runs
        ],
        "cases_per_bank": {bank: count for bank, count in per_bank.all()},
        "failed_actions": [
            {
                "type": a.type,
                "state": a.state,
                "error": a.error,
                "account_id": a.body.get("account_id"),
                "created_at": a.created_at.isoformat(),
            }
            for a in failed
        ],
        "refused_freezes": [
            {"account_id": e.account_id, "bank": e.bank, "state": e.state, "amount": e.amount}
            for e in rejected
        ],
        "llm_cost_usd_total": float(total_cost or 0),
    }


# --- cases and freezes -----------------------------------------------------------------------


def _visible(query, principal: Principal):
    if principal.is_admin:
        return query
    return query.where(Case.banks_involved.contains([principal.user.bank]))


@router.get("/cases")
async def list_cases(
    run_uid: uuid.UUID | None = None,
    principal: Principal = Depends(require_viewer),
    session: AsyncSession = Depends(db_session, scope="function"),
) -> list[dict]:
    query = _visible(select(Case).order_by(Case.created_at.desc()).limit(200), principal)
    if run_uid:
        query = query.where(Case.run_uid == run_uid)
    rows = [
        await case_summary(
            session, case, None if sees_everything(principal, case) else principal.user.bank
        )
        for case in await session.scalars(query)
    ]
    order = {"HIGH": 0, "MEDIUM": 1, "LOW": 2}
    rows.sort(key=lambda row: (row["state"] == "CLOSED", order[row["urgency"]["level"]]))
    return rows


@router.get("/cases/{case_uid}")
async def get_case(
    case_uid: uuid.UUID,
    principal: Principal = Depends(require_viewer),
    session: AsyncSession = Depends(db_session, scope="function"),
) -> dict:
    case = await session.get(Case, case_uid)
    if case is None or (not principal.is_admin and principal.user.bank not in case.banks_involved):
        raise HTTPException(404, "No such case")  # never confirm that a hidden case exists
    return await case_detail(session, case, principal)


class CorrectionIn(BaseModel):
    account_id: str = Field(min_length=3, max_length=32)
    says: Literal["NOT_A_MULE", "IS_A_MULE"]
    reason: str = Field(min_length=3, max_length=500)


@router.post("/cases/{case_uid}/corrections", status_code=201)
async def correct_case(
    case_uid: uuid.UUID,
    body: CorrectionIn,
    principal: Principal = Depends(require_viewer),
    session: AsyncSession = Depends(db_session, scope="function"),
) -> dict:
    """An officer marks the code's verdict on an account wrong (optional task). Only the
    victim's bank or the bank holding the account may; the code keeps every hard rule."""
    case = await session.get(Case, case_uid)
    if case is None or (not principal.is_admin and principal.user.bank not in case.banks_involved):
        raise HTTPException(404, "No such case")
    account_bank = ACCOUNT_PREFIX_TO_BANK.get(body.account_id[:3])
    if not sees_everything(principal, case) and principal.user.bank != account_bank:
        raise HTTPException(403, "Only the victim's bank or the account's bank may correct this")
    run = await session.get(Run, case.run_uid)
    try:
        correction = await add_correction(
            session,
            case,
            officer_uid=principal.user.user_uid,
            officer_bank=principal.user.bank or "ADMIN",
            account_id=body.account_id,
            says=body.says,
            reason=body.reason,
            now=city_now(run) if run else None,
        )
    except CorrectionRefused as refused:
        raise HTTPException(400, str(refused)) from refused
    return {"correction_uid": str(correction.correction_uid)}


@router.get("/freezes")
async def list_freezes(
    principal: Principal = Depends(require_viewer),
    session: AsyncSession = Depends(db_session, scope="function"),
) -> list[dict]:
    query = (
        select(LedgerEntry)
        .where(LedgerEntry.freeze_id.isnot(None))
        .order_by(LedgerEntry.created_at.desc())
        .limit(300)
    )
    if not principal.is_admin:
        query = query.where(LedgerEntry.bank == principal.user.bank)
    return [
        {
            "freeze_id": e.freeze_id,
            "bank": e.bank,
            "account_id": e.account_id,
            "amount": e.amount,
            "state": e.state,
            "basis": e.basis,
            "expires_at": e.expires_at_city.isoformat() if e.expires_at_city else None,
        }
        for e in await session.scalars(query)
    ]


# --- documents and notices -------------------------------------------------------------------


@router.get("/documents")
async def list_documents(_: Principal = Depends(require_viewer)) -> list[dict]:
    return [
        {
            "doc_id": d.doc_id,
            "issuer": d.issuer,
            "title": d.title,
            "effective": d.effective,
            "replaces": d.replaces,
            "format": d.format,
            "standing": standing_on(d, "2027-01-01"),
        }
        for d in load_library().values()
    ]


@router.get("/documents/{doc_id}")
async def get_document(doc_id: str, _: Principal = Depends(require_viewer)) -> dict:
    document = load_library().get(doc_id)
    if document is None:
        raise HTTPException(404, "No such document")
    return {
        "doc_id": document.doc_id,
        "title": document.title,
        "issuer": document.issuer,
        "effective": document.effective,
        "standing": standing_on(document, "2027-01-01"),
        "text": document.text,
    }


def _notice_bank(principal: Principal, requested: str | None) -> str:
    if principal.is_admin:
        if not requested or requested.upper() not in BANKS:
            raise HTTPException(400, "Choose a bank")
        return requested.upper()
    return principal.user.bank or ""


@router.get("/notices")
async def list_notices(
    principal: Principal = Depends(require_viewer),
    session: AsyncSession = Depends(db_session, scope="function"),
) -> list[dict]:
    query = select(Notice).where(Notice.deleted_at.is_(None)).order_by(Notice.created_at.desc())
    if not principal.is_admin:
        query = query.where(Notice.bank == principal.user.bank)
    return [
        {
            "notice_uid": str(n.notice_uid),
            "bank": n.bank,
            "text": n.text,
            "created_at": n.created_at.isoformat(),
        }
        for n in await session.scalars(query)
    ]


@router.post("/notices", status_code=201)
async def add_notice(
    body: NoticeIn,
    principal: Principal = Depends(require_viewer),
    session: AsyncSession = Depends(db_session, scope="function"),
) -> dict:
    notice = Notice(
        bank=_notice_bank(principal, body.bank), text=body.text, author_uid=principal.user.user_uid
    )
    session.add(notice)
    await session.flush()
    return {"notice_uid": str(notice.notice_uid)}


async def _own_notice(session, principal, notice_uid) -> Notice:
    notice = await session.get(Notice, notice_uid)
    if (
        notice is None
        or notice.deleted_at is not None
        or (not principal.is_admin and notice.bank != principal.user.bank)
    ):
        raise HTTPException(404, "No such notice")
    return notice


@router.put("/notices/{notice_uid}")
async def replace_notice(
    notice_uid: uuid.UUID,
    body: NoticeIn,
    principal: Principal = Depends(require_viewer),
    session: AsyncSession = Depends(db_session, scope="function"),
) -> dict:
    notice = await _own_notice(session, principal, notice_uid)
    notice.deleted_at = datetime.now(UTC)
    replacement = Notice(bank=notice.bank, text=body.text, author_uid=principal.user.user_uid)
    session.add(replacement)
    await session.flush()
    return {"notice_uid": str(replacement.notice_uid)}


@router.delete("/notices/{notice_uid}")
async def remove_notice(
    notice_uid: uuid.UUID,
    principal: Principal = Depends(require_viewer),
    session: AsyncSession = Depends(db_session, scope="function"),
) -> dict:
    notice = await _own_notice(session, principal, notice_uid)
    notice.deleted_at = datetime.now(UTC)
    return {"ok": True}
