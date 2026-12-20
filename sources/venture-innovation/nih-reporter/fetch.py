"""Fetch nih-reporter: NIH RePORTER ExPORTER bulk files (projects, abstracts, publications, link tables,
patents, clinical studies).

One zip per fiscal year and kind, from https://reporter.nih.gov/exporter/<kind>/download/<FY>
(the URL 302-redirects to a signed public.era.nih.gov download; no key, no Range support).
  projects     RePORTER_PRJ_C_FY<FY>.zip       project metadata (one CSV row per project-year)
  abstracts    RePORTER_PRJABS_C_FY<FY>.zip    full abstract text
  publications RePORTER_PUB_C_FY<FY>.zip       publications citing project support
  linktables   RePORTER_PUBLNK_C_FY<FY>.zip    project -> PMID links
and two undated cumulative CSVs: patents/download (Patents.csv), clinicalstudies/download.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: newest fiscal year; the first ~N project rows and abstracts, read from the
                head of each zip (the stream is cut, the single CSV inside is inflated as far as it goes)
  limit=None -> every FY 1985-present for all four kinds, zips saved as-is, plus the two cumulative CSVs
                (resumable: existing files are skipped)
"""

import datetime as dt
import struct
import zlib
from pathlib import Path

from ofd import http

BASE = "https://reporter.nih.gov/exporter/%s/download/%s"
KINDS = {"projects": "PRJ", "abstracts": "PRJABS", "publications": "PUB", "linktables": "PUBLNK"}
FIRST_FY = 1985


def _inflate_head(blob):
    """Inflate as much of the first member of a (truncated) zip as `blob` allows."""
    if blob[:4] != b"PK\x03\x04":
        raise http.FetchError("not a zip stream: %r" % blob[:20])
    (method,) = struct.unpack("<H", blob[8:10])
    fnlen, exlen = struct.unpack("<HH", blob[26:30])
    name = blob[30 : 30 + fnlen].decode("utf-8", "replace")
    data = blob[30 + fnlen + exlen :]
    raw = zlib.decompressobj(-15).decompress(data) if method == 8 else data
    cut = raw.rfind(b"\n")
    return name, raw[: cut + 1] if cut > 0 else raw


def _newest_fy():
    fy = dt.date.today().year + (1 if dt.date.today().month >= 10 else 0)
    for y in range(fy, FIRST_FY - 1, -1):
        try:
            http.get(BASE % ("projects", y), max_bytes=64, retries=0)
            return y
        except http.FetchError as e:
            if e.status not in (400, 404):
                raise
    raise http.FetchError("no fiscal year found")


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, records = [], 0
    if limit is not None:
        fy = _newest_fy()
        for kind in ("projects", "abstracts"):
            r = http.get(BASE % (kind, fy), max_bytes=max(300_000, limit * 4_000))
            name, raw = _inflate_head(r.content)
            dest = out_dir / name
            dest.write_bytes(raw)
            files.append(str(dest))
            if kind == "projects":
                records = max(0, raw.count(b"\n") - 1)
        r = http.get((BASE % ("patents", "")).rstrip("/"), max_bytes=200_000)
        dest = out_dir / "Patents_head.csv"
        dest.write_bytes(r.content[: r.content.rfind(b"\n") + 1])
        files.append(str(dest))
        return {
            "files": files,
            "records": records,
            "notes": "FY%d heads of projects+abstracts zips (truncated stream) and Patents.csv head" % fy,
        }
    last = dt.date.today().year + 1
    for kind, code in KINDS.items():
        for fy in range(last, FIRST_FY - 1, -1):
            dest = out_dir / kind / ("RePORTER_%s_C_FY%d.zip" % (code, fy))
            if dest.exists():
                files.append(str(dest))
                continue
            try:
                http.download(BASE % (kind, fy), dest, retries=2, resume=False)
                files.append(str(dest))
            except http.FetchError as e:
                if e.status not in (400, 404):
                    raise
    for kind, fname in (("patents", "Patents.csv"), ("clinicalstudies", "ClinicalStudies.csv")):
        dest = out_dir / fname
        if not dest.exists():
            http.download((BASE % (kind, "")).rstrip("/"), dest, resume=False)
        files.append(str(dest))
    return {"files": files[:20], "records": 0, "notes": "%d files saved" % len(files)}
