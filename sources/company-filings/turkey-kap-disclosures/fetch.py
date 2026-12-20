"""Fetch turkey-kap-disclosures: Turkey's Public Disclosure Platform (KAP, run by MKK), one server-rendered page per disclosure.

KAP has no documented keyless API and its internal POST endpoints (api/disclosure/list/main ...) answer 400/500 to bodies
tried without the site's own session. But every disclosure has a stable, server-rendered page with the full text, the
XBRL-labelled tables (bilingual Turkish/English) and the attachment list:
  https://www.kap.org.tr/en/Bildirim/<index>        index is a sequential integer: ids below about 84,000 answer 404,
                                                     then about 98% of ids to the current maximum (about 1.72M in Dec 2026) are live
Pages are 100-260 KB of HTML each (mostly site chrome), so they are stored gzip-compressed, 1,000 per shard file
(shard_<index//1000>.jsonl.gz: one JSON object per line {"id", "html"}), written to a .part file and renamed when complete.
Attachments (PDF/Excel) are not downloaded. The site's terms could not be retrieved (robots.txt answers a 500 error page):
check them before running the full crawl.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: N consecutive disclosures starting at index 1,500,000, one shard
  limit=None -> every shard from START to the end of the id space (stops after 3 empty shards past 1.7M); resumable
"""

import gzip
import json
from pathlib import Path

from ofd import http

URL = "https://www.kap.org.tr/en/Bildirim/%d"
START = 84000
SHARD = 1000
SAMPLE_START = 1500000


def grab(ids, dest):
    """Download the given disclosure indexes into one gzip JSON-lines shard; returns the number found."""
    tmp = dest.with_suffix(".part")
    found = 0
    with gzip.open(tmp, "wt", encoding="utf-8") as fh:
        for i in ids:
            try:
                html = http.get(URL % i, timeout=60).content.decode("utf-8", "replace")
            except http.FetchError as e:
                if e.status == 404:  # gap in the id space (or past the newest disclosure)
                    continue
                raise
            fh.write(json.dumps({"id": i, "html": html}, ensure_ascii=False) + "\n")
            found += 1
    tmp.rename(dest)
    return found


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, n = [], 0
    if limit is not None:
        dest = out_dir / ("shard_%d_sample.jsonl.gz" % (SAMPLE_START // SHARD))
        n = grab(range(SAMPLE_START, SAMPLE_START + limit), dest)
        return {"files": [str(dest)], "records": n, "notes": "sample of %d consecutive disclosures" % limit}
    empty = 0
    shard = START // SHARD
    while empty < 3:
        dest = out_dir / ("shard_%d.jsonl.gz" % shard)
        if dest.exists():
            files.append(str(dest))
            empty = 0
        else:
            got = grab(range(shard * SHARD, (shard + 1) * SHARD), dest)
            n += got
            files.append(str(dest))
            empty = empty + 1 if (got == 0 and shard * SHARD > 1700000) else 0
        shard += 1
    return {"files": files, "records": n, "notes": "records = disclosure pages"}
