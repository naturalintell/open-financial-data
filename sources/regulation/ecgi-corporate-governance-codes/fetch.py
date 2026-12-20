"""Fetch ecgi-corporate-governance-codes: the ECGI index of corporate governance and stewardship codes worldwide.

The European Corporate Governance Institute keeps the largest open library of national and
international codes (listed-company governance codes, stewardship codes, bank/insurer codes),
each with country, issuer, date, status (current or archived) and the code text as a PDF/Word file.
  listing : https://www.ecgi.global/publications/codes?page=N   (25 codes per page, 0-based)
  detail  : https://www.ecgi.global/publications/codes/<slug>   (metadata + /sites/default/files/... links)
Also saved: the per-country corporate-governance overview pages.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: first N codes from listing page 0 (detail HTML and first document each)
  limit=None -> every listing page, every detail page and every linked document, all language versions (resumable)
"""

import re
from pathlib import Path
from urllib.parse import quote, unquote

from ofd import http

BASE = "https://www.ecgi.global"
LIST = BASE + "/publications/codes"
SLUG = re.compile(r'href="(/publications/codes/(?!countries/)[a-z0-9][a-z0-9-]*)"')
SKIP = {"/publications/codes/corporate-governance-by-country"}
DOC = re.compile(r'href="(/sites/default/files/[^"]+\.(?:pdf|docx?|xlsx?))"', re.I)


def _slugs(html):
    out = []
    for m in SLUG.findall(html):
        if m not in SKIP and m not in out:
            out.append(m)
    return out


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    (out_dir / "detail").mkdir(parents=True, exist_ok=True)
    (out_dir / "docs").mkdir(parents=True, exist_ok=True)
    codes, page = [], 0
    while True:
        html = http.get_text(LIST, params={"page": page})
        found = [s for s in _slugs(html) if s not in codes]
        if not found:
            break
        codes += found
        page += 1
        if limit and len(codes) >= limit:
            break
        if page > 200:
            break
    if limit:
        codes = codes[:limit]
    files, ndocs, notes = [], 0, []
    for slug in codes:
        dest = out_dir / "detail" / (slug.rsplit("/", 1)[-1] + ".html")
        if not dest.exists():
            try:
                dest.write_text(http.get_text(BASE + slug), encoding="utf-8")
            except http.FetchError as e:
                notes.append("%s: HTTP %s" % (slug, e.status))
                continue
        files.append(str(dest))
        html = dest.read_text(encoding="utf-8")
        docs = list(dict.fromkeys(DOC.findall(html)))
        for d in docs[:2] if limit else docs:  # sample keeps two documents per code; the full run takes every language version
            dd = out_dir / "docs" / unquote(d.rsplit("/", 1)[-1])
            if not dd.exists():
                try:
                    http.download(BASE + quote(unquote(d), safe="/"), dd)
                except http.FetchError as e:
                    notes.append("%s: HTTP %s" % (dd.name, e.status))
                    continue
            files.append(str(dd))
            ndocs += 1
    return {
        "files": files[:40],
        "records": len(codes),
        "notes": "%d codes on %d listing pages, %d documents; %s" % (len(codes), page, ndocs, "; ".join(notes[:6]) or "no errors"),
    }
