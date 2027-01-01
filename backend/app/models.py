"""Database tables (plan section 8). Owned by P1: change only through a new Alembic migration.

City ids keep the city's names (`city_run_id`, `freeze_id`); our own ids end in `_uid`.
Money is whole Taka. Fields that hold city time end in `_city`.
"""

import uuid
from datetime import datetime

from sqlalchemy import (
    BigInteger,
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB, UUID
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


def _uid() -> Mapped[uuid.UUID]:
    return mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)


def _created() -> Mapped[datetime]:
    return mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


# --- Runs and events ---------------------------------------------------------------------


class Source(Base):
    __tablename__ = "sources"

    source_id: Mapped[str] = mapped_column(String(40), primary_key=True)
    city_url: Mapped[str] = mapped_column(Text)
    key_sha256: Mapped[str] = mapped_column(String(64))
    label: Mapped[str | None] = mapped_column(Text)


class Run(Base):
    __tablename__ = "runs"
    __table_args__ = (
        Index(
            "uq_runs_open_per_city_run",
            "source_id",
            "city_run_id",
            unique=True,
            postgresql_where=text("state = 'OPEN'"),
        ),
    )

    run_uid: Mapped[uuid.UUID] = _uid()
    source_id: Mapped[str] = mapped_column(String(40))
    city_run_id: Mapped[str] = mapped_column(String(40))
    state: Mapped[str] = mapped_column(String(16), default="OPEN")  # OPEN, ENDED, SUPERSEDED
    status_city: Mapped[str | None] = mapped_column(String(16))  # JOINING, RUNNING, ENDED
    starts_at_city: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    ends_at_city: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    seconds_per_minute: Mapped[int | None] = mapped_column(Integer)
    contiguous_n: Mapped[int] = mapped_column(Integer, default=0)
    clock_city_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    clock_real_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = _created()


class RunBank(Base):
    __tablename__ = "run_banks"

    run_uid: Mapped[uuid.UUID] = mapped_column(ForeignKey("runs.run_uid"), primary_key=True)
    bank: Mapped[str] = mapped_column(String(8), primary_key=True)
    token_sha256: Mapped[str] = mapped_column(String(64))
    token: Mapped[str] = mapped_column(Text)  # needed once, to connect; valid for this run only
    joined_n: Mapped[int] = mapped_column(Integer)
    connected_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    connect_error: Mapped[str | None] = mapped_column(Text)


class Event(Base):
    __tablename__ = "events"
    __table_args__ = (
        Index(
            "ix_events_unprocessed", "run_uid", "n", postgresql_where=text("processed_at IS NULL")
        ),
    )

    run_uid: Mapped[uuid.UUID] = mapped_column(ForeignKey("runs.run_uid"), primary_key=True)
    n: Mapped[int] = mapped_column(Integer, primary_key=True)
    kind: Mapped[str] = mapped_column(String(24))
    at_city: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    received_at: Mapped[datetime] = _created()
    via: Mapped[str] = mapped_column(String(8), default="PUSH")  # PUSH or INBOX
    payload: Mapped[dict] = mapped_column(JSONB)
    processed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    error: Mapped[str | None] = mapped_column(Text)


# --- Documents and rules -------------------------------------------------------------------


class Document(Base):
    __tablename__ = "documents"

    doc_id: Mapped[str] = mapped_column(String(16), primary_key=True)
    issuer: Mapped[str] = mapped_column(Text)
    title: Mapped[str] = mapped_column(Text)
    issued: Mapped[str] = mapped_column(String(10))
    effective: Mapped[str] = mapped_column(String(10))
    replaces: Mapped[str | None] = mapped_column(String(16))
    format: Mapped[str] = mapped_column(String(4))  # TEXT or PDF
    text: Mapped[str] = mapped_column(Text, default="")
    file_path: Mapped[str | None] = mapped_column(Text)
    sha256: Mapped[str | None] = mapped_column(String(64))
    standing: Mapped[str] = mapped_column(String(16))  # IN_FORCE, REPLACED, NOT_YET, NO_AUTHORITY


