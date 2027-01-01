"""Risk P1 and P2: phones, keys and one-time codes never reach logs or stored events."""

import pytest

from app.guard.redact import PHONE_MASK, redact_text, strip_one_time_code


@pytest.mark.parametrize(
    "phone",
    [
        "01XXX-220871",
        "01712220871",
        "+8801712220871",
        "8801712220871",
        "017 1222 0871",
        "০১৭১২২২০৮৭১",
    ],
)
def test_P2_every_phone_form_is_masked(phone):
    assert redact_text(f"call me on {phone} now") == f"call me on {PHONE_MASK} now"


def test_P2_amounts_and_ids_are_left_alone():
    text = "85000 taka from BC-1029 via TX-7043816 at 23:10"
    assert redact_text(text) == text


def test_keys_are_masked():
    assert "[key]" in redact_text("Authorization: Bearer abc.def")
    assert redact_text("key test-AbCdEf123456 end") == "key [key] end"


def test_P1_one_time_code_is_removed_before_storage():
    event = {"kind": "ACTION_RESULT", "result": {"phone": "01XXX-110234", "code": "569847"}}
    cleaned = strip_one_time_code(event)
    assert "code" not in cleaned["result"]
    assert cleaned["result"]["phone"] == PHONE_MASK
    assert event["result"]["code"] == "569847"  # the original is not mutated
