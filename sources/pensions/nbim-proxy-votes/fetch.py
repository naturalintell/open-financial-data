"""Fetch nbim-proxy-votes: how Norges Bank Investment Management voted at every shareholder meeting.

API (key required, free; see manual_setup): base https://vd.a.nbim.no/v1, header x-api-key.
Endpoints, as used by the community client omerfarukdemir/nbimvr (no licence, so only the
endpoint names were referenced):
  GET /ds/companies           all companies the fund has voted at (id, name)
  GET /query/companyid/{id}   one company with its meetings (meetingId, meetingType, meetingDate)
  GET /query/meeting/{id}     one meeting with every voted proposal and the fund's vote + rationale

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the first N companies and all their meetings
  limit=None -> every company/meeting (resumable via meetings/{id}.json). The API blocks a key for
                ~24 h after several thousand rapid requests, so the full run is throttled and
                should be run in daily chunks (set OFD_NBIM_MAX_REQUESTS to cap a run).
"""

import json
import os
import time
import urllib.parse
from pathlib import Path

from ofd import config, http

BASE = "https://vd.a.nbim.no/v1"


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    (out_dir / "meetings").mkdir(parents=True, exist_ok=True)
    key = config.require(
        "NBIM_API_KEY",
        "Free key by email: https://www.nbim.no/en/responsible-investment/voting/our-voting-records/api-access-to-our-voting/",
    )
    hdr = {"x-api-key": key}
    budget = int(os.environ.get("OFD_NBIM_MAX_REQUESTS", "0")) or None
    used = [0]

    def call(path):
        if budget and used[0] >= budget:
            raise StopIteration
        used[0] += 1
        time.sleep(0.5)
        return http.get_json(BASE + path, headers=hdr)

    companies_path = out_dir / "companies.json"
    if companies_path.exists():
        companies = json.loads(companies_path.read_text())
    else:
        data = call("/ds/companies")
        companies = (data.get("dscompanies") or {}).get("companies") or []
        companies_path.write_text(json.dumps(companies, ensure_ascii=False), encoding="utf-8")
    files, meetings, n_comp = [str(companies_path)], 0, 0
    try:
        for c in companies:
            if limit is not None and n_comp >= limit:
                break
            n_comp += 1
            q = call("/query/company/" + urllib.parse.quote(c["n"], safe=""))
            for comp in q.get("companies") or []:
                for m in comp.get("meetings") or []:
                    mid = m.get("meetingId")
                    dest = out_dir / "meetings" / ("%s.json" % mid)
                    if dest.exists():
                        continue
                    detail = call("/query/meeting/%s" % mid).get("meeting")
                    if not detail:
                        continue
                    detail["_company"] = {k: comp.get(k) for k in ("id", "name", "isin", "ticker", "country")}
                    dest.write_text(json.dumps(detail, ensure_ascii=False), encoding="utf-8")
                    files.append(str(dest))
                    meetings += 1
    except StopIteration:
        pass
    return {"files": files[:20], "records": meetings, "notes": "%d companies, %d meetings, %d requests" % (n_comp, meetings, used[0])}
