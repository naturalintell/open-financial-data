"""Fetch wto-dispute-settlement-cases: WTO dispute settlement case pages (DS1 ... latest).

Per dispute: the public case page https://www.wto.org/english/tratop_e/dispu_e/cases_e/ds<N>_e.htm
(title, complainant, consultations, panel and Appellate Body summary text, links to reports), plus the two
site-wide data arrays that populate the 'key facts' and timeline widgets:
  /library/disputes/dispute_arrays_e.js  (complainants, respondents, agreements cited, status)
  /library/disputes/ds_dates_array.js    (panel request, establishment, circulation, adoption dates)

fetch(out_dir, limit=None)
  limit=N    -> sample: the two arrays plus case pages DS1..DSN
  limit=None -> DS1 up to the first run of 6 consecutive empty numbers (about 650 cases), resumable
"""

from pathlib import Path

from ofd import http

BASE = "https://www.wto.org"
CASE = BASE + "/english/tratop_e/dispu_e/cases_e/ds%d_e.htm"
ARRAYS = ["/library/disputes/dispute_arrays_e.js", "/library/disputes/ds_dates_array.js"]


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    (out_dir / "cases").mkdir(parents=True, exist_ok=True)
    files = []
    for a in ARRAYS:
        dest = out_dir / a.rsplit("/", 1)[1]
        dest.write_text(http.get_text(BASE + a), encoding="utf-8")
        files.append(str(dest))
    n, misses, got = 1, 0, 0
    while misses < 6 and (limit is None or n <= limit) and n < 2000:
        dest = out_dir / "cases" / ("ds%d.html" % n)
        if dest.exists():
            got += 1
            misses = 0
            n += 1
            continue
        try:
            page = http.get_text(CASE % n)
        except http.FetchError as e:
            if e.status != 404:
                raise
            page = ""
        if "Summary of the dispute" in page or "Consultations" in page:
            dest.write_text(page, encoding="utf-8")
            files.append(str(dest))
            got += 1
            misses = 0
        else:
            misses += 1
        n += 1
    if not got:
        raise http.FetchError("no WTO dispute case pages found", None, CASE % 1)
    return {"files": files[:20], "records": got, "notes": "%d case pages; last number tried DS%d" % (got, n - 1)}
