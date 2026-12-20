"""Fetch sec-corpfin-staff-guidance: SEC Division of Corporation Finance staff guidance.

The staff's reading of the Securities Act and Exchange Act disclosure rules: Compliance and
Disclosure Interpretations (C&DIs, by rule/form: Reg S-K, S-X, 13D/G, Rule 144, Reg A, Reg CF...),
the Financial Reporting Manual (staff view on Reg S-X and 10-K/10-Q/S-1 financial statements),
Staff Legal Bulletins, Staff Accounting Bulletins and Disclosure Guidance Topics. These pages tell
a filer how a rule maps to the form items in the filing datasets. SEC hosts need OFD_CONTACT in
.env; written against the documented URLs and not yet run live.

fetch(out_dir, limit=None)
  limit=N    -> sample: first N linked documents
  limit=None -> all C&DI pages/PDFs, the Financial Reporting Manual PDF, SLBs, SABs, disclosure guidance
"""

import json
import re
from pathlib import Path

from ofd import config, http

BASE = "https://www.sec.gov"
# Seed pages (SEC's 2025-26 site layout; /corpfin/cf-manual and the older .../corporation-finance/... paths redirect or 404).
PAGES = [
    "/rules-regulations/staff-guidance/compliance-disclosure-interpretations",
    "/rules-regulations/staff-guidance/compliance-disclosure-interpretations/consolidated-cdi",
    "/about/divisions-offices/division-corporation-finance/financial-reporting-manual",
    "/rules-regulations/staff-guidance/staff-legal-bulletins",
    "/rules-regulations/staff-guidance/staff-accounting-bulletins",
    "/rules-regulations/staff-guidance/disclosure-guidance",
]
# Document links worth saving: C&DI / SAB / SLB / disclosure-guidance pages, the legacy /divisions/corpfin/guidance,
# /interps/legal (SLBs) and /interps/account (SABs) documents, /corpfin/*-cdi pages, /oca SAB pages, the FRM PDF.
LINKS = (
    r"^/(rules-regulations/staff-guidance/(compliance-disclosure-interpretations|staff-accounting-bulletins|"
    r"selected-staff-accounting-bulletins|staff-legal-bulletins|disclosure-guidance)/[^/]+"
    r"|divisions/corpfin/guidance/[^/]+|interps/(legal|account)/[^/]+|corpfin/[a-z0-9-]*(cdi|interps|forms|sections)[a-z0-9-]*"
    r"|oca/staff-accounting-bulletin-[0-9]+|files/(cf-frm|corpfin)[^/]*)"
)


def _links(html, link_re):
    """Wanted document paths on a page. Handles relative and absolute sec.gov hrefs (the site uses both)."""
    out = []
    for h in re.findall(r"href=[\"']?([^\s\"'>]+)", html):
        h = re.sub(r"^https?://(www\.)?sec\.gov", "", h).split("#")[0].split("?")[0]
        if h.startswith("/") and re.search(link_re, h) and h not in out:
            out.append(h)
    return out


def _crawl(out_dir, pages, link_re, limit):
    """Save each seed page, follow wanted links one level, download PDFs/pages (resumable)."""
    out_dir = Path(out_dir)
    (out_dir / "docs").mkdir(parents=True, exist_ok=True)
    (out_dir / "pages").mkdir(parents=True, exist_ok=True)
    seen, files, bad_seeds = [], [], []
    for p in pages:
        try:
            html = http.get_text(BASE + p, timeout=120)
        except http.FetchError as e:
            bad_seeds.append("%s (%s)" % (p, e.status))
            continue
        (out_dir / "pages" / (re.sub(r"[^A-Za-z0-9._-]+", "_", p.strip("/")) + ".html")).write_text(html, encoding="utf-8")
        for l in _links(html, link_re):
            if l not in seen and l not in pages:
                seen.append(l)
    if len(bad_seeds) == len(pages):
        raise RuntimeError("no seed page could be fetched: " + "; ".join(bad_seeds))
    if limit:  # sample: spread over the seeds' links rather than taking only the first seed's
        todo = seen[:: max(len(seen) // limit, 1)][:limit]
    else:
        todo = seen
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
    return files, len(seen), bad_seeds


def fetch(out_dir, limit=None):
    config.require("OFD_CONTACT", "SEC requires a contact address in the User-Agent: add OFD_CONTACT=<your address> to .env")
    files, total, bad = _crawl(out_dir, PAGES, LINKS, limit)
    return {
        "files": files[:20],
        "records": len(files),
        "notes": "%d of %d linked documents%s" % (len(files), total, "; seed pages failed: " + ", ".join(bad) if bad else ""),
    }
