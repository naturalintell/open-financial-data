"""Fetch un-data: the UN Statistics Division SDG Global Database (unstats.un.org/sdgapi), the official UN series behind the
17 Sustainable Development Goals: about 700 series (poverty, finance and ODA, debt service, remittances, trade, employment,
inflation of food prices, financial inclusion, ...) by country, year and disaggregation, with footnotes and sources.

Keyless REST API, documented at https://unstats.un.org/sdgapi/swagger. Saved files:
  meta/goals.json        goals -> targets -> indicators tree (names, descriptions)
  meta/series.json       the series catalogue (code, description, indicators it serves)
  series/{code}.csv      every observation of one series (POST /v1/sdg/Series/DataCSV)

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the first N series (alphabetical order of code)
  limit=None -> all series, resumable (existing CSVs are skipped)
Other UN datasets named in the 'UN Data' brief (National Accounts Main Aggregates, UNdata SDMX, Comtrade) have their own sources or
are listed in leads.
"""

import json
from pathlib import Path

from ofd import http

API = "https://unstats.un.org/sdgapi/v1/sdg"


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    (out_dir / "meta").mkdir(parents=True, exist_ok=True)
    (out_dir / "series").mkdir(parents=True, exist_ok=True)
    goals = http.get_json(API + "/Goal/List", params={"includechildren": "true"})
    (out_dir / "meta" / "goals.json").write_text(json.dumps(goals, ensure_ascii=False), encoding="utf-8")
    series = http.get_json(API + "/Series/List")
    (out_dir / "meta" / "series.json").write_text(json.dumps(series, ensure_ascii=False), encoding="utf-8")
    codes = sorted({s["code"] for s in series})
    if not codes:
        raise RuntimeError("empty series list from the SDG API")
    chosen = codes if limit is None else codes[:limit]
    files, nbytes, rows = [str(out_dir / "meta" / "goals.json"), str(out_dir / "meta" / "series.json")], 0, 0
    for code in chosen:
        dest = out_dir / "series" / (code + ".csv")
        if not dest.exists():
            r = http.request(API + "/Series/DataCSV", data={"seriesCodes": code}, method="POST", timeout=300)
            if not r.content.startswith(b"Goal,"):
                raise RuntimeError("unexpected response for series %s: %r" % (code, r.content[:120]))
            dest.write_bytes(r.content.rstrip(b" \t\r\n\x00") + b"\n")  # the server pads the CSV with NUL bytes to a 256 KB multiple
        files.append(str(dest))
        nbytes += dest.stat().st_size
        rows += max(0, dest.read_bytes().count(b"\n") - 1)
    return {"files": files, "records": rows, "notes": "%d of %d series, %d CSV bytes" % (len(chosen), len(codes), nbytes)}
