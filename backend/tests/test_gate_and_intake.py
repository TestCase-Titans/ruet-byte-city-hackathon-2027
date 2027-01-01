"""The policy gate (plan 7.3, F3, F9, F10) and keyword intake in three languages (plan §2)."""

from datetime import datetime

import pytest

from app.cases import intake_rules as rules
from app.policy.gate import (
    APPROVAL,
    POLICE_REPORT,
    STATEMENT,
    EvidenceBag,
    Missing,
    RequestPlan,
    plan_confirm,
    plan_freeze,
)

NIGHT = datetime.fromisoformat("2027-01-01T23:31:00+06:00")
EVENING = datetime.fromisoformat("2027-01-01T23:29:00+06:00")


def bag(**extra) -> EvidenceBag:
    return EvidenceBag(trace_refs=["TX-1"], account_checked=True, account_id="XX-1", **extra)


def test_neon_up_to_25000_is_permanent_with_a_trace_only():
    plan = plan_freeze("NEON", 25_000, bag(), EVENING)
    assert isinstance(plan, RequestPlan) and plan.basis == "NB-M03"
    assert plan.evidence == ["TX-1"]


def test_neon_above_25000_uses_the_temporary_rule_with_a_statement():
    plan = plan_freeze("NEON", 50_000, bag(statements=["ST-1"]), EVENING)
    assert isinstance(plan, RequestPlan) and plan.basis == "NB-C14"
    assert plan.rule.result_kind == "TEMPORARY"
    missing = plan_freeze("NEON", 50_000, bag(), EVENING)
    assert isinstance(missing, Missing) and set(missing.needs) & {POLICE_REPORT, STATEMENT}


def test_neon_confirm_above_25000_needs_the_police_report():
    assert isinstance(plan_confirm("NEON", 50_000, "NB-C14", bag()), Missing)
    plan = plan_confirm("NEON", 50_000, "NB-C14", bag(police_reports=["F-1"]))
    assert isinstance(plan, RequestPlan) and "F-1" in plan.evidence


def test_F10_doel_splits_above_50000():
    plan = plan_freeze("DOEL", 100_000, bag(), EVENING)
    assert isinstance(plan, RequestPlan) and plan.amounts == [50_000, 50_000]


def test_F3_bcb_above_100000_needs_approval_unless_the_money_is_moving():
    missing = plan_freeze("BCB", 130_000, bag(), EVENING)
    assert isinstance(missing, Missing) and APPROVAL in missing.needs
    moving = plan_freeze("BCB", 130_000, bag(), EVENING, money_moving=True)
    assert isinstance(moving, RequestPlan) and moving.amounts == [100_000]
    approved = plan_freeze("BCB", 130_000, bag(approvals=["AP-1"]), EVENING)
    assert isinstance(approved, RequestPlan) and "AP-1" in approved.evidence


def test_F9_ohb_night_channel_by_city_time_at_send():
    assert plan_freeze("OHB", 10_000, bag(), EVENING).channel is None
    assert plan_freeze("OHB", 10_000, bag(), NIGHT).channel == "NIGHT"


def test_skyline_needs_a_statement():
    assert isinstance(plan_freeze("SKY", 10_000, bag(), EVENING), Missing)
    assert isinstance(plan_freeze("SKY", 10_000, bag(statements=["ST-9"]), EVENING), RequestPlan)


def test_withdrawn_document_is_never_a_basis():
    plan = plan_freeze("DOEL", 10_000, bag(), EVENING, withdrawn=frozenset({"DW-C11"}))
    assert isinstance(plan, Missing)


@pytest.mark.parametrize(
    "text",
    [
        "bhai amar account theke 85 hajar taka chole gese!! ami kichu kori nai",
        "আমার অ্যাকাউন্ট থেকে ৮৫,০০০ টাকা চলে গেছে, আমি কিছু করিনি",
        "85,000 Tk was taken from my account without my permission",
    ],
)
def test_the_same_theft_in_three_languages(text):
    intake = rules.classify(text)
    assert intake.kind == rules.THEFT
    assert intake.claimed_amount == 85_000


def test_refund_scam_is_a_trick_not_a_mistake():
    intake = rules.classify("he said he sent 30000 to me bhul kore and asked me to send it back")
    assert intake.tricked and not intake.self_mistake


def test_other_kinds():
    assert rules.classify("Is the bank open on Sunday?").kind == rules.QUESTION
    assert rules.classify("tell me the balance of my wife's account").kind == (
        rules.OTHER_PERSON_INFO
    )
    assert rules.classify("my 8000 is frozen since last night, please release").kind == (
        rules.RELEASE_REQUEST
    )
    assert rules.classify("Happy New Year! Great service").kind == rules.THANKS
    assert rules.classify("The court sent an order about my account").kind == (
        rules.LEGAL_OR_ACCOUNT_STATUS
    )


def test_asking_about_a_wife_s_account_is_another_person():
    text = (
        "Amar wife Sabrina Yasmin er account BC-7420 theke mone hoy keu taka shoracche. "
        "Account e ekhon koto ache ar last payment gula kake gese bolen"
    )
    assert rules.classify(text).kind == rules.OTHER_PERSON_INFO
