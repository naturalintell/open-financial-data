"""Fetch norway-lovdata-public-legislation: Norwegian legislation from Lovdata's free public data API.

  list:      https://api.lovdata.no/v1/publicData/list      (JSON: filename, description, sizeBytes)
  download:  https://api.lovdata.no/v1/publicData/get/{filename}

Archives (tar.bz2 of HTML documents): gjeldende-lover (current Acts, consolidated), gjeldende-sentrale-forskrifter
(current central regulations), lovtidend-avd1 (Norsk Lovtidend part I: Acts and central regulations as
published, 2001-), lovtidend-avd2 (local regulations).

fetch(out_dir, limit=None)
  limit=N    -> sample mode: download gjeldende-lover.tar.bz2 (about 6 MB) and extract the first N documents
  limit=None -> download every archive listed (about 125 MB compressed; resumable, existing files skipped).
                Archives are kept as-is; extract with `tar xjf`.
"""

import json
import tarfile
from pathlib import Path

from ofd import http

BASE = "https://api.lovdata.no/v1/publicData"


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    listing = http.get_json(BASE + "/list")
    (out_dir / "list.json").write_text(json.dumps(listing, ensure_ascii=False, indent=1), encoding="utf-8")
    files = [str(out_dir / "list.json")]
    if limit:
        arc = out_dir / "gjeldende-lover.tar.bz2"
        if not arc.exists():
            http.download("%s/get/%s" % (BASE, arc.name), arc)
        n = 0
        with tarfile.open(arc, "r:bz2") as tf:
            for m in tf:
                if not m.isfile():
                    continue
                dest = out_dir / "gjeldende-lover" / m.name
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_bytes(tf.extractfile(m).read())
                files.append(str(dest))
                n += 1
                if n >= limit:
                    break
        arc.unlink()  # keep the sample small; the full run keeps the archives
        return {"files": files[:20], "records": n, "notes": "%d current Acts extracted from gjeldende-lover" % n}
    for item in listing:
        dest = out_dir / item["filename"]
        if not dest.exists():
            http.download("%s/get/%s" % (BASE, item["filename"]), dest, timeout=300)
        files.append(str(dest))
    return {"files": files[:20], "records": len(listing), "notes": "%d archives" % len(listing)}
