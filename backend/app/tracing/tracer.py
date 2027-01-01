"""Follow stolen money hop by hop with lower and upper bounds (plan 6.3).

For every account we keep `s_min` and `s_max`: the least and the most stolen money it can hold.
For one outgoing payment `out`, with balance `B` just before it:

    stolen in the payment:  t_min = max(0, out - (B - s_min))     t_max = min(out, s_max)
    left in the account:    s_min = max(0, s_min - out)           s_max = min(s_max, B - out)

This is the lowest-intermediate-balance idea: a claim never exceeds the lowest balance since
the money arrived. The tracer stops at cash, at accounts judged honest, at unconnected banks
(whose records hide where money goes next) and after `max_hops`.
"""

from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from datetime import datetime

from app.tracing.model import CASH, AccountView, NodeResult, Outflow

HONEST = "HONEST"
MAX_RECOMPUTES_PER_ACCOUNT = 6


@dataclass(frozen=True)
class Inflow:
    ref: str
    at: datetime
    amount: int
    t_min: int
    t_max: int


@dataclass
class TraceResult:
    nodes: dict[str, NodeResult] = field(default_factory=dict)
    cash_min: int = 0
    cash_max: int = 0


Fetch = Callable[[str], Awaitable[AccountView | None]]
Judge = Callable[[AccountView, NodeResult], Awaitable[str]]


def balances_before(view: AccountView) -> list[int | None]:
    """Balance just before each transfer (oldest first), walking back from today's balance."""
    if view.balance is None:
        return [None] * len(view.transfers)
    result: list[int | None] = [None] * len(view.transfers)
    running = view.balance
    for index in range(len(view.transfers) - 1, -1, -1):
        tx = view.transfers[index]
        running = running - tx.amount if tx.dir == "IN" else running + tx.amount
        result[index] = running
    return result


def compute_node(view: AccountView, inflows: dict[str, Inflow], hop: int) -> NodeResult:
    """Bounds for one account, given the stolen inflows we know of. Pure; no lookups."""
    node = NodeResult(account_id=view.account_id, bank=view.bank, hop=hop, view=view.view)
    before = balances_before(view)
    seen_refs = {tx.ref for tx in view.transfers}
    # A stolen inflow missing from the account's list (outside its window) still counts.
    pending = [inflow for inflow in inflows.values() if inflow.ref not in seen_refs]
    s_min = s_max = 0

    def absorb(inflow: Inflow) -> None:
        nonlocal s_min, s_max
        s_min += inflow.t_min
        s_max += inflow.t_max
        node.entry_refs.append(inflow.ref)
        if node.first_in_at is None or inflow.at < node.first_in_at:
            node.first_in_at = inflow.at

    for inflow in sorted(pending, key=lambda item: item.at):
        absorb(inflow)
    for index, tx in enumerate(view.transfers):
        if tx.dir == "IN":
            if tx.ref in inflows:
                absorb(inflows[tx.ref])
            continue
        if s_max <= 0:
            continue
        balance = before[index]
        if balance is None:  # unconnected bank: no balance, no counterparty
            t_min, t_max = 0, min(tx.amount, s_max)
            s_min = 0 if tx.amount >= s_max else max(0, s_min - tx.amount)
        else:
            t_min = max(0, tx.amount - (balance - s_min))
            t_max = min(tx.amount, s_max)
            s_min = max(0, s_min - tx.amount)
            s_max = max(0, min(s_max, balance - tx.amount))
        if tx.other == CASH:
            node.cash_min += t_min
            node.cash_max += t_max
        elif tx.other and view.view == "FULL" and t_max > 0:
            node.outflows.append(
                Outflow(tx.other, tx.other_bank, tx.ref, tx.at, tx.amount, t_min, t_max)
            )
    node.s_min, node.s_max = s_min, max(s_min, s_max)
    return node


async def trace(
    seeds: list[tuple[str, Inflow]], fetch: Fetch, judge: Judge, *, max_hops: int = 5
) -> TraceResult:
    """Trace from the seed transfers (recipient, stolen inflow) until nothing new is found."""
    inflows: dict[str, dict[str, Inflow]] = {}
    hops: dict[str, int] = {}
    for account, inflow in seeds:
        inflows.setdefault(account, {})[inflow.ref] = inflow
        hops[account] = 1
    result = TraceResult()
    views: dict[str, AccountView | None] = {}
    recomputes: dict[str, int] = {}
    queue = [account for account, _ in seeds]

    while queue:
        account = queue.pop(0)
        recomputes[account] = recomputes.get(account, 0) + 1
        if recomputes[account] > MAX_RECOMPUTES_PER_ACCOUNT:
            continue
        if account not in views:
            views[account] = await fetch(account)
        view = views[account]
        if view is None:
            continue
        node = compute_node(view, inflows[account], hops[account])
        node.verdict = await judge(view, node)
        result.nodes[account] = node
        if node.verdict == HONEST or node.hop >= max_hops or view.view != "FULL":
            continue
        for outflow in node.outflows:
            child = inflows.setdefault(outflow.to_account, {})
            new = Inflow(outflow.ref, outflow.at, outflow.amount, outflow.t_min, outflow.t_max)
            if child.get(outflow.ref) != new:
                child[outflow.ref] = new
                hops[outflow.to_account] = min(hops.get(outflow.to_account, 99), node.hop + 1)
                if outflow.to_account not in queue:
                    queue.append(outflow.to_account)

    result.cash_min = sum(node.cash_min for node in result.nodes.values())
    result.cash_max = sum(node.cash_max for node in result.nodes.values())
    return result
