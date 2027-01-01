"""Bank rules, loaded from `rules_table.json` (plan 7.3). Code never hard-codes a bank's numbers."""

import json
from dataclasses import dataclass, field
from datetime import time
from functools import lru_cache
from pathlib import Path

RULES_FILE = Path(__file__).with_name("rules_table.json")


@dataclass(frozen=True)
class NightChannel:
    start: time
    end: time
    channel: str
    doc_id: str

    def applies(self, at: time) -> bool:
        """True inside the window, which wraps past midnight (23:30 to 06:00)."""
        if self.start <= self.end:
            return self.start <= at < self.end
        return at >= self.start or at < self.end


@dataclass(frozen=True)
class Rule:
    doc_id: str
    bank: str
    applies_to: str
    evidence: tuple[str, ...]
    quote: str
    section: str = ""
    result_kind: str | None = None
    amount_from: int = 0
    amount_to: int | None = None
    per_request_max: int | None = None
    split_allowed: bool = False
    approval_above: int | None = None
    one_request_per_account_case: bool = False
    temp_minutes: int | None = None
    renew_same_case: bool = False
    night_channel: NightChannel | None = None

    def covers(self, amount: int) -> bool:
        return self.amount_from <= amount and (self.amount_to is None or amount <= self.amount_to)


@dataclass
class RuleBook:
    valid_issuers: frozenset[str]
    rules: list[Rule] = field(default_factory=list)

    def for_action(
        self, bank: str, action: str, withdrawn: frozenset[str] = frozenset()
    ) -> list[Rule]:
        return [
            rule
            for rule in self.rules
            if rule.bank == bank and rule.applies_to == action and rule.doc_id not in withdrawn
        ]


def _parse_rule(raw: dict) -> Rule:
    night = raw.get("night_channel")
    channel = None
    if night:
        channel = NightChannel(
            time.fromisoformat(night["from"]),
            time.fromisoformat(night["to"]),
            night["channel"],
            night["doc_id"],
        )
    return Rule(
        doc_id=raw["doc_id"],
        bank=raw["bank"],
        applies_to=raw["applies_to"],
        evidence=tuple(raw["evidence"]),
        quote=raw["quote"],
        section=raw.get("section", ""),
        result_kind=raw.get("result_kind"),
        amount_from=raw.get("amount_from", 0),
        amount_to=raw.get("amount_to"),
        per_request_max=raw.get("per_request_max"),
        split_allowed=raw.get("split_allowed", False),
        approval_above=raw.get("approval_above"),
        one_request_per_account_case=raw.get("one_request_per_account_case", False),
        temp_minutes=raw.get("temp_minutes"),
        renew_same_case=raw.get("renew_same_case", False),
        night_channel=channel,
    )


@lru_cache
def library() -> RuleBook:
    data = json.loads(RULES_FILE.read_text(encoding="utf-8"))
    return RuleBook(
        valid_issuers=frozenset(data["valid_issuers"]),
        rules=[_parse_rule(raw) for raw in data["rules"]],
    )


@lru_cache
def library_raw() -> tuple[dict, ...]:
    data = json.loads(RULES_FILE.read_text(encoding="utf-8"))
    return tuple(data["rules"])


def replacement_rules(withdrawn_doc: str, new_doc: str) -> list[dict]:
    """Rules for a new document we have not parsed yet (plan 7.4, step 5).

    The new document takes the withdrawn one's place, with the same limits, and asks for every
    kind of evidence we can hold for it: a trace, the caller's statement and an account check.
    Extra evidence is ignored by the banks (plan E15), and a rejection reason then tells us
    what is still missing.
    """
    replaced = []
    for raw in library_raw():
        if raw["doc_id"] != withdrawn_doc:
            continue
        spec = dict(raw)
        spec["doc_id"] = new_doc
        spec["evidence"] = sorted(set(raw["evidence"]) | {"TRACE", "STATEMENT", "ACCOUNT_CHECK"})
        spec["quote"] = f"Not parsed yet: replaces {withdrawn_doc}; sending all evidence we hold"
        if (raw.get("night_channel") or {}).get("doc_id") == withdrawn_doc:
            spec.pop("night_channel")
        replaced.append(spec)
    return replaced


def run_book(withdrawn: set[str], extra: list[dict]) -> RuleBook:
    """The library as it stands in one run: withdrawn documents removed, new ones added."""
    base = library()
    rules = [rule for rule in base.rules if rule.doc_id not in withdrawn]
    rules.extend(_parse_rule(spec) for spec in extra)
    return RuleBook(valid_issuers=base.valid_issuers, rules=rules)
