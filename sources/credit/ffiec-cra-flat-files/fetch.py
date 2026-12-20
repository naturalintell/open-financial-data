"""Fetch ffiec-cra-flat-files: FFIEC Community Reinvestment Act (CRA) flat files, via the Internet Archive.

ffiec.gov itself answers every automated client with a CAPTCHA wall (HTTP 403), which this project does not bypass.
The Internet Archive's Wayback Machine holds the publisher's static files, so the fetcher reads those public
snapshots instead (keyless, honest User-Agent): the CDX index lists every capture of https://www.ffiec.gov/cra/xls/*
and the newest 200 capture of each file is downloaded raw with the `id_` flag (original bytes, no Wayback rewriting).

Files kept (28 data years, 1996-2023 at the time of writing, newest archived year is what the Archive holds):
  <yy>exp_aggr.zip   aggregate small-business and small-farm lending by county/tract (tables A1-1 ... A2-2)
  <yy>exp_discl.zip  disclosure statements: per-bank lending by county/tract (D1-1 ... D2-2)
  <yy>exp_trans.zip  transmittal sheet: respondent (bank) names, addresses, RSSD/agency ids, assets
  <year>DistressedorUnderservedTracts.xls   tract designations (legacy xls, saved as is)
  msa<yy>inc.xls     MSA median family income (legacy xls, saved as is)
The records are fixed-width .dat files inside the zips; the layouts are in the FFIEC CRA documentation.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the N smallest files of the newest archived data year (transmittal, then aggregate,
                then disclosure), downloaded whole, plus a *.head.txt with the first 25 lines of every member
  limit=None -> every file above, newest capture each (about 520 MB of zips), resumable (existing files skipped);
                archive_manifest.json records the capture timestamp of each file
"""

import json
import re
import zipfile
from pathlib import Path

from ofd import http
from ofd.kit import archive_org

PATTERNS = [
    re.compile(r"(\d\d)exp_(aggr|discl|trans)\.zip", re.I),
    re.compile(r"\d{4}distressedorunderservedtracts.*\.xls", re.I),
    re.compile(r"msa\d\dinc\.xls", re.I),
]


def _captures():
    """Newest 200 capture per file name: {lowercase name: (original url, timestamp, bytes)}."""
    rows = archive_org.cdx_rows("ffiec.gov/cra/xls/*", "original,timestamp,length")
    best = {}
    for original, ts, length in rows:
        name = original.rsplit("/", 1)[-1]
        if not any(p.fullmatch(name) for p in PATTERNS):
            continue
        key = name.lower()
        if key not in best or ts > best[key][1]:
            best[key] = (original, ts, int(length or 0), name)
    return best


def _head(zpath, dest):
    with zipfile.ZipFile(zpath) as zf, open(dest, "w", encoding="utf-8") as out:
        for info in zf.infolist():
            out.write("== %s (%d bytes uncompressed)\n" % (info.filename, info.file_size))
            with zf.open(info) as fh:
                for _ in range(25):
                    ln = fh.readline()
                    if not ln:
                        break
                    out.write(ln.decode("latin-1").rstrip("\r\n") + "\n")


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    caps = _captures()
    if not caps:
        raise http.FetchError("no archived FFIEC CRA files found in the Wayback CDX index", None, archive_org.CDX)
    if limit is not None:
        newest = max(m.group(1) for k in caps for m in [PATTERNS[0].fullmatch(caps[k][3])] if m and m.group(1) < "90")
        order = {"trans": 0, "aggr": 1, "discl": 2}
        pick = sorted((k for k in caps if k.startswith(newest + "exp_")), key=lambda k: order[k.split("_")[1][:-4]])
        caps = {k: caps[k] for k in pick[:limit]}
    files, manifest = [], {}
    for key, (original, ts, length, name) in sorted(caps.items()):
        dest = out_dir / name
        if not (limit is None and dest.exists() and dest.stat().st_size > 0):
            http.download(archive_org.wayback_url(ts, original), dest)
        manifest[name] = {"original": original, "snapshot": ts, "bytes": dest.stat().st_size}
        files.append(str(dest))
        if limit is not None and name.lower().endswith(".zip"):
            head = out_dir / (name + ".head.txt")
            _head(dest, head)
            files.append(str(head))
    (out_dir / "archive_manifest.json").write_text(json.dumps(manifest, indent=1), encoding="utf-8")
    files.append(str(out_dir / "archive_manifest.json"))
    return {"files": files, "records": len(manifest), "notes": "Internet Archive snapshots of ffiec.gov/cra/xls; %d files" % len(manifest)}
