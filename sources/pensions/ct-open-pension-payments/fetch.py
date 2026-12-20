"""Fetch ct-open-pension-payments: Connecticut Open Pension: state retiree pension payment records, 2014-present.

Socrata SODA API on data.ct.gov, dataset rmqj-976w (8.3M rows, one row per retiree payment). The table is partitioned by
balance_year and each partition is paged with $limit/$offset ordered by :id, so a full run is resumable: a finished year gets a
.done marker, an interrupted year is continued from the number of complete lines already on disk.

The publisher's rows also carry first_name, last_name and middle_initial of retirees (real names for most rows since 2014).
This fetcher does not request those three columns ($select): a financial corpus does not need named individuals, and the hashed
ct_empl_id_rcd already links one retiree's payments over time.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the first N rows (earliest balance_year first), same requests and parsing as the full run
  limit=None -> every row of every year (resumable)
"""

import json
from pathlib import Path

from ofd import http

URL = "https://data.ct.gov/resource/rmqj-976w.json"
PAGE = 50000
COLUMNS = (
    "ct_empl_id_rcd,bargaining_unit,union_descr,tier_descr,state,check_date,pay_end_date,"
    "balance_year,pension_wage,position_type,retire_type,retire_type_descr"
)


def _years():
    rows = http.get_json(URL, params={"$select": "balance_year,count(*) as n", "$group": "balance_year", "$order": "balance_year"})
    return [(r["balance_year"], int(r["n"])) for r in rows if r.get("balance_year")]


def _complete_lines(path):
    """Number of complete JSON lines in path; truncates a torn last line left by an interrupted run."""
    if not path.exists():
        return 0
    data = path.read_bytes()
    if data and not data.endswith(b"\n"):
        data = data[: data.rfind(b"\n") + 1]
        path.write_bytes(data)
    return data.count(b"\n")


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, total = [], 0
    for year, expected in _years():
        if limit is not None and total >= limit:
            break
        dest = out_dir / ("rmqj-976w_%s.jsonl" % year)
        done = out_dir / ("rmqj-976w_%s.done" % year)
        if limit is None and done.exists():
            files.append(str(dest))
            total += _complete_lines(dest)
            continue
        offset = _complete_lines(dest) if limit is None else 0
        n = offset
        with dest.open("a" if limit is None else "w", encoding="utf-8") as fh:
            while True:
                size = PAGE if limit is None else min(PAGE, limit - total)
                if size <= 0 or (limit is None and n >= expected):
                    break
                batch = http.get_json(
                    URL,
                    params={"$select": COLUMNS, "$where": "balance_year='%s'" % year, "$limit": size, "$offset": offset, "$order": ":id"},
                    timeout=300,
                )
                for rec in batch:
                    fh.write(json.dumps(rec) + "\n")
                fh.flush()
                n += len(batch)
                offset += len(batch)
                if limit is not None:
                    total += len(batch)
                if len(batch) < size:
                    break
        if limit is None:
            done.write_text("ok")
            total += n
        files.append(str(dest))
    return {"files": files, "records": total, "notes": "%d year partitions of rmqj-976w (name columns not requested)" % len(files)}
