"""Fetch reginfo-eo12866-reviews: OIRA Executive Order 12866 regulatory review XML (1981-present).

reginfo.gov publishes one XML per report on /public/do/XMLReportList:
  EO_RULES_UNDER_REVIEW.xml, EO_RULE_COMPLETED_30_DAYS.xml, EO_RULE_COMPLETED_YTD.xml,
  EO_RULE_COMPLETED_<year>.xml (1981 onward), EO_<year>_Meeting_Data_*.xml (EO 12866 meetings with
  outside parties: requester organisation, RIN, date), AGY_AGENCY_LIST.xml. Each review row has the RIN, agency, title,
  stage, received/concluded dates and the conclusion (consistent, withdrawn, etc.).

fetch(out_dir, limit=None)
  limit=N    -> sample: under-review file plus the N most recent yearly files
  limit=None -> every file listed (resumable)
"""

import re
from pathlib import Path

from ofd import http

BASE = "https://www.reginfo.gov/public/do/"


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    page = http.get_text(BASE + "XMLReportList", timeout=120)
    names = list(dict.fromkeys(re.findall(r"XMLViewFileAction\?f=((?:EO_|AGY_)[A-Za-z0-9_]+\.xml)", page)))
    if not names:
        raise RuntimeError("no EO review XML links found on XMLReportList")
    if limit:
        # sample: the live under-review file, the agency list, the newest meeting file, then newest yearly files
        pri = [n for n in names if not n.startswith("EO_RULE_COMPLETED_20")]
        yrs = sorted([n for n in names if n.startswith("EO_RULE_COMPLETED_20")], reverse=True)
        names = pri[:3] + yrs[: max(limit - 1, 1)]
    files, records = [], 0
    for n in names:
        dest = out_dir / n
        if not dest.exists():
            http.download(BASE + "XMLViewFileAction", dest, params={"f": n}, timeout=300)
        b = dest.read_bytes()
        records += b.count(b"<REGACT>") + b.count(b"<ROW>") + b.count(b"<AGENCY>")
        files.append(str(dest))
    return {"files": files, "records": records, "notes": "%d report files" % len(files)}
