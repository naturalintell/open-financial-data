"""Fetch cfpb-credit-card-market-data: CFPB credit card market data (TCCP survey workbooks, Consumer Credit Trends, card market report figure data).

www.consumerfinance.gov and files.consumerfinance.gov/f/ answer 403 (Akamai) to scripted clients, so the official host is
not used. The same public-domain files are read through the Internet Archive's Wayback Machine, which keeps copies of the
CFPB data pages and of every file they link:

  1. For each CFPB data page, load its newest Wayback snapshot unmodified (".../web/2id_/<url>" redirects to the latest
     capture and "id_" returns the original bytes) and read the links to files.consumerfinance.gov data files.
  2. Download each linked workbook / CSV / guide the same way. A file that was never archived (HTTP 404) is skipped
     and counted in the notes.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the N first files (data files before PDFs, newest first)
  limit=None -> every file linked from the pages below (about 20 files, 10-15 MB); resumable (existing files are skipped)
"""

import gzip
import re
from pathlib import Path

from ofd import http

WAYBACK = "http://web.archive.org/web/2id_/"
PAGES = [
    "https://www.consumerfinance.gov/data-research/credit-card-data/terms-credit-card-plans-survey/",
    "https://www.consumerfinance.gov/data-research/consumer-credit-trends/",
    "https://www.consumerfinance.gov/data-research/credit-card-data/",
    "https://www.consumerfinance.gov/data-research/research-reports/the-consumer-credit-card-market-2025/",
    "https://www.consumerfinance.gov/data-research/research-reports/the-consumer-credit-card-market-2023/",
    "https://www.consumerfinance.gov/data-research/research-reports/the-consumer-credit-card-market-2021/",
]
FILE_RE = re.compile(r"https://files\.consumerfinance\.gov/(?:f/documents|data)/[^\s\"'<>]+?\.(?:xlsx|xlsm|xls|csv|zip|pdf)", re.I)
DATA_EXT = (".xlsx", ".xlsm", ".xls", ".csv", ".zip")
# a user guide and the figure data are wanted; unrelated registration PDFs on the same pages are not
SKIP = ("collect-registration", "collect_mfa", "collect_registration")


def _links():
    seen, out, pages_ok = set(), [], 0
    for page in PAGES:
        try:
            html = http.get_text(WAYBACK + page, timeout=120)
        except http.FetchError as e:
            if e.status in (403, 404):
                continue  # report page of that year not archived
            raise
        pages_ok += 1
        for m in FILE_RE.findall(html):
            if m not in seen and not any(s in m for s in SKIP):
                seen.add(m)
                out.append(m)
    if not out:
        raise http.FetchError("no CFPB data file links found in the Wayback copies of the CFPB data pages", 200, WAYBACK)
    # data files first (newest names last-sorted descending), PDFs after
    out.sort(key=lambda u: (not u.lower().endswith(DATA_EXT), u), reverse=False)
    return out, pages_ok


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    links, pages_ok = _links()
    if limit:
        links = links[:limit]
    files, missing = [], []
    for u in links:
        dest = out_dir / u.rsplit("/", 1)[-1]
        if not (dest.exists() and dest.stat().st_size):
            try:
                http.download(WAYBACK + u, dest, timeout=300)
            except http.FetchError as e:
                if e.status == 404:
                    missing.append(u.rsplit("/", 1)[-1])
                    continue
                raise
            head = dest.read_bytes()[:8]
            if head[:2] == b"\x1f\x8b":  # the archive sometimes hands back the stored gzip stream as-is
                dest.write_bytes(gzip.decompress(dest.read_bytes()))
                head = dest.read_bytes()[:8]
            if head[:5] == b"<!DOC" or head[:5].lower() == b"<html":
                dest.unlink()
                missing.append(u.rsplit("/", 1)[-1])
                continue
        files.append(str(dest))
    if not files:
        raise http.FetchError("none of the CFPB files could be read from the Wayback Machine", 404, WAYBACK)
    return {
        "files": files,
        "records": len(files),
        "notes": "%d files via the Wayback Machine from %d archived CFPB pages; %d not archived (%s)"
        % (len(files), pages_ok, len(missing), ", ".join(missing[:5])),
    }
