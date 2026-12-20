"""Fetch france-cour-des-comptes-and-crc-reports: reports of the French Cour des comptes and the regional and
territorial chambers of accounts (CRTC): audits of communes, departments, regions, hospitals, public enterprises,
social-security bodies and the State accounts, with the audited body's reply.

Route (keyless, robots.txt allows /fr/publications and /sites/default/files):
  1. https://www.ccomptes.fr/sitemap_publication/sitemap.xml        ~38,600 publication pages
  2. publication page  -> links /fr/documents/<id>   (one per report, annex, reply)  or direct /sites/default/files/*.pdf
  3. /fr/documents/<id> -> href="/sites/default/files/.../<name>.pdf"

  limit=N    -> sample mode: N publications spread evenly across the sitemap (all eras and all chambers)
  limit=None -> every publication: meta/<slug>.json (title, lastmod, document ids) and pdf/<slug>/<file>.pdf
                 (resumable: existing files are skipped)
"""

import json
import re
from pathlib import Path
from urllib.parse import quote, unquote

from ofd import http

BASE = "https://www.ccomptes.fr"
SITEMAP = BASE + "/sitemap_publication/sitemap.xml"
ENTRY = re.compile(r"<loc>([^<]+)</loc>(?:(?!</url>).)*?<lastmod>([^<]+)</lastmod>", re.S)
DOC = re.compile(r"/fr/documents/\d+")
PDF = re.compile(r'href="(/sites/default/files/[^"]+\.pdf)"', re.I)
TITLE = re.compile(r"<title>([^<]*)</title>")


def _pdf_links(html):
    return sorted(set(PDF.findall(html)))


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    (out_dir / "meta").mkdir(parents=True, exist_ok=True)
    pubs = ENTRY.findall(http.get_text(SITEMAP))
    if not pubs:
        raise http.FetchError("no publications in the sitemap (layout changed?)", None, SITEMAP)
    if limit is not None:
        step = max(1, len(pubs) // max(1, limit))
        pubs = pubs[::step][:limit]
    files, npub, npdf, nbytes = [], 0, 0, 0
    for url, lastmod in pubs:
        slug = url.rstrip("/").split("/")[-1][:120]
        meta = out_dir / "meta" / (slug + ".json")
        try:
            if meta.exists():
                rec = json.loads(meta.read_text(encoding="utf-8"))
            else:
                html = http.get_text(url)
                t = TITLE.search(html)
                pdfs = _pdf_links(html)
                docs = sorted(set(DOC.findall(html)))
                for d in docs:
                    pdfs += _pdf_links(http.get_text(BASE + d))
                rec = {
                    "url": url,
                    "lastmod": lastmod,
                    "title": t.group(1).strip() if t else "",
                    "documents": docs,
                    "pdfs": sorted(set(pdfs)),
                }
                meta.write_text(json.dumps(rec, ensure_ascii=False), encoding="utf-8")
        except http.FetchError as e:
            if e.status in (404, 410):
                continue
            raise
        npub += 1
        if len(files) < 20:
            files.append(str(meta))
        for p in rec["pdfs"]:
            dest = out_dir / "pdf" / slug / unquote(p.rsplit("/", 1)[1])
            if dest.exists():
                npdf += 1
                continue
            try:
                info = http.download(BASE + quote(p, safe="/%"), dest, resume=False, retries=2, timeout=180)
            except http.FetchError as e:
                if e.status in (403, 404):
                    continue
                raise
            npdf += 1
            nbytes += info["bytes"]
            if len(files) < 20:
                files.append(str(dest))
    return {"files": files, "records": npub, "notes": "%d publications, %d PDFs, %d bytes downloaded this run" % (npub, npdf, nbytes)}
