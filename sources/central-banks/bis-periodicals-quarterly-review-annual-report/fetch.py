"""Fetch bis-periodicals-quarterly-review-annual-report: BIS Quarterly Review issues, BIS Papers, BIS Bulletins, Annual Reports, CGFS papers, FSI Insights/Briefs/Papers, IFC publications and CPMI Briefs as PDFs.

The BIS Drupal sitemap (https://www.bis.org/default/sitemap.xml, 4 pages) lists every publication page. Item pages are
  /publications/qr-<YYYYMM>                    Quarterly Review issue (whole-issue PDF; article sub-pages are skipped)
  /publications/paper-<N>-<slug>               BIS Papers
  /publications/bulletin-<N>-<slug>            BIS Bulletins
  /publications/annual-report-<YYYY>           BIS Annual Report (Annual Economic Report plus governance and accounts)
  /publications/cgfs-paper-<N>-<slug>          Committee on the Global Financial System papers
  /publications/fsi-insight|fsi-brief|fsi-paper-<N>-<slug>   Financial Stability Institute
  /publications/ifc-bulletin|ifc-working-paper|ifc-report-<N>-<slug>   Irving Fisher Committee (central bank statistics)
  /publications/cpmi-brief-<N>-<slug>          CPMI briefs
and the PDF is the same URL plus ".pdf". Working Papers are in the sibling source bis-working-papers and are not fetched here.

fetch(out_dir, limit=None)
  limit=N    -> index of all items plus about N PDFs, spread round-robin over the kinds (newest first), skipping annual reports (up to 33 MB each)
  limit=None -> every PDF, resumable
"""

import json
import re
from pathlib import Path

from ofd import http

SITEMAP = "https://www.bis.org/default/sitemap.xml"
KINDS = [
    ("qr", re.compile(r"/publications/(qr-[0-9]{6})$")),
    ("bis-paper", re.compile(r"/publications/(paper-[0-9]+-[^/]+)$")),
    ("bulletin", re.compile(r"/publications/(bulletin-[0-9]+-[^/]+)$")),
    ("annual-report", re.compile(r"/publications/(annual-report-[0-9]{4})$")),
    ("cgfs-paper", re.compile(r"/publications/(cgfs-paper-[0-9]+-[^/]+)$")),
    ("fsi", re.compile(r"/publications/(fsi-(?:insight|brief|paper)-[0-9]+-[^/]+)$")),
    ("ifc", re.compile(r"/publications/(ifc-(?:bulletin|working-paper|report)-[0-9]+-[^/]+)$")),
    ("cpmi-brief", re.compile(r"/publications/(cpmi-brief-[0-9]+-[^/]+)$")),
]


def _sortkey(slug):
    m = re.search(r"-(\d+)(?:-|$)", slug)
    return int(m.group(1)) if m else 0


def list_items():
    items = {k: [] for k, _ in KINDS}
    root = http.get_text(SITEMAP)
    for page in re.findall(r"<loc>([^<]+)</loc>", root):
        for loc in re.findall(r"<loc>([^<]+)</loc>", http.get_text(page)):
            for kind, rx in KINDS:
                m = rx.search(loc)
                if m:
                    items[kind].append((m.group(1), loc))
                    break
    for kind in items:
        items[kind] = sorted(set(items[kind]), key=lambda t: _sortkey(t[0]), reverse=True)
    return items


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    (out_dir / "pdf").mkdir(parents=True, exist_ok=True)
    items = list_items()
    index = out_dir / "index.jsonl"
    with open(index, "w", encoding="utf-8") as fh:
        for kind, rows in items.items():
            for slug, url in rows:
                fh.write(json.dumps({"kind": kind, "id": slug, "page": url, "pdf": url + ".pdf"}) + "\n")
    chosen = []
    if limit is None:
        chosen = [(k, s, u) for k, rows in items.items() for s, u in rows]
    else:
        queues = [[(k, s, u) for s, u in rows] for k, rows in items.items() if k != "annual-report"]
        i = 0
        while len(chosen) < limit and any(queues):
            q = queues[i % len(queues)]
            if q:
                chosen.append(q.pop(0))
            i += 1
    files, n = [str(index)], 0
    for kind, slug, url in chosen:
        dest = out_dir / "pdf" / (slug[:120] + ".pdf")
        if not dest.exists():
            try:
                http.download(url + ".pdf", dest, timeout=300)
            except http.FetchError as e:
                if e.status in (403, 404):
                    continue
                raise
            if dest.read_bytes()[:4] != b"%PDF":
                dest.unlink()
                continue
        files.append(str(dest))
        n += 1
    return {"files": files, "records": n, "notes": "%d items listed in the sitemap" % sum(len(v) for v in items.values())}
