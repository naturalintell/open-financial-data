"""Fetch ffiec-census-flat-file: FFIEC census flat files (tract demographics, median family income, income-level
indicators and distressed/underserved flags used for CRA and HMDA), via the Internet Archive.

ffiec.gov answers every automated client with a CAPTCHA wall (HTTP 403), which this project does not bypass. The
Internet Archive's Wayback Machine holds the publisher's static files, so this reads those public snapshots (keyless,
honest User-Agent): the CDX index lists every capture under https://www.ffiec.gov/Census/ and the newest 200 capture of
each file is fetched raw with the `id_` flag (original bytes, no Wayback rewriting).

Files kept:
  Census_Flat_Files/*.zip   one tract-level flat file per year: 1990-2002 in "Zip Files/<year>.zip", 2003-2024 as
                            CENS<year>.ZIP / Census<year>.zip / CensusFlatFile<year>.zip (a few hundred MB each unzipped)
  Census_Flat_Files/*.xlsx, readme.txt   field definitions
  doc/*.xlsx                MSA / state / county / tract by year crosswalks and median family income tables
The 2003-2007 files exist both at top level and in "Zip Files/"; only the top-level copy is taken.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the newest year's flat file read through HTTP Range requests (the zip is not
                downloaded): header plus the first N rows of its csv, and the newest field-definition xlsx saved whole
  limit=None -> every file above, newest capture each (about 2.2 GB of zips), resumable (existing files skipped);
                archive_manifest.json records the capture timestamp of each file
"""

import json
import re
from pathlib import Path
from urllib.parse import unquote

from ofd import http
from ofd.kit import archive_org

KEEP = re.compile(r".*\.(zip|xlsx|txt)$", re.I)


def _url(original, ts):
    return archive_org.wayback_url(ts, original.replace(" ", "%20"))


def _captures():
    """Newest 200 capture per kept file: {lowercase relative path: (original url, timestamp, bytes, relative path)}."""
    rows = archive_org.cdx_rows("ffiec.gov/census/*", "original,timestamp,length", ["statuscode:200", "!mimetype:text/html"])
    best = {}
    for original, ts, length in rows:
        path = unquote(original).split("/", 3)[-1].split("?")[0]  # e.g. Census/Census_Flat_Files/CENSUS2018.zip
        rel = path[len("Census/") :] if path.lower().startswith("census/") else path
        if not (rel.lower().startswith(("census_flat_files/", "doc/")) and KEEP.fullmatch(rel)):
            continue
        key = rel.lower()
        if key not in best or ts > best[key][1]:
            best[key] = (original, ts, int(length or 0), rel)
    # 2003-2007 appear twice (top level and "Zip Files/<year>.zip"): keep the top-level copy
    top_years = {
        re.search(r"(\d{4})", k.rsplit("/", 1)[-1]).group(1)
        for k in best
        if k.startswith("census_flat_files/")
        and "zip files/" not in k
        and k.endswith(".zip")
        and re.search(r"(\d{4})", k.rsplit("/", 1)[-1])
    }
    return {k: v for k, v in best.items() if not ("zip files/" in k and re.search(r"(\d{4})", k.rsplit("/", 1)[-1]).group(1) in top_years)}


def _text(raw):
    try:
        return raw.decode("utf-8-sig").rstrip("\r\n")
    except UnicodeDecodeError:
        return raw.decode("latin-1").rstrip("\r\n")


def _newest_flat(caps):
    flat = [
        v
        for k, v in caps.items()
        if k.startswith("census_flat_files/")
        and "zip files/" not in k
        and k.endswith(".zip")
        and re.search(r"(?:census|cens|flatfile)\D*(\d{4})\.zip$", k, re.I)
    ]
    return max(flat, key=lambda v: int(re.search(r"(\d{4})\.zip$", v[3], re.I).group(1)))


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    caps = _captures()
    if not caps:
        raise http.FetchError("no archived FFIEC census flat files found in the Wayback CDX index", None, archive_org.CDX)
    files, manifest = [], {}
    if limit is not None:
        original, ts, length, rel = _newest_flat(caps)
        z = http.open_remote_zip(_url(original, ts))
        member = [n for n in z.namelist() if n.lower().endswith((".csv", ".dat", ".txt"))][0]
        lines = []
        with z.open(member) as fh:
            for _ in range(limit + 1):
                ln = fh.readline()
                if not ln:
                    break
                lines.append(_text(ln))
        dest = out_dir / (Path(member).name + ".head.txt")
        dest.write_text("\n".join(lines) + "\n", encoding="utf-8")
        files.append(str(dest))
        manifest[rel] = {"original": original, "snapshot": ts, "member": member, "rows_kept": len(lines) - 1}
        defs = sorted(v for k, v in caps.items() if "file_definitions" in k)
        if defs:
            d_original, d_ts, d_len, d_rel = max(defs, key=lambda v: v[1])
            http.download(_url(d_original, d_ts), out_dir / Path(d_rel).name)
            files.append(str(out_dir / Path(d_rel).name))
            manifest[d_rel] = {"original": d_original, "snapshot": d_ts}
        n = len(lines) - 1
    else:
        for key, (original, ts, length, rel) in sorted(caps.items()):
            dest = out_dir / rel.replace("/", "__")
            if not (dest.exists() and dest.stat().st_size > 0):
                http.download(_url(original, ts), dest)
            manifest[rel] = {"original": original, "snapshot": ts, "bytes": dest.stat().st_size}
            files.append(str(dest))
        n = len(manifest)
    (out_dir / "archive_manifest.json").write_text(json.dumps(manifest, indent=1), encoding="utf-8")
    files.append(str(out_dir / "archive_manifest.json"))
    return {"files": files, "records": n, "notes": "Internet Archive snapshots of ffiec.gov/Census; %d files" % len(manifest)}
