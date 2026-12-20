"""Fetch bank-of-canada-valet-groups: every series group of the Bank of Canada Valet API as CSV.

Valet (https://www.bankofcanada.ca/valet/docs) is the Bank's keyless REST API. /valet/lists/groups/json names
~2,650 series groups (FX rates, yields, policy rates, bank lending, BCPI commodity indices, balance sheet items,
surveys...). /valet/observations/group/<name>/csv returns one group with its metadata header and all observations.
(The existing bank-of-canada-valet-yields source covers only the yield-curve groups.)

fetch(out_dir, limit=None)
  limit=N    -> first N groups (alphabetical)
  limit=None -> all groups; resumable (existing files skipped)
"""

import json
from pathlib import Path

from ofd import http

API = "https://www.bankofcanada.ca/valet"


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    (out_dir / "groups").mkdir(parents=True, exist_ok=True)
    listing = http.get_json(API + "/lists/groups/json")["groups"]
    (out_dir / "groups_list.json").write_text(json.dumps(listing, ensure_ascii=False), encoding="utf-8")
    names = sorted(listing)
    if limit:
        names = names[:limit]
    files, lines, skipped = [str(out_dir / "groups_list.json")], 0, 0
    for name in names:
        dest = out_dir / "groups" / (name + ".csv")
        if not dest.exists():
            try:
                http.download(API + "/observations/group/%s/csv" % name, dest)
            except http.FetchError:
                skipped += 1
                continue
        files.append(str(dest))
        with open(dest, "rb") as fh:
            lines += sum(1 for _ in fh)
    return {
        "files": files,
        "records": lines,
        "notes": "%d groups of %d listed (records = CSV lines); %d skipped" % (len(names) - skipped, len(listing), skipped),
    }
