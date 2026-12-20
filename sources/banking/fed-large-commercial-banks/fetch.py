"""Fetch fed-large-commercial-banks: Federal Reserve "Large Commercial Banks" release (LBR).

Quarterly ranking of every US domestically chartered commercial bank by consolidated assets, 2001 to present:
bank name and parent holding company, national rank, Bank ID (RSSD), headquarters city and state, charter type, consolidated
and domestic assets ($ millions), share of industry assets, cumulative share, and counts of domestic branches, foreign
branches and IBF status.
releaseDates.json lists the release folders (YYYYMMDD); each holds lrg_bnk_lst.txt (the fixed-width table). The release page
(default.htm, 0.8-1.6 MB) only repeats the same table inside HTML, so it is not fetched.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the newest N releases
  limit=None -> every release folder (about 100), lrg_bnk_lst.txt (resumable)
"""

import json
from pathlib import Path

from ofd import http

BASE = "https://www.federalreserve.gov/releases/lbr"


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    years = http.get_json(BASE + "/releaseDates.json")
    dates = sorted({d for y in years for m in y["Months"] for d in m["Dates"]}, reverse=True)
    (out_dir / "releaseDates.json").write_text(json.dumps(years, indent=1), encoding="utf-8")
    files, n = [str(out_dir / "releaseDates.json")], 0
    for d in dates:
        if limit is not None and n >= limit:
            break
        folder = out_dir / d
        folder.mkdir(exist_ok=True)
        got = 0
        for name in ("lrg_bnk_lst.txt",):
            dest = folder / name
            if not dest.exists():
                try:
                    http.download("%s/%s/%s" % (BASE, d, name), dest)
                except http.FetchError as e:
                    if e.status == 404:  # listed release dates without a published folder (for example 20260331)
                        continue
                    raise
            files.append(str(dest))
            got += 1
        if got:
            n += 1
        else:
            folder.rmdir()
    return {"files": files, "records": n, "notes": "%d releases" % n}
