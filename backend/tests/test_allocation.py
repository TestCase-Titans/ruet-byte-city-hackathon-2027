"""Plan 6.5 and 6.6: the stolen amount is split so certain money is covered first."""

from app.cases.allocation import allocate


def node(bank: str, s_min: int, s_max: int, verdict: str = "MULE") -> dict:
    return {"bank": bank, "s_min": s_min, "s_max": s_max, "verdict": verdict, "moving": True}


def test_worked_example_freezes_neon_50000_and_doel_35000():
    nodes = {
        "BC-2207": node("BCB", 0, 3_983),
        "NB-4471": node("NEON", 46_017, 50_000),
        "DW-0090": node("DOEL", 31_017, 35_000),
    }
    assert allocate(nodes, 85_000, theft_established=True) == {
        "BC-2207": 0,
        "NB-4471": 50_000,
        "DW-0090": 35_000,
    }


def test_never_more_than_stolen_and_never_at_an_honest_account():
    nodes = {
        "A": node("NEON", 10_000, 60_000),
        "B": node("BCB", 0, 60_000),
        "SHOP": node("BCB", 5_000, 5_000, verdict="HONEST"),
    }
    result = allocate(nodes, 50_000, theft_established=True)
    assert "SHOP" not in result
    assert sum(result.values()) <= 50_000


def test_unclear_accounts_get_only_the_certain_money():
    nodes = {"U": node("NEON", 12_000, 40_000, verdict="UNCLEAR")}
    assert allocate(nodes, 40_000, theft_established=True) == {"U": 12_000}
