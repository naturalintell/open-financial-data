"""Fetch house-financial-disclosures: US House Clerk financial disclosure reports and periodic transaction reports (PTRs).

Per year the Clerk publishes an index (YYYYFD.zip with .xml and .txt: member name, state/district, filing type,
filing date, DocID) and the filed documents as PDFs:
  annual / candidate / amendment / termination reports (FilingType C, A, O, X, D, T, ...) ->
      https://disclosures-clerk.house.gov/public_disc/financial-pdfs/<year>/<DocID>.pdf
  periodic transaction reports, the stock-trade disclosures (FilingType P) ->
      https://disclosures-clerk.house.gov/public_disc/ptr-pdfs/<year>/<DocID>.pdf

fetch(out_dir, limit=None)
  limit=N    -> sample mode: current year index plus the N newest PDFs (PTRs first, they are the trades)
  limit=None -> every year 2008..current: index + every PDF (resumable)
"""

import datetime as dt
import re
import zipfile
from pathlib import Path

from ofd import http

BASE = "https://disclosures-clerk.house.gov/public_disc/"
FIRST_YEAR = 2008
MEMBER = re.compile(r"<Member>(.*?)</Member>", re.S)


def _field(block, tag):
    m = re.search(r"<%s>(.*?)</%s>" % (tag, tag), block, re.S)
    return m.group(1).strip() if m else ""


def _year(year, out_dir, pdf_budget):
    """Download one year's index, then up to pdf_budget PDFs (None = all). Returns (files, n_filings, n_pdfs)."""
    out_dir.mkdir(parents=True, exist_ok=True)
    zp = out_dir / ("%dFD.zip" % year)
    http.download(BASE + "financial-pdfs/%dFD.zip" % year, zp)
    files = [str(zp)]
    with zipfile.ZipFile(zp) as z:
        for name in z.namelist():
            (out_dir / name).write_bytes(z.read(name))
        xml = z.read("%dFD.xml" % year).decode("utf-8-sig", errors="replace")
    members = [(_field(b, "FilingType"), _field(b, "DocID"), _field(b, "FilingDate")) for b in MEMBER.findall(xml)]
    # PTRs first (stock trades), then the rest
    members.sort(key=lambda m: (m[0] != "P",))
    pdfs = 0
    for ftype, doc_id, _date in members:
        if pdf_budget is not None and pdfs >= pdf_budget:
            break
        if not doc_id:
            continue
        folder = "ptr-pdfs" if ftype == "P" else "financial-pdfs"
        dest = out_dir / "pdf" / ("%s-%s.pdf" % (ftype, doc_id))
        if not dest.exists():
            try:
                http.download("%s%s/%d/%s.pdf" % (BASE, folder, year, doc_id), dest)
            except http.FetchError as e:
                if e.status in (403, 404):
                    continue
                raise
        pdfs += 1
        files.append(str(dest))
    return files, len(members), pdfs


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    this_year = dt.date.today().year
    files, filings, pdfs = [], 0, 0
    years = [this_year] if limit is not None else range(this_year, FIRST_YEAR - 1, -1)
    for y in years:
        f, n, p = _year(y, out_dir / str(y), limit)
        files += f
        filings += n
        pdfs += p
    return {"files": files[:20], "records": filings, "notes": "%d filings indexed, %d PDFs fetched" % (filings, pdfs)}
