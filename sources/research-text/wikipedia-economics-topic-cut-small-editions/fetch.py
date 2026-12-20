"""Fetch wikipedia-economics-topic-cut-small-editions: Wikipedia business-and-economics articles, selected by topic label.

Construction (extract). Cutting a Wikipedia dump by category tree leaks (a deep tree under Economics reaches 98,000 English
articles including biographies of politicians) and by WikiProject tag needs the talk-page dump. CirrusSearch, the search
index behind every Wikipedia, stores a machine-learned topic label for each article in every language edition
(articletopic:business-and-economics, from the language-agnostic outlink topic model). The recipe is:
  1. per language, list articles with list=search&srsearch=articletopic:business-and-economics (500 per request,
     result window 10,000; two sort orders, create_timestamp_asc and _desc, double the reachable window);
  2. fetch plain text for each article with prop=extracts&explaintext (TextExtracts gives full text for one page per request);
  3. write one JSON line per article: lang, pageid, title, wordcount, text.
No dump download or wikitext parsing is needed. Editions: EDITIONS below (the editions not covered by wikipedia-dumps and
wikipedia-multilingual-dumps). The same code with another lang list reproduces the cut for English and the other 38.

fetch(out_dir, limit=None)
  limit=N    -> sample: N articles from the first two editions in EDITIONS (simple English, Armenian)
  limit=None -> every reachable article of every edition in EDITIONS (resumable per edition via <lang>.jsonl)
"""

import json
from pathlib import Path

from ofd import http

EDITIONS = [
    "simple",
    "hy",
    "ka",
    "ta",
    "ml",
    "te",
    "mr",
    "ur",
    "kk",
    "uz",
    "eu",
    "gl",
    "az",
    "be",
    "mk",
    "lv",
    "bs",
    "af",
    "sq",
    "la",
    "nn",
    "cy",
    "ne",
    "kn",
    "gu",
    "pa",
    "lb",
    "my",
    "mn",
    "sw",
    "tl",
    "ckb",
    "arz",
    "azb",
    "sh",
    "ceb",
    "war",
]
TOPIC = "articletopic:business-and-economics"
SORTS = ["create_timestamp_asc", "create_timestamp_desc"]


def _api(lang):
    return "https://%s.wikipedia.org/w/api.php" % ("simple" if lang == "simple" else lang)


def _articles(lang, want):
    """Yield articles labelled business-and-economics. TextExtracts returns full text for one page per request only,
    so titles come from the search listing (500 per request) and each text from its own extracts request."""
    seen = set()
    for sort in SORTS:
        off = 0
        while off < 10000:
            r = http.get_json(
                _api(lang),
                params={
                    "action": "query",
                    "format": "json",
                    "list": "search",
                    "srsearch": TOPIC,
                    "srnamespace": 0,
                    "srlimit": 500,
                    "sroffset": off,
                    "srsort": sort,
                    "srprop": "wordcount",
                },
                timeout=90,
            )
            hits = (r.get("query") or {}).get("search") or []
            if not hits:
                break
            for h in hits:
                if h["pageid"] in seen:
                    continue
                seen.add(h["pageid"])
                e = http.get_json(
                    _api(lang),
                    params={
                        "action": "query",
                        "format": "json",
                        "prop": "extracts",
                        "explaintext": 1,
                        "exsectionformat": "plain",
                        "pageids": h["pageid"],
                    },
                    timeout=90,
                )
                page = ((e.get("query") or {}).get("pages") or {}).get(str(h["pageid"])) or {}
                text = page.get("extract") or ""
                yield {"lang": lang, "pageid": h["pageid"], "title": h["title"], "words": len(text.split()), "text": text}
                if want and len(seen) >= want:
                    return
            if "continue" not in r:
                break
            off += 500
        if len(seen) < 9000:  # window not exhausted: the second sort order would only repeat the same articles
            break


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    langs = EDITIONS[:2] if limit is not None else EDITIONS
    files, n = [], 0
    for lang in langs:
        dest = out_dir / ("%s.jsonl" % lang)
        if limit is None and dest.exists():
            files.append(str(dest))
            continue
        tmp = dest.with_suffix(".part")
        k = 0
        with open(tmp, "w", encoding="utf-8") as fh:
            for rec in _articles(lang, limit):
                fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
                k += 1
        tmp.replace(dest)
        files.append(str(dest))
        n += k
    return {"files": files, "records": n, "notes": "%d articles from editions %s" % (n, ", ".join(langs))}
