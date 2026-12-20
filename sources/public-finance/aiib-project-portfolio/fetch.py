"""Fetch aiib-project-portfolio: Asian Infrastructure Investment Bank project list and project detail pages.

all-projects-data.js is a static JS array (var data=[{...}]) of every AIIB project (approved, proposed, on hold,
cancelled): economy, sector, sovereign/non-sovereign, approved funding, status and detail-page path. Each detail page
holds the project summary, financing plan, E&S category and links to the project documents (PSI, ESIA, ESMP, PAD).

fetch(out_dir, limit=None)
  limit=N    -> sample: the project list JSON plus N detail pages and at most 2 linked PDFs each (1.5 MB cap)
  limit=None -> list plus every detail page (resumable: existing pages skipped)
"""

import json
import re
from pathlib import Path
from urllib.parse import quote

from ofd import http

LIST = "https://www.aiib.org/en/projects/list/.content/all-projects-data.js"


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    (out_dir / "pages").mkdir(parents=True, exist_ok=True)
    (out_dir / "pdf").mkdir(parents=True, exist_ok=True)
    js = http.get_text(LIST, timeout=120)
    m = re.search(r"var\s+data\s*=\s*(\[.*\])\s*;?\s*$", js, re.S)
    if not m:
        raise RuntimeError("all-projects-data.js format changed")
    body = re.sub(r",\s*\]", "]", m.group(1))
    projects = json.loads(body)
    (out_dir / "projects.jsonl").write_text("\n".join(json.dumps(p) for p in projects) + "\n", encoding="utf-8")
    files = [str(out_dir / "projects.jsonl")]
    todo = [p for p in projects if p.get("path")]
    if limit is not None:
        todo = todo[:limit]
    for p in todo:
        dest = out_dir / "pages" / (re.sub(r"[^A-Za-z0-9._-]", "_", p["path"].strip("/")))
        if not dest.exists():
            try:
                http.download("https://www.aiib.org" + p["path"], dest, resume=False)
            except Exception:
                continue
        files.append(str(dest))
        html = dest.read_text(encoding="utf-8", errors="replace")
        hrefs = sorted(set(re.findall(r'href="(/en/projects/details/[^"]*?/_download/[^"]+\.pdf)"', html)))
        for href in hrefs if limit is None else hrefs[:2]:
            pdf = out_dir / "pdf" / re.sub(r"[^A-Za-z0-9._-]", "_", href.strip("/"))
            if not pdf.exists():
                try:
                    http.download(
                        "https://www.aiib.org" + quote(href, safe="/%"),
                        pdf,
                        resume=False,
                        max_bytes=100_000_000 if limit is None else 1_500_000,
                    )
                except Exception:
                    continue
            files.append(str(pdf))
    return {"files": files, "records": len(projects), "notes": "%d files fetched (detail pages and project PDFs)" % (len(files) - 1)}
