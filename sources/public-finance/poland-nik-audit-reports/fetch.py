"""Fetch poland-nik-audit-reports: Najwyzsza Izba Kontroli (Supreme Audit Office of Poland), published audit results.

Every audit has a page https://www.nik.gov.pl/kontrole/wyniki-kontroli-nik/kontrole,<id>.html (ids 1 to about 26,600,
dense) carrying the title, registry number (Nr ewidencyjny), thematic area (Dzial tematyczny:
"finanse publiczne", "budzet", "Skarb Panstwa", "zdrowie", ...), publication date and links to the PDFs:
the audit report ("Informacja o wynikach kontroli") and its attachments. Per-unit post-audit findings
("wystapienia pokontrolne") sit on separate /kontrole/<reg no>/<unit>/ pages that this fetcher does not follow.
The PDFs are fetched through /kontrole/wyniki-kontroli-nik/pobierz,...pdf links on that page.

  pages/<id>.json    metadata parsed from the page
  text/<id>_<k>.txt  pdftotext output of the k-th PDF when `pdftotext` is on PATH (not a repo dependency);
                     otherwise pdf/<id>_<k>.pdf is kept

fetch(out_dir, limit=None)
  limit=N    -> N audit pages spread evenly over id 1..MAX_ID (every year, every thematic area)
  limit=None -> every id, resumable (existing pages/<id>.json are skipped); each audit's PDFs capped at MAX_PDFS
"""

import html
import json
import re
import shutil
import subprocess
from pathlib import Path

from ofd import http

HOST = "https://www.nik.gov.pl"
PAGE = HOST + "/kontrole/wyniki-kontroli-nik/kontrole,%d.html"
MAX_ID = 26700
MAX_PDFS = 30
MAX_PDF_BYTES = 80_000_000


def _text(fragment):
    return html.unescape(re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", fragment))).strip()


def _parse(page_html):
    """Registry number, publication date and thematic area from the <p class="info"> block."""

    def field(label):
        m = re.search(label + r"\s*:\s*([^<]*)", page_html)
        return html.unescape(m.group(1)).strip() if m else None

    title = re.search(r"<title>(.*?)</title>", page_html, re.S)
    return {
        "title": _text(title.group(1)).split(" - Najwy")[0] if title else None,
        "reg_no": field("Nr ewidencyjny"),
        "published": field("Data publikacji"),
        "topic": field("Dział tematyczny"),
    }


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    for d in ("pages", "text", "pdf"):
        (out_dir / d).mkdir(parents=True, exist_ok=True)
    have = shutil.which("pdftotext") is not None
    if limit is None:
        ids = range(1, MAX_ID + 1)
    else:
        step = max(1, MAX_ID // limit)
        ids = list(range(step // 2 + 1, MAX_ID + 1, step))[:limit]
    audits = npdf = chars = missing = 0
    files = []
    for i in ids:
        meta_path = out_dir / "pages" / ("%d.json" % i)
        if meta_path.exists():
            continue
        try:
            page = http.get(PAGE % i, timeout=90).text
        except http.FetchError as e:
            if e.status in (404, 410):
                missing += 1
                continue
            raise
        meta = _parse(page)
        links = list(dict.fromkeys(re.findall(r'href="(/kontrole/wyniki-kontroli-nik/pobierz,[^"]*?\.pdf)"', page)))[:MAX_PDFS]
        meta.update({"id": i, "pdf_links": links, "texts": []})
        for k, link in enumerate(links):
            try:
                r = http.get(HOST + link, timeout=120)
            except http.FetchError:
                continue
            if r.content[:4] != b"%PDF" or len(r.content) > MAX_PDF_BYTES:
                continue
            pdf = out_dir / "pdf" / ("%d_%d.pdf" % (i, k))
            pdf.write_bytes(r.content)
            npdf += 1
            if have:
                txt = out_dir / "text" / ("%d_%d.txt" % (i, k))
                subprocess.run(["pdftotext", "-q", "-enc", "UTF-8", str(pdf), str(txt)], check=False, timeout=300)
                if txt.exists():
                    n = len(txt.read_text(encoding="utf-8", errors="replace"))
                    meta["texts"].append({"file": txt.name, "chars": n, "pdf_bytes": len(r.content)})
                    chars += n
                    files.append(str(txt))
                pdf.unlink()
            else:
                files.append(str(pdf))
        meta_path.write_text(json.dumps(meta, ensure_ascii=False), encoding="utf-8")
        audits += 1
    return {
        "files": files[:50],
        "records": audits,
        "notes": "%d audit pages, %d pdfs, %d text chars, %d missing ids, pdftotext=%s" % (audits, npdf, chars, missing, have),
    }
