"""Fetch ffiec-examination-manuals: FFIEC BSA/AML Examination Manual, IT Examination Handbook booklets and Call Report forms.

ffiec.gov and its subdomains answer scripted clients with HTTP 403 (Cloudflare challenge), so this fetcher
reads the Internet Archive's public captures of the same pages and files (web.archive.org, honest
User-Agent, no bypass of ffiec.gov's own controls). Two index pages are parsed in their newest capture:
  bsaaml.ffiec.gov/manual           whole-manual PDF plus about 80 section PDFs under /docs/manual/
  ithandbook.ffiec.gov/it-booklets/ the IT Handbook booklets (PDF)
  (the Call Report form PDFs on ffiec.gov/resources/reporting-forms are not in the archive; the Fed hosts the forms and instructions: see fed-reporting-forms)

Files written: <bsaaml|ithandbook>/index.html and the PDFs, manifest.jsonl (url, capture timestamp, file, bytes, truncated flag).

fetch(out_dir, limit=None)
  limit=N    -> sample: each index page plus the first N PDFs of each, cut at 3 MB
  limit=None -> every linked PDF whole (about 95 files); resumable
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


SITES = [  # (folder, index url, origin for relative links, link filter)
    ("bsaaml", "https://bsaaml.ffiec.gov/manual", "https://bsaaml.ffiec.gov", r"/docs/manual/"),
    ("ithandbook", "https://ithandbook.ffiec.gov/it-booklets/", "https://ithandbook.ffiec.gov", r"/media/.*\.pdf"),
]


def fetch(out_dir, limit=None):
    run = _Run(out_dir)
    notes = []
    for folder, index, origin, keep in SITES:
        ts = _capture(index)
        if not ts:
            notes.append("%s: no capture" % folder)
            continue
        html = run.text(run.grab(index, folder + "/index.html", ts))
        links = []
        for h in re.findall(r"href=[\"']?([^\s\"'>#]+\.pdf)", html, re.I):
            u = h.replace("~/", "/", 1) if h.startswith("~/") else h
            u = u if u.startswith("http") else origin + (u if u.startswith("/") else "/" + u)
            if re.search(keep, u) and u not in links:
                links.append(u)
        for u in links[:limit] if limit else links:
            run.grab(
                u,
                folder + "/" + re.sub(r"[^A-Za-z0-9._-]+", "_", u.split("//", 1)[1].split("/", 1)[1])[-120:],
                ts,
                max_bytes=3_000_000 if limit else None,
            )
        notes.append("%s %d PDFs (capture %s)" % (folder, len(links), ts))
    return run.finish("via Internet Archive; " + "; ".join(notes))
