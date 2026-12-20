"""Fetch france-decp-consolidated: DECP, Donnees essentielles de la commande publique (consolidated awards).

The French public-procurement award register (every contract above EUR 40,000 awarded by a French public buyer,
published by buyers on their profiles and consolidated by the Etalab / data.gouv.fr "decp" pipeline).
Dataset: https://www.data.gouv.fr/datasets/donnees-essentielles-de-la-commande-publique-fichiers-consolides/
The data.gouv.fr API lists the resource files; the yearly files decp-<yyyy>.json hold every award for that
period (monthly files decp-<yyyy>-<mm>.json, decp-global.json, decp.xml and decp.ocds.json are re-cuts of the same
records and are skipped).

  limit=N    -> sample mode: first 2 MB of the smallest-numbered monthly file, closed into valid JSON (N is the
                number of files, capped at 2)
  limit=None -> every yearly decp-<yyyy>.json in full (about 3 GB), resumable (existing files skipped)
"""

import re
from pathlib import Path

from ofd import http

API = "https://www.data.gouv.fr/api/1/datasets/donnees-essentielles-de-la-commande-publique-fichiers-consolides/"
YEARLY = re.compile(r"^decp-\d{4}\.json$")
MONTHLY = re.compile(r"^decp-\d{4}-\d{2}\.json$")


def _resources():
    return http.get_json(API)["resources"]


def _close(path):
    """Cut a truncated pretty-printed DECP JSON at the last complete market object and close it."""
    b = path.read_bytes()
    cut = b.rfind(b"\n      },\n")
    if cut > 0:
        path.write_bytes(b[:cut] + b"\n      }\n    ]\n  }\n}\n")


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    res = _resources()
    files, records = [], 0
    if limit is not None:
        monthly = sorted([r for r in res if MONTHLY.match(r["title"])], key=lambda r: r["title"])
        # pick the files from 2025 on (full schema); small ones first keep the sample cheap
        monthly = [r for r in monthly if r["title"] >= "decp-2025"][: max(1, min(limit, 2))]
        for r in monthly:
            dest = out_dir / r["title"]
            http.download(r["url"], dest, max_bytes=2 << 20, resume=False)
            _close(dest)
            records += dest.read_bytes().count(b'"acheteur"')
            files.append(str(dest))
        return {"files": files, "records": records, "notes": "first 2 MB of %d monthly file(s), closed into valid JSON" % len(files)}
    todo = sorted([r for r in res if YEARLY.match(r["title"])], key=lambda r: r["title"])
    if not todo:
        raise http.FetchError("no yearly decp-<yyyy>.json resources found (dataset layout changed?)", None, API)
    for r in todo:
        dest = out_dir / r["title"]
        if not dest.exists():
            http.download(r["url"], dest)
        files.append(str(dest))
    return {"files": files, "records": 0, "notes": "%d yearly files" % len(files)}