class RunDocument(Base):
    __tablename__ = "run_documents"

    run_uid: Mapped[uuid.UUID] = mapped_column(ForeignKey("runs.run_uid"), primary_key=True)
    doc_id: Mapped[str] = mapped_column(String(16), primary_key=True)
    withdrawn_at_city: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    from_rule_change_n: Mapped[int | None] = mapped_column(Integer)
    payload: Mapped[dict | None] = mapped_column(JSONB)


class Rule(Base):
    __tablename__ = "rules"
    __table_args__ = (Index("ix_rules_bank_action", "bank", "applies_to"),)

    rule_uid: Mapped[uuid.UUID] = _uid()
    run_uid: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("runs.run_uid"))  # null = library
    doc_id: Mapped[str] = mapped_column(String(16))
    bank: Mapped[str] = mapped_column(String(8))
    applies_to: Mapped[str] = mapped_column(String(24))
    spec: Mapped[dict] = mapped_column(JSONB)  # the 7.3 schema
    quote: Mapped[str] = mapped_column(Text)
    parsed_by: Mapped[str] = mapped_column(String(8), default="HUMAN")
    confidence: Mapped[float] = mapped_column(Float, default=1.0)


# --- Messages, cases and money -------------------------------------------------------------


class Message(Base):
    __tablename__ = "messages"
    __table_args__ = (Index("ix_messages_customer", "run_uid", "customer_id"),)

    run_uid: Mapped[uuid.UUID] = mapped_column(ForeignKey("runs.run_uid"), primary_key=True)
    message_id: Mapped[str] = mapped_column(String(32), primary_key=True)
    bank: Mapped[str] = mapped_column(String(8))
    customer_id: Mapped[str] = mapped_column(String(32))
    customer_name: Mapped[str] = mapped_column(Text)
    customer_accounts: Mapped[list[str]] = mapped_column(ARRAY(Text))
    text: Mapped[str] = mapped_column(Text)
    transfer_ref: Mapped[str | None] = mapped_column(String(32))
    attachments: Mapped[list] = mapped_column(JSONB, default=list)
    at_city: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    kind: Mapped[str | None] = mapped_column(String(32))
    language: Mapped[str | None] = mapped_column(String(16))
    intake: Mapped[dict | None] = mapped_column(JSONB)
    case_uid: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("cases.case_uid"))
    replied_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Case(Base):
    __tablename__ = "cases"
    __table_args__ = (
        UniqueConstraint("run_uid", "city_case_id", name="uq_cases_city_case"),
        Index("ix_cases_banks", "banks_involved", postgresql_using="gin"),
    )

    case_uid: Mapped[uuid.UUID] = _uid()
    run_uid: Mapped[uuid.UUID] = mapped_column(ForeignKey("runs.run_uid"))
    city_case_id: Mapped[str | None] = mapped_column(String(32))
    kind: Mapped[str] = mapped_column(String(32))
    state: Mapped[str] = mapped_column(String(24), default="OPEN")
    outcome: Mapped[str | None] = mapped_column(String(24))
    banks_involved: Mapped[list[str]] = mapped_column(ARRAY(String(8)), default=list)
    victim_bank: Mapped[str | None] = mapped_column(String(8))
    opened_at_city: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    closed_at_city: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    llm_cost_usd: Mapped[float] = mapped_column(Numeric(12, 6), default=0)
    urgency: Mapped[dict | None] = mapped_column(JSONB)
    # The case engine's own bookkeeping: what was asked, when it last traced, money-map edges.
    engine: Mapped[dict] = mapped_column(JSONB, default=dict, server_default=text("'{}'::jsonb"))
    created_at: Mapped[datetime] = _created()


class CaseMessage(Base):
    __tablename__ = "case_messages"

    run_uid: Mapped[uuid.UUID] = mapped_column(ForeignKey("runs.run_uid"), primary_key=True)
    message_id: Mapped[str] = mapped_column(
        String(32), primary_key=True
    )  # a message is in one case
    case_uid: Mapped[uuid.UUID] = mapped_column(ForeignKey("cases.case_uid"))


