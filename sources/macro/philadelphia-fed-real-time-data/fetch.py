"""Fetch philadelphia-fed-real-time-data: Philadelphia Fed Real-Time Data Research files.

Files are static downloads under /-/media/FRBP/Assets/Surveys-And-Data/ :
  * Real-Time Data Set for Macroeconomists (RTDSM): <var>MvQd.xlsx (quarterly data) / <var>MvMd.xlsx (monthly data),
    one workbook per variable with every data vintage since 1965; variable names are read from the
    "first, second, third release" page, then probed (the site answers 200 + HTML for missing files).
  * Survey of Professional Forecasters (SPF): mean/median/individual/dispersion workbooks, documentation, and the
    quarterly survey PDFs spfq<Q><YY>.pdf.
  * Livingston Survey, ADS business conditions index (all vintages), GDPplus, ATSIX vintages.
Links are scraped from the public pages, so new files are picked up automatically.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the first N files (small spreadsheets and documents first)
  limit=None -> every discovered file, resumable
"""

import datetime as dt
import re
from pathlib import Path

from ofd import http

SITE = "https://www.philadelphiafed.org"
RTD = SITE + "/surveys-and-data/real-time-data-research/"
MEDIA = SITE + "/-/media/FRBP/Assets/Surveys-And-Data/"
PAGES = [
    "mean-forecasts",
    "median-forecasts",
    "individual-forecasts",
    "dispersion-forecasts",
    "anxious-index",
    "survey-of-professional-forecasters",
    "livingston-survey",
    "gdpplus",
    "atsix",
    "ads",
    "real-time-data-set-for-macroeconomists",
    "first-second-third",
]
SAMPLE_MAX_FILE = 20_000_000  # sample mode skips bigger files (the ADS all-vintages workbook is 172 MB)
LINK = re.compile(r'href="(/-/media/FRBP/Assets/Surveys-And-Data/[^"?]+\.(?:xlsx|xls|zip|csv|txt|pdf))', re.I)
SKIP = ("business-review", "research-rap", "working-papers")
DOC_OK = ("spf-", "livingston-", "ads-technical", "ATSIX-Technical", "gen_doc", "ADS_Data-Use")


def is_doc_or_data(path):
    low = path.lower()
    if low.endswith(".pdf"):
        return any(k.lower() in path.lower() for k in DOC_OK) or re.search(r"/spfq\d\d\d\d\.pdf$", low) is not None
    return True


def exists(url, kinds):
    try:
        ctype = http.head(url).get("content-type", "").lower()
    except http.FetchError:
        return False
    return any(k in ctype for k in kinds)


def discover():
    """Yield file URLs: files linked from the pages first, then probed RTDSM workbooks and SPF reports."""
    seen = set()

    def new(url):
        key = url.lower()
        if key in seen:
            return False
        seen.add(key)
        return True

    rtds = []
    for page in PAGES:
        try:
            html = http.get_text(RTD + page, retries=1)
        except http.FetchError:
            continue
        for m in LINK.findall(html):
            if any(s in m for s in SKIP) or not is_doc_or_data(m):
                continue
            if new(SITE + m):
                yield SITE + m
        if page == "first-second-third":
            rtds = sorted(set(re.findall(r"xlsx/([A-Za-z0-9]+)_first_second_third\.xlsx", html)))
    # RTDSM workbooks (names are lower-case in the media library; the site answers 200 + HTML when missing)
    for var in rtds + ["m1", "m2", "tbill", "tbond", "rnx", "rinvchi", "pop"]:
        for suffix in ("MvQd", "MvMd"):
            url = MEDIA + "real-time-data/data-files/xlsx/%s%s.xlsx" % (var, suffix)
            if new(url) and exists(url, ("sheet", "excel")):
                yield url
    # quarterly SPF reports that the pages do not link
    for y in range(1990, dt.date.today().year + 1):
        for q in range(1, 5):
            url = MEDIA + "survey-of-professional-forecasters/%d/spfq%d%02d.pdf" % (y, q, y % 100)
            if new(url) and exists(url, ("pdf",)):
                yield url


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, total = [], 0
    for u in discover():
        if limit is not None and len(files) >= limit:
            break
        dest = out_dir / u.split("/Surveys-And-Data/")[1]
        if limit is not None and not dest.exists() and (http.content_length(u) or 0) > SAMPLE_MAX_FILE:
            continue
        if not dest.exists():
            http.download(u, dest)
        files.append(str(dest))
        total += dest.stat().st_size
    return {"files": files[:40], "records": len(files), "notes": "%d files, %.1f MB" % (len(files), total / 1e6)}
