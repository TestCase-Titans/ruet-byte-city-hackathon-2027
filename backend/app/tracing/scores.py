"""Theft score (plan 6.2) and mule score (plan 6.4). Code decides; every signal keeps its numbers.

The bank usual ranges come from the bank documents (plan 7.1): BC-M04 §3, DW-M02 §5,
NB-M03 §3 with NB-C16, OH-M05 §3, SK-M01 §4. Each bank says they are a guide, not proof.
"""

from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone

from app.tracing.model import CASH, AccountView, NodeResult

_CITY_TZ = timezone(timedelta(hours=6))


def _city_date(at: datetime) -> date:
    """The date on Byte City's clock (+06:00); the database hands times back in UTC."""
    return (at.astimezone(_CITY_TZ) if at.tzinfo else at).date()


MULE = "MULE"
HONEST = "HONEST"
UNCLEAR = "UNCLEAR"

# (usual monthly total received, usual largest payment) by bank and account type.
USUAL_RANGES: dict[str, dict[str, tuple[int, int]]] = {
    "BCB": {"STUDENT": (20_000, 10_000), "SALARY": (70_000, 50_000), "PERSONAL": (70_000, 50_000)},
    "DOEL": {
        "STUDENT": (15_000, 8_000),
        "SALARY": (60_000, 45_000),
        "PERSONAL": (70_000, 45_000),
        "AGENT": (65_000, 9_000),
    },
    "NEON": {"STUDENT": (20_000, 7_500), "SALARY": (80_000, 45_000), "PERSONAL": (60_000, 45_000)},
    "OHB": {"STUDENT": (15_000, 7_000), "SALARY": (60_000, 50_000), "PERSONAL": (60_000, 45_000)},
    "SKY": {"STUDENT": (15_000, 7_000), "SALARY": (60_000, 50_000), "PERSONAL": (85_000, 45_000)},
}
NEON_SEMESTER_STUDENT_MONTHLY = 60_000  # NB-C16 §1, until 31 January 2027, fees to a university
NEON_SEMESTER_UNTIL = date(2027, 1, 31)

WEIGHTS = {
    "THEFT_RECIPIENT": 0.30,
    "CHAIN_RECIPIENT": 0.25,
    "FAST_OUT": 0.35,
    "SPIKE": 0.25,
    "TYPE_MISMATCH": 0.15,
    "MANY_STRANGERS": 0.20,
    "CUT_KEPT": 0.15,
    "CASH_OUT": 0.30,
    "SIM_RECENT": 0.10,
    "SHARED_PHONE": 0.10,
    "NEW_ACCOUNT": 0.10,
    "PRIOR_DEALINGS": -0.50,
    "ESTABLISHED_BUSINESS": -0.30,
    "GOODS_MEMO": -0.20,
}
SUPPORT_ONLY = {"SIM_RECENT", "SHARED_PHONE", "NEW_ACCOUNT"}
# Signals that come only from the caller's claim, not from the account's own records. They keep
# their weight but never count as one of the two signals a MULE verdict needs, so a false claim
# alone cannot make an honest receiver a mule.
FROM_CLAIM_ONLY = {"THEFT_RECIPIENT"}
# Record signals that, on their own, justify freezing the certain part of an UNCLEAR account.
INDEPENDENT = {"FAST_OUT", "SPIKE", "MANY_STRANGERS", "CUT_KEPT", "CASH_OUT", "CHAIN_RECIPIENT"}
GOODS_WORDS = (
    "baki",
    "advance",
    "order",
    "delivery",
    "bill",
    "phone",
    "charger",
    "book",
    "medicine",
    "grocery",
    "rent",
    "fee",
    "tuition",
    "salary",
    "bazar",
)
FAST_OUT_MINUTES = 15


