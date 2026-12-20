"""Fetch nyfed-markets-data: Federal Reserve Bank of New York Markets Data API (keyless JSON).

Groups of tasks, each writing one JSON file, newest first inside a group:
  rates      reference rates (EFFR, OBFR, SOFR, BGCR, TGCR, SOFR averages/index) per year   rates/all/search.json
  soma       SOMA summary, as-of date list, and full holdings per as-of date (tsy, agency; the agency file also carries all MBS rows)
  pd         primary dealer statistics: series list, then each series (1,500+ keyids)
  ops        repo/reverse repo, Treasury, agency MBS operations and securities-lending results per year
  other      market share report, FX swap lines

fetch(out_dir, limit=None)
  limit=N    -> sample: the first N tasks, taken round-robin across the groups (newest first)
  limit=None -> every task; existing files are skipped so the run resumes
"""

import datetime as dt
import json
from pathlib import Path

from ofd import http

API = "https://markets.newyorkfed.org/api"
YEAR0 = {"rates": 2000, "rp": 2013, "tsy": 2000, "ambs": 2009, "seclending": 2000}


def _year_ranges(first):
    this = dt.date.today().year
    for y in range(this, first - 1, -1):
        yield y, "%d-01-01" % y, ("%d-12-31" % y) if y < this else dt.date.today().isoformat()


def _get(path, params=None):
    try:
        return http.get(API + path, params=params).content
    except http.FetchError as e:
        if e.status in (400, 404):
            return None
        raise


def _tasks():
    """Yield (group, relative filename, path, params) in an order that is newest first within a group."""
    groups = {}
    g = groups.setdefault
    g("rates", []).extend(
        ("rates", "rates/all_%d.json" % y, "/rates/all/search.json", {"startDate": a, "endDate": b})
        for y, a, b in _year_ranges(YEAR0["rates"])
    )
    soma = g("soma", [])
    soma.append(("soma", "soma/summary.json", "/soma/summary.json", None))
    # as-of dates are discovered lazily by the caller (needs a request); placeholder marker
    soma.append(("soma", "soma/asofdates.json", "/soma/asofdates/list.json", None))
    ops = g("ops", [])
    for y, a, b in _year_ranges(YEAR0["rp"]):
        ops.append(("ops", "ops/repo_%d.json" % y, "/rp/results/search.json", {"startDate": a, "endDate": b}))
        ops.append(
            ("ops", "ops/reverserepo_propositions_%d.json" % y, "/rp/reverserepo/propositions/search.json", {"startDate": a, "endDate": b})
        )
    for key in ("tsy", "ambs", "seclending"):
        for y, a, b in _year_ranges(YEAR0[key]):
            ops.append(("ops", "ops/%s_%d.json" % (key, y), "/%s/all/results/details/search.json" % key, {"startDate": a, "endDate": b}))
    g("other", []).extend(
        [
            ("other", "other/marketshare_quarterly.json", "/marketshare/qtrly/latest.json", None),
            ("other", "other/fxs_latest.json", "/fxs/all/latest.json", None),
        ]
    )
    return groups


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    groups = _tasks()

    # SOMA holdings tasks and primary dealer series need two discovery requests.
    asof = json.loads(_get("/soma/asofdates/list.json"))["soma"]["asOfDates"]
    holdings = []
    for d in asof:  # newest first
        # The agency endpoint already returns the MBS rows (securityType "MBS", identical to /soma/mbs/get/asof)
        # plus agency debt, so /soma/mbs is not fetched separately (it would double the SOMA volume).
        for kind in ("tsy", "agency"):
            holdings.append(("soma", "soma/%s/%s.json" % (kind, d), "/soma/%s/get/asof/%s.json" % (kind, d), None))
    groups["soma"].extend(holdings)
    pd_list = _get("/pd/list/timeseries.json")
    pd_tasks = [("pd", "pd/list_timeseries.json", "/pd/list/timeseries.json", None)]
    if pd_list:
        keys = sorted({x["keyid"] for x in json.loads(pd_list)["pd"]["timeseries"]})
        pd_tasks += [("pd", "pd/series/%s.json" % k, "/pd/get/%s.json" % k, None) for k in keys]
    groups["pd"] = pd_tasks

    order = []  # round-robin so a small sample touches every group
    queues = [list(v) for v in groups.values()]
    while any(queues):
        for q in queues:
            if q:
                order.append(q.pop(0))
    if limit is not None:
        order = order[:limit]

    files, records, skipped_empty = [], 0, 0
    for group, rel, path, params in order:
        dest = out_dir / rel
        if dest.exists():
            files.append(str(dest))
            continue
        body = _get(path, params)
        if not body or len(body) < 40:
            skipped_empty += 1
            continue
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(body)
        files.append(str(dest))
        records += 1
    return {"files": files, "records": records, "notes": "%d files written, %d empty/unavailable skipped" % (records, skipped_empty)}
