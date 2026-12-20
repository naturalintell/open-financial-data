"""Fetch fsb-crypto-and-stablecoin-publications: Financial Stability Board publications on crypto-assets and global stablecoins.

The FSB topic page https://www.fsb.org/work-of-the-fsb/financial-innovation-and-structural-change/crypto-assets-and-global-stablecoins/
links every publication page (2018 to present: stablecoin recommendations, crypto-asset regulatory framework,
DeFi risks, IMF-FSB synthesis paper, G20 roadmap status reports, thematic reviews). Each publication page links
the report PDFs under https://www.fsb.org/uploads/. The fetcher saves the PDF(s) of each publication plus the
publication page HTML (title, date, summary). PDF text extraction is a later stage.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the N oldest publication pages with their PDFs
  limit=None -> every publication page listed on the topic page (resumable: existing files skipped)
"""

import json
import re
from pathlib import Path

from ofd import http

TOPIC = "https://www.fsb.org/work-of-the-fsb/financial-innovation-and-structural-change/crypto-assets-and-global-stablecoins/"
PUB_RE = re.compile(r'href="(https://www\.fsb\.org/20\d\d/\d\d/[a-z0-9-]+/)"')
PDF_RE = re.compile(r'href="(https://www\.fsb\.org/uploads/[^"]+?\.pdf)"')
# Topic page also lists unrelated FSB items (G-SIB list, annual report); keep every linked publication, tag by slug in the manifest.


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    topic = http.get_text(TOPIC, max_bytes=5_000_000)
    (out_dir / "topic_page.html").write_text(topic, encoding="utf-8")
    pubs = sorted(set(PUB_RE.findall(topic)))
    if limit is not None:
        pubs = pubs[:limit]
    files, manifest, total = [], [], 0
    for url in pubs:
        slug = "-".join(url.rstrip("/").split("/")[-3:])
        page = out_dir / "pages" / (slug + ".html")
        if not page.exists():
            http.download(url, page)
        html = page.read_text(encoding="utf-8", errors="replace")
        title = re.search(r"<title>(.*?)</title>", html, flags=re.S)
        pdfs = sorted(set(PDF_RE.findall(html)))
        entry = {"url": url, "title": re.sub(r"\s+", " ", title.group(1)).strip() if title else "", "pdfs": []}
        for pdf in pdfs:
            dest = out_dir / "pdf" / pdf.rsplit("/", 1)[-1]
            if not dest.exists():
                try:
                    http.download(pdf, dest)
                except http.FetchError:
                    continue
            files.append(str(dest))
            total += dest.stat().st_size
            entry["pdfs"].append(pdf)
        manifest.append(entry)
    (out_dir / "manifest.jsonl").write_text("".join(json.dumps(m, ensure_ascii=False) + "\n" for m in manifest), encoding="utf-8")
    return {
        "files": files[:25] + [str(out_dir / "manifest.jsonl")],
        "records": len(files),
        "notes": "%d publication pages, %d PDFs, %.1f MB" % (len(pubs), len(files), total / 1e6),
    }
