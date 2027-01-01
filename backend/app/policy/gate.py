"""The policy gate: turns "freeze X at account A" into requests a bank will accept (plan 7.3).

It chooses the document that allows the action for this bank, amount and city time, checks
that we hold every kind of evidence that document asks for, splits where the bank wants
separate requests, and sets the night channel. If evidence is missing, it says which.
"""

from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone

from app.policy.rules import Rule, RuleBook, library

TRACE = "TRACE"
ACCOUNT_CHECK = "ACCOUNT_CHECK"
STATEMENT = "STATEMENT"
POLICE_REPORT = "POLICE_REPORT"
APPROVAL = "APPROVAL"


@dataclass
class EvidenceBag:
    """Evidence ids we hold for one account in one case (API reference §6)."""

    trace_refs: list[str] = field(default_factory=list)  # TX- that brought money into the account
    account_checked: bool = False
    account_id: str = ""
    statements: list[str] = field(default_factory=list)  # ST- ids of this case's callers
    police_reports: list[str] = field(default_factory=list)  # F- ids of this case's callers
    approvals: list[str] = field(default_factory=list)  # AP- ids for this account

    def ids_for(self, kind: str) -> list[str]:
        if kind == TRACE:
            return self.trace_refs
        if kind == ACCOUNT_CHECK:
            return [self.account_id] if self.account_checked and self.account_id else []
        if kind == STATEMENT:
            return self.statements[:1]
        if kind == POLICE_REPORT:
            return self.police_reports[:1]
        if kind == APPROVAL:
            return self.approvals[:1]
        return []


@dataclass
class RequestPlan:
    rule: Rule
    amounts: list[int]
    evidence: list[str]
    channel: str | None

    @property
    def basis(self) -> str:
        return self.rule.doc_id


@dataclass
class Missing:
    needs: list[str]
    rule: Rule | None = None


# Byte City times are +06:00. The database hands times back in UTC, so a window like the OHB
# night desk (23:30-06:00) must be checked on the city's own clock, never the raw value.
CITY_TZ = timezone(timedelta(hours=6))


def city_local(at_city: datetime) -> datetime:
    return at_city.astimezone(CITY_TZ) if at_city.tzinfo else at_city


def _channel(rule: Rule, at_city: datetime) -> str | None:
    local = city_local(at_city).time()
    if rule.night_channel and rule.night_channel.applies(local):
        return rule.night_channel.channel
    return None


def _split(amount: int, rule: Rule) -> list[int]:
    if rule.per_request_max and amount > rule.per_request_max:
        if not rule.split_allowed:
            return [rule.per_request_max]
        parts, left = [], amount
        while left > 0:
            part = min(rule.per_request_max, left)
            parts.append(part)
            left -= part
        return parts
    return [amount]


def _evidence(rule: Rule, bag: EvidenceBag, needs: list[str]) -> list[str]:
    evidence: list[str] = []
    for kind in rule.evidence:
        ids = bag.ids_for(kind)
        if not ids:
            needs.append(kind)
        evidence.extend(ids)
    return evidence


def plan_freeze(
    bank: str,
    amount: int,
    bag: EvidenceBag,
    at_city: datetime,
    *,
    money_moving: bool = False,
    withdrawn: frozenset[str] = frozenset(),
    book: RuleBook | None = None,
) -> RequestPlan | Missing:
    """Choose the basis and evidence for a freeze of `amount` at one account."""
    book = book or library()
    candidates = [
        rule for rule in book.for_action(bank, "REQUEST_FREEZE", withdrawn) if rule.covers(amount)
    ]
    # Prefer a permanent freeze we can send now, then a temporary one, then ask for evidence.
    candidates.sort(key=lambda rule: 0 if rule.result_kind == "PERMANENT" else 1)
    first_missing: Missing | None = None
    for rule in candidates:
        needs: list[str] = []
        evidence = _evidence(rule, bag, needs)
        request_amount = amount
        if rule.approval_above and amount > rule.approval_above:
            approval = bag.ids_for(APPROVAL)
            if approval:
                evidence.extend(approval)
            elif money_moving:
                request_amount = rule.approval_above  # freeze what the desk may freeze now (F3)
            else:
                needs.append(APPROVAL)
        if needs:
            first_missing = first_missing or Missing(needs, rule)
            continue
        return RequestPlan(rule, _split(request_amount, rule), evidence, _channel(rule, at_city))
    return first_missing or Missing([], None)


def plan_confirm(
    bank: str,
    amount: int,
    basis: str,
    bag: EvidenceBag,
    *,
    withdrawn: frozenset[str] = frozenset(),
    book: RuleBook | None = None,
) -> RequestPlan | Missing:
    """Evidence for confirming a temporary freeze; the basis stays the document it used."""
    book = book or library()
    candidates = [
        rule for rule in book.for_action(bank, "CONFIRM_FREEZE", withdrawn) if rule.covers(amount)
    ]
    same_doc = [rule for rule in candidates if rule.doc_id == basis] or candidates
    first_missing: Missing | None = None
    for rule in same_doc:
        needs: list[str] = []
        evidence = _evidence(rule, bag, needs)
        if needs:
            first_missing = first_missing or Missing(needs, rule)
            continue
        return RequestPlan(rule, [amount], evidence, None)
    return first_missing or Missing([], None)
