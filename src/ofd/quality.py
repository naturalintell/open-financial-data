"""The quality score: how ready a source is to use, 0-100, from five parts.

Every point comes from a field in ``source.json`` or from the last live test, so
the score explains itself. It is computed, never stored: to raise it, fix what
``./ofd show <id>`` lists under "held back by".
"""

from __future__ import annotations

from typing import Any, Dict, List

PARTS = (("value", 30), ("access", 25), ("verification", 20), ("licence", 15), ("documentation", 10))
GRADES = (("A", 90), ("B", 75), ("C", 60), ("D", 45), ("E", 0))
MEANING = {
    "A": "Ready: open, verified live, high value.",
    "B": "Good: one caveat (a free key, licence conditions or a rough size estimate).",
    "C": "Usable with effort: harder collection, unclear licence or supporting content.",
    "D": "Weak: marginal or duplicate content, or significant barriers.",
    "E": "Not usable now: blocked, failing or forbidden.",
}
# A source that cannot be collected today cannot grade above E, whatever else it has.
BLOCKED_CAP = 39
FAILED_CAP = 44

_VALUE = {"core": 18, "supporting": 11, "marginal": 2}
_KIND = {"text": 7, "mixed": 5, "tabular": 4}
_DIFFICULTY = {1: 15, 2: 12, 3: 7, 4: 3, 5: 0}
_STATUS = {"tested": 14, "needs_setup": 7, "untested": 4, "failed": 1, "blocked": 0}
_CONFIDENCE = {"high": 6, "medium": 4, "low": 2}
_LICENCE = {"yes": 15, "conditional": 9, "unknown": 4, "no": 1}


def unique_fraction(size: Dict[str, Any]) -> float:
    """``size.unique_fraction`` clamped to 0..1; 1.0 when missing or malformed."""
    try:
        return max(0.0, min(1.0, float(size.get("unique_fraction", 1.0))))
    except (TypeError, ValueError):
        return 1.0


def grade_of(score: int) -> str:
    return next(g for g, floor in GRADES if score >= floor)


def score(source: Dict[str, Any], status: str, n_links: int = 0) -> Dict[str, Any]:
    """Score one source. Returns ``{"score", "grade", "parts", "reasons"}``.

    value          what the content is worth (core, supporting or marginal; kind; uniqueness)
    access         how hard full collection is (difficulty level, manual setup)
    verification   whether the fetcher ran live, and how well the size is known
    licence        whether the content may be redistributed
    documentation  relationships, prior art, coverage and description recorded
    """
    size = source.get("size") or {}
    reasons: List[str] = []

    uf = unique_fraction(size)
    cv = size.get("corpus_value") or "supporting"
    # Content shared with another source adds little: scale the content points by uniqueness.
    value = (_VALUE.get(cv, 11) + _KIND.get(size.get("kind"), 4)) * (0.4 + 0.6 * uf) + 5 * uf
    if cv == "marginal":
        reasons.append("marginal content")
    if uf < 0.5:
        reasons.append("mostly duplicates another source")

    level = (source.get("difficulty") or {}).get("level")
    setup = bool((source.get("manual_setup") or {}).get("required"))
    access = _DIFFICULTY.get(level, 0) + (0 if status == "blocked" else 5 if setup else 10)
    if level in (3, 4, 5):
        reasons.append("difficulty %s" % level)
    if setup and status != "blocked":
        reasons.append("needs manual setup")

    confidence = size.get("confidence")
    verification = _STATUS.get(status, 0) + _CONFIDENCE.get(confidence, 2)
    if status != "tested":
        reasons.append("fetcher %s" % status.replace("_", " "))
    if confidence == "low":
        reasons.append("size is a rough estimate")

    redistribution = (source.get("license") or {}).get("redistribution")
    licence = _LICENCE.get(redistribution, 4)
    if redistribution != "yes":
        reasons.append("redistribution %s" % (redistribution or "unknown"))

    documentation = min(4, n_links)
    documentation += 2 if source.get("prior_art") else 1 if source.get("prior_art_searched") else 0
    documentation += 1 if (source.get("coverage") or {}).get("start") else 0
    documentation += 1 if source.get("update_frequency") else 0
    documentation += 2 if len(str(source.get("description") or "")) >= 80 else 0

    parts = {"value": round(value, 1), "access": access, "verification": verification, "licence": licence, "documentation": documentation}
    total = round(sum(parts.values()))
    if status == "blocked":
        total = min(total, BLOCKED_CAP)
    elif status == "failed":
        total = min(total, FAILED_CAP)
    return {"score": total, "grade": grade_of(total), "parts": parts, "reasons": reasons}
