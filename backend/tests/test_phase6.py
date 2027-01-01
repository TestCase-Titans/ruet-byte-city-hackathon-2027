"""Optional tasks: linked cases and officer corrections (plan §12 OPT rows, plan §8 rule 8)."""

import uuid

from sqlalchemy import select

from app.cases.corrections import (
    IS_A_MULE,
    NOT_A_MULE,
    KnownCorrection,
    corrected_verdict,
    find_similar,
    load_corrections,
)
from app.cases.intake_rules import classify
from app.db import session_scope
from app.models import Case, Run, Step, Taint, Theft
from app.portal.views import linked_cases
from app.tracing.scores import HONEST, MULE, UNCLEAR
from tests.test_portal import login, make_user, new_client  # noqa: F401  (fixture)


def known(says: str, signals: set[str], bank: str = "NEON", kind: str = "STUDENT"):
    return KnownCorrection(
        correction_uid=str(uuid.uuid4()),
        city_case_id="K-1",
        officer_bank=bank,
        account_bank=bank,
        account_type=kind,
        signals=frozenset(signals),
        says=says,
    )


def test_a_correction_matches_only_a_similar_account_of_the_same_bank_and_type():
    item = known(NOT_A_MULE, {"SPIKE", "TYPE_MISMATCH", "NEW_ACCOUNT", "SIM_RECENT"})
    assert find_similar([item], "NEON", "student", {"SPIKE", "TYPE_MISMATCH", "NEW_ACCOUNT"})
    assert (
        find_similar([item], "DOEL", "STUDENT", {"SPIKE", "TYPE_MISMATCH", "NEW_ACCOUNT"}) is None
    )
    assert find_similar([item], "NEON", "SALARY", {"SPIKE", "TYPE_MISMATCH"}) is None
    assert find_similar([item], "NEON", "STUDENT", {"FAST_OUT", "CASH_OUT"}) is None


def test_a_correction_changes_only_an_unclear_verdict():
    honest = known(NOT_A_MULE, {"SPIKE"})
    mule = known(IS_A_MULE, {"SPIKE"})
    assert corrected_verdict(UNCLEAR, honest) == HONEST
    assert corrected_verdict(UNCLEAR, mule) == MULE
    assert corrected_verdict(MULE, honest) == MULE  # a clear verdict is never overridden
    assert corrected_verdict(HONEST, mule) == HONEST
    assert corrected_verdict(UNCLEAR, None) == UNCLEAR


async def _case_with_taint(
    run_uid: uuid.UUID, city_case_id: str, accounts: dict[str, tuple[str, int]], engine: dict
) -> uuid.UUID:
    async with session_scope() as session:
        banks = sorted({"BCB", *(bank for bank, _ in accounts.values())})
        case = Case(
            run_uid=run_uid,
            city_case_id=city_case_id,
            kind="THEFT",
            state="OPEN",
            banks_involved=banks,
            victim_bank="BCB",
            engine=engine,
        )
        session.add(case)
        await session.flush()
        theft = Theft(run_uid=run_uid, case_uid=case.case_uid, stolen=20_000, seed_refs=[])
        session.add(theft)
        await session.flush()
        for account_id, (bank, s_max) in accounts.items():
            session.add(
                Taint(
                    theft_uid=theft.theft_uid,
                    account_id=account_id,
                    bank=bank,
                    s_min=0,
                    s_max=s_max,
                    entry_refs=[],
                )
            )
        return case.case_uid


async def _run() -> uuid.UUID:
    async with session_scope() as session:
        run = Run(source_id="primary", city_run_id="R-9", state="OPEN", contiguous_n=0)
        session.add(run)
        await session.flush()
        return run.run_uid


