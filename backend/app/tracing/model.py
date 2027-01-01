"""Plain data the tracer and the scores work on, built from the city's lookups."""

from dataclasses import dataclass, field
from datetime import datetime

CASH = "CASH"


@dataclass(frozen=True)
class Tx:
    """One transfer as seen from one account (`GET /accounts/{id}/transfers`)."""

    ref: str
    at: datetime
    dir: str  # IN or OUT
    amount: int
    other: str | None  # the counterparty account, CASH, or None at an unconnected bank
    other_bank: str | None
    memo: str = ""
    dealt_before: bool | None = None


@dataclass
class AccountView:
    account_id: str
    bank: str
    view: str  # FULL or LIMITED
    type: str
    opened: str
    monthly: list[dict]
    transfers: list[Tx]  # oldest first
    balance: int | None = None
    frozen: int = 0  # money already under an active freeze (balance includes it, E12)
    customer_id: str | None = None
    owner: str | None = None
    phone: str | None = None
    sim_changed: str | None = None
    freezes: list[dict] = field(
        default_factory=list
    )  # freezes on the account, as the city lists them

    @property
    def free_balance(self) -> int | None:
        return None if self.balance is None else max(0, self.balance - self.frozen)


@dataclass
class Outflow:
    to_account: str
    to_bank: str | None
    ref: str
    at: datetime
    amount: int
    t_min: int
    t_max: int


@dataclass
class NodeResult:
    """How much stolen money one account holds now, and where the rest went from it."""

    account_id: str
    bank: str
    hop: int
    view: str
    s_min: int = 0
    s_max: int = 0
    entry_refs: list[str] = field(default_factory=list)  # transfers that brought stolen money in
    first_in_at: datetime | None = None
    outflows: list[Outflow] = field(default_factory=list)
    cash_min: int = 0
    cash_max: int = 0
    verdict: str | None = None
    score: float | None = None
    signals: dict = field(default_factory=dict)
