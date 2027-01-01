"""Extract ids and amounts from a caller's PDF: text layer first, the LLM for scans.

What a file says is a claim; code checks every id against the records. Limits keep a huge or
broken file from hanging the worker (risk S10).
"""

import re
from dataclasses import dataclass, field

import pymupdf

from app.llm.client import LlmClient
from app.llm.tasks import llm_read_file

MAX_BYTES = 10_000_000
MAX_PAGES = 2
_TX = re.compile(r"\bTX-\d{5,}\b")
_ACCOUNT = re.compile(r"\b(?:BC|DW|NB|OH|SK)-\d{3,}\b")
_AMOUNT = re.compile(r"(?:Tk|BDT|৳|taka)\s*([\d,]{3,})|([\d,]{3,})\s*(?:Tk|BDT|taka)", re.I)


@dataclass
class FileFacts:
    transfer_ids: list[str] = field(default_factory=list)
    accounts: list[str] = field(default_factory=list)
    amounts: list[int] = field(default_factory=list)
    source: str = "NONE"  # TEXT, LLM or NONE


def _from_text(text: str) -> FileFacts:
    amounts = []
    for match in _AMOUNT.finditer(text):
        digits = (match.group(1) or match.group(2) or "").replace(",", "")
        if digits.isdigit():
            amounts.append(int(digits))
    return FileFacts(
        sorted(set(_TX.findall(text))), sorted(set(_ACCOUNT.findall(text))), amounts, "TEXT"
    )


async def read_pdf(content: bytes, llm: LlmClient, session, run_uid, case_uid=None) -> FileFacts:
    if len(content) > MAX_BYTES:
        return FileFacts()
    try:
        document = pymupdf.open(stream=content, filetype="pdf")
    except Exception:  # a broken file is simply not evidence
        return FileFacts()
    pages = list(document)[:MAX_PAGES]
    text = "".join(page.get_text() for page in pages)
    if len(text.strip()) >= 20:
        facts = _from_text(text)
        if facts.transfer_ids or facts.amounts:
            return facts
    # A scan or a photo: render the pages and let the vision model read them.
    images = [page.get_pixmap(dpi=150).tobytes("png") for page in pages]
    data = await llm_read_file(llm, session, images, run_uid, case_uid)
    if not data:
        return FileFacts()
    return FileFacts(
        transfer_ids=[t for t in data.get("transfer_ids", []) if _TX.fullmatch(t)],
        accounts=[a for a in data.get("accounts", []) if _ACCOUNT.fullmatch(a)],
        amounts=[int(a) for a in data.get("amounts", []) if isinstance(a, int)],
        source="LLM",
    )
