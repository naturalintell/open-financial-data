"""Fetch riksbank-swea-api: Sveriges Riksbank SWEA open API (interest rates, SEK exchange rates, swap/government yields, macro series).

  GET https://api.riksbank.se/swea/v1/Series                       -> catalogue of ~117 series
  GET https://api.riksbank.se/swea/v1/Groups                       -> group tree
  GET https://api.riksbank.se/swea/v1/Observations/{seriesId}/{from}[/{to}]  -> [{"date","value"}]
Without an API key the service allows about 5 calls per minute, so the fetcher paces itself at ~13 s per call.

fetch(out_dir, limit=None)
  limit=N    -> catalogue + groups + the first N series (policy rate first), full history of each
  limit=None -> every series, one JSON file each; resumable (existing files skipped)
"""

import json
import time
from pathlib import Path

from ofd import http

BASE = "https://api.riksbank.se/swea/v1"
PACE = 13.0
_last = [0.0]


def _get(path):
    wait = _last[0] + PACE - time.time()
    if wait > 0:
        time.sleep(wait)
    try:
        return http.get_json(BASE + path, retries=6)
    finally:
        _last[0] = time.time()


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    (out_dir / "observations").mkdir(parents=True, exist_ok=True)
    files = []
    series = _get("/Series")
    (out_dir / "series.json").write_text(json.dumps(series, ensure_ascii=False), encoding="utf-8")
    groups = _get("/Groups")
    (out_dir / "groups.json").write_text(json.dumps(groups, ensure_ascii=False), encoding="utf-8")
    files += [str(out_dir / "series.json"), str(out_dir / "groups.json")]
    series.sort(key=lambda s: (s["seriesId"] != "SECBREPOEFF", s["seriesId"]))
    rows = 0
    n = 0
    for s in series:
        if limit is not None and n >= limit:
            break
        dest = out_dir / "observations" / (s["seriesId"] + ".json")
        n += 1
        if dest.exists():
            continue
        start = s.get("observationMinDate") or "1990-01-01"
        obs = _get("/Observations/%s/%s" % (s["seriesId"], start))
        if not isinstance(obs, list):
            continue
        dest.write_text(json.dumps({"series": s, "observations": obs}, ensure_ascii=False), encoding="utf-8")
        files.append(str(dest))
        rows += len(obs)
    return {"files": files, "records": rows, "notes": "%d of %d series fetched" % (n, len(series))}
