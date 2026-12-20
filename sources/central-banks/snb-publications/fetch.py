"""Fetch snb-publications: Swiss National Bank monetary policy assessments (press releases), speeches and the Quarterly Bulletin, as PDFs.

Listing pages (all https://www.snb.ch):
  /en/the-snb/mandates-goals/monetary-policy/decisions                         links to every monetary policy assessment press release (2000-)
  /en/news-publications/speeches~page-0=<N>~                                    paginated list of speeches by Governing Board members (1997-), 37 pages
  /en/news-publications/economy/quarterly-bulletin/quarterly-bulletin~page-1=<N>~ paginated Quarterly Bulletin issues (1983-), 10 pages
Each item page /en/publications/... has a matching PDF asset
  /public/asset/en/www-snb-ch/publications/<same path>/publications0_<lang>/<name>.<lang>.pdf
English first; when a speech has no English version the German, French or Italian PDF is taken. Saved raw with index.jsonl.

fetch(out_dir, limit=None)
  limit=N    -> about N documents spread over the three streams (newest first)
  limit=None -> everything (about 125 assessments, 370 speeches, 170 bulletins); resumable
"""

import json
import re
from pathlib import Path

from ofd import http

BASE = "https://www.snb.ch"
LANGS = ("en", "de", "fr", "it")
ITEM = re.compile(
    r'href="(/en/publications/(?:communication/(?:press-releases(?:-restricted)?|speeches(?:-restricted)?)|quarterly-bulletin)/[^"#?]+)"'
)
STREAMS = [
    ("monetary-policy-assessment", "/en/the-snb/mandates-goals/monetary-policy/decisions", None),
    ("speech", "/en/news-publications/speeches~page-0=%d~", 40),
    ("quarterly-bulletin", "/en/news-publications/economy/quarterly-bulletin/quarterly-bulletin~page-1=%d~", 14),
]


def _items(kind, pattern, pages):
    seen = set()
    for p in range(1, (pages or 1) + 1):
        url = pattern if pages is None else pattern % p
        try:
            html = http.get_text(BASE + url)
        except http.FetchError as e:
            if e.status == 404:
                break
            raise
        found = [x for x in ITEM.findall(html) if x not in seen]
        if not found and pages:
            break
        for path in found:
            seen.add(path)
            if kind == "monetary-policy-assessment" and "/press-releases" not in path:
                continue
            if kind == "speech" and "/speeches" not in path:
                continue
            if kind == "quarterly-bulletin" and "/quarterly-bulletin/" not in path:
                continue
            yield path


def _download_pdf(asset, dest):
    if dest.exists() and dest.stat().st_size > 0:
        return True
    try:
        http.download(BASE + asset, dest)
    except http.FetchError as e:
        if e.status not in (403, 404):
            raise
        return False
    if dest.exists() and dest.read_bytes()[:4] == b"%PDF":
        return True
    if dest.exists():
        dest.unlink()
    return False


def _pdf(path, dest_dir):
    """Download the PDFs of one item, best language first. Returns (list of files, lang).

    The item page lists its assets (a speech can have the text as <name>_1.<lang>.pdf and slides as _2), so the links are
    read from the page; the guessed <name>/publications0_<lang>/<name>.<lang>.pdf pattern is only a fallback."""
    name = path.rsplit("/", 1)[-1]
    prefix = "/public/asset/en/www-snb-ch" + path[len("/en") :] + "/"
    try:
        page = http.get_text(BASE + path)
    except http.FetchError as e:
        if e.status not in (403, 404):
            raise
        page = ""
    found = {}
    for href in re.findall(r'href="(/public/asset/[^"#?]+\.pdf)"', page):
        if not href.startswith(prefix):
            continue
        m = re.search(r"\.(en|de|fr|it)\.pdf$", href)
        if m and href not in found.setdefault(m.group(1), []):
            found[m.group(1)].append(href)
    for lang in LANGS:
        assets = found.get(lang) or ([prefix + "publications0_%s/%s.%s.pdf" % (lang, name, lang)] if not found else [])
        got = []
        for asset in assets:
            dest = dest_dir / asset.rsplit("/", 1)[-1]
            if _download_pdf(asset, dest):
                got.append(dest)
        if got:
            return got, lang
    return [], None


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    pdfs = out_dir / "pdf"
    pdfs.mkdir(parents=True, exist_ok=True)
    index = out_dir / "index.jsonl"
    per = max(1, -(-limit // 3)) if limit is not None else None
    files, n = [], 0
    with open(index, "w", encoding="utf-8") as fh:
        for kind, pattern, pages in STREAMS:
            k = 0
            for path in _items(kind, pattern, pages):
                if per is not None and k >= per:
                    break
                got, lang = _pdf(path, pdfs)
                fh.write(
                    json.dumps(
                        {
                            "kind": kind,
                            "page": BASE + path,
                            "file": got[0].name if got else None,
                            "files": [g.name for g in got],
                            "lang": lang,
                        }
                    )
                    + "\n"
                )
                if got:
                    files += [str(g) for g in got]
                    k += 1
                    n += 1
    return {"files": [str(index)] + files, "records": n, "notes": "PDFs; speeches may be German/French only"}
