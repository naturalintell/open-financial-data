"""Fetch fsa-student-aid-data: Federal Student Aid Data Center workbooks.

The studentaid.gov Data Center index pages are an Angular app (no file links in the static HTML), but
every report they list is a static workbook under /sites/default/files/fsawg/datacenter/library/ (a few
under /sites/default/files/) with a predictable name. The names below were read from the rendered
Data Center pages (Federal Student Loan Portfolio, Title IV Program Volume Reports, Default Rates,
Composite Scores). Static names are listed explicitly; the quarterly and annual series are generated
from their naming patterns up to next year, so new releases are picked up without a browser. Every
candidate is checked by file signature (the host answers 404 for a missing name), so unknown names
are skipped silently.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: stop after N workbooks have been downloaded (same candidate list, same checks)
  limit=None -> every candidate that exists (resumable: existing files are skipped), ~300 workbooks
"""

import datetime as dt
from pathlib import Path

from ofd import http

ROOT = "https://studentaid.gov/sites/default/files/"
LIB = ROOT + "fsawg/datacenter/library/"
MAGIC = (b"\xd0\xcf\x11\xe0", b"PK\x03\x04")  # OLE2 .xls, zip-based .xlsx/.zip

# Portfolio page (Federal Student Loan Portfolio), static names.
PORTFOLIO = """PortfolioSummary.xls PortfoliobyLoanType.xls Portfolio-by-Age.xls DLPortfolio-by-Age.xls
IDRPortfolio-by-Age.xls Portfolio-by-Debt-Size.xls DLPortfolio-by-Debt-Size.xls IDRPortfolio-by-Debt-Size.xls
Portfolio-by-Location.xls DLPortfolio-by-Location.xls IDRPortfolio-by-Location.xls default-by-location.xls
Portfolio-by-School-Type.xls DLPortfolio-by-School-Type.xls IDRPortfolio-by-School-Type.xls
Portfolio-by-Age-Debt-Size.xls Portfolio-by-Location-by-Debt-Size.xls Portfolio-by-Location-by-Age.xls
LocationofFFELPLoans.xls PortfoliobyLoanStatus.xls DLbyDefermentType.xls DLbyForbearanceType.xls
FFELbyDefermentType.xls DLPortfoliobyRepaymentPlan.xls DLPortfoliobyDelinquencyStatus.xls
nonpayment-rates.xlsx idr-portfolio-by-scheduled-monthly-payment-amount.xlsx idr-portfolio-by-academic-level.xlsx
DLEnteringDefaults.xls Default_Recoveries_PCA.xls AidRecipientsSummary.xls SummarybySchoolType.xls""".split()

# Title IV / Pell / campus-based / College Board data-book files with irregular names.
IRREGULAR = [
    "23-24%20EOY%20PELL%20Pub%20Tables.zip",
    "23-24%20EOY%20PELL%20Research%20Tables.zip",
    "22-23%20EOY%20Publication%20tables.zip",
    "22-23%20EOY%20Research%20Tables.zip",
    "2021-2022-Pell-EOY-Tables.zip",
    "2021-2022-Pell-Research-Tables.zip",
    "2020-2021-Pell-EOY-Tables.zip",
    "2020-2021-Pell-Research-Tables.zip",
    "2019-2020%20Pell%20EOY%20Tables.zip",
    "2019-2020%20Pell%20Research%20Tables.zip",
    "2018-2019%20Pell%20EOY%20Tables.zip",
    "18-19%20EOY%20Pell%20Research%20Reports.zip",
    "CB%20Data%20Book%202025.zip",
    "CB%20DATA%20BOOK%202024.zip",
    "2023-CB-Data-Book.zip",
    "2022-CB-Data-Book.zip",
    "2021%20CB%20Data%20Book.zip",
    "2020%20CB%20Data%20Book.zip",
    "AY16Disbursements-by-Program.xlsx",
    "2016-17CampusBased.xls",
    "2015-16CampusBased.xls",
    "PCA_Report_FY16Q3.xlsx",
    "pca-report-fy18q4.xls",
    "PCA_Report_FY18Q3.xls",
    "PCA_Report_FY18Q2.xls",
    "PCA_Report_FY17Q4.xls",
    "PCA_Report_FY17Q3.xls",
    "PCA_Report_FY17Q2.xls",
    "PCA_Report_FY17Q1.xls",
    "PCA_Report_FY16Q4.xls",
    "PCA_Report_FY16Q2.xls",
    "PCA_Report_FY16Q1.xls",
    "20152016CompositeScores.xls",
    "20142015CompositeScores.xls",
    "20132014CompositeScores.xls",
    "1213CompositeScores.xls",
    "1112CompositeScores.xls",
    "1011CompositeScores.xls",
    "0910CompositeScores.xls",
    "0809CompositeScores.xls",
    "0708CompositeScores.xls",
    "0607CompositeScores.xls",
    "Q41718AY.xls",
    "Q31718AY.xls",
    "Q21718AY.xls",
    "Q11718AY.xls",
    "Q41617AY.xls",
    "Q31617AY.xls",
    "Q21617AY.xls",
    "Q11617AY.xls",
    "Q41516AY.xls",
    "Q31516AY.xls",
    "Q21516AY.xls",
    "Q11516AY.xls",
    "Q41415AY.xls",
    "Q31415AY.xls",
    "Q21415AY.xls",
    "Q41314AY.xls",
    "Q21314AY.xls",
    "Q11314AY.xls",
]


