"""Phase 5: the LLM client and its fallbacks, release judgement, and question answering."""

import json
from datetime import datetime, timedelta

import httpx

from app.cases.question import pick_documents
from app.cases.release import judge_history
from app.llm.client import LlmClient, parse_json
from app.tracing.model import AccountView, Tx

T0 = datetime.fromisoformat("2027-01-01T23:00:00+06:00")


class FakeSession:
    def __init__(self) -> None:
        self.added = []

    def add(self, item) -> None:
        self.added.append(item)


def groq_reply(payload: dict) -> dict:
    return {
        "choices": [{"message": {"content": json.dumps(payload), "reasoning": "ignored"}}],
        "usage": {"prompt_tokens": 1000, "completion_tokens": 100},
    }


def client_with(handler, monkeypatch, key="fake-key") -> LlmClient:
    monkeypatch.setenv("GROQ_API_KEY", key)
    from app.config import get_settings

    get_settings.cache_clear()
    client = LlmClient(http=httpx.AsyncClient(transport=httpx.MockTransport(handler)))
    get_settings.cache_clear()
    return client


async def test_llm_answer_is_parsed_costed_and_recorded(monkeypatch):
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.headers["Authorization"] == "Bearer fake-key"
        assert str(request.url) == "https://api.groq.com/openai/v1/chat/completions"
        body = json.loads(request.content)
        assert body["model"] == "openai/gpt-oss-20b"
        assert body["response_format"]["json_schema"]["schema"] == {"type": "object"}
        assert "fake-key" not in str(request.url)  # the key never goes into the URL
        return httpx.Response(200, json=groq_reply({"kind": "THEFT"}))

    session = FakeSession()
    result = await client_with(handler, monkeypatch).call(
        session, task="intake", prompt="p", data="call me 01712220871", schema={"type": "object"}
    )
    assert result.data == {"kind": "THEFT"}
    assert result.cost_usd == round((1000 * 0.17 + 100 * 0.36) / 1_000_000, 6)
    assert len(session.added) == 1 and session.added[0].status == "OK"


async def test_R8_a_503_falls_back_to_the_second_model_then_to_code(monkeypatch):
    calls = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(json.loads(request.content)["model"])
        return httpx.Response(503)

    session = FakeSession()
    result = await client_with(handler, monkeypatch).call(
        session, task="intake", prompt="p", data="d", schema={}
    )
    assert result is None  # the caller now uses its keyword or template fallback
    assert calls == ["openai/gpt-oss-20b", "openai/gpt-oss-120b"]
    assert [record.status for record in session.added] == ["HTTP_503", "HTTP_503"]


async def test_groq_file_read_uses_the_vision_model(monkeypatch):
    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        assert body["model"] == "qwen/qwen3.8-27b"
        assert body["response_format"] == {"type": "json_object"}
        assert body["messages"][1]["content"][1] == {
            "type": "image_url",
            "image_url": {"url": "data:image/png;base64,aW1hZ2U="},
        }
        return httpx.Response(200, json=groq_reply({"transfer_ids": ["TX-1"]}))

    result = await client_with(handler, monkeypatch).call(
        FakeSession(), task="read_file", prompt="Read the file",
        data="(see images)", schema={"type": "object"}, images=[b"image"],
    )
    assert result.data == {"transfer_ids": ["TX-1"]}


async def test_the_llm_is_off_without_a_key(monkeypatch):
    client = client_with(lambda request: httpx.Response(500), monkeypatch, key="")
    assert not client.enabled
    assert await client.call(FakeSession(), task="intake", prompt="p", data="d", schema={}) is None


def test_json_is_found_in_fenced_or_chatty_answers():
    assert parse_json('```json\n{"a": 1}\n```') == {"a": 1}
    assert parse_json('Sure! {"a": 2} hope that helps') == {"a": 2}
    assert parse_json("no json here") is None


def account(transfers: list[Tx]) -> AccountView:
    return AccountView(
        account_id="NB-1",
        bank="NEON",
        view="FULL",
        type="PERSONAL",
        opened="2020-01-01",
        monthly=[],
        transfers=transfers,
        balance=9000,
    )


def test_release_is_supported_by_a_regular_payer():
    payments = [
        Tx(f"TX-{i}", T0 - timedelta(days=31 * i), "IN", 8_000, "BC-7", "BCB", "tuition")
        for i in range(1, 5)
    ]
    frozen = Tx("TX-NOW", T0, "IN", 8_000, "BC-7", "BCB", "tuition")
    supported, contradicted, months = judge_history(account([*payments, frozen]), frozen)
    assert supported and not contradicted and months >= 2


def test_release_is_contradicted_by_a_first_time_sender():
    salary = [
        Tx(f"TX-{i}", T0 - timedelta(days=31 * i), "IN", 16_000, "BC-EMP", "BCB", "salary")
        for i in range(1, 4)
    ]
    frozen = Tx("TX-NOW", T0, "IN", 28_000, "BC-NEW", "BCB", "")
    supported, contradicted, _ = judge_history(account([*salary, frozen]), frozen)
    assert not supported and contradicted


def test_questions_find_the_right_notice_in_three_languages():
    for text in ["Is the bank open on Sunday?", "rabibar bank khola thakbe?", "রবিবার কি খোলা?"]:
        documents = pick_documents(text, "BCB")
        assert documents and documents[0].doc_id == "BC-N21", text
    assert pick_documents("Is the New Year cashback real?", "DOEL")[0].doc_id == "DW-N15"
    assert all(d.standing != "REPLACED" for d in pick_documents("what are the charges", "BCB"))
