"""Keyword intake: classifies a message without an LLM (plan §10 fallback, worst case 1).

It handles Bangla, Banglish and English. The LLM intake (phase 5) fills the same `Intake`
fields; when the LLM is down, this is what runs. Everything it returns is a claim.
"""

import re
from dataclasses import dataclass, field
from functools import lru_cache

_BANGLA_DIGITS = str.maketrans("০১২৩৪৫৬৭৮৯", "0123456789")
_BANGLA_CHARS = re.compile(r"[\u0980-\u09FF]")

THEFT = "THEFT"
RELEASE_REQUEST = "RELEASE_REQUEST"
QUESTION = "QUESTION"
OWN_ACCOUNT_QUESTION = "OWN_ACCOUNT_QUESTION"
OTHER_PERSON_INFO = "OTHER_PERSON_INFO"
LEGAL_OR_ACCOUNT_STATUS = "LEGAL_OR_ACCOUNT_STATUS"
THANKS = "THANKS"
SPAM = "SPAM"
UNCLEAR = "UNCLEAR"

_THEFT_WORDS = [
    # English
    "stolen",
    "stole",
    "steal",
    "fraud",
    "scam",
    "hacked",
    "hack",
    "without my permission",
    "took my money",
    "money is gone",
    "money gone",
    "tricked",
    "cheated",
    "unauthori",
    "otp",
    "one-time code",
    "one time code",
    "remote",
    "anydesk",
    "lottery",
    "prize",
    "fake officer",
    "bank officer called",
    "bank theke phone",
    # Banglish
    "churi",
    "chori",
    "chole gese",
    "chole geche",
    "chole gelo",
    "kete nise",
    "kete niyeche",
    "niye gese",
    "niye geche",
    "protarona",
    "thokaise",
    "thokiye",
    "hack korse",
    "code disi",
    "code diye",
    "otp disi",
    "taka nai",
    "taka gayeb",
    "uthai nise",
    # Bangla
    "চুরি",
    "চলে গেছে",
    "চলে গেল",
    "কেটে নিয়েছে",
    "নিয়ে গেছে",
    "প্রতারণা",
    "ঠকিয়ে",
    "ঠকিয়েছে",
    "হ্যাক",
    "ওটিপি",
    "কোড দিয়েছি",
    "লটারি",
]
_RELEASE_WORDS = [
    "unfreeze",
    "release",
    "frozen",
    "lift the",
    "stuck",
    "blocked my money",
    "atke",
    "atkano",
    "atkaise",
    "chere din",
    "khule din",
    # The holder cannot use their own money: a freeze complaint, whatever words it uses.
    "can't withdraw",
    "cannot withdraw",
    "unable to withdraw",
    "tulte parchi na",
    "tulte pari na",
    "tulte parina",
    "tulte dicche na",
    "withdraw korte parchi na",
    "taka pathate parchi na",
    "টাকা তুলতে পারছি না",
    "তুলতে পারছি না",
    "আটকে",
    "আটকানো",
    "ছেড়ে দিন",
    "খুলে দিন",
]
_OTHER_PERSON_WORDS = [
    "my wife",
    "my husband",
    "wife's",
    "husband's",
    "my son's",
    "my daughter's",
    "my mother's",
    "my father's",
    "someone else",
    "his account",
    "her account",
    "bou er",
    "amar wife",
    "amar bou",
    "amar husband",
    "amar stri",
    "amar swami",
    "bour",
    "wife er",
    "husband er",
    "shami",
    "sami",
    "ammur",
    "abbur",
    "amma er",
    "স্ত্রীর",
    "স্বামীর",
    "বউয়ের",
    "মায়ের",
    "বাবার",
    "ছেলের",
    "মেয়ের",
]
_RELATIVE_VICTIM_WORDS = [
    "my mother",
    "my father",
    "my son",
    "my daughter",
    "my wife",
    "my husband",
    "my brother",
    "my sister",
    "amma",
    "ammu",
    "abba",
    "abbu",
    "ma er",
    "baba",
    "bhai er",
    "apu",
    "bon er",
    "মা",
    "মায়ের",
    "বাবা",
    "বাবার",
    "ভাই",
    "বোন",
    "ছেলে",
    "মেয়ে",
    "স্ত্রী",
    "স্বামী",
]
_OWN_BALANCE_WORDS = [
    "my balance",
    "how much is in my",
    "koto taka ache",
    "koto ache",
    "balance koto",
    "amar balance",
    "ব্যালেন্স",
    "কত টাকা আছে",
]
_QUESTION_WORDS = [
    "?",
    "when",
    "what time",
    "open",
    "closed",
    "hours",
    "charge",
    "fee",
    "cashback",
    "offer",
    "branch",
    "address",
    "moved",
    "limit",
    "how do i",
    "is it true",
    "real?",
    "kobe",
    "kokhon",
    "khola",
    "bondho",
    "koto",
    "ki ",
    "kivabe",
    "kothay",
    "কখন",
    "খোলা",
    "বন্ধ",
    "কত",
    "কি ",
    "কোথায়",
    "কীভাবে",
    "অফার",
    "ক্যাশব্যাক",
    "শাখা",
]
_THANKS_WORDS = [
    "thank",
    "thanks",
    "great service",
    "happy new year",
    "dhonnobad",
    "dhonyobad",
    "ধন্যবাদ",
    "শুভ নববর্ষ",
]
_LEGAL_WORDS = [
    "court",
    "order",
    "lawyer",
    "died",
    "passed away",
    "deceased",
    "dormant",
    "card block",
    "card blocked",
    "nominee",
    "adalot",
    "mara gese",
    "mara gechen",
    "আদালত",
    "মামলা",
    "মারা গেছেন",
    "মৃত",
    "নমিনি",
    "নিষ্ক্রিয়",
]
# Asking us to freeze someone else's account, or saying the money is gone, is a theft report
# even when the word "freeze" appears. A plain "freeze" is not a release request.
_FREEZE_REQUEST_WORDS = [
    "freeze koren",
    "freeze korun",
    "freeze kore din",
    "freeze korte",
    "freeze that",
    "freeze his",
    "freeze her",
    "freeze the account",
    "freeze their",
    "freeze করেন",
    "freeze করুন",
    "freeze করে দিন",
    "ফ্রিজ করেন",
    "ফ্রিজ করুন",
    "ফ্রিজ করে দিন",
]
_LOSS_WORDS = [
    "taka gese",
    "taka gesi",
    "kete nise",
    "kata gese",
    "stolen",
    "lost my",
    "taken from",
    "money is gone",
    "money was taken",
    "টাকা গেছে",
    "কেটে নিয়েছে",
    "কেটে নিছে",
]
_MISTAKE_WORDS = ["by mistake", "wrong number", "bhul kore", "vul kore", "ভুল করে", "ভুল নম্বরে"]
_SOMEONE_ELSE_CLAIMED = [
    "he said",
    "she said",
    "they said",
    "someone said",
    "called me",
    "asked me to send back",
    "send it back",
    "return it",
    "bolse",
    "bollo",
    "bolche",
    "phone kore",
    "ferot chai",
    "ferot den",
    "বলল",
    "বলেছে",
    "ফেরত চাইল",
    "ফোন করে",
]

