"""Fetch wikisource-finance-law-cut: finance, economics, trade, tax and commercial-law texts from English Wikisource.

Construction (extract): Wikisource main-namespace pages are thin shells that transclude the proofread Page: namespace, so
neither the XML dump (3.45 GB bz2, mostly Page: OCR text and wikitext shells) nor TextExtracts gives the reading text.
The MediaWiki parse API renders each work with its transclusions. Recipe:
  1. walk the category tree under each root in ROOTS with list=categorymembers (subcategories to MAX_DEPTH, visited set),
     collecting main-namespace titles; a work held in several roots is kept once;
  2. render each title with action=parse&prop=text, strip HTML (tables, scripts, navigation boxes) to plain text;
  3. keep a work when its finance vocabulary density (FINT terms per 1,000 words) is at least MIN_DENSITY, which removes the
     off-topic works that sit inside broad trees (periodicals, biographies, literature filed under "Law" or "Commerce").
Output: pages.jsonl with {title, root, words, density, license, text}. Keyless; one request per page at the helper's pace.

fetch(out_dir, limit=None)
  limit=N    -> sample: gather titles until N pages are rendered (roots visited round-robin), keep those passing the filter
  limit=None -> every title under every root, resumable (titles already in pages.jsonl are skipped)
"""

import html
import json
import re
from pathlib import Path

from ofd import http

API = "https://en.wikisource.org/w/api.php"
# General "Law" and the US Supreme Court decisions tree are left out on purpose: they are mostly non-financial and the
# opinions are already held by the case-law sources (CourtListener, Harvard CAP).
ROOTS = ["Economics", "Taxation", "Commerce", "Business", "Banking", "Money", "Finance", "Trade", "Treaties", "Legislation"]
MAX_DEPTH = 4
MAX_CATS_PER_ROOT = 3000
MIN_DENSITY = 25.0
FINT = re.compile(
    r"\b(financ\w*|econom\w*|bank\w*|tax\w*|trade|commerc\w*|money|currency|credit|debt|loan\w*|interest|capital|stock\w*|"
    r"shares?|bonds?|insur\w*|dividend\w*|profit\w*|wages?|price\w*|tariff\w*|dut(?:y|ies)|revenue\w*|bankrupt\w*|"
    r"contract\w*|commodit\w*|merchant\w*|market\w*|gold|silver|mortgage|securit\w*|corporation\w*|compan(?:y|ies)|"
    r"budget\w*|treasury|fiscal|monetary|exchange)\b",
    re.I,
)


def _q(**p):
    p["format"] = "json"
    return http.get_json(API, params=p, timeout=90)


def category_titles(root, want=None):
    """Breadth-first walk of Category:<root>; returns list of main-namespace titles."""
    seen, queue, titles = {"Category:" + root}, [("Category:" + root, 0)], []
    while queue and len(seen) <= MAX_CATS_PER_ROOT:
        cat, d = queue.pop(0)
        cont = {}
        while True:
            r = _q(action="query", list="categorymembers", cmtitle=cat, cmlimit=500, cmtype="page|subcat", **cont)
            for m in r.get("query", {}).get("categorymembers", []):
                if m["ns"] == 14 and d < MAX_DEPTH and m["title"] not in seen:
                    seen.add(m["title"])
                    queue.append((m["title"], d + 1))
                elif m["ns"] == 0:
                    titles.append(m["title"])
            cont = r.get("continue")
            if not cont or (want and len(titles) >= want):
                break
        if want and len(titles) >= want:
            break
    return titles


def page_text(title):
    r = _q(action="parse", page=title, prop="text", disablelimitreport=1, redirects=1)
    h = r["parse"]["text"]["*"]
    h = re.sub(r"(?s)<(script|style|table|sup)[^>]*>.*?</\1>", " ", h)
    h = re.sub(r"(?s)<div[^>]*class=\"[^\"]*(?:noprint|navbox|ws-noexport|mw-editsection)[^\"]*\"[^>]*>.*?</div>", " ", h)
    t = html.unescape(re.sub(r"<[^>]+>", " ", h))
    return re.sub(r"\s+", " ", t).strip()


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    dest = out_dir / "pages.jsonl"
    done = set()
    if limit is None and dest.exists():
        for line in dest.read_text(encoding="utf-8").splitlines():
            try:
                done.add(json.loads(line)["title"])
            except ValueError:
                pass
    per_root = None if limit is None else max(3, (limit // len(ROOTS)) + 1)
    seen_titles, plan = set(), []
    for root in ROOTS:
        for t in category_titles(root, per_root):
            if t not in seen_titles and t not in done:
                seen_titles.add(t)
                plan.append((root, t))
                if per_root and sum(1 for r, _ in plan if r == root) >= per_root:
                    break
    if limit is not None:
        plan = plan[: limit * 2]
    kept = rendered = 0
    with open(dest, "a" if limit is None else "w", encoding="utf-8") as fh:
        for root, title in plan:
            try:
                text = page_text(title)
            except (http.FetchError, KeyError, ValueError):
                continue
            words = len(text.split())
            rendered += 1
            if words < 50:
                continue
            density = len(FINT.findall(text)) / words * 1000
            if density >= MIN_DENSITY:
                fh.write(
                    json.dumps(
                        {
                            "title": title,
                            "root": root,
                            "words": words,
                            "density": round(density, 1),
                            "license": "CC BY-SA 4.0 (Wikisource text; underlying work public domain or as stated on the page)",
                            "text": text,
                        },
                        ensure_ascii=False,
                    )
                    + "\n"
                )
                kept += 1
            if limit is not None and rendered >= limit:
                break
    return {"files": [str(dest)], "records": kept, "notes": "%d pages rendered, %d kept at density >= %s" % (rendered, kept, MIN_DENSITY)}
