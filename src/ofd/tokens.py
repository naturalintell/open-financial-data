"""Token and size arithmetic without a tokenizer dependency.

Convention used across the directory: ``tokens_estimate`` is the number of LLM
tokens in the *usable content* of the full dataset: raw text for CSV, JSON and
XML, visible text for HTML, extracted text for PDF.
"""

from __future__ import annotations

import re

# Bytes of raw, uncompressed file per token of usable text. Rough planning numbers.
BYTES_PER_TOKEN = {
    "prose": 4.2,  # plain English text
    "html": 9.0,  # raw HTML bytes per token of visible text
    "xml": 3.4,  # XML and XBRL tokenised raw (tags count)
    "json": 3.4,
    "csv": 2.9,  # numeric-heavy tables tokenise badly
    "pdf": 14.0,  # text PDFs; scanned PDFs are far higher
    "cjk": 2.6,  # UTF-8 Chinese, Japanese, Korean text
}

_WORD = re.compile(r"[A-Za-z]+")
_DIGIT = re.compile(r"\d")
_OTHER = re.compile(r"[^\sA-Za-z\d]")
_TAG = re.compile(r"(?is)<(script|style)\b.*?</\1>|<[^>]+>")


def estimate_text(text: str) -> int:
    """Approximate LLM token count of a string (within about 15% for English and tables)."""
    words = len(_WORD.findall(text))
    digits = len(_DIGIT.findall(text))
    other = len(_OTHER.findall(text))
    return int(words * 1.3 + digits / 2.5 + other * 0.6)


def strip_html(text: str) -> str:
    """Visible text of an HTML document: tags, scripts and styles removed, whitespace collapsed."""
    return re.sub(r"\s+", " ", _TAG.sub(" ", text))


def estimate_bytes(n_bytes: float, kind: str = "prose") -> int:
    """Tokens in ``n_bytes`` of uncompressed data of a given kind."""
    return int(n_bytes / BYTES_PER_TOKEN.get(kind, 4.0))


def _scaled(n: float, units, zero: str) -> str:
    n = float(n or 0)
    for unit, size in units:
        if abs(n) >= size:
            return "%.1f%s" % (n / size, unit)
    return zero % n


def human(n: float) -> str:
    """A count in short form: 1234567 -> '1.2M'. T is trillion."""
    return _scaled(n, (("T", 1e12), ("B", 1e9), ("M", 1e6), ("K", 1e3)), "%d")


def human_bytes(n: float) -> str:
    """A byte count in decimal units: 1234567 -> '1.2 MB'."""
    return _scaled(n, ((" TB", 1e12), (" GB", 1e9), (" MB", 1e6), (" KB", 1e3)), "%d B")
