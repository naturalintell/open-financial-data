"""Fetch canada-proactive-disclosure-contracts-grants: Government of Canada proactive disclosure.

Two CKAN datasets on open.canada.ca, discovered through the CKAN action API (keyless):
  d8f85d91-7dec-4fd1-8055-483b77225d8b  Proactive Publication - Contracts (over $10,000, plus legacy data
                                         and a $10K-and-under aggregate)
  432527ab-7aac-45b5-81d6-7597107a7013  Proactive Disclosure - Grants and Contributions
Their CSV resources are one big file each (contracts about 650 MB, grants about 2.5 GB), bilingual
column names. "Nothing to Report" files are skipped.

  limit=N    -> sample mode: the first N MB of each CSV (HTTP Range), cut at a line boundary
  limit=None -> every CSV resource of both datasets in full (resumable: existing files skipped)
"""

from pathlib import Path

from ofd import http

CKAN = "https://open.canada.ca/data/api/3/action/package_show"
DATASETS = {"contracts": "d8f85d91-7dec-4fd1-8055-483b77225d8b", "grants": "432527ab-7aac-45b5-81d6-7597107a7013"}


def _name(r):
    n = r.get("name")
    return (n.get("en") or n.get("fr") or "") if isinstance(n, dict) else (n or "")


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, nbytes, rows = [], 0, 0
    for key, pid in DATASETS.items():
        pkg = http.get_json(CKAN, params={"id": pid})["result"]
        for r in pkg["resources"]:
            if (r.get("format") or "").upper() != "CSV" or "nothing to report" in _name(r).lower():
                continue
            dest = out_dir / key / (r["id"] + ".csv")
            dest.parent.mkdir(exist_ok=True)
            if limit is not None or not dest.exists():
                info = http.download(r["url"], dest, max_bytes=limit * 1024 * 1024 if limit else None, resume=limit is None)
                nbytes += info["bytes"]
                if info["truncated"]:
                    b = dest.read_bytes()
                    dest.write_bytes(b[: b.rfind(b"\n") + 1])
            (dest.with_suffix(".name.txt")).write_text(_name(r) + "\n" + r["url"] + "\n")
            rows += dest.read_bytes().count(b"\n") if limit is not None else 0
            files.append(str(dest))
    return {"files": files, "records": rows, "notes": "%d CSV resources, %d bytes downloaded this run" % (len(files), nbytes)}
