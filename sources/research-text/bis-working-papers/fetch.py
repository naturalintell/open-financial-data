"""Fetch bis-working-papers: BIS Working Papers (No. 1 to present) as PDFs.

The BIS Drupal sitemap (https://www.bis.org/default/sitemap.xml?page=N) lists every publication page; the
working-paper pages are /publications/working-paper-<NNNN>-<slug> and the PDF is the same URL plus ".pdf".

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the index of all working papers plus the first N PDFs (newest first)
  limit=None -> every PDF, resumable (existing files are skipped)
"""

import json
import re
from pathlib import Path

from ofd import http

SITEMAP = "https://www.bis.org/default/sitemap.xml"
WP = re.compile(r"/publications/working-paper-(\d+)-")


def list_papers():
    papers = {}
    root = http.get_text(SITEMAP)
    pages = re.findall(r"<loc>([^<]+)</loc>", root)
    for page in pages:
        xml = http.get_text(page)
        for loc in re.findall(r"<loc>([^<]+)</loc>", xml):
            m = WP.search(loc)
            if m:
                papers[int(m.group(1))] = loc
    return [(n, papers[n]) for n in sorted(papers, reverse=True)]


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    papers = list_papers()
    index = out_dir / "index.jsonl"
    with open(index, "w", encoding="utf-8") as fh:
        for n, url in papers:
            fh.write(json.dumps({"number": n, "page": url, "pdf": url + ".pdf"}) + "\n")
    files, total = [str(index)], 0
    chosen = papers if limit is None else papers[:limit]
    for n, url in chosen:
        dest = out_dir / "pdf" / ("work%04d.pdf" % n)
        if not dest.exists():
            try:
                http.download(url + ".pdf", dest)
            except http.FetchError as e:
                files.append("skipped %d: %s" % (n, e))
                continue
        files.append(str(dest))
        total += dest.stat().st_size
    return {
        "files": files[:60],
        "records": len(chosen),
        "notes": "%d working papers listed in the sitemap; %.1f MB of PDFs fetched" % (len(papers), total / 1e6),
    }