class Theft(Base):
    __tablename__ = "thefts"

    theft_uid: Mapped[uuid.UUID] = _uid()
    run_uid: Mapped[uuid.UUID] = mapped_column(ForeignKey("runs.run_uid"))
    case_uid: Mapped[uuid.UUID] = mapped_column(ForeignKey("cases.case_uid"), unique=True)
    stolen: Mapped[int] = mapped_column(BigInteger, default=0)
    claimed: Mapped[int | None] = mapped_column(BigInteger)
    seed_refs: Mapped[list[str]] = mapped_column(ARRAY(Text), default=list)
    theft_score: Mapped[int | None] = mapped_column(Integer)


class Transfer(Base):
    __tablename__ = "transfers"
    __table_args__ = (
        Index("ix_transfers_from", "run_uid", "from_account"),
        Index("ix_transfers_to", "run_uid", "to_account"),
    )

    run_uid: Mapped[uuid.UUID] = mapped_column(ForeignKey("runs.run_uid"), primary_key=True)
    ref: Mapped[str] = mapped_column(String(32), primary_key=True)
    at_city: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    amount: Mapped[int] = mapped_column(BigInteger)
    from_account: Mapped[str | None] = mapped_column(String(32))
    to_account: Mapped[str | None] = mapped_column(String(32))
    from_bank: Mapped[str | None] = mapped_column(String(8))
    to_bank: Mapped[str | None] = mapped_column(String(8))
    memo: Mapped[str | None] = mapped_column(Text)


class AccountSnapshot(Base):
    __tablename__ = "account_snapshots"
    __table_args__ = (
        Index("ix_account_snapshots_latest", "run_uid", "account_id", "fetched_at_city"),
    )

    snap_uid: Mapped[uuid.UUID] = _uid()
    run_uid: Mapped[uuid.UUID] = mapped_column(ForeignKey("runs.run_uid"))
    account_id: Mapped[str] = mapped_column(String(32))
    bank: Mapped[str] = mapped_column(String(8))
    view: Mapped[str] = mapped_column(String(8))
    payload: Mapped[dict] = mapped_column(JSONB)
    fetched_at_city: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = _created()


class Taint(Base):
    __tablename__ = "taint"

    theft_uid: Mapped[uuid.UUID] = mapped_column(ForeignKey("thefts.theft_uid"), primary_key=True)
    account_id: Mapped[str] = mapped_column(String(32), primary_key=True)
    bank: Mapped[str] = mapped_column(String(8))
    s_min: Mapped[int] = mapped_column(BigInteger, default=0)
    s_max: Mapped[int] = mapped_column(BigInteger, default=0)
    hop: Mapped[int] = mapped_column(Integer, default=0)
    verdict: Mapped[str | None] = mapped_column(String(12))
    score: Mapped[float | None] = mapped_column(Float)
    signals: Mapped[dict | None] = mapped_column(JSONB)
    entry_refs: Mapped[list[str]] = mapped_column(ARRAY(Text), default=list)
    updated_at: Mapped[datetime] = _created()


class TaintSeen(Base):
    __tablename__ = "taint_seen"

    theft_uid: Mapped[uuid.UUID] = mapped_column(ForeignKey("thefts.theft_uid"), primary_key=True)
    ref: Mapped[str] = mapped_column(String(32), primary_key=True)