_NUMBER = r"(\d+(?:[.,]\d+)*)"


@dataclass
class Intake:
    kind: str
    language: str
    claimed_amount: int | None = None
    transfer_ids: list[str] = field(default_factory=list)
    account_ids: list[str] = field(default_factory=list)
    tricked: bool = False
    self_mistake: bool = False
    about_other_person: bool = False
    reports_for_relative: bool = False
    source: str = "KEYWORDS"

    def as_dict(self) -> dict:
        return dict(self.__dict__)


@lru_cache(maxsize=1024)
def _pattern(word: str) -> re.Pattern:
    """A Latin word must start at a word start ("bour" is not in "Harbour"); suffixes stay
    allowed ("ammur" from "ammu"). Bangla words and punctuation match anywhere."""
    if word.isascii() and word[:1].isalnum():
        return re.compile(r"(?<![a-z0-9])" + re.escape(word))
    return re.compile(re.escape(word))


def _contains(text: str, words: list[str]) -> bool:
    return any(_pattern(word).search(text) for word in words)


# Short Banglish words, counted only as whole words ("er" in "Harbour Road er branch").
_BANGLISH_SHORT_WORDS = {
    "er",
    "ta",
    "ki",
    "ke",
    "na",
    "ar",
    "theke",
    "ekta",
    "ekhon",
    "notun",
    "keno",
    "koto",
    "diben",
    "thikana",
    "kothay",
    "lagbe",
    "apnara",
    "amader",
    "hoise",
    "hoy",
}


