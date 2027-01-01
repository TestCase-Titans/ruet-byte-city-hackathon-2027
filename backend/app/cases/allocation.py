"""How much to ask for at each account (plan 6.5, worked example 6.6)."""

from app.tracing.scores import HONEST, INDEPENDENT, MULE, UNCLEAR


def bank_order(bank: str) -> int:
    return 0 if bank == "DOEL" else 1  # money leaves wallets first (CN-03 §1.3)


def wanted_amount(info: dict, theft_established: bool) -> int:
    verdict = info.get("verdict")
    if verdict == MULE:
        return int(info["s_max"])
    # An UNCLEAR account is frozen only for its certain part, and only when the money is moving
    # or its own records show a signal beyond the caller's claim.
    if verdict == UNCLEAR and (info.get("moving") or INDEPENDENT & set(info.get("signals", []))):
        return int(info["s_min"])
    return 0


def allocate(nodes: dict[str, dict], stolen: int, theft_established: bool) -> dict[str, int]:
    """Split the stolen amount over the accounts (plan 6.5, worked example 6.6).

    Every account first gets the money that must be stolen (`s_min`). What is left of the
    stolen amount then goes, up to each account's upper bound, to wallets first (they cash out
    sooner, CN-03 §1.3) and then to the accounts where more of the money is certainly stolen.
    So an account whose upper bound may be the holder's own money comes last.
    """
    upper = {
        account: wanted_amount(info, theft_established)
        for account, info in nodes.items()
        if info["verdict"] != HONEST
    }
    allocation = {
        account: min(int(nodes[account]["s_min"]), limit) for account, limit in upper.items()
    }
    budget = max(0, stolen - sum(allocation.values()))
    priority = sorted(
        upper, key=lambda account: (bank_order(nodes[account]["bank"]), -nodes[account]["s_min"])
    )
    for account in priority:
        extra = min(upper[account] - allocation[account], budget)
        if extra > 0:
            allocation[account] += extra
            budget -= extra
    return allocation
