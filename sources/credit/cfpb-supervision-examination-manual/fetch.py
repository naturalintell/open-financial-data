"""Fetch cfpb-supervision-examination-manual: CFPB Supervision and Examination Manual and related examiner documents.

consumerfinance.gov and files.consumerfinance.gov answer scripted clients with HTTP 403 (bot challenge), so this
fetcher reads the Internet Archive's public captures of the same pages and PDFs (web.archive.org, honest
User-Agent, no bypass of the CFPB's own controls). The newest capture of the supervision-and-examinations
page is parsed for every PDF it links (the manual itself, the introduction to CFPB exams, examiner documents)
and each PDF is downloaded from the archive.

Files written: index.html (landing page), pdf/<name>.pdf, manifest.jsonl (url, capture timestamp, file, bytes, truncated flag).

fetch(out_dir, limit=None)
  limit=N    -> sample: landing page plus the first N linked PDFs, each cut at 3 MB
  limit=None -> landing page plus every linked PDF whole (about 15-20 MB); resumable
"""

import gzip
import json
import re
from pathlib import Path

from ofd import http

AVAIL = "https://archive.org/wayback/available"
WB = "https://web.archive.org/web/%sid_/%s"


def _capture(url):
    """Timestamp of the newest Wayback capture of `url`, or None."""
    j = http.get_json(AVAIL, params={"url": url})
    snap = (j.get("archived_snapshots") or {}).get("closest") or {}
    return snap.get("timestamp") if snap.get("available") else None


def _get(url, ts, dest, max_bytes=None):
    """Download one capture. Returns (bytes, suspect) where suspect = cut off by us or by the archive."""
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
    bad = url.lower().endswith(".pdf") and not r.get("truncated") and b"%%EOF" not in raw[-2048:]
    return len(raw), bool(r.get("truncated")) or bad  # Wayback sometimes stores a PDF cut off at 1 MB


class _Run:
    def __init__(self, out_dir):
        self.out = Path(out_dir)
        self.out.mkdir(parents=True, exist_ok=True)
        self.rows, self.files = [], []

    def grab(self, url, rel, ts, max_bytes=None):
        dest = self.out / rel
        try:
            n, suspect = _get(url, ts, dest, max_bytes)
        except http.FetchError as e:
            self.rows.append({"url": url, "capture": ts, "error": str(e)[:200]})
            return None
        self.rows.append({"url": url, "capture": ts, "file": rel, "bytes": n, "truncated": suspect})
        self.files.append(str(dest))
        return dest

    def text(self, dest):
        return dest.read_text(encoding="utf-8", errors="replace") if dest else ""

    def finish(self, notes):
        (self.out / "manifest.jsonl").write_text("".join(json.dumps(r) + "\n" for r in self.rows), encoding="utf-8")
        ok = [r for r in self.rows if "file" in r]
        return {
            "files": self.files[:20],
            "records": len(ok),
            "notes": "%s; %d files, %d errors, %d flagged truncated"
            % (notes, len(ok), len(self.rows) - len(ok), sum(1 for r in ok if r["truncated"])),
        }


INDEX = "https://www.consumerfinance.gov/compliance/supervision-examinations/"


def fetch(out_dir, limit=None):
    run = _Run(out_dir)
    ts = _capture(INDEX)
    if not ts:
        raise RuntimeError("no Wayback capture of the CFPB supervision page")
    html = run.text(run.grab(INDEX, "index.html", ts))
    pdfs = list(dict.fromkeys(re.findall(r"href=[\"']?(https://files\.consumerfinance\.gov/f/documents/[^\s\"'>#]+\.pdf)", html)))
    pdfs.sort(key=lambda u: "examination-manual" not in u)  # the manual itself first
    for u in pdfs[:limit] if limit else pdfs:
        run.grab(u, "pdf/" + u.rsplit("/", 1)[-1], ts, max_bytes=3_000_000 if limit else None)
    return run.finish("via Internet Archive capture %s; %d PDFs linked on the page" % (ts, len(pdfs)))
