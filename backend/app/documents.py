"""The bank document library, read once from `docs/city-reference/` (saved through the API).

The library is the same on the Test Runner and the Evaluator (rulebook §5). Standing is computed
from the documents themselves (plan 7.2): issuer authority, `replaces`, and effective dates.
"""

import json
import os
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from app.config import REPO_ROOT

VALID_ISSUERS = {"BCB", "DOEL", "NEON", "OHB", "SKY", "CITY"}


def _library_dir() -> Path:
    return Path(os.environ.get("CITY_REFERENCE_DIR", REPO_ROOT / "docs" / "city-reference"))


@dataclass(frozen=True)
class LibraryDocument:
    doc_id: str
    issuer: str
    title: str
    issued: str
    effective: str
    replaces: str | None
    format: str
    text: str
    standing: str


@lru_cache
def load_library() -> dict[str, LibraryDocument]:
    folder = _library_dir()
    raw: dict[str, dict] = {}
    for path in sorted((folder / "documents").glob("*.json")):
        if path.name.startswith("_"):
            continue
        raw[path.stem] = json.loads(path.read_text(encoding="utf-8"))
    replaced = {
        doc["replaces"]
        for doc in raw.values()
        if doc.get("replaces") and doc.get("issuer") in VALID_ISSUERS
    }
    library: dict[str, LibraryDocument] = {}
    for doc_id, doc in raw.items():
        text = doc.get("body") or ""
        if not text:
            extracted = folder / "extracted" / f"{doc_id}.txt"
            text = extracted.read_text(encoding="utf-8") if extracted.exists() else ""
        if doc.get("issuer") not in VALID_ISSUERS:
            standing = "NO_AUTHORITY"
        elif doc_id in replaced:
            standing = "REPLACED"
        else:
            standing = "IN_FORCE"
        library[doc_id] = LibraryDocument(
            doc_id=doc_id,
            issuer=doc.get("issuer", ""),
            title=doc.get("title", ""),
            issued=doc.get("issued", ""),
            effective=doc.get("effective", ""),
            replaces=doc.get("replaces"),
            format="PDF" if doc.get("attachment") else "TEXT",
            text=text,
            standing=standing,
        )
    return library


def standing_on(document: LibraryDocument, city_date: str) -> str:
    """Standing on a city date (YYYY-MM-DD): a document has no force before it is effective."""
    if document.standing == "IN_FORCE" and document.effective > city_date:
        return "NOT_YET"
    return document.standing
