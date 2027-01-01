"""Shared vocabulary: event kinds, states and outcomes. Owned by P1 (plan R2).

The frontend mirrors the portal payloads in `frontend/src/api/types.ts`.
"""

from enum import StrEnum


class EventKind(StrEnum):
    CONNECTION_CHECK = "CONNECTION_CHECK"
    BANK_JOINED = "BANK_JOINED"
    RUN_STARTED = "RUN_STARTED"
    MESSAGE = "MESSAGE"
    ACTION_RESULT = "ACTION_RESULT"
    CALLER_UPDATE = "CALLER_UPDATE"
    TRANSFER_SEEN = "TRANSFER_SEEN"
    FREEZE_LAPSED = "FREEZE_LAPSED"
    RULE_CHANGE = "RULE_CHANGE"
    RUN_ENDED = "RUN_ENDED"


class RunState(StrEnum):
    OPEN = "OPEN"
    ENDED = "ENDED"
    SUPERSEDED = "SUPERSEDED"


class ActionState(StrEnum):
    """Plan R4. Every call that changes the city is an action row first."""

    PLANNED = "PLANNED"
    RESERVED = "RESERVED"
    SENDING = "SENDING"
    SENT = "SENT"
    RETRY_WAIT = "RETRY_WAIT"
    UNCERTAIN = "UNCERTAIN"
    ADOPTED = "ADOPTED"
    DONE = "DONE"
    FAILED = "FAILED"


class FreezeState(StrEnum):
    REQUESTED = "REQUESTED"
    UNCERTAIN = "UNCERTAIN"
    REJECTED = "REJECTED"
    ACTIVE_TEMP = "ACTIVE_TEMP"
    CONFIRMING = "CONFIRMING"
    ACTIVE_PERM = "ACTIVE_PERM"
    UNDER_REVIEW = "UNDER_REVIEW"
    LAPSED = "LAPSED"
    RELEASED = "RELEASED"


# Ledger rows in these states count against the per-theft and per-account caps (plan 6.5).
HELD_STATES = frozenset(
    {
        "RESERVED",
        FreezeState.REQUESTED,
        FreezeState.UNCERTAIN,
        FreezeState.ACTIVE_TEMP,
        FreezeState.CONFIRMING,
        FreezeState.ACTIVE_PERM,
        FreezeState.UNDER_REVIEW,
    }
)


class Outcome(StrEnum):
    RECOVERED = "RECOVERED"
    PARTIAL = "PARTIAL"
    LOST = "LOST"
    REJECTED = "REJECTED"
    DUPLICATE = "DUPLICATE"
    RELEASED = "RELEASED"
    RELEASE_REFUSED = "RELEASE_REFUSED"


BANKS = ("BCB", "DOEL", "NEON", "OHB", "SKY")
ACCOUNT_PREFIX_TO_BANK = {"BC-": "BCB", "DW-": "DOEL", "NB-": "NEON", "OH-": "OHB", "SK-": "SKY"}


def bank_of_account(account_id: str) -> str | None:
    """The bank an account belongs to, from its id prefix (rulebook §5)."""
    for prefix, bank in ACCOUNT_PREFIX_TO_BANK.items():
        if account_id.startswith(prefix):
            return bank
    return None
