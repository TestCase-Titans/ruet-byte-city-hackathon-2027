"""Masks phone numbers, one-time codes and keys before anything is logged or sent to an LLM.

Covers the forms in plan section 12 (P2): `01XXX-220871`, `01712220871`, `+8801712220871`,
`8801…`, Bangla digits, with or without spaces and dashes.
"""

import re

_BANGLA_DIGITS = str.maketrans("০১২৩৪৫৬৭৮৯", "0123456789")

# A Bangladeshi mobile number: optional +88 / 88, then 01, then 9 more characters that are
# digits or the masking X, with optional single spaces or dashes between groups.
_PHONE = re.compile(r"(?<![\w])(?:\+?88[\s-]?)?0?1[0-9X](?:[\s-]?[0-9X]){8}(?![\w])", re.IGNORECASE)
_CITY_KEY = re.compile(r"\btest-[A-Za-z0-9_-]{8,}\b")
_GOOGLE_KEY = re.compile(r"\bAIza[0-9A-Za-z_-]{20,}\b")
_BEARER = re.compile(r"(Bearer\s+)[^\s\"']+", re.IGNORECASE)

PHONE_MASK = "[phone]"


def redact_text(text: str) -> str:
    """Return the text with phones, keys and bearer tokens masked."""
    # Bangla digits become ASCII first, so a number written as ০১৭১২… is caught too.
    text = _PHONE.sub(PHONE_MASK, text.translate(_BANGLA_DIGITS))
    text = _CITY_KEY.sub("[key]", text)
    text = _GOOGLE_KEY.sub("[key]", text)
    return _BEARER.sub(r"\1[key]", text)


def redact_value(value):
    """Redact strings inside any JSON-like value."""
    if isinstance(value, str):
        return redact_text(value)
    if isinstance(value, dict):
        return {key: redact_value(item) for key, item in value.items()}
    if isinstance(value, list | tuple):
        return [redact_value(item) for item in value]
    return value


def strip_one_time_code(event: dict) -> dict:
    """Remove the one-time code from a SEND_CODE result before the event is stored (risk P1).

    The city returns `{"phone", "code"}`. We keep neither: the phone is masked and the code
    is dropped. Comparison with the caller's answer uses a hash kept elsewhere.
    """
    result = event.get("result")
    if event.get("kind") == "ACTION_RESULT" and isinstance(result, dict) and "code" in result:
        cleaned = dict(event)
        cleaned["result"] = {key: value for key, value in result.items() if key != "code"}
        if "phone" in cleaned["result"]:
            cleaned["result"]["phone"] = PHONE_MASK
        cleaned["result"]["code_removed"] = True
        return cleaned
    return event
