"""Fetch gleif-bic-mic-lei-mapping: GLEIF BIC-to-LEI and MIC-to-LEI relationship files.

Two small keyless zips from mapping.gleif.org: BIC (SWIFT bank identifier) -> LEI and
MIC (ISO 10383 market identifier code) -> operating-entity LEI. They are small (1.3 MB and 27 KB
uncompressed) so both are always fetched whole; limit only trims the saved CSV rows in sample mode.

fetch(out_dir, limit=None)
"""

import json
import zipfile
from pathlib import Path

from ofd import http

KINDS = {"bic-lei": "BIC", "mic-lei": "MIC"}


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, total = [], 0
    for kind in KINDS:
        meta = http.get_json("https://mapping.gleif.org/api/v2/%s/latest" % kind)["data"]
        attrs = meta["attributes"]
        zpath = out_dir / attrs["fileName"]
        if not zpath.exists():
            http.download(attrs["downloadLink"], zpath)
        with zipfile.ZipFile(zpath) as z:
            name = z.namelist()[0]
            text = z.read(name).decode("utf-8", "replace")
        lines = text.splitlines()
        n = len(lines) - 1
        total += n
        if limit is not None:
            dest = out_dir / ("%s.sample.csv" % kind)
            dest.write_text("\n".join(lines[: limit + 1]) + "\n", encoding="utf-8")
            zpath.unlink()
            files.append(str(dest))
        else:
            files.append(str(zpath))
        (out_dir / ("%s.meta.json" % kind)).write_text(json.dumps(meta, indent=1), encoding="utf-8")
        files.append(str(out_dir / ("%s.meta.json" % kind)))
    return {"files": files, "records": total, "notes": "BIC and MIC files, %d rows in the full files" % total}
