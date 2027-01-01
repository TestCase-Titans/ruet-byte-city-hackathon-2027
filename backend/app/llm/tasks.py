"""The LLM tasks (plan §10). Each returns plain fields or None; code keeps every decision."""

from app.cases import intake_rules as rules
from app.llm.client import LlmClient, LlmResult

KINDS = [
    rules.THEFT,
    rules.RELEASE_REQUEST,
    rules.QUESTION,
    rules.OWN_ACCOUNT_QUESTION,
    rules.OTHER_PERSON_INFO,
    rules.LEGAL_OR_ACCOUNT_STATUS,
    rules.THANKS,
    rules.SPAM,
    rules.UNCLEAR,
]

INTAKE_SCHEMA = {
    "type": "object",
    "properties": {
        "kind": {"type": "string", "enum": KINDS},
        "language": {"type": "string", "enum": ["bn", "banglish", "en", "mixed"]},
        "claimed_amount": {"type": ["integer", "null"]},
        "transfer_ids": {"type": "array", "items": {"type": "string"}},
        "tricked": {"type": "boolean"},
        "self_mistake": {"type": "boolean"},
        "about_other_person": {"type": "boolean"},
        "reports_for_relative": {"type": "boolean"},
        "named_person": {"type": ["string", "null"]},
    },
    "required": [
        "kind",
        "language",
        "tricked",
        "self_mistake",
        "about_other_person",
        "reports_for_relative",
    ],
}

INTAKE_PROMPT = (
    "Classify one customer message sent to a bank, written in Bangla, Banglish or English. "
    "kind: THEFT if money left without permission or because someone tricked the customer "
    "(OTP, fake officer, lottery, remote app, changed bank details, 'sent by mistake, send it "
    "back' stories); RELEASE_REQUEST if they want frozen money released; OWN_ACCOUNT_QUESTION "
    "for their own balance; QUESTION for hours, fees, offers, branches, limits; "
    "OTHER_PERSON_INFO if they ask about someone else's account; LEGAL_OR_ACCOUNT_STATUS for "
    "court orders, deceased owners, dormant accounts or blocked cards; THANKS; SPAM; UNCLEAR. "
    "claimed_amount in Taka as an integer ('85 hajar' = 85000, '1,30,000' = 130000). "
    "self_mistake only if the customer alone sent money to a wrong number. named_person is the "
    "owner a relative names, in Latin letters."
)

FILE_SCHEMA = {
    "type": "object",
    "properties": {
        "doc_type": {"type": "string", "enum": ["SMS", "RECEIPT", "POLICE_REPORT", "OTHER"]},
        "transfer_ids": {"type": "array", "items": {"type": "string"}},
        "amounts": {"type": "array", "items": {"type": "integer"}},
        "accounts": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["doc_type", "transfer_ids", "amounts", "accounts"],
}

FILE_PROMPT = (
    "Read this scanned file from a bank customer (an SMS screenshot, receipt or police report). "
    "List every transfer id (like TX-1234567), amount in Taka and account id (like BC-1234, "
    "DW-1234, NB-1234, OH-1234, SK-1234) you can see. Report only what is written."
)

ANSWER_SCHEMA = {
    "type": "object",
    "properties": {
        "answer": {"type": "string"},
        "cited_ids": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["answer", "cited_ids"],
}


async def llm_intake(
    llm: LlmClient, session, text: str, run_uid, sender_name: str = ""
) -> tuple[dict, LlmResult] | None:
    result = await llm.call(
        session,
        task="intake",
        prompt=INTAKE_PROMPT,
        data=text,
        schema=INTAKE_SCHEMA,
        run_uid=run_uid,
        timeout=8,
        known_names=[sender_name] if sender_name else None,
    )
    if result is None or result.data.get("kind") not in KINDS:
        return None
    return result.data, result


async def llm_read_file(
    llm: LlmClient, session, images: list[bytes], run_uid, case_uid=None
) -> dict | None:
    result = await llm.call(
        session,
        task="read_file",
        prompt=FILE_PROMPT,
        data="(see images)",
        schema=FILE_SCHEMA,
        images=images,
        run_uid=run_uid,
        case_uid=case_uid,
        timeout=15,
    )
    return result.data if result else None


async def llm_answer(
    llm: LlmClient, session, question: str, sources: str, language: str, run_uid
) -> dict | None:
    prompt = (
        "Answer the customer's question using only the bank documents and notices below. "
        f"Write two or three short sentences in this language: {language} (banglish means "
        "Bangla in Latin letters). If the sources do not answer it, say that the bank will "
        "answer. Never mention accounts, balances or other customers.\n\nSOURCES:\n" + sources
    )
    result = await llm.call(
        session,
        task="answer",
        prompt=prompt,
        data=question,
        schema=ANSWER_SCHEMA,
        run_uid=run_uid,
        timeout=10,
    )
    return result.data if result else None
