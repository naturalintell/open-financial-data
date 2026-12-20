"""Fetch esma-consultation-responses: ESMA public consultations, call-for-evidence pages and every published response.

  - pages/<slug>.html          the consultation page (dates, topic, linked documents)
  - docs/<slug>/<file>         the consultation paper / call for evidence PDF (files under /sites/default/files)
  - responses/<slug>/<file>    each stakeholder response (files under /system/files/webform/..., docx/pdf/xlsx)
  - index.jsonl                one line per consultation: slug, title, url, document urls, response urls

fetch(out_dir, limit=None)
  limit=N    -> sample: the N newest consultations that already have responses, at most 4 responses each
  limit=None -> the whole listing (about 80 consultations), every response (resumable by file)
"""

import html as _html
import json
import re
from pathlib import Path
from urllib.parse import unquote, urljoin

from ofd import http

BASE = "https://www.esma.europa.eu"
LIST = BASE + "/press-news/consultations"


def _listing():
    seen = []
    page = 0
    while True:
        t = http.get_text(LIST, params={"page": page})
        new = [h for h in dict.fromkeys(re.findall(r'href="(/press-news/consultations/[^"#?]+)"', t)) if h not in seen]
        if not new:
            return seen
        seen += new
        page += 1


def _name(url):
    n = unquote(url.rsplit("/", 1)[-1])
    return re.sub(r"[^A-Za-z0-9._-]+", "_", n)[:150] or "file"


def fetch(out_dir, limit=None):
    out = Path(out_dir)
    for s in ("pages", "docs", "responses"):
        (out / s).mkdir(parents=True, exist_ok=True)
    cons = _listing()
    index, nfiles, files = [], 0, []
    for href in cons:
        if limit and len(index) >= limit:
            break  # sample: stop once N consultations that have published responses are found
        slug = href.rsplit("/", 1)[-1]
        t = http.get_text(BASE + href)
        (out / "pages" / (slug + ".html")).write_text(t, encoding="utf-8")
        title = re.search(r"<title>([^<]*)</title>", t)
        links = list(dict.fromkeys(re.findall(r'href="([^"]+\.(?:pdf|docx?|xlsx?|zip))"', t, re.I)))
        resp = [urljoin(BASE, l) for l in links if "/system/files/webform" in l]
        docs = [
            urljoin(BASE, l)
            for l in links
            if "/system/files/webform" not in l and "/sites/default/files/" in l and not l.endswith("public_consultations.pdf")
        ]
        if limit and not resp:
            continue  # open consultations have no responses yet; keep scanning for ones that do
        index.append(
            {
                "slug": slug,
                "url": BASE + href,
                "title": _html.unescape(title.group(1)).strip() if title else "",
                "documents": docs,
                "responses": resp,
            }
        )
        todo = [("docs", u) for u in docs[:6]] + [("responses", u) for u in (resp[:4] if limit else resp)]
        for kind, u in todo:
            dest = out / kind / slug / _name(u)
            if dest.exists():
                continue
            try:
                http.download(u, dest, max_bytes=4_000_000 if limit else None, resume=False)
            except http.FetchError as e:
                if e.status in (403, 404):
                    continue
                raise
            nfiles += 1
            files.append(str(dest))
    (out / "index.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in index), encoding="utf-8")
    nresp = sum(len(r["responses"]) for r in index)
    return {
        "files": files[:20],
        "records": len(index),
        "notes": "%d consultations, %d response links listed, %d files downloaded" % (len(index), nresp, nfiles),
    }
