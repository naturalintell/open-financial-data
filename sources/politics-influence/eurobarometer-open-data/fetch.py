"""Fetch eurobarometer-open-data: Standard, Special and Flash Eurobarometer surveys and their published files.

The Eurobarometer portal (an Angular app) is backed by an open JSON API under https://europa.eu/eurobarometer/api/:
  survey/get/latest?nb=N            list of published surveys (id, reference, title, series, instrument, dates, EuroVoc themes)
  survey/get/one?id=ID              one survey with its deliverables (reports, data annexes, results tables, raw data)
  deliverable/download/file?deliverableId=ID   the file itself
The old data.europa.eu download keys (webgate.ec.europa.eu/ebsm/...) return 404, so this fetcher goes through the portal API.

Saved:
  surveys/<id>.json                   full survey record, including key findings and the deliverable list
  files/<id>/<name>                   English-language (or language-neutral) reports, data annexes, first results,
                                      summaries, results tables and raw data files; country factsheets, infographics,
                                      presentations and contract documents are skipped (duplicated or not content)

fetch(out_dir, limit=None)
  limit=N    -> sample: the N newest finance/economy-theme surveys, at most 3 files each, each capped at 3 MB
  limit=None -> every finance/economy-theme survey and all wanted deliverables (resumable by file)
"""

import json
import re
from pathlib import Path

from ofd import http

API = "https://europa.eu/eurobarometer/api/"
# deliverable type codes worth keeping (see metadata/deliverable_type/get/all)
WANT_ORDER = [
    "REPORS",
    "REPORT",
    "PUBREPORT",
    "FIRRES",
    "FIRSTR",
    "SUMMAR",
    "SUMMARY",
    "DATANX",
    "ANNEX",
    "CSV",
    "CSVRAW",
    "SPSS",
    "SAVRAW",
    "ODP",
    "QUEANX",
    "TECANX",
]


# EuroVoc micro-thesaurus codes of the finance and economy themes; surveys with none of them (humanitarian aid, civil
# protection, culture, ...) are skipped so the corpus stays on money, prices, banking, taxes and the economy.
FINANCE_THEMES = {
    "MT1606",
    "MT1611",
    "MT1621",
    "MT1626",
    "MT1631",
    "MT2406",
    "MT2411",
    "MT2416",
    "MT2421",
    "MT2426",
    "MT2431",
    "MT2436",
    "MT2441",
    "MT2446",
    "MT2451",
    "MT2026",
    "MT1021",
}


def _is_finance(s):
    return any((t.get("code") or "") in FINANCE_THEMES for t in s.get("themes") or [])


def _code(t):
    return t.get("code") if isinstance(t, dict) else t


def _wanted(detail):
    picks = []
    for d in detail.get("deliverables") or []:
        if _code(d.get("type")) not in WANT_ORDER:
            continue
        lang = _code(d.get("language")) or "en"
        if lang.lower() != "en" or d.get("country"):
            continue  # English (or language-neutral) EU-level files only; national copies are duplicates
        picks.append(d)
    picks.sort(key=lambda d: (WANT_ORDER.index(_code(d["type"])), d["id"]))
    return picks


def fetch(out_dir, limit=None):
    out = Path(out_dir)
    (out / "surveys").mkdir(parents=True, exist_ok=True)
    listing = http.get_json(API + "survey/get/latest", params={"nb": 10000})
    listing = [s for s in listing if _is_finance(s)]
    listing.sort(key=lambda s: (s.get("publicationFirstDate") or "", s["id"]), reverse=True)
    if limit:
        listing = listing[:limit]
    files, nsurveys, nfiles, nbytes = [], 0, 0, 0
    for s in listing:
        spath = out / "surveys" / ("%d.json" % s["id"])
        if spath.exists():
            detail = json.loads(spath.read_text(encoding="utf-8"))
        else:
            detail = http.get_json(API + "survey/get/one", params={"id": s["id"]})
            spath.write_text(json.dumps(detail, ensure_ascii=False), encoding="utf-8")
        nsurveys += 1
        files.append(str(spath))
        picks = _wanted(detail)
        for d in picks[:3] if limit else picks:
            name = re.sub(r"[^A-Za-z0-9._-]+", "_", d.get("name") or ("deliverable_%d" % d["id"]))
            dest = out / "files" / str(s["id"]) / name
            if dest.exists():
                continue
            try:
                http.download(
                    API + "deliverable/download/file",
                    dest,
                    params={"deliverableId": d["id"]},
                    max_bytes=3_000_000 if limit else None,
                    resume=False,
                )
            except http.FetchError as e:
                if e.status in (403, 404, 500):
                    continue
                raise
            nfiles += 1
            nbytes += dest.stat().st_size
            files.append(str(dest))
    return {
        "files": files[:20],
        "records": nsurveys,
        "notes": "%d surveys, %d deliverable files downloaded (%d bytes)" % (nsurveys, nfiles, nbytes),
    }
