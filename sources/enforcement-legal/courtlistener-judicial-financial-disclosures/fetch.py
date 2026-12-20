"""Fetch courtlistener-judicial-financial-disclosures: US federal judges' annual financial disclosure reports as structured tables.

Source: Free Law Project's CourtListener bulk-data S3 bucket (keyless, public listing). Each quarter FLP publishes a
dated snapshot of every table; this fetcher lists the bucket and takes the newest snapshot of each table:
  financial-disclosures            one row per filed report (judge, year, report type, PDF url)
  financial-disclosure-investments one row per reported holding / transaction (asset, value code, income, gross value, buy/sell)
  financial-disclosures-{positions,agreements,debts,gifts,non-investment-income,reimbursements,spousal-income}
  people-db-people / people-db-positions    judge identities and careers (join key: person id, fjc id)

fetch(out_dir, limit=None)
  limit=N    -> first N rows of each table (a prefix of the bz2 stream is enough), written as plain CSV
  limit=None -> the newest bz2 snapshot of every table, kept compressed (resumable)
"""

import bz2
import re
import urllib.parse
from pathlib import Path

from ofd import http

BUCKET = "https://com-courtlistener-storage.s3-us-west-2.amazonaws.com/"
PREFIX = "bulk-data/"
TABLES = [
    "financial-disclosures",
    "financial-disclosure-investments",
    "financial-disclosures-positions",
    "financial-disclosures-agreements",
    "financial-disclosures-debts",
    "financial-disclosures-gifts",
    "financial-disclosures-non-investment-income",
    "financial-disclosures-reimbursements",
    "financial-disclosures-spousal-income",
    "people-db-people",
    "people-db-positions",
]
DATED = re.compile(r"^(?P<t>.+)-(?P<d>\d{4}-\d{2}-\d{2})\.csv\.bz2$")


def _latest(table):
    """Newest dated snapshot key for one table (S3 listing is alphabetical, so the last match is the newest)."""
    best = None
    marker = ""
    while True:
        xml = http.get_text(BUCKET, params={"prefix": PREFIX + table + "-2", "marker": marker, "max-keys": 1000})
        keys = re.findall(r"<Key>([^<]+)</Key>", xml)
        for k in keys:
            m = DATED.match(k[len(PREFIX) :])
            if m and m.group("t") == table:
                best = k
        if "<IsTruncated>true</IsTruncated>" not in xml or not keys:
            return best
        marker = keys[-1]


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, rows = [], 0
    for table in TABLES:
        key = _latest(table)
        if not key:
            continue
        url = BUCKET + urllib.parse.quote(key)
        name = key[len(PREFIX) :]
        if limit is None:
            dest = out_dir / name
            if not dest.exists():
                http.download(url, dest, timeout=600)
            files.append(str(dest))
            continue
        resp = http.get(url, max_bytes=1_500_000, timeout=300)
        text = bz2.BZ2Decompressor().decompress(resp.content).decode("utf-8", errors="replace")
        lines = text.split("\n")[: limit + 1]
        dest = out_dir / name.replace(".csv.bz2", ".sample.csv")
        dest.write_text("\n".join(lines) + "\n", encoding="utf-8")
        files.append(str(dest))
        rows += len(lines) - 1
    return {"files": files, "records": rows, "notes": "%d tables (newest snapshots)" % len(files)}
