"""Fetch usitc-hts-schedule: the current US Harmonized Tariff Schedule (every 8/10-digit line with duty rates).

API: https://hts.usitc.gov/reststop/  (public REST behind hts.usitc.gov)
  exportList?from=0101&to=9999&format=JSON&styles=false -> the whole current schedule as one JSON array (~12.6 MB):
        htsno, indent, description, superior, units, general / special / other duty, footnotes, quotaQuantity, additionalDuties
  releaseList                                           -> metadata of every published revision (187 at last count)
  file?release=currentRelease&filename=General%20Notes  -> General Notes (binary, saved as-is, full run only)
  (The `release=` parameter of exportList is ignored by the server: it always returns the current schedule, so
   history has to be captured by re-running this fetcher on a schedule; see source.json leads for archives.)

fetch(out_dir, limit=None)
  limit=N    -> sample mode: chapters 01..N only (from=0101, to=NN99)
  limit=None -> the whole schedule in one request, plus releaseList and the General Notes file.
"""

import json
from pathlib import Path

from ofd import http

BASE = "https://hts.usitc.gov/reststop/"


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    releases = http.get_json(BASE + "releaseList")
    (out_dir / "releaseList.json").write_text(json.dumps(releases, indent=1), encoding="utf-8")
    current = next((r["name"] for r in releases if r.get("status") == "current"), releases[0]["name"])
    to = "9999" if limit is None else "%02d99" % min(max(int(limit), 1), 99)
    resp = http.get(BASE + "exportList", params={"from": "0101", "to": to, "format": "JSON", "styles": "false"}, timeout=180)
    rows = json.loads(resp.content.decode("utf-8-sig"))
    dest = out_dir / ("hts_%s.json" % current)
    dest.write_bytes(resp.content)
    files = [str(out_dir / "releaseList.json"), str(dest)]
    if limit is None:
        gn = out_dir / "General_Notes.bin"
        if not gn.exists():
            http.download(BASE + "file?release=currentRelease&filename=General%20Notes", gn)
        files.append(str(gn))
    return {"files": files, "records": len(rows), "notes": "release %s, %d lines, %d releases listed" % (current, len(rows), len(releases))}
