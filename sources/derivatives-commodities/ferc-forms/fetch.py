"""Fetch ferc-forms: FERC financial and operating forms (Form 1, 2, 6, 60, 714) as SQLite databases.

FERC publishes the annual/quarterly reports of electric utilities (Form 1), natural gas pipelines
(Form 2), oil pipelines (Form 6), service companies (Form 60) and balancing-authority planning areas
(Form 714) as Visual FoxPro (DBF, up to 2020) and XBRL (2021+) filings. The Catalyst Cooperative PUDL
project converts both to SQLite on a keyless public S3 bucket (CC-BY-4.0 licence for the conversion;
the underlying filings are public FERC data):
  https://s3.us-west-2.amazonaws.com/pudl.catalyst.coop/stable/{ferc1,ferc2,ferc6,ferc60}_{dbf,xbrl}.sqlite.zip
  https://s3.us-west-2.amazonaws.com/pudl.catalyst.coop/stable/ferc714_xbrl.sqlite.zip
  ..._datapackage.json (table and column schemas) and ..._xbrl_taxonomy_metadata.json
FERC's own raw bulk files (forms.ferc.gov DBF zips, XBRL filing downloads) are the upstream and a lead.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the N smallest SQLite zips (ferc60_dbf 2.9 MB, ferc60_xbrl 5.6 MB, ...);
                the schema JSONs come after all zips and are only fetched by the full run
  limit=None -> all 9 SQLite zips plus every schema/metadata JSON (about 1 GB, resumable)
"""

import re
from pathlib import Path

from ofd import http

BUCKET = "https://s3.us-west-2.amazonaws.com/pudl.catalyst.coop"
WANT = re.compile(r"^stable/ferc(?:1|2|6|60|714)_(?:dbf|xbrl)(?:\.sqlite\.zip|_datapackage\.json|_taxonomy_metadata\.json)$")


def _list():
    xml = http.get_text(BUCKET + "/", params={"list-type": 2, "prefix": "stable/ferc", "delimiter": "/", "max-keys": 1000})
    items = [(k, int(s)) for k, s in re.findall(r"<Key>([^<]*)</Key>.*?<Size>(\d+)</Size>", xml, re.S) if WANT.match(k)]
    return items


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    items = sorted(_list(), key=lambda kv: (kv[0].endswith(".json"), kv[1], kv[0]))  # SQLite zips smallest first, then JSON metadata
    if not items:
        raise RuntimeError("no FERC objects found under stable/ferc* (bucket layout changed?)")
    chosen = items if limit is None else items[:limit]
    files, nbytes = [], 0
    for key, size in chosen:
        dest = out_dir / Path(key).name
        if not dest.exists() or dest.stat().st_size != size:
            http.download(BUCKET + "/" + key, dest)
        files.append(str(dest))
        nbytes += dest.stat().st_size
    return {
        "files": files,
        "records": len(files),
        "notes": "%d of %d objects, %d bytes (full set is %d bytes)" % (len(chosen), len(items), nbytes, sum(s for _, s in items)),
    }
