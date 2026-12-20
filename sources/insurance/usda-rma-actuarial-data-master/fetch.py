"""Fetch usda-rma-actuarial-data-master: USDA RMA Actuarial Data Master (ADM), the rates, yields, prices and coverage tables
behind US federal crop insurance, one zip per reinsurance year.

Index: https://pubfs-rma.fpac.usda.gov/pub/References/actuarial_data_master/<year>/index.html lists <year>_ADM_YTD.zip
(year-to-date full table set; 2.2-2.7 GB zipped per year from 2015). Each zip holds ~55 pipe-delimited tables
(A00030 InsuranceOffer, A00200 Date, A01010 BaseRate, A01100 YieldAndTyield, A00810 Price, A01130 AreaCoverageLevel...).
Layout: <year>/ADMLayout.zip.

fetch(out_dir, limit=None)
  limit=N    -> sample: the small lookup tables (Commodity, County, State, Type, Practice...) fully and the first ~N lines of
                three big tables, read from the newest year's zip through HTTP Range (no full download)
  limit=None -> all <year>_ADM_YTD.zip files for every year the index lists (about 27 GB compressed), resumable
"""

import re
from pathlib import Path

from ofd import http

BASE = "https://pubfs-rma.fpac.usda.gov/pub/References/actuarial_data_master/"
SMALL = ("A00420_Commodity", "A00440_County", "A00520_State", "A00540_Type", "A00510_Practice", "A00460_InsurancePlan")
BIG = ("A01010_BaseRate", "A00810_Price", "A00030_InsuranceOffer")


def years():
    html = http.get_text(BASE)
    return sorted(set(re.findall(r"\./(\d{4})/index\.html", html)), reverse=True)


def ytd_name(year):
    html = http.get_text("%s%s/index.html" % (BASE, year))
    m = re.search(r'href="\./(%s_ADM_YTD\.zip)"' % year, html)
    return m.group(1) if m else None


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, records, notes = [], 0, []
    if limit is not None:
        for year in years():
            name = ytd_name(year)
            if not name:
                continue
            z = http.open_remote_zip(BASE + year + "/" + name)
            for info in z.infolist():
                stem = info.filename
                if any(s in stem for s in SMALL):
                    take = None
                elif any(s in stem for s in BIG):
                    take = limit * 200
                else:
                    continue
                with z.open(info) as fh:
                    data = fh.read(take) if take else fh.read()
                if take:
                    data = data[: data.rfind(b"\n") + 1]
                dest = out_dir / stem
                dest.write_bytes(data)
                records += data.count(b"\n")
                files.append(str(dest))
            notes.append("sample from %s/%s" % (year, name))
            break
        return {"files": files, "records": records, "notes": "; ".join(notes)}
    for year in years():
        name = ytd_name(year)
        if not name:
            continue
        dest = out_dir / name
        if not dest.exists():
            http.download(BASE + year + "/" + name, dest, timeout=1800)
        files.append(str(dest))
    return {"files": files, "records": None, "notes": "full YTD zips for %d years" % len(files)}
