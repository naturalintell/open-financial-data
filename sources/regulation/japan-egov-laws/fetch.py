"""Fetch japan-egov-laws: every Japanese law, cabinet order and ministerial ordinance from the e-Gov Law API v2 (Japanese XML).

  https://laws.e-gov.go.jp/api/2/laws?limit=100&offset=N      paged catalogue (law_id, number, title, category, abbreviations)
  https://laws.e-gov.go.jp/api/2/law_file/xml/{law_id}        current text of the law as Standard Law XML

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the N first laws of category 金融・保険 (finance and insurance), then others
  limit=None -> all laws (resumable: existing files are skipped)
"""

import json
from pathlib import Path

from ofd import http

API = "https://laws.e-gov.go.jp/api/2"


def _catalogue(max_laws=None):
    offset, total = 0, None
    while (total is None or offset < total) and (max_laws is None or offset < max_laws):
        page = http.get_json(API + "/laws", params={"limit": 100, "offset": offset})
        total = page["total_count"]
        if not page["laws"]:
            return
        for law in page["laws"]:
            yield law
        offset += len(page["laws"])


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    (out_dir / "xml").mkdir(parents=True, exist_ok=True)
    laws = list(_catalogue(None if limit is None else 300))  # sample: first 3 catalogue pages only (limit=None walks all 96)
    (out_dir / "catalogue.jsonl").write_text("".join(json.dumps(l, ensure_ascii=False) + "\n" for l in laws), encoding="utf-8")
    laws.sort(key=lambda l: l["revision_info"].get("category") != "金融・保険")  # finance first (stable)
    if limit is not None:
        laws = laws[:limit]
    files, nbytes = [], 0
    for law in laws:
        law_id = law["law_info"]["law_id"]
        dest = out_dir / "xml" / (law_id + ".xml")
        if not dest.exists():
            try:
                http.download(API + "/law_file/xml/" + law_id, dest, timeout=180)
            except http.FetchError as e:
                if e.status != 404:
                    raise
                # promulgated but not yet in force: no current text under law_id, only under its revision id
                rev = law["revision_info"]["law_revision_id"]
                try:
                    http.download(API + "/law_file/xml/" + rev, dest, timeout=180)
                except http.FetchError as e2:
                    if e2.status == 404:
                        continue
                    raise
        nbytes += dest.stat().st_size
        if len(files) < 20:
            files.append(str(dest))
    return {"files": files, "records": len(laws), "notes": "%d laws, %.1f MB XML" % (len(laws), nbytes / 1e6)}