@dataclass
class MuleContext:
    """What the judge knows beyond the account itself."""

    now_city: datetime
    victim_paid_before: set[str] = field(default_factory=set)  # accounts the victim paid earlier
    theft_established: bool = False
    from_victim: bool = False  # the account received money straight from the victim
    upstream_mule: bool = False
    shared_phone_accounts: set[str] = field(default_factory=set)


@dataclass
class ScoreResult:
    verdict: str
    score: float
    signals: dict[str, dict]


def _month_key(value: datetime) -> str:
    return value.strftime("%Y-%m")


def _earlier_months(view: AccountView, now_city: datetime) -> list[dict]:
    current = _month_key(now_city)
    return [month for month in view.monthly if month.get("month") != current]


def _tonight(view: AccountView, now_city: datetime) -> list:
    start = now_city - timedelta(hours=12)
    return [tx for tx in view.transfers if tx.at >= start]


def mule_score(view: AccountView, node: NodeResult, context: MuleContext) -> ScoreResult:
    signals: dict[str, dict] = {}
    earlier = _earlier_months(view, context.now_city)
    tonight = _tonight(view, context.now_city)
    tainted_in = [tx for tx in view.transfers if tx.ref in node.entry_refs]
    tainted_total = sum(tx.amount for tx in tainted_in) or node.s_max
    known_senders = {
        tx.other
        for tx in view.transfers
        if tx.dir == "IN" and tx.at < (node.first_in_at or context.now_city) - timedelta(hours=12)
    }

    if context.from_victim and context.theft_established:
        signals["THEFT_RECIPIENT"] = {"from_victim": True}
    if context.upstream_mule:
        signals["CHAIN_RECIPIENT"] = {"from_mule": True}

    # FAST_OUT and forwarding to strangers.
    if node.first_in_at is not None and tainted_total > 0:
        window_end = node.first_in_at + timedelta(minutes=FAST_OUT_MINUTES)
        left_fast = sum(o.t_max for o in node.outflows if o.at <= window_end)
        left_fast += (
            node.cash_max
            if any(
                tx.other == CASH and node.first_in_at <= tx.at <= window_end
                for tx in view.transfers
            )
            else 0
        )
        if left_fast >= 0.5 * tainted_total:
            signals["FAST_OUT"] = {"left_within_minutes": FAST_OUT_MINUTES, "amount": left_fast}

    best_month_in = max((month.get("in", 0) for month in earlier), default=0)
    biggest_stolen = max((tx.amount for tx in tainted_in), default=node.s_max)
    if not earlier or biggest_stolen > 1.2 * best_month_in:
        signals["SPIKE"] = {"payment": biggest_stolen, "best_earlier_month": best_month_in}

    usual = USUAL_RANGES.get(view.bank, {}).get(view.type.upper())
    if usual:
        monthly_limit, largest_limit = usual
        if (
            view.bank == "NEON"
            and view.type.upper() == "STUDENT"
            and _city_date(context.now_city) <= NEON_SEMESTER_UNTIL
            and not any(o for o in node.outflows if o.to_account == CASH)
        ):
            monthly_limit = NEON_SEMESTER_STUDENT_MONTHLY
        this_month = next(
            (m for m in view.monthly if m.get("month") == _month_key(context.now_city)), {"in": 0}
        )
        if this_month.get("in", 0) > monthly_limit or biggest_stolen > largest_limit:
            signals["TYPE_MISMATCH"] = {
                "month_in": this_month.get("in", 0),
                "usual_month": monthly_limit,
                "usual_largest": largest_limit,
            }

    strangers = {
        tx.other
        for tx in tonight
        if tx.dir == "IN" and tx.other not in known_senders and (tx.dealt_before is not True)
    }
    is_agent = view.type.upper() == "AGENT"
    if len(strangers) >= 3 and not is_agent:
        signals["MANY_STRANGERS"] = {"count": len(strangers)}

    ins = [tx for tx in tonight if tx.dir == "IN"]
    for out in (tx for tx in tonight if tx.dir == "OUT"):
        for inc in ins:
            if timedelta(0) <= out.at - inc.at <= timedelta(minutes=30) and (
                0.90 <= out.amount / max(1, inc.amount) <= 0.99
            ):
                if not is_agent:
                    signals["CUT_KEPT"] = {"in": inc.amount, "out": out.amount}
                break

    if node.cash_max > 0:
        signals["CASH_OUT"] = {"amount": node.cash_max}
    if view.sim_changed:
        try:
            changed = datetime.fromisoformat(view.sim_changed)
            if timedelta(0) <= context.now_city - changed <= timedelta(hours=72):
                signals["SIM_RECENT"] = {"sim_changed": view.sim_changed}
        except ValueError:
            pass
    if view.account_id in context.shared_phone_accounts:
        signals["SHARED_PHONE"] = {}
    try:
        opened = date.fromisoformat(view.opened)
        if (_city_date(context.now_city) - opened).days < 90:
            signals["NEW_ACCOUNT"] = {"opened": view.opened}
    except ValueError:
        opened = None

    prior = view.account_id in context.victim_paid_before or any(
        tx.dealt_before is True for tx in tainted_in
    )
    if prior:
        signals["PRIOR_DEALINGS"] = {}
    months_both_ways = sum(1 for m in earlier if m.get("in", 0) > 0 and m.get("out", 0) > 0)
    established = (
        view.type.upper() in ("BUSINESS", "AGENT")
        and opened is not None
        and (_city_date(context.now_city) - opened).days > 365
        and months_both_ways >= 3
    )
    if established:
        signals["ESTABLISHED_BUSINESS"] = {"months_both_ways": months_both_ways}
    memos = [tx.memo.lower() for tx in tainted_in if tx.memo]
    earlier_memos = " ".join(tx.memo.lower() for tx in view.transfers if tx.memo)
    if any(word in memo for memo in memos for word in GOODS_WORDS) and any(
        word in earlier_memos for word in GOODS_WORDS
    ):
        signals["GOODS_MEMO"] = {}

    score = round(sum(WEIGHTS[name] for name in signals), 3)
    positives = sum(
        1
        for name in signals
        if WEIGHTS[name] > 0 and name not in SUPPORT_ONLY and name not in FROM_CLAIM_ONLY
    )
    forwarded = (
        any(
            o.to_account != CASH
            and o.to_account not in known_senders
            and node.first_in_at is not None
            and o.at <= node.first_in_at + timedelta(minutes=FAST_OUT_MINUTES)
            for o in node.outflows
        )
        and "FAST_OUT" in signals
    )

    if established and "SPIKE" not in signals and (is_agent or not forwarded):
        verdict = HONEST
    elif score >= 0.50 and positives >= 2:
        verdict = MULE
    elif score <= 0.10 or (prior and established):
        verdict = HONEST
    else:
        verdict = UNCLEAR
    if view.view == "LIMITED" and verdict == HONEST and not prior:
        verdict = UNCLEAR  # silence at an unconnected bank is not honesty
    return ScoreResult(verdict, score, signals)


@dataclass
class TheftInput:
    claims_theft: bool
    tricked: bool
    self_mistake: bool
    reporter_is_owner: bool
    first_time_payee: bool
    victim_payments_to_recipient_before: int
    goods_story: bool
    recipient_mule_signals: bool


def theft_score(item: TheftInput) -> tuple[int, dict[str, int]]:
    parts: dict[str, int] = {}
    if item.claims_theft or item.tricked:
        parts["claim"] = 3 if item.reporter_is_owner else 2
    if item.first_time_payee:
        parts["first_time_payee"] = 2
    if item.recipient_mule_signals:
        parts["recipient_mule_signals"] = 2
    if item.victim_payments_to_recipient_before >= 2:
        parts["regular_payee"] = -4
    if item.goods_story:
        parts["goods"] = -3
    if item.self_mistake and not item.tricked:
        parts["own_mistake"] = -2
    return sum(parts.values()), parts
