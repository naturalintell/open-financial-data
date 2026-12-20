"""Fetch fdic-risk-management-manual: FDIC Risk Management Manual of Examination Policies and Consumer Compliance Examination Manual.

fdic.gov answers scripted clients with HTTP 403 (bot challenge), so this fetcher reads the Internet
Archive's public captures of the same pages and files (web.archive.org, honest User-Agent, no bypass of
fdic.gov's own controls). For each page it asks the Wayback availability API for the newest capture,
then downloads the raw capture (the `id_` form returns the original bytes, no Wayback banner).

Files written:
  rms/index.html                     manual landing page (links to updates, section PDFs, videos)
  rms/<section>.pdf and table-contents.pdf   the RMS manual by section (the one-file "complete" PDF is truncated in the archive)
  compliance/index.html + compliance/<slug>.html   one HTML page per Consumer Compliance Examination Manual section
  manifest.jsonl                     url, capture timestamp, file, bytes, truncated flag (or error)

fetch(out_dir, limit=None)
  limit=N    -> sample: the RMS index, N section PDFs, the compliance index and N-1 section pages
  limit=None -> everything above (about 45 section PDFs and about 75 compliance pages); resumable (existing files are skipped)
"""

import gzip
import json
import re
from pathlib import Path

from ofd import http

ORIGIN = "https://www.fdic.gov"
RMS_INDEX = (
    ORIGIN + "/risk-management-manual-examination-policies"
)  # canonical page; the older /resources/supervision-and-examinations/examination-policies-manual redirects here
CC_INDEX = ORIGIN + "/consumer-compliance-examination-manual"
AVAIL = "https://archive.org/wayback/available"
WB = "https://web.archive.org/web/%sid_/%s"


def _capture(url):
    """Timestamp of the newest Wayback capture of `url`, or None."""
    j = http.get_json(AVAIL, params={"url": url})
    snap = (j.get("archived_snapshots") or {}).get("closest") or {}
    return snap.get("timestamp") if snap.get("available") else None


def _get(url, ts, dest, max_bytes=None):
    if dest.exists():
        return dest.stat().st_size, False
    dest.parent.mkdir(parents=True, exist_ok=True)
    try:
        r = http.download(WB % (ts, url), dest, max_bytes=max_bytes, timeout=600)
    except http.FetchError as e:
        # the nearest capture to the index page's timestamp can be a captured 403/404; ask for this URL's own newest good capture
        ts2 = _capture(url) if e.status in (403, 404) else None
        if not ts2 or ts2 == ts:
            raise
        r = http.download(WB % (ts2, url), dest, max_bytes=max_bytes, timeout=600)
    raw = dest.read_bytes()
    if raw[:2] == b"\x1f\x8b":  # some captures come back gzip-compressed without a Content-Encoding header
        raw = gzip.decompress(raw)
        dest.write_bytes(raw)
    bad = url.endswith(".pdf") and not r.get("truncated") and b"%%EOF" not in raw[-2048:]
    return len(raw), bool(r.get("truncated")) or bad  # Wayback sometimes stores a PDF cut off at 1 MB: flagged here


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    files = []
    man = out_dir / "manifest.jsonl"
    out_dir.mkdir(parents=True, exist_ok=True)
    rows = []

    def grab(url, rel, ts, max_bytes=None):
        dest = out_dir / rel
        try:
            n, trunc = _get(url, ts, dest, max_bytes)
        except http.FetchError as e:
            rows.append({"url": url, "capture": ts, "error": str(e)[:200]})
            return None
        rows.append({"url": url, "capture": ts, "file": rel, "bytes": n, "truncated": trunc})
        files.append(str(dest))
        return dest

    ts = _capture(RMS_INDEX)
    if not ts:
        raise RuntimeError("no Wayback capture of the FDIC manual page")
    idx = grab(RMS_INDEX, "rms/index.html", ts)
    html = idx.read_text(encoding="utf-8", errors="replace") if idx else ""
    # Section PDFs: the Wayback copy of risk-management-manual-complete.pdf is cut off at 1 MB, the section files are intact.
    pdfs = [l for l in dict.fromkeys(re.findall(r"href=[\"']?([^\s\"'>#]+\.pdf)", html)) if "complete" not in l]
    pdfs.sort(
        key=lambda l: "section" not in l.rsplit("/", 1)[-1]
    )  # section PDFs first (the index also lists a table of contents that is not archived)
    for l in pdfs[: max(limit, 1)] if limit else pdfs:
        grab(ORIGIN + l if l.startswith("/") else l, "rms/" + l.rsplit("/", 1)[-1], ts, max_bytes=3_000_000 if limit else None)

    cts = _capture(CC_INDEX) or ts
    cidx = grab(CC_INDEX, "compliance/index.html", cts)
    chtml = cidx.read_text(encoding="utf-8", errors="replace") if cidx else ""
    pages = [l for l in dict.fromkeys(re.findall(r"href=[\"']?(/consumer-compliance-examination-manual/[a-z0-9-]+)", chtml))]
    for l in pages[: max(limit - 1, 1)] if limit else pages:
        grab(ORIGIN + l, "compliance/%s.html" % l.rsplit("/", 1)[-1], cts)

    man.write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
    ok = [r for r in rows if "file" in r]
    return {
        "files": files[:20],
        "records": len(ok),
        "notes": "via Internet Archive captures %s (RMS) / %s (compliance); %d files, %d errors; %d compliance pages listed"
        % (ts, cts, len(ok), len(rows) - len(ok), len(pages)),
    }