class Action(Base):
    __tablename__ = "actions"
    __table_args__ = (UniqueConstraint("run_uid", "city_action_id", name="uq_actions_city_action"),)

    action_uid: Mapped[uuid.UUID] = _uid()  # also the Idempotency-Key
    run_uid: Mapped[uuid.UUID] = mapped_column(ForeignKey("runs.run_uid"))
    case_uid: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("cases.case_uid"))
    type: Mapped[str] = mapped_column(String(24))
    body: Mapped[dict] = mapped_column(JSONB)
    state: Mapped[str] = mapped_column(String(16), default="PLANNED")
    city_action_id: Mapped[str | None] = mapped_column(String(32))
    ready_at_city: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    result: Mapped[dict | None] = mapped_column(JSONB)
    error: Mapped[str | None] = mapped_column(Text)
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = _created()
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    done_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class LedgerEntry(Base):
    __tablename__ = "ledger"
    __table_args__ = (
        Index("ix_ledger_account_state", "run_uid", "account_id", "state"),
        Index("ix_ledger_theft_state", "theft_uid", "state"),
    )

    ledger_uid: Mapped[uuid.UUID] = _uid()
    run_uid: Mapped[uuid.UUID] = mapped_column(ForeignKey("runs.run_uid"))
    theft_uid: Mapped[uuid.UUID] = mapped_column(ForeignKey("thefts.theft_uid"))
    account_id: Mapped[str] = mapped_column(String(32))
    bank: Mapped[str] = mapped_column(String(8))
    amount: Mapped[int] = mapped_column(BigInteger)
    state: Mapped[str] = mapped_column(String(16), default="RESERVED")
    action_uid: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("actions.action_uid"))
    freeze_id: Mapped[str | None] = mapped_column(String(32))
    kind: Mapped[str | None] = mapped_column(String(12))
    expires_at_city: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    basis: Mapped[str | None] = mapped_column(String(16))
    renewals: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = _created()


class Freeze(Base):
    __tablename__ = "freezes"

    run_uid: Mapped[uuid.UUID] = mapped_column(ForeignKey("runs.run_uid"), primary_key=True)
    freeze_id: Mapped[str] = mapped_column(String(32), primary_key=True)
    ledger_uid: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("ledger.ledger_uid"))
    case_uid: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("cases.case_uid"))
    account_id: Mapped[str] = mapped_column(String(32))
    amount: Mapped[int] = mapped_column(BigInteger)
    kind: Mapped[str] = mapped_column(String(12))
    basis: Mapped[str | None] = mapped_column(String(16))
    status: Mapped[str] = mapped_column(String(16))
    accepted_at_city: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    expires_at_city: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = _created()


class Evidence(Base):
    __tablename__ = "evidence"

    run_uid: Mapped[uuid.UUID] = mapped_column(ForeignKey("runs.run_uid"), primary_key=True)
    evidence_id: Mapped[str] = mapped_column(String(32), primary_key=True)
    kind: Mapped[str] = mapped_column(String(8))  # TX, ACCOUNT, ST, AP, F
    case_uid: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("cases.case_uid"))
    message_id: Mapped[str | None] = mapped_column(String(32))
    summary: Mapped[str | None] = mapped_column(Text)
    payload: Mapped[dict | None] = mapped_column(JSONB)


# --- Records -----------------------------------------------------------------------------


class Step(Base):
    """Append-only audit trail of every lookup, decision, action and result (rulebook §9)."""

    __tablename__ = "steps"
    __table_args__ = (Index("ix_steps_case_seq", "case_uid", "seq"),)

    step_id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    case_uid: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("cases.case_uid"))
    run_uid: Mapped[uuid.UUID] = mapped_column(ForeignKey("runs.run_uid"))
    seq: Mapped[int] = mapped_column(Integer, default=0)
    city_time: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    real_time: Mapped[datetime] = _created()
    type: Mapped[str] = mapped_column(String(16))
    summary: Mapped[str] = mapped_column(Text)
    reason: Mapped[str | None] = mapped_column(Text)
    basis: Mapped[str | None] = mapped_column(String(16))
    evidence: Mapped[list[str]] = mapped_column(ARRAY(Text), default=list)
    alternatives: Mapped[list | None] = mapped_column(JSONB)
    doubts: Mapped[list | None] = mapped_column(JSONB)
    result: Mapped[str | None] = mapped_column(Text)
    detail: Mapped[dict | None] = mapped_column(JSONB)
    llm_call_uid: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))


