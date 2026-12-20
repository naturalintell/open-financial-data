"""Fetch eia-open-data: the U.S. Energy Information Administration open data bulk files.

EIA publishes each API route as a bulk download: one zip per dataset (ELEC, PET, NG, COAL, STEO, AEO,
INTL, SEDS, TOTAL, EBA hourly grid data, ...) containing a single line-delimited JSON text file, one
series per line (metadata plus a "data" array of [period, value] pairs). The manifest lists them all:
  https://www.eia.gov/opendata/bulk/manifest.txt   (JSON: dataset -> accessURL, last_updated)
This is the keyless route; the v2 REST API (api.eia.gov/v2) needs a free key and is not used.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: for every dataset in the manifest, the first N series (lines), read from
                the remote zip with HTTP Range requests (the zips are not downloaded)
  limit=None -> every zip in the manifest saved as-is (about 1.6 GB, resumable: existing files skipped)
"""

import io
import json
from pathlib import Path

from ofd import http

MANIFEST = "https://www.eia.gov/opendata/bulk/manifest.txt"


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    manifest = json.loads(http.get_text(MANIFEST))["dataset"]
    (out_dir / "manifest.json").write_text(json.dumps(manifest, indent=1), encoding="utf-8")
    files = [str(out_dir / "manifest.json")]
    n = 0
    for key, meta in sorted(manifest.items()):
        url = meta["accessURL"]
        if limit is None:
            dest = out_dir / url.rsplit("/", 1)[1]
            if not dest.exists():
                http.download(url, dest)
            files.append(str(dest))
            n += 1
            continue
        z = http.open_remote_zip(url)
        member = z.namelist()[0]
        dest = out_dir / (key + ".head.jsonl")
        with z.open(member) as src, open(dest, "w", encoding="utf-8") as fh:
            for i, line in enumerate(io.TextIOWrapper(src, encoding="utf-8", errors="replace")):
                if i >= limit:
                    break
                fh.write(line)
                n += 1
        files.append(str(dest))
    return {
        "files": files[:40],
        "records": n,
        "notes": "%d datasets in manifest; %s" % (len(manifest), "series lines sampled" if limit else "zips saved"),
    }
