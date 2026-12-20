"""Fetch harvard-case-law: Harvard Caselaw Access Project (static.case.law), ~6.7M US court cases 1658-2020.

Each reporter volume is published as <reporter>/<volume>.zip containing json/ (one file per case with
metadata + casebody text + cites_to), html/ and metadata/.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: first N cases, read from a remote volume zip by HTTP Range (no full download),
                written as cases.jsonl (priority reporters first: US Reports, F.3d, F.2d, F.Supp.)
  limit=None -> download every volume zip (about 40,600 zips, ~95 GB; resumable, existing zips skipped)
"""

import json
from pathlib import Path

from ofd import http

BASE = "https://static.case.law/"
PRIORITY = ["us", "f3d", "f2d", "f-supp-2d", "f-supp", "f-appx", "br", "ny", "cal"]


def volumes():
    vols = http.get_json(BASE + "VolumesMetadata.json")
    rank = {s: i for i, s in enumerate(PRIORITY)}
    vols.sort(key=lambda v: (rank.get(v["reporter_slug"], 99), v["reporter_slug"], v["volume_folder"]))
    return vols


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    vols = volumes()
    if limit is not None:
        out = out_dir / "cases.jsonl"
        n = 0
        with open(out, "w", encoding="utf-8") as fh:
            for v in vols:
                url = "%s%s/%s.zip" % (BASE, v["reporter_slug"], v["volume_folder"])
                try:
                    z = http.open_remote_zip(url)
                except http.FetchError:
                    continue
                for name in z.namelist():
                    if not name.startswith("json/") or not name.endswith(".json"):
                        continue
                    case = json.loads(z.read(name).decode("utf-8"))
                    case["_volume"] = "%s/%s" % (v["reporter_slug"], v["volume_folder"])
                    fh.write(json.dumps(case, ensure_ascii=False) + "\n")
                    n += 1
                    if n >= limit:
                        return {"files": [str(out)], "records": n, "notes": "%d volumes listed in VolumesMetadata.json" % len(vols)}
        return {"files": [str(out)], "records": n, "notes": "ran out of volumes"}
    files, got = [], 0
    for v in vols:
        dest = out_dir / v["reporter_slug"] / (v["volume_folder"] + ".zip")
        if not dest.exists():
            try:
                http.download(BASE + "%s/%s.zip" % (v["reporter_slug"], v["volume_folder"]), dest, timeout=300)
            except http.FetchError as e:
                if e.status != 404:
                    raise
                continue
        got += 1
        files.append(str(dest))
    return {"files": files[:50], "records": got, "notes": "%d volume zips" % got}
