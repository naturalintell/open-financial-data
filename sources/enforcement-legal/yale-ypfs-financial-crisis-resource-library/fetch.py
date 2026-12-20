"""Fetch yale-ypfs-financial-crisis-resource-library: the Yale Program on Financial Stability (YPFS) Resource Library on
EliScholar (about 18,400 documents on the 2008 crisis, the euro crisis and COVID-19 interventions).

Route (all keyless, no challenge bypassed):
  1. Metadata: OAI-PMH on elischolar.library.yale.edu (set publication:ypfs-documents, oai_dc) -> records.jsonl.
  2. PDFs: elischolar.library.yale.edu itself answers scripted clients with a Cloudflare challenge (HTTP 403), which we
     do not bypass. The Internet Archive Wayback Machine holds captures of the same files
     (cgi/viewcontent.cgi?article=<n>&context=ypfs-documents). The Wayback CDX API lists them; for each article the
     largest 200 capture is used (some captures are truncated), downloaded raw from
     https://web.archive.org/web/<timestamp>id_/<original url>.
  When poppler `pdftotext` is on PATH the text layer is written next to each PDF.

fetch(out_dir, limit=None)
  limit=N    -> N PDFs spread evenly over the article-sorted list, and only the first OAI page of metadata
  limit=None -> the whole OAI listing and every captured PDF (resumable: existing files skipped)
"""

import json
import re
import shutil
import subprocess
import xml.etree.ElementTree as ET
from pathlib import Path

from ofd import http

OAI = "https://elischolar.library.yale.edu/do/oai/"
CDX = "https://web.archive.org/cdx/search/cdx"
NS = {"o": "http://www.openarchives.org/OAI/2.0/", "dc": "http://purl.org/dc/elements/1.1/"}


def _oai(max_pages=None):
    params = {"verb": "ListRecords", "metadataPrefix": "oai_dc", "set": "publication:ypfs-documents"}
    pages = 0
    while True:
        root = ET.fromstring(http.get_text(OAI, params=params).encode("utf-8"))
        for rec in root.iterfind(".//o:record", NS):
            ident = rec.findtext("o:header/o:identifier", "", NS)
            m = re.search(r"-(\d+)$", ident)
            if not m or rec.find("o:header[@status='deleted']", NS) is not None:
                continue
            md = rec.find(".//{http://www.openarchives.org/OAI/2.0/oai_dc/}dc")
            row = {"article": m.group(1), "datestamp": rec.findtext("o:header/o:datestamp", "", NS)}
            if md is not None:
                for tag in ("title", "creator", "date", "publisher", "subject", "description"):
                    vals = [e.text for e in md.findall("dc:" + tag, NS) if e.text]
                    if vals:
                        row[tag] = vals if tag in ("creator", "subject") else vals[0]
            yield row
        pages += 1
        tok = root.findtext(".//o:resumptionToken", "", NS).strip()
        if not tok or (max_pages and pages >= max_pages):
            return
        params = {"verb": "ListRecords", "resumptionToken": tok}


def _captures():
    rows = http.get_json(
        CDX,
        params={
            "url": "elischolar.library.yale.edu/cgi/viewcontent.cgi*",
            "filter": ["statuscode:200", "mimetype:application/pdf", "original:.*context=ypfs-documents.*"],
            "output": "json",
            "fl": "original,timestamp,length",
        },
        timeout=300,
    )[1:]
    by = {}
    for original, ts, length in rows:
        m = re.search(r"[?&]article=(\d+)", original)
        if m:
            by.setdefault(m.group(1), []).append({"article": m.group(1), "original": original, "timestamp": ts, "bytes": int(length)})
    out = []
    for a, caps in by.items():
        caps.sort(key=lambda c: (-c["bytes"], c["timestamp"]))
        out.append(dict(caps[0], alternates=[{k: c[k] for k in ("original", "timestamp")} for c in caps[1:4]]))
    return sorted(out, key=lambda r: int(r["article"]))


def _spread(items, n):
    if n is None or n >= len(items):
        return items
    step = len(items) / float(n)
    return [items[int(i * step)] for i in range(n)]


def _save(row, folder):
    dest = folder / ("%s.pdf" % row["article"])
    if not dest.exists():
        for cap in [row] + row.get("alternates", []):
            try:
                http.download("https://web.archive.org/web/%sid_/%s" % (cap["timestamp"], cap["original"]), dest)
                break
            except http.FetchError as e:  # capture not replayable: try the next one
                if e.status not in (404, 403):
                    raise
        else:
            return []
    files = [str(dest)]
    if shutil.which("pdftotext"):
        txt = dest.with_suffix(".txt")
        if not txt.exists():
            subprocess.run(["pdftotext", "-layout", str(dest), str(txt)], check=False, timeout=300)
        if txt.exists():
            files.append(str(txt))
    return files


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    pdf_dir = out_dir / "pdf"
    pdf_dir.mkdir(parents=True, exist_ok=True)
    meta = list(_oai(max_pages=1 if limit is not None else None))
    (out_dir / "records.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in meta), encoding="utf-8")
    caps = _captures()
    (out_dir / "captures.json").write_text(json.dumps(caps, indent=1), encoding="utf-8")
    files, n = [str(out_dir / "records.jsonl"), str(out_dir / "captures.json")], 0
    for row in _spread(caps, limit):
        got = _save(row, pdf_dir)
        if got:
            files += got
            n += 1
    return {
        "files": files,
        "records": n,
        "notes": "%d metadata records read; %d articles with a Wayback PDF capture (%.1f GB); fetched %d"
        % (len(meta), len(caps), sum(c["bytes"] for c in caps) / 1e9, n),
    }
