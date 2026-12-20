"""Fetch sec-edgar-filer-manual: the EDGAR Filer Manual (Vols I-III) and EDGAR technical specifications.

The Filer Manual is the rulebook for how every SEC form is submitted electronically: form types,
submission header tags, exhibits, XBRL/Inline XBRL rules, validation. Volume II (EDGAR Filing)
has a per-form chapter ("index to forms") and the Technical Specifications page links the XML
schemas (Form 4, 13F, N-PORT, Form D...) behind each filing family. SEC hosts need OFD_CONTACT
in .env (see manual_setup); this fetcher was written against the documented URL layout and has not
been run live yet.

fetch(out_dir, limit=None)
  limit=N    -> sample: first N linked PDFs/specs
  limit=None -> every linked current manual PDF and specification document (resumable); /archive/ (prior manual versions) is skipped as repeats
"""

import json
import re
from pathlib import Path

from ofd import config, http

BASE = "https://www.sec.gov"
# Canonical pages after SEC's 2025-26 site move (/edgar/filermanual and /edgar/filer-information/current-edgar-technical-specifications redirect here).
PAGES = ["/submit-filings/edgar-filer-manual", "/submit-filings/technical-specifications"]
LINKS = r"(/files/edgar/filermanual/|/files/edgar/filer-information/|/files/edgar/specifications|/info/edgar/specifications/).*\.(pdf|zip|xsd)$|edgarfm-vol"


def _crawl(out_dir, pages, link_re, limit):
    """Save each seed page, follow links matching link_re one level, download PDFs and pages."""
    out_dir = Path(out_dir)
    (out_dir / "docs").mkdir(parents=True, exist_ok=True)
    (out_dir / "pages").mkdir(parents=True, exist_ok=True)
    seen, files = [], []
    for p in pages:
        html = http.get_text(BASE + p, timeout=120)
        (out_dir / "pages" / (re.sub(r"[^A-Za-z0-9._-]+", "_", p.strip("/")) + ".html")).write_text(html, encoding="utf-8")
        for h in re.findall(r"href=[\"']?([^\s\"'>]+)", html):
            l = re.sub(r"^https?://(www\.)?sec\.gov", "", h).split("#")[0].split("?")[0]
            if l.startswith("/") and "/archive/" not in l and re.search(link_re, l) and l not in seen and l not in pages:
                seen.append(l)
    todo = seen[:limit] if limit else seen
    with (out_dir / "manifest.jsonl").open("w", encoding="utf-8") as man:
        for l in todo:
            dest = out_dir / "docs" / re.sub(r"[^A-Za-z0-9._-]+", "_", l.strip("/"))[-160:]
            if not dest.exists():
                try:
                    http.download(BASE + l, dest, timeout=600)
                except http.FetchError as e:
                    man.write(json.dumps({"url": l, "error": str(e)[:200]}) + "\n")
                    continue
            man.write(json.dumps({"url": l, "file": dest.name, "bytes": dest.stat().st_size}) + "\n")
            files.append(str(dest))
    return files, len(seen)


def fetch(out_dir, limit=None):
    config.require("OFD_CONTACT", "SEC requires a contact address in the User-Agent: add OFD_CONTACT=<your address> to .env")
    files, total = _crawl(out_dir, PAGES, LINKS, limit)
    return {"files": files[:20], "records": len(files), "notes": "%d of %d linked documents" % (len(files), total)}