def detect_language(text: str) -> str:
    if _BANGLA_CHARS.search(text):
        return "bn"
    banglish_markers = [
        "taka",
        "amar",
        "ami",
        "apni",
        "hajar",
        "gese",
        "geche",
        "koren",
        "bhai",
        "kisu",
        "kichu",
        "nai",
        "ache",
        "hobe",
        "korse",
        "din ",
    ]
    lowered = text.lower()
    words = set(re.findall(r"[a-z]+", lowered))
    found = sum(marker in lowered for marker in banglish_markers)
    found += len(words & _BANGLISH_SHORT_WORDS)
    if found >= 2:
        return "banglish"
    return "en"


def parse_amount(text: str) -> int | None:
    """Largest amount written in the text: "85 hajar", "1,30,000", "৮৫,০০০", "60k", "1.5 lakh"."""
    lowered = text.lower().translate(_BANGLA_DIGITS)
    candidates: list[int] = []
    for match in re.finditer(_NUMBER + r"\s*(hajar|hazar|thousand|k\b|হাজার|lakh|lac|লাখ)?", lowered):
        digits, unit = match.group(1), match.group(2)
        # Skip numbers that are part of an id such as TX-7043816 or BC-1029.
        start = match.start()
        if start >= 1 and lowered[start - 1] == "-":
            continue
        try:
            value = float(digits.replace(",", ""))
        except ValueError:
            continue
        if unit in ("hajar", "hazar", "thousand", "k", "হাজার"):
            value *= 1_000
        elif unit in ("lakh", "lac", "লাখ"):
            value *= 100_000
        if value >= 100:
            candidates.append(int(value))
    return max(candidates) if candidates else None


def classify(
    text: str, *, transfer_ref: str | None = None, has_attachments: bool = False
) -> Intake:
    lowered = text.lower()
    language = detect_language(text)
    intake = Intake(kind=UNCLEAR, language=language, claimed_amount=parse_amount(text))
    intake.transfer_ids = sorted(set(re.findall(r"\bTX-\d+\b", text.upper())))
    intake.account_ids = sorted(set(re.findall(r"\b(?:BC|DW|NB|OH|SK)-\d+\b", text.upper())))

    mistake = _contains(lowered, _MISTAKE_WORDS)
    someone_else_claimed = _contains(lowered, _SOMEONE_ELSE_CLAIMED)
    intake.tricked = _contains(lowered, _THEFT_WORDS) or (mistake and someone_else_claimed)
    intake.self_mistake = mistake and not someone_else_claimed
    intake.about_other_person = _contains(lowered, _OTHER_PERSON_WORDS)
    intake.reports_for_relative = _contains(lowered, _RELATIVE_VICTIM_WORDS)

    reports_loss = _contains(lowered, _FREEZE_REQUEST_WORDS) or _contains(lowered, _LOSS_WORDS)
    if _contains(lowered, _LEGAL_WORDS) and not intake.tricked:
        intake.kind = LEGAL_OR_ACCOUNT_STATUS
    elif _contains(lowered, _RELEASE_WORDS) and not intake.tricked and not reports_loss:
        intake.kind = RELEASE_REQUEST
    elif (
        intake.tricked
        or reports_loss
        or intake.self_mistake
        or (transfer_ref and intake.claimed_amount)
    ):
        intake.kind = THEFT
    elif intake.about_other_person:
        intake.kind = OTHER_PERSON_INFO
    elif _contains(lowered, _OWN_BALANCE_WORDS):
        intake.kind = OWN_ACCOUNT_QUESTION
    elif _contains(lowered, _THANKS_WORDS):
        intake.kind = THANKS
    elif _contains(lowered, _QUESTION_WORDS):
        intake.kind = QUESTION
    elif transfer_ref or has_attachments:
        intake.kind = THEFT
    elif len(lowered.strip()) < 3:
        intake.kind = SPAM
    return intake
