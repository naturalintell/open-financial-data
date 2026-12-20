"""Fetch nz-legislation-api: New Zealand Parliamentary Counsel Office legislation API (api.legislation.govt.nz).

Documented API (https://api.legislation.govt.nz/docs/), key needed (header X-Api-Key; 401 without it, confirmed live):
  GET /v0/works/?page=N&per_page=100&sort_by=year_asc[&legislation_type=act|secondary_legislation|bill|amendment_paper]
      -> {"results":[{"work_id","legislation_type","legislation_status",...,
                      "latest_matching_version":{"title","version_id","is_latest_version","formats":[{"type","url"}]}}],
          "page","per_page","total"}
  GET /v0/works/{work_id}/versions/   and   GET /v0/versions/{version_id}/   (older versions; not fetched here)
The latest version's XML URL is in latest_matching_version.formats (type "xml"), so no extra API request per work is needed.
Quota: 10,000 requests per key per day and 2,000 per IP per 5 minutes: the full run is resumable across days.

fetch(out_dir, limit=None)
  limit=N    -> first N works (metadata) and the latest XML of each
  limit=None -> every work (metadata appended to works.jsonl, deduplicated by work_id) and its latest XML in xml/<work_id>.xml;
                existing XML files are skipped. XML is served from www.legislation.govt.nz, which may challenge scripted
                clients: such failures are listed in xml_failed.txt rather than bypassed.
"""

import json
from pathlib import Path

from ofd import config, http

API = "https://api.legislation.govt.nz/v0"


def _xml_url(work):
    v = work.get("latest_matching_version") or {}
    for f in v.get("formats") or []:
        if str(f.get("type", "")).lower() == "xml" and str(f.get("url", "")).startswith("http"):
            return f["url"]
    return None


def fetch(out_dir, limit=None):
    key = config.require("NZ_LEGISLATION_API_KEY", "Free key from the NZ Parliamentary Counsel Office: see manual_setup steps.")
    out_dir = Path(out_dir)
    (out_dir / "xml").mkdir(parents=True, exist_ok=True)
    out = out_dir / "works.jsonl"
    failed = out_dir / "xml_failed.txt"
    hdr = {"X-Api-Key": key}
    seen = set()
    if limit is None and out.exists():
        for line in open(out, encoding="utf-8"):
            try:
                seen.add(json.loads(line)["work_id"])
            except Exception:
                pass
    n, got, page, files = 0, 0, 1, [str(out)]
    with open(out, "w" if limit is not None else "a", encoding="utf-8") as fh, open(failed, "w" if limit is not None else "a") as bad:
        while True:
            data = http.get_json(API + "/works/", params={"page": page, "per_page": 100, "sort_by": "year_asc"}, headers=hdr)
            rows = data.get("results") or []
            if not rows:
                break
            for w in rows:
                wid = w.get("work_id")
                dest = out_dir / "xml" / ("%s.xml" % wid)
                if wid not in seen:
                    fh.write(json.dumps(w, ensure_ascii=False) + "\n")
                    seen.add(wid)
                    n += 1
                url = _xml_url(w)
                if url and not dest.exists():
                    try:
                        http.download(url, str(dest), max_bytes=80_000_000)
                        got += 1
                        files.append(str(dest))
                    except http.FetchError as e:
                        bad.write("%s\t%s\t%s\n" % (wid, e.status, url))
                if limit is not None and n >= limit:
                    return {"files": files, "records": n, "notes": "sample works; %d XML files" % got}
            if page * 100 >= int(data.get("total") or 0):
                break
            page += 1
    return {"files": files, "records": n, "notes": "%d new works, %d XML files" % (n, got)}
