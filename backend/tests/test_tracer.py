"""Plan 6.3 and 6.6: the tracer's bounds, on the worked example and on random chains."""

import random
from datetime import datetime, timedelta

from app.tracing.model import CASH, AccountView, Tx
from app.tracing.tracer import Inflow, compute_node, trace

T0 = datetime.fromisoformat("2027-01-01T23:00:00+06:00")


def at(minute: int) -> datetime:
    return T0 + timedelta(minutes=minute)


def view(account: str, balance: int, transfers: list[Tx]) -> AccountView:
    return AccountView(
        account_id=account,
        bank="BCB",
        view="FULL",
        type="PERSONAL",
        opened="2020-01-01",
        monthly=[],
        transfers=transfers,
        balance=balance,
    )


async def test_worked_example_from_plan_6_6():
    mule = view(
        "BC-2207",
        3_983,
        [
            Tx("TX-IN", at(1), "IN", 85_000, "BC-1029", "BCB"),
            Tx("TX-N", at(4), "OUT", 50_000, "NB-4471", "NEON"),
            Tx("TX-D", at(5), "OUT", 35_000, "DW-0090", "DOEL"),
        ],
    )
    node = compute_node(mule, {"TX-IN": Inflow("TX-IN", at(1), 85_000, 85_000, 85_000)}, hop=1)
    assert (node.s_min, node.s_max) == (0, 3_983)
    bounds = {o.to_account: (o.t_min, o.t_max) for o in node.outflows}
    assert bounds == {"NB-4471": (46_017, 50_000), "DW-0090": (31_017, 35_000)}


async def test_cash_out_is_counted_as_lost_and_not_traced():
    mule = view(
        "BC-1",
        0,
        [
            Tx("TX-IN", at(1), "IN", 20_000, "BC-9", "BCB"),
            Tx("TX-C", at(10), "OUT", 20_000, CASH, None),
        ],
    )
    node = compute_node(mule, {"TX-IN": Inflow("TX-IN", at(1), 20_000, 20_000, 20_000)}, hop=1)
    assert (node.cash_min, node.cash_max) == (20_000, 20_000)
    assert node.outflows == [] and node.s_max == 0


async def test_T_random_chains_keep_the_bounds_consistent():
    rng = random.Random(7)
    for _ in range(500):
        stolen = rng.randrange(5_000, 150_000)
        accounts: dict[str, AccountView] = {}
        # Build a random chain: each hop keeps some own money, forwards parts, may cash out.
        frontier = [("A-0", stolen, "TX-S")]
        hop_count = rng.randrange(1, 5)
        for hop in range(hop_count):
            next_frontier = []
            for account, amount, ref_in in frontier:
                own = rng.randrange(0, 20_000)
                minute = hop * 5 + 1
                txs = [Tx(ref_in, at(minute), "IN", amount, "X", "BCB")]
                remaining = amount + own
                for part in range(rng.randrange(0, 3)):
                    out = rng.randrange(0, remaining + 1)
                    if out == 0:
                        continue
                    target = CASH if rng.random() < 0.2 else f"A-{hop + 1}-{account}-{part}"
                    ref = f"TX-{account}-{part}"
                    txs.append(Tx(ref, at(minute + part + 1), "OUT", out, target, "BCB"))
                    remaining -= out
                    if target != CASH:
                        next_frontier.append((target, out, ref))
                accounts[account] = view(account, remaining, txs)
            frontier = next_frontier
        for account, amount, ref_in in frontier:
            accounts.setdefault(
                account, view(account, amount, [Tx(ref_in, at(30), "IN", amount, "X", "BCB")])
            )

        async def fetch(account_id, accounts=accounts):
            return accounts.get(account_id)

        async def judge(_view, _node):
            return "UNCLEAR"

        seed = Inflow("TX-S", at(1), stolen, stolen, stolen)
        result = await trace([("A-0", seed)], fetch, judge, max_hops=6)
        total_min = sum(node.s_min for node in result.nodes.values())
        total_max = sum(node.s_max for node in result.nodes.values())
        for node in result.nodes.values():
            balance = accounts[node.account_id].balance
            assert 0 <= node.s_min <= node.s_max <= max(balance, node.s_min)
        assert total_min + result.cash_min <= stolen
        assert total_max + result.cash_max >= stolen - 1