async def test_two_victims_paying_one_mule_show_each_other_as_linked():
    run_uid = await _run()
    first = await _case_with_taint(
        run_uid, "K-1", {"NB-1": ("NEON", 20_000), "DW-9": ("DOEL", 5_000)}, {}
    )
    second = await _case_with_taint(run_uid, "K-2", {"NB-1": ("NEON", 15_000)}, {})
    other = await _case_with_taint(run_uid, "K-3", {"OH-4": ("OHB", 9_000)}, {})
    async with session_scope() as session:
        links = await linked_cases(session, await session.get(Case, first))
        assert [(row["city_case_id"], row["shared_accounts"]) for row in links] == [
            ("K-2", ["NB-1"])
        ]
        assert [
            row["city_case_id"]
            for row in await linked_cases(session, await session.get(Case, second))
        ] == ["K-1"]
        assert await linked_cases(session, await session.get(Case, other)) == []
        # An officer of a bank that holds none of the shared accounts sees no link.
        assert await linked_cases(session, await session.get(Case, first), "DOEL") == []


async def test_an_officer_correction_is_recorded_and_checked(new_client):  # noqa: F811
    run_uid = await _run()
    engine = {
        "nodes": {
            "NB-1": {
                "bank": "NEON",
                "type": "STUDENT",
                "verdict": UNCLEAR,
                "score": 0.35,
                "signals": ["SPIKE", "TYPE_MISMATCH"],
                "s_min": 0,
                "s_max": 20_000,
            },
            "NB-2": {
                "bank": "NEON",
                "type": "SALARY",
                "verdict": HONEST,
                "score": 0.0,
                "s_min": 0,
                "s_max": 0,
            },
        }
    }
    case_uid = await _case_with_taint(run_uid, "K-1", {"NB-1": ("NEON", 20_000)}, engine)
    await make_user("neon@example.com", "OFFICER", "NEON")
    await make_user("ohb@example.com", "OFFICER", "OHB")
    async with new_client() as neon, new_client() as ohb:
        await login(neon, "neon@example.com")
        await login(ohb, "ohb@example.com")
        body = {"account_id": "NB-1", "says": NOT_A_MULE, "reason": "Known tuition payer"}
        assert (await ohb.post(f"/api/cases/{case_uid}/corrections", json=body)).status_code == 404
        assert (await neon.post(f"/api/cases/{case_uid}/corrections", json=body)).status_code == 201
        same = {"account_id": "NB-2", "says": NOT_A_MULE, "reason": "Already honest"}
        assert (await neon.post(f"/api/cases/{case_uid}/corrections", json=same)).status_code == 400
        detail = (await neon.get(f"/api/cases/{case_uid}")).json()
        assert detail["corrections"][0]["says"] == NOT_A_MULE
    async with session_scope() as session:
        steps = list(await session.scalars(select(Step).where(Step.case_uid == case_uid)))
        assert any(step.type == "CORRECTION" and "NB-1" in step.summary for step in steps)
        stored = await load_corrections(session)
        assert stored[0].account_type == "STUDENT"
        assert stored[0].signals == frozenset({"SPIKE", "TYPE_MISMATCH"})


def test_a_keyword_inside_another_word_does_not_count():
    """ "bour" (wife) inside "Harbour" once sent a branch question to the privacy reply."""
    intake = classify("Harbour Road er branch ta ki shore gese? notun thikana ta diben?")
    assert intake.kind == "QUESTION"
    assert intake.language == "banglish"
    assert classify("Amar ammur account theke taka churi hoise, 85000").kind == "THEFT"


def test_a_holder_who_cannot_withdraw_is_a_release_request():
    assert classify("amar wallet theke taka tulte parchi na, taka lagbe ekhoni").kind == (
        "RELEASE_REQUEST"
    )
    assert classify("I cannot withdraw my salary, please help").kind == "RELEASE_REQUEST"


def test_a_claim_alone_never_makes_an_unclear_receiver_frozen():
    """A false claim: the receiver's own records show nothing, so nothing is asked for."""
    from app.cases.allocation import wanted_amount

    quiet = {"verdict": UNCLEAR, "s_min": 5_000, "s_max": 8_000, "moving": False}
    assert wanted_amount({**quiet, "signals": ["THEFT_RECIPIENT"]}, True) == 0
    assert wanted_amount({**quiet, "signals": ["THEFT_RECIPIENT", "SPIKE"]}, True) == 5_000
    assert wanted_amount({**quiet, "moving": True, "signals": []}, False) == 5_000
