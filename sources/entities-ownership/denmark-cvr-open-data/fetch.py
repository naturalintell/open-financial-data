"""Fetch denmark-cvr-open-data: Danish CVR (Det Centrale Virksomhedsregister) "system-til-system"
open data from Erhvervsstyrelsen (Danish Business Authority): every Danish company and
participant relation (owners with ownership share bands, board, directors, auditors), as an
Elasticsearch index. Free but access is only granted after a written request to Erhvervsstyrelsen,
which returns a user name and password.

Endpoint (per Erhvervsstyrelsen's documentation): HTTP Basic auth against
  http://distribution.virk.dk/cvr-permanent/virksomhed/_search   (companies, with deltagerRelation)
  http://distribution.virk.dk/cvr-permanent/deltager/_search     (participants)
  http://distribution.virk.dk/cvr-permanent/produktionsenhed/_search (production units)
Deep paging uses the Elasticsearch scroll API (POST ?scroll=2m, then POST /_search/scroll).
NOT VERIFIED LIVE: no credentials were available when this was written.

fetch(out_dir, limit=None)
  limit=N    -> one page of N companies (default 20)
  limit=None -> scroll the whole company index into JSONL files of 10,000 documents (resumable by file count)
"""

import base64
import json
import urllib.request
from pathlib import Path

from ofd import config, http

HOST = "http://distribution.virk.dk"


def _post(path, body, auth):
    http.throttle(HOST)
    req = urllib.request.Request(
        HOST + path,
        data=json.dumps(body).encode(),
        method="POST",
        headers={"Content-Type": "application/json", "Authorization": auth, "User-Agent": http.user_agent(HOST)},
    )
    with urllib.request.urlopen(req, timeout=120) as r:
        return json.loads(r.read().decode("utf-8"))


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    user = config.require(
        "CVR_USER",
        "Email cvrselvbetjening@erst.dk asking for system-to-system access to the CVR index; "
        "they reply with a user name and password. Put CVR_USER=... and CVR_PASSWORD=... in .env.",
    )
    pw = config.require("CVR_PASSWORD", "See CVR_USER.")
    auth = "Basic " + base64.b64encode(("%s:%s" % (user, pw)).encode()).decode()
    size = limit or 20
    if limit is not None:
        d = _post("/cvr-permanent/virksomhed/_search", {"size": size, "query": {"match_all": {}}}, auth)
        hits = d["hits"]["hits"]
        dest = out_dir / "virksomhed_sample.jsonl"
        dest.write_text("\n".join(json.dumps(h, ensure_ascii=False) for h in hits) + "\n", encoding="utf-8")
        return {"files": [str(dest)], "records": len(hits), "notes": "total %s" % d["hits"].get("total")}
    files, n_total, part = [], 0, 0
    d = _post("/cvr-permanent/virksomhed/_search?scroll=2m", {"size": 3000, "query": {"match_all": {}}}, auth)
    buf = []
    while d["hits"]["hits"]:
        buf.extend(d["hits"]["hits"])
        if len(buf) >= 10000:
            dest = out_dir / ("virksomhed_%05d.jsonl" % part)
            dest.write_text("\n".join(json.dumps(h, ensure_ascii=False) for h in buf) + "\n", encoding="utf-8")
            files.append(str(dest))
            n_total += len(buf)
            buf, part = [], part + 1
        d = _post("/_search/scroll", {"scroll": "2m", "scroll_id": d["_scroll_id"]}, auth)
    if buf:
        dest = out_dir / ("virksomhed_%05d.jsonl" % part)
        dest.write_text("\n".join(json.dumps(h, ensure_ascii=False) for h in buf) + "\n", encoding="utf-8")
        files.append(str(dest))
        n_total += len(buf)
    return {"files": files, "records": n_total, "notes": "scrolled company index"}
