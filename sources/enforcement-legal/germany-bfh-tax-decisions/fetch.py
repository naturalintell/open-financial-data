"""Fetch germany-bfh-tax-decisions: Bundesfinanzhof (German Federal Fiscal Court) decisions.

Source: rechtsprechung-im-internet.de, the federal courts' official open decision database.
  rii-toc.xml lists every decision of every federal court (about 85k items); we keep the
  BFH items (gericht starts with "BFH"), newest first, and download each decision zip
  (one XML per decision with norms, headnotes, Tenor, Tatbestand, Entscheidungsgruende).

fetch(out_dir, limit=None)
  limit=N    -> the N newest BFH decisions
  limit=None -> every BFH decision in the TOC (about 11.8k; resumable, existing zips skipped)
"""

import json
import re
from pathlib import Path

from ofd import http

TOC = "https://www.rechtsprechung-im-internet.de/rii-toc.xml"
ITEM = re.compile(r"<item>(.*?)</item>", re.S)


def _tag(block, name):
    m = re.search(r"<%s>(.*?)</%s>" % (name, name), block, re.S)
    return m.group(1).strip() if m else ""


def bfh_index():
    xml = http.get(TOC, timeout=180).text
    rows = []
    for block in ITEM.findall(xml):
        court = _tag(block, "gericht")
        if not court.startswith("BFH"):
            continue
        link = _tag(block, "link").replace("http://", "https://")
        rows.append(
            {
                "court": court,
                "date": _tag(block, "entsch-datum"),
                "file_number": _tag(block, "aktenzeichen"),
                "url": link,
                "modified": _tag(block, "modified"),
            }
        )
    rows.sort(key=lambda r: r["date"], reverse=True)
    return rows


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    (out_dir / "decisions").mkdir(parents=True, exist_ok=True)
    rows = bfh_index()
    todo = rows if limit is None else rows[:limit]
    (out_dir / "bfh_index.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
    files, n = [], 0
    for r in todo:
        dest = out_dir / "decisions" / r["url"].rsplit("/", 1)[-1]
        if not dest.exists():
            try:
                http.download(r["url"], dest, retries=2)
            except http.FetchError as e:
                if e.status == 404:
                    continue
                raise
        files.append(str(dest))
        n += 1
    return {"files": files[:20], "records": n, "notes": "%d BFH decisions downloaded of %d in the TOC" % (n, len(rows))}
