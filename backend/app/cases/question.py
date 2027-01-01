"""Answer ordinary questions from the bank's documents and its portal notices (plan §5, §10).

Documents are chosen by topic words in Bangla, Banglish and English, from the caller's bank and
the City Banking Office, never from replaced documents or issuers with no authority. A portal
notice is read fresh each time, so a changed notice takes effect without a deploy. With the LLM
the answer is written in the caller's language; without it, the matching text is quoted.
"""

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.documents import LibraryDocument, load_library
from app.guard.redact import redact_text
from app.llm.client import get_llm
from app.llm.tasks import llm_answer
from app.models import Message, Notice, Run

TOPICS: dict[str, tuple[list[str], list[str]]] = {
    # topic: (words in the question, words in a document title)
    "hours": (
        [
            "open",
            "close",
            "hours",
            "sunday",
            "monday",
            "friday",
            "saturday",
            "time",
            "khola",
            "khole",
            "bondho",
            "kokhon",
            "kobe",
            "shomoy",
            "rabibar",
            "robibar",
            "খোলা",
            "বন্ধ",
            "কখন",
            "সময়",
            "রবিবার",
        ],
        ["hours", "সময়সূচি"],
    ),
    "cashback": (
        ["cashback", "offer", "discount", "ক্যাশব্যাক", "অফার"],
        ["cashback", "ক্যাশব্যাক", "offer"],
    ),
    "branch": (
        ["branch", "moved", "moving", "address", "office", "shakha", "thikana", "শাখা", "ঠিকানা"],
        ["branch", "moving", "office", "service point", "সার্ভিস পয়েন্ট"],
    ),
    "charges": (
        ["charge", "fee", "cost", "koto taka lage", "চার্জ", "খরচ"],
        ["charges", "costs", "চার্জ"],
    ),
    "limits": (["limit", "how much can", "maximum", "সীমা"], ["limits", "সীমা"]),
    "cards": (["card", "কার্ড"], ["card"]),
    "loans": (["loan", "rin", "ঋণ"], ["loan", "borrowing", "ঋণ"]),
    "complaints": (["complain", "complaint", "abhijog", "অভিযোগ"], ["complain", "অভিযোগ"]),
    "app": (["app", "update", "version", "অ্যাপ"], ["app", "অ্যাপ"]),
    "locker": (["locker", "লকার"], ["locker"]),
    "certificate": (["certificate", "sonod", "সনদ"], ["certificate", "সনদ"]),
}
PREFIX = {"BCB": "BC-", "DOEL": "DW-", "NEON": "NB-", "OHB": "OH-", "SKY": "SK-"}
NOT_USABLE = {"REPLACED", "NO_AUTHORITY"}


def topics_of(text: str) -> list[str]:
    lowered = text.lower()
    return [name for name, (words, _) in TOPICS.items() if any(w in lowered for w in words)]


def pick_documents(question: str, bank: str) -> list[LibraryDocument]:
    topics = topics_of(question)
    if not topics:
        return []
    scored = []
    for document in load_library().values():
        if document.standing in NOT_USABLE:
            continue
        if not (document.doc_id.startswith(PREFIX.get(bank, "?")) or document.issuer == "CITY"):
            continue
        title = document.title.lower()
        hits = sum(1 for topic in topics for word in TOPICS[topic][1] if word in title)
        if hits:
            # Short notices answer everyday questions best; manuals come after them.
            scored.append((hits, "-N" in document.doc_id, -len(document.text), document))
    scored.sort(key=lambda item: (item[0], item[1], item[2]), reverse=True)
    return [item[3] for item in scored[:2]]


async def _notices(session: AsyncSession, bank: str, question: str) -> list[Notice]:
    """The bank's live portal notices on the same topic as the question."""
    topics = set(topics_of(question))
    notices = await session.scalars(
        select(Notice)
        .where(Notice.bank == bank, Notice.deleted_at.is_(None))
        .order_by(Notice.created_at.desc())
    )
    return [notice for notice in notices if topics & set(topics_of(notice.text))]


async def answer_question(session: AsyncSession, run: Run, message: Message, language: str) -> str:
    bank = message.bank
    documents = pick_documents(message.text, bank)
    notices = await _notices(session, bank, message.text)
    sources = "\n\n".join(
        [f"[NOTICE from {bank}] {notice.text}" for notice in notices]
        + [f"[{d.doc_id}: {d.title}, effective {d.effective}]\n{d.text[:2500]}" for d in documents]
    )
    llm = get_llm()
    if sources and llm.enabled:
        data = await llm_answer(llm, session, message.text, sources, language, run.run_uid)
        if data and data.get("answer"):
            return redact_text(data["answer"])[:900]
    # Without the LLM: quote the newest notice of this bank, or the best matching document.
    if notices:
        return f"{bank} notice: {notices[0].text}"[:900]
    if documents:
        document = documents[0]
        body = " ".join(document.text.split())
        return f"From {document.doc_id} ({document.title}): {body[:600]}"
    if language == "bn":
        return "আপনার প্রশ্নের জন্য ধন্যবাদ। আমরা এটি আপনার ব্যাংকে পাঠিয়েছি, তারা শিগগির উত্তর দেবে।"
    if language == "banglish":
        return "Apnar proshner jonno dhonnobad. Amra eta apnar bank e pathiyechi, tara uttor dibe."
    return "Thank you for your question. We have passed it to your bank, which will answer shortly."
