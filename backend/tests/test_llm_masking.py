"""P2: what goes to the LLM carries no real ids and not the sender's name; answers get them back."""

import json
import re

import httpx

from app.llm.client import mask_for_llm, unmask
from tests.test_phase5 import FakeSession, client_with, gemini_reply


def sent_text(request: httpx.Request) -> str:
    return json.loads(request.content)["contents"][0]["parts"][0]["text"]


async def test_P2_ids_and_sender_name_are_masked_and_restored(monkeypatch):
    seen = []

    def handler(request: httpx.Request) -> httpx.Response:
        text = sent_text(request)
        seen.append(text)
        # The model answers with the aliases it was shown, as a real one would.
        return httpx.Response(
            200,
            json=gemini_reply(
                {
                    "kind": "THEFT",
                    "transfer_ids": re.findall(r"\bTX_\d+\b", text),
                    "accounts": re.findall(r"\bACC_\d+\b", text),
                }
            ),
        )

    result = await client_with(handler, monkeypatch).call(
        FakeSession(),
        task="intake",
        prompt="p",
        data="TX-5550001 theke BC-4321 e taka gese, ami Nasrin. C-778 amar id",
        schema={},
        known_names=["Nasrin Akter"],
    )
    assert "TX-5550001" not in seen[0] and "BC-4321" not in seen[0] and "C-778" not in seen[0]
    assert "nasrin" not in seen[0].lower()
    assert "TX_1" in seen[0] and "ACC_1" in seen[0] and "CUST_1" in seen[0]
    assert result.data["transfer_ids"] == ["TX-5550001"]
    assert result.data["accounts"] == ["BC-4321"]


def test_P2_other_peoples_names_are_kept_for_linking():
    text, aliases = mask_for_llm(
        "ami Nasrin Akter, amar ammu Salma Khatun er taka gese", ["Nasrin Akter"]
    )
    assert "Salma Khatun" in text and "Nasrin" not in text
    assert unmask({"named_person": "Salma Khatun", "x": [text]}, aliases) == {
        "named_person": "Salma Khatun",
        "x": ["ami Nasrin Akter, amar ammu Salma Khatun er taka gese"],
    }


def test_P2_same_id_gets_one_alias_and_no_names_means_no_name_masking():
    text, aliases = mask_for_llm("TX-100 ar tx-100 ar TX-200", None)
    assert text == "TX_1 ar TX_1 ar TX_2"
    assert aliases == {"TX_1": "TX-100", "TX_2": "TX-200"}
