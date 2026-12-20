"""Fetch mit-election-lab-returns: MIT Election Data and Science Lab (MEDSL) US election returns.

Published on Harvard Dataverse, collection 'medsl' (https://dataverse.harvard.edu/dataverse/medsl), CC0.
Selected datasets: national precinct-level returns (President, Senate, House, state and local offices, 2016-2024),
county and constituency returns (President 1976-2024, Senate statewide, House, county president 2000-2024),
Election Night Returns 2024 and historical House results 1840-1974. The 'by Individual State' re-splits of the same
precinct files are skipped because they duplicate the national files.
  search: /api/search?q=*&subtree=medsl&type=dataset
  files:  /api/datasets/:persistentId/versions/:latest/files?persistentId=<doi>
  data:   /api/access/datafile/<fileId>

Some files (about half of the selected ones) are behind a Dataverse guestbook that asks the downloader for
name/email and terms; the fetcher never answers it. Those files are listed in guestbook_blocked.json.

Keyless fallback for the blocked constituency and county files: MEDSL's own public GitHub repos hold older cuts of the
same CC0 data (github.com/MEDSL/constituency-returns: President 1976-2016, House and Senate 1976-2018;
github.com/MEDSL/county-returns: President by county 2000-2016). They are saved under github_medsl/<repo>/<file>.
The newer cuts (2020 and 2024 additions) exist only in the guestbook-gated Dataverse files.

Output: <doi suffix>/<filename>, github_medsl/<repo>/<file>, plus datasets.jsonl and guestbook_blocked.json
fetch(out_dir, limit=None)
  limit=N    -> N datasets, each file cut at 3 MB (truncated mid-row)
  limit=None -> every selected dataset, whole files, resumable
"""

import json
import re
import urllib.parse
from pathlib import Path

from ofd import http

HOST = "https://dataverse.harvard.edu"
WANT = re.compile(
    r"Precinct-Level Returns|constituency|county|Election Night Returns|U\.S\. House 1976|U\.S\. President 1976|U\.S\. Senate statewide|Election Results 1840|results",
    re.I,
)
SKIP = re.compile(r"by Individual State|Replication|Audits|Elections Performance|EPI|Drop Boxes", re.I)
OK_EXT = (".csv", ".tab", ".tsv", ".md")
GITHUB_REPOS = ("constituency-returns", "county-returns")  # github.com/MEDSL/<repo>, older cuts of the guestbook-gated sets


def _github_fallback(out_dir, limit):
    got = []
    for repo in GITHUB_REPOS:
        try:
            listing = http.get_json("https://api.github.com/repos/MEDSL/%s/contents/" % repo)
        except http.FetchError:
            continue  # unauthenticated GitHub API quota used up; the Dataverse files are unaffected
        for it in listing:
            if it.get("type") != "file" or not it["name"].lower().endswith(OK_EXT) or not it.get("download_url"):
                continue
            dest = out_dir / "github_medsl" / repo / it["name"]
            if dest.exists() and limit is None:
                continue
            r = http.download(urllib.parse.quote(it["download_url"], safe=":/%"), dest, max_bytes=3_000_000 if limit is not None else None)
            got.append(r["path"])
    return got


def _datasets():
    start, items = 0, []
    while True:
        d = http.get_json(HOST + "/api/search", params={"q": "*", "subtree": "medsl", "type": "dataset", "per_page": 100, "start": start})[
            "data"
        ]
        items += d["items"]
        start += 100
        if start >= d["total_count"]:
            break
    return sorted([i for i in items if WANT.search(i["name"]) and not SKIP.search(i["name"])], key=lambda i: i["name"])


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, nds, blocked = [], 0, []
    with open(out_dir / "datasets.jsonl", "w", encoding="utf-8") as meta:
        for ds in _datasets():
            if limit is not None and nds >= limit:
                break
            doi = ds["global_id"]
            fl = http.get_json(HOST + "/api/datasets/:persistentId/versions/:latest/files", params={"persistentId": doi})["data"]
            meta.write(
                json.dumps(
                    {
                        "doi": doi,
                        "name": ds["name"],
                        "files": [
                            {"id": f["dataFile"]["id"], "name": f["dataFile"]["filename"], "bytes": f["dataFile"].get("filesize")}
                            for f in fl
                        ],
                    }
                )
                + "\n"
            )
            nds += 1
            d = out_dir / doi.split("/")[-1]
            for f in fl:
                df = f["dataFile"]
                if not df["filename"].lower().endswith(OK_EXT):
                    continue
                dest = d / df["filename"].replace("/", "_")
                if dest.exists():
                    continue
                try:
                    r = http.download(
                        "%s/api/access/datafile/%d" % (HOST, df["id"]), dest, max_bytes=3_000_000 if limit is not None else None
                    )
                except http.FetchError as e:
                    if e.status == 400:  # Dataverse answers 400 "required Guestbook response" for these files
                        blocked.append({"doi": doi, "file": df["filename"], "id": df["id"]})
                        continue
                    raise
                files.append(r["path"])
    (out_dir / "guestbook_blocked.json").write_text(json.dumps(blocked, indent=1), encoding="utf-8")
    gh = _github_fallback(out_dir, limit)
    files += gh
    return {
        "files": files,
        "records": nds,
        "notes": "%d datasets, %d files saved (%d from MEDSL GitHub), %d files need a human guestbook response (see guestbook_blocked.json)"
        % (nds, len(files), len(gh), len(blocked)),
    }
