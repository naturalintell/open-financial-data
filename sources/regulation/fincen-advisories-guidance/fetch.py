"""Fetch fincen-advisories-guidance: FinCEN advisories, bulletins, fact sheets and guidance pages.

FinCEN (Treasury) turns the Bank Secrecy Act (31 USC 5311 ff.) and 31 CFR Chapter X into
guidance: red-flag advisories, FAQs, administrative rulings, SAR/CTR filing instructions and
BSA E-Filing technical specs. This fetcher crawls the listing page(s) and saves each linked
page/PDF so the text can be parsed later.

fetch(out_dir, limit=None)
  limit=N    -> sample: about N linked documents (two of them landing pages, whose PDFs are followed too)
  limit=None -> all listing pages (?page=0..N until empty) and every linked document (resumable)
"""

import json
import re
from pathlib import Path

from ofd import http

BASE = "https://www.fincen.gov"
LIST = BASE + "/resources/advisoriesbulletinsfact-sheets"


def _links(html):
    """Document links on a listing page; the site is minified so attribute quotes are optional."""
    out = re.findall(r"href=[\"']?(/system/files/[^\s\"'>#]+)", html)
    out += [
        l
        for l in re.findall(r"href=[\"']?(/[a-z0-9][^\s\"'>#?]*)", html)
        if re.match(
            r"/(resources/advisories/|fact-sheet|fincen-notice|fin-\d|fincen-advisory|fincen-bulletin|advisory|guidance|administrative-ruling|fincen-ruling|frequently-asked)",
            l,
        )
    ]
    return list(dict.fromkeys(l.rstrip("/") for l in out))


def _pdfs_on_page(html):
    """PDF attachments on an advisory landing page (the advisory text itself is the PDF)."""
    return [l.rstrip("/") for l in dict.fromkeys(re.findall(r"href=[\"']?(/system/files/[0-9][^\s\"'>#]+\.pdf)", html))]


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    (out_dir / "docs").mkdir(parents=True, exist_ok=True)
    (out_dir / "lists").mkdir(parents=True, exist_ok=True)
    seen, pages = [], 0

    def crawl(url, paged):
        nonlocal pages
        page = 0
        while True:
            html = http.get_text(url, params={"page": page} if paged else None, timeout=120)
            (out_dir / "lists" / ("%s-%03d.html" % (url.rsplit("/", 1)[-1], page))).write_text(html, encoding="utf-8")
            pages += 1
            new = [l for l in _links(html) if l not in seen]
            seen.extend(new)
            if not paged or not new or page >= 80 or (limit and len(seen) >= limit):
                return
            page += 1

    crawl(LIST, False)  # alerts, notices, bulletins, fact sheets
    if not limit or len(seen) < limit:
        crawl(LIST + "/advisories", True)
    todo = list(seen)
    if limit:
        pages_ = [l for l in seen if not l.startswith("/system/")]
        todo = [l for l in seen if l not in pages_][: max(limit - 2, 1)] + pages_[:2]  # exercise the landing-page path too
    files = []
    with (out_dir / "manifest.jsonl").open("w", encoding="utf-8") as man:
        i = 0
        while i < len(todo):
            l = todo[i]
            i += 1
            name = re.sub(r"[^A-Za-z0-9._-]+", "_", l.strip("/"))[-150:]
            if not name.endswith(".pdf"):
                name += ".html"
            dest = out_dir / "docs" / name
            if not dest.exists():
                try:
                    http.download(BASE + l, dest, timeout=300)
                except http.FetchError as e:
                    man.write(json.dumps({"url": l, "error": str(e)[:200]}) + "\n")
                    continue
            man.write(json.dumps({"url": l, "file": name, "bytes": dest.stat().st_size}) + "\n")
            files.append(str(dest))
            if name.endswith(".html"):  # advisory landing page: follow it to its PDF
                for pdf in _pdfs_on_page(dest.read_text(encoding="utf-8", errors="replace")):
                    if pdf not in todo:
                        todo.append(pdf)
    return {"files": files[:20], "records": len(files), "notes": "%d documents from %d listing pages" % (len(files), pages)}
