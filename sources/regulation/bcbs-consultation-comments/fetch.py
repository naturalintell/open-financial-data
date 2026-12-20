"""Fetch bcbs-consultation-comments: public comments received on Basel Committee (BCBS) consultative documents.

BCBS publication numbers run d1..d6xx. For each number the page
  https://www.bis.org/bcbs/publ/comments/d{N}/overview.htm
exists only when the document was consulted on; it redirects to the consultation page that lists every
published comment letter as a PDF (https://www.bis.org/YYYY-MM/<submitter>.pdf). We save
  - pages/d{N}.html     the consultation page (title, dates, list of respondents)
  - comments/d{N}/<file>.pdf   each comment letter
  - index.jsonl         one line per consultation with its comment urls

fetch(out_dir, limit=None)
  limit=N    -> sample: scan downward from d MAXN until N consultations are found, at most 4 letters each
  limit=None -> d1..MAXN, all letters (resumable by file)
"""

import json
import re
from pathlib import Path

from ofd import http

BASE = "https://www.bis.org"
MAXN = 680
PDF = re.compile(r'href="((?:https://www\.bis\.org)?/(?:20\d\d-\d\d|publ/bcbs[^"/]*|bcbs/publ/comments)/[^"]+\.pdf)"')


def fetch(out_dir, limit=None):
    out = Path(out_dir)
    for s in ("pages", "comments"):
        (out / s).mkdir(parents=True, exist_ok=True)
    index, nfiles, files = [], 0, []
    for n in range(MAXN, 0, -1):
        if limit and len(index) >= limit:
            break
        try:
            t = http.get_text("%s/bcbs/publ/comments/d%d/overview.htm" % (BASE, n))
        except http.FetchError as e:
            if e.status == 404:
                continue
            raise
        title = re.search(r"<title>([^<]*)</title>", t)
        urls = [u if u.startswith("http") else BASE + u for u in dict.fromkeys(PDF.findall(t))]
        # the first pdf link is usually the consultative document itself; keep it apart
        main = [u for u in urls if "/publications/" in u]
        urls = [u for u in urls if "/publications/" not in u]
        (out / "pages" / ("d%d.html" % n)).write_text(t, encoding="utf-8")
        index.append(
            {"bcbs_number": "d%d" % n, "title": (title.group(1).strip() if title else ""), "document_urls": main, "comment_urls": urls}
        )
        for u in urls[:4] if limit else urls:
            dest = out / "comments" / ("d%d" % n) / u.rsplit("/", 1)[-1]
            if dest.exists():
                continue
            try:
                http.download(u, dest, max_bytes=3_000_000 if limit else None, resume=False)
            except http.FetchError as e:
                if e.status in (403, 404, 429, None):  # missing or transient: rerun resumes
                    continue
                raise
            nfiles += 1
            files.append(str(dest))
    (out / "index.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in index), encoding="utf-8")
    return {
        "files": files[:20],
        "records": len(index),
        "notes": "%d consultations, %d comment urls, %d letters downloaded"
        % (len(index), sum(len(r["comment_urls"]) for r in index), nfiles),
    }
