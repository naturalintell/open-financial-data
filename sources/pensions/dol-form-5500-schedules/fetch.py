"""Fetch dol-form-5500-schedules: the schedule tables of DOL EBSA Form 5500 filings (EFAST2, 2009-present).

DOL publishes, per plan year, one zip per table at
  https://www.askebsa.dol.gov/FOIA%20Files/{year}/Latest/{TABLE}_{year}_Latest.zip
holding a CSV plus a *_layout.txt data dictionary. "Latest" = most recent amendment of each filing.
This source covers the schedule tables, each keyed by ACK_ID to dol-form-5500:
  F_SCH_A insurance contracts and broker commissions; F_SCH_C service-provider compensation (C + parts);
  F_SCH_D DFE/plan-asset interests (master trusts, 103-12 entities); F_SCH_H large-plan financials (assets,
  income, expenses); F_SCH_I small-plan financials; F_SCH_MB / F_SCH_SB multiemployer / single-employer
  actuarial info; F_SCH_R retirement plan information; F_SCH_G financial transaction schedules.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: newest published plan year, first N data rows of each table, read from the
                zip via HTTP Range requests (the zip is not downloaded)
  limit=None -> every plan year 2009..newest, each zip saved as-is (resumable: existing zips skipped)
"""

import datetime as dt
import io
from pathlib import Path

from ofd import http

URL = "https://www.askebsa.dol.gov/FOIA%20Files/{y}/Latest/{t}_{y}_Latest.zip"
TABLES = [
    "F_SCH_A",
    "F_SCH_A_PART1",
    "F_SCH_C",
    "F_SCH_C_PART1_ITEM1",
    "F_SCH_C_PART1_ITEM2",
    "F_SCH_C_PART1_ITEM2_CODES",
    "F_SCH_C_PART1_ITEM3",
    "F_SCH_C_PART2",
    "F_SCH_D",
    "F_SCH_D_PART1",
    "F_SCH_D_PART2",
    "F_SCH_G",
    "F_SCH_G_PART1",
    "F_SCH_G_PART2",
    "F_SCH_G_PART3",
    "F_SCH_H",
    "F_SCH_H_PART1",
    "F_SCH_I",
    "F_SCH_MB",
    "F_SCH_MB_PART2",
    "F_SCH_R",
    "F_SCH_R_PART1",
    "F_SCH_SB",
    "F_SCH_SB_PART1",
]
FIRST_YEAR = 2009


def _years_newest_first():
    return range(dt.date.today().year, FIRST_YEAR - 1, -1)


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, rows, years = [], 0, set()
    for y in _years_newest_first():
        got = False
        for t in TABLES:
            url = URL.format(y=y, t=t)
            try:
                if limit is None:
                    dest = out_dir / ("%s_%d_Latest.zip" % (t, y))
                    if not dest.exists():
                        http.download(url, dest, timeout=300)
                    files.append(str(dest))
                    got = True
                    continue
                z = http.open_remote_zip(url)
            except http.FetchError as e:
                if e.status in (403, 404):  # year not published yet
                    continue
                raise
            for name in z.namelist():
                low = name.lower()
                if not (low.endswith(".csv") or low.endswith("_layout.txt")):
                    continue
                dest = out_dir / str(y) / Path(name).name
                dest.parent.mkdir(parents=True, exist_ok=True)
                with z.open(name) as src, open(dest, "w", encoding="utf-8") as fh:
                    for i, line in enumerate(io.TextIOWrapper(src, encoding="utf-8", errors="replace")):
                        if low.endswith(".csv") and i > limit:
                            break
                        fh.write(line)
                        if low.endswith(".csv"):
                            rows += 1
                files.append(str(dest))
            got = True
        if got:
            years.add(y)
            if limit is not None:
                break  # sample mode: newest year only
    return {"files": files[:20], "records": rows, "notes": "plan years: %s" % sorted(years)}
