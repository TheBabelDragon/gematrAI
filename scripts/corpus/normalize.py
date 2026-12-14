"""Text normalization for gematrAI corpus tower.

Preserves original surface forms; produces calculation-ready forms.
Language-aware; never merges distinct scripts or calculation systems.

Hebrew: NFKC, strip niqqud/cantillation, keep final letters as-is.
Greek: NFD strip combining, NFKC, final sigma → sigma for calc form.
English: NFKC, case fold letters only for calculation form.
"""
from __future__ import annotations
import re
import unicodedata
from typing import Any

_HEBREW_MARKS = re.compile(
    r"[\u0591-\u05C7\u05F3\u05F4\u200E\u200F\u202A-\u202E\uFEFF]"
)
_WS = re.compile(r"\s+")
_FINAL_SIGMA = "\u03c2"
_SIGMA = "\u03c3"


def strip_marks(text: str) -> str:
    if not text:
        return ""
    t = unicodedata.normalize("NFKC", text)
    t = _HEBREW_MARKS.sub("", t)
    return t


def for_display(text: str) -> str:
    return strip_marks(text).strip()


def for_calculation_hebrew(text: str) -> str:
    t = strip_marks(text)
    t = t.replace("\u05BE", "")
    t = _WS.sub("", t)
    return t


def for_calculation_greek(text: str) -> str:
    t = unicodedata.normalize("NFD", text or "")
    t = "".join(c for c in t if not unicodedata.combining(c))
    t = unicodedata.normalize("NFKC", t)
    t = t.replace(_FINAL_SIGMA, _SIGMA)
    t = "".join(
        c for c in t if ("\u0370" <= c <= "\u03ff") or ("\u1f00" <= c <= "\u1fff") or c.isalpha()
    )
    return t.lower()


def for_calculation_english(text: str) -> str:
    t = unicodedata.normalize("NFKC", text or "")
    return re.sub(r"[^a-zA-Z]", "", t).lower()


def normalize_for_language(text: str, language: str) -> str:
    lang = (language or "en").lower()[:2]
    if lang == "he":
        return for_calculation_hebrew(text)
    if lang == "el":
        return for_calculation_greek(text)
    return for_calculation_english(text)


def tokenize(text: str, language: str = "he") -> list[dict[str, Any]]:
    if not text:
        return []
    raw = strip_marks(text)
    parts = re.findall(r"[\u0590-\u05FF\u0370-\u03FF\u1F00-\u1FFFa-zA-Z']+", raw)
    tokens: list[dict[str, Any]] = []
    pos = 0
    lang = (language or "he").lower()[:2]
    for p in parts:
        if not p:
            continue
        if lang == "he":
            norm = for_calculation_hebrew(p)
        elif lang == "el":
            norm = for_calculation_greek(p)
        else:
            norm = for_calculation_english(p)
        if not norm:
            continue
        tokens.append({"surface": p, "normalized": norm, "position": pos})
        pos += 1
    return tokens


def tokenization_metadata(text: str, language: str) -> dict[str, Any]:
    toks = tokenize(text, language)
    return {
        "token_count": len(toks),
        "tokens": toks,
        "unicode_form": "NFKC",
        "language": (language or "en").lower()[:2],
    }
