"""Fetch arxiv-financial-corpus-papers: arXiv papers that introduce or describe financial corpora, datasets and LLMs.

Records are arXiv Atom entries (title, abstract, authors, categories, dates, arXiv id) for searches such as
"financial AND corpus", "financial language model pretraining", "earnings call dataset". The abstracts state the corpus sizes
(tokens, GB, documents), so this is the paper-side reference for the size benchmark. API: https://info.arxiv.org/help/api/

fetch(out_dir, limit=None)
  limit=N    -> N results for the first 2 queries
  limit=None -> every query, up to 10 pages of 100 results each (arXiv asks for one request every 3 seconds)
Raw Atom XML pages are saved unparsed, plus papers.jsonl (id, title, summary, published, categories).
"""

import json
import re
import time
from html import unescape
from pathlib import Path

from ofd import http

API = "http://export.arxiv.org/api/query"
QUERIES = [
    'all:"financial" AND all:"corpus"',
    'all:"financial" AND all:"pre-training" AND all:"language model"',
    'all:"financial" AND all:"dataset" AND all:"LLM"',
    'all:"earnings call" AND all:"dataset"',
    'all:"SEC filings" AND all:"dataset"',
    'all:"financial news" AND all:"dataset"',
    'all:"financial" AND all:"benchmark" AND all:"language model"',
    'all:"financial sentiment" AND all:"dataset"',
    'all:"Chinese financial" AND all:"corpus"',
    'all:"multilingual" AND all:"financial" AND all:"dataset"',
]
PAGE = 100
MAX_PAGES = 10


def _entries(xml):
    for m in re.finditer(r"<entry>(.*?)</entry>", xml, re.S):
        e = m.group(1)
        g = lambda tag, e=e: (re.search(r"<%s[^>]*>(.*?)</%s>" % (tag, tag), e, re.S) or [None, ""])[1]
        yield {
            "id": g("id").strip().rsplit("/abs/", 1)[-1],
            "title": unescape(" ".join(g("title").split())),
            "summary": unescape(" ".join(g("summary").split())),
            "published": g("published").strip(),
            "updated": g("updated").strip(),
            "authors": [unescape(a.strip()) for a in re.findall(r"<name>(.*?)</name>", e, re.S)][:12],
            "categories": re.findall(r'<category term="([^"]+)"', e),
        }


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    seen, files, calls = {}, [], 0
    queries = QUERIES if limit is None else QUERIES[:2]
    for qi, q in enumerate(queries):
        pages = MAX_PAGES if limit is None else 1
        for p in range(pages):
            if calls:
                time.sleep(3.1)
            calls += 1
            size = PAGE if limit is None else limit
            xml = http.get_text(
                API, params={"search_query": q, "start": p * PAGE, "max_results": size, "sortBy": "relevance", "sortOrder": "descending"}
            )
            raw = out_dir / ("atom_q%02d_p%02d.xml" % (qi, p))
            raw.write_text(xml, encoding="utf-8")
            files.append(str(raw))
            got = list(_entries(xml))
            for e in got:
                e["query"] = q
                seen.setdefault(e["id"], e)
            total = re.search(r"<opensearch:totalResults[^>]*>(\d+)<", xml)
            if len(got) < size or (total and (p + 1) * PAGE >= int(total.group(1))):
                break
    dest = out_dir / "papers.jsonl"
    dest.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in seen.values()), encoding="utf-8")
    files.append(str(dest))
    return {
        "files": files,
        "records": len(seen),
        "notes": "%d unique papers from %d queries (%d API calls)" % (len(seen), len(queries), calls),
    }