def _candidates(today=None):
    today = today or dt.date.today()
    last = today.year + 1
    out = list(PORTFOLIO) + list(IRREGULAR)
    for y in range(2014, 2018):  # old dashboard names
        out += ["DL_Dashboard_AY%d_%d_Q%d.xls" % (y, y + 1, q) for q in (1, 2, 3, 4)]
    for y in range(2018, last + 1):
        yy = y % 100
        out += ["dl-dashboard-ay%d-%d-q%d.xls" % (y, y + 1, q) for q in (1, 2, 3, 4)]
        out += ["grants-ay%02d-%02d-q%d.xls" % (yy, yy + 1, q) for q in (1, 2, 3, 4)]
    for yy in range(16, last % 100 + 2):
        out += [
            "AY%dDisbursements-by-Age.xls" % yy,
            "AY%dDisbursements-by-Location.xls" % yy,
            "AY%dDisbursements-by-Program.xls" % yy,
            "AY%dDisbursements-By-Program.xls" % yy,
        ]
    for yy in range(18, last % 100 + 1):
        out += [
            "ay%d-%d-campus-based.xls" % (yy, yy + 1),
            "ay-%d-%d-composite-scores.xls" % (yy, yy + 1),
            "ay%d-%d-composite-scores.xls" % (yy, yy + 1),
        ]
    # Servicer portfolio snapshots: quarter-end dates, mmddyy, from 2018 Q3 on.
    for y in range(2018, last + 1):
        for md in ("0331", "0630", "0930", "1231"):
            stamp = md + "%02d" % (y % 100)
            for stem in ("servicer-portfolio-by-loan-status", "servicer-portfolio-by-repayment-plan"):
                out.append("%s%s.xls" % (stem, stamp))
    # 2014-2018 servicer files used other stems (mdyy without zero padding in places); try the common forms.
    for y in range(2014, 2019):
        for md in ("331", "630", "930", "1231", "0331", "0630", "0930"):
            for stem in ("ServicerPortfoliobyLoanStatus", "ServicerPortfoliobyRepaymentPlan"):
                out.append("%s%s%02d.xls" % (stem, md, y % 100))
        for stem in ("ServicerPortfoliobyRepaymentPlan",):
            for md in ("3312", "6302", "9302", "12312"):
                out.append("%s%s%d.xls" % (stem, md, y))
    seen, uniq = set(), []
    for n in out:
        if n not in seen:
            seen.add(n)
            uniq.append(n)
    return uniq


def _get(name, out_dir):
    """Download one candidate if it exists. Returns the path or None."""
    dest = out_dir / name.replace("%20", " ")
    if dest.exists():
        return dest
    for base in (LIB, ROOT):
        url = base + name
        try:
            head = http.get(url, max_bytes=8).content
        except http.FetchError as e:
            if e.status in (403, 404):
                continue
            raise
        if not head.startswith(MAGIC):
            continue
        http.download(url, dest)
        return dest
    return None


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, tried = [], 0
    for name in _candidates():
        if limit is not None and len(files) >= limit:
            break
        tried += 1
        p = _get(name, out_dir)
        if p:
            files.append(str(p))
    if not files:
        raise http.FetchError("no FSA Data Center workbooks downloaded (%d names tried)" % tried)
    return {"files": files[:20], "records": len(files), "notes": "%d workbooks downloaded, %d names tried" % (len(files), tried)}
