"""Fetch ecfr-agencies-cfr-map: eCFR admin API agency list with CFR title/chapter assignments.

One JSON document: every agency and sub-agency with name, short_name, slug, parent/children
and cfr_references (title + chapter [+ subtitle/part]). It maps an issuing agency to the exact
parts of the CFR it writes, which is how a rule is tied to the agency that must enforce it.
Also saves the eCFR titles listing (title names, latest amended/issue dates, reserved flags)
and the per-title structure endpoint is left for the ecfr source.

fetch(out_dir, limit=None)
  limit is ignored (the whole dataset is about 100 KB)
"""

import json
from pathlib import Path

from ofd import http


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    ag = http.get_json("https://www.ecfr.gov/api/admin/v1/agencies.json")
    (out_dir / "agencies.json").write_text(json.dumps(ag, ensure_ascii=False, indent=1), encoding="utf-8")
    titles = http.get_json("https://www.ecfr.gov/api/versioner/v1/titles.json")
    (out_dir / "titles.json").write_text(json.dumps(titles, ensure_ascii=False, indent=1), encoding="utf-8")

    def count(a):
        return 1 + sum(count(c) for c in a.get("children") or [])

    n = sum(count(a) for a in ag.get("agencies", []))
    return {
        "files": [str(out_dir / "agencies.json"), str(out_dir / "titles.json")],
        "records": n,
        "notes": "%d agencies and sub-agencies, %d titles" % (n, len(titles.get("titles", []))),
    }