class Doubt(Base):
    __tablename__ = "doubts"

    doubt_uid: Mapped[uuid.UUID] = _uid()
    case_uid: Mapped[uuid.UUID] = mapped_column(ForeignKey("cases.case_uid"))
    text: Mapped[str] = mapped_column(Text)
    severity: Mapped[str] = mapped_column(String(8), default="MEDIUM")
    created_at: Mapped[datetime] = _created()
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class LlmCall(Base):
    __tablename__ = "llm_calls"
    __table_args__ = (Index("ix_llm_calls_case", "case_uid"),)

    call_uid: Mapped[uuid.UUID] = _uid()
    run_uid: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("runs.run_uid"))
    case_uid: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("cases.case_uid"))
    task: Mapped[str] = mapped_column(String(24))
    model: Mapped[str] = mapped_column(String(48))
    prompt_sha256: Mapped[str] = mapped_column(String(64))
    tokens_in: Mapped[int] = mapped_column(Integer, default=0)
    tokens_out: Mapped[int] = mapped_column(Integer, default=0)
    latency_ms: Mapped[int] = mapped_column(Integer, default=0)
    status: Mapped[str] = mapped_column(String(16))
    cost_usd: Mapped[float] = mapped_column(Numeric(12, 6), default=0)
    created_at: Mapped[datetime] = _created()


class Job(Base):
    __tablename__ = "jobs"
    __table_args__ = (Index("ix_jobs_due", "due_real", postgresql_where=text("done_at IS NULL")),)

    job_uid: Mapped[uuid.UUID] = _uid()
    run_uid: Mapped[uuid.UUID] = mapped_column(ForeignKey("runs.run_uid"))
    case_uid: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("cases.case_uid"))
    kind: Mapped[str] = mapped_column(String(32))
    due_real: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    locked_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    payload: Mapped[dict] = mapped_column(JSONB, default=dict)
    done_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    error: Mapped[str | None] = mapped_column(Text)


# --- Portal ------------------------------------------------------------------------------


class BankOrg(Base):
    __tablename__ = "bank_orgs"

    bank: Mapped[str] = mapped_column(String(8), primary_key=True)
    status: Mapped[str] = mapped_column(
        String(12), default="PENDING"
    )  # PENDING, APPROVED, SUSPENDED
    changed_at: Mapped[datetime] = _created()
    changed_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))


class User(Base):
    __tablename__ = "users"

    user_uid: Mapped[uuid.UUID] = _uid()
    email: Mapped[str] = mapped_column(String(254), unique=True)
    password_hash: Mapped[str] = mapped_column(Text)
    role: Mapped[str] = mapped_column(String(8))  # ADMIN or OFFICER
    bank: Mapped[str | None] = mapped_column(String(8))
    status: Mapped[str] = mapped_column(
        String(12), default="PENDING"
    )  # PENDING, APPROVED, REJECTED
    created_at: Mapped[datetime] = _created()


class Session(Base):
    __tablename__ = "sessions"

    token_sha256: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_uid: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.user_uid"))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Notice(Base):
    __tablename__ = "notices"
    __table_args__ = (
        Index("ix_notices_live", "bank", postgresql_where=text("deleted_at IS NULL")),
    )

    notice_uid: Mapped[uuid.UUID] = _uid()
    bank: Mapped[str] = mapped_column(String(8))
    text: Mapped[str] = mapped_column(Text)
    author_uid: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.user_uid"))
    created_at: Mapped[datetime] = _created()
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Correction(Base):
    __tablename__ = "corrections"

    correction_uid: Mapped[uuid.UUID] = _uid()
    case_uid: Mapped[uuid.UUID] = mapped_column(ForeignKey("cases.case_uid"))
    step_id: Mapped[int | None] = mapped_column(BigInteger)
    bank: Mapped[str] = mapped_column(String(8))
    officer_uid: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.user_uid"))
    says: Mapped[str] = mapped_column(String(24))
    reason: Mapped[str] = mapped_column(Text)
    signals: Mapped[dict | None] = mapped_column(JSONB)
    applied: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = _created()
