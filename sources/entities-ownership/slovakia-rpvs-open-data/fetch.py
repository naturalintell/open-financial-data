"""Fetch slovakia-rpvs-open-data: Slovak Register of Public Sector Partners (RPVS) OData v2 API.

Companies that win public contracts or EU funds must register in RPVS and disclose their
authorised person and *ultimate beneficial owners* (konecni uzivatelia vyhod) and any public
officials among them. Keyless OData v4 at https://rpvs.gov.sk/opendatav2/. The server caps $top
at 0 (unsupported) and pages 20 rows at a time via @odata.nextLink ($skiptoken=Id-N).

fetch(out_dir, limit=None)
  limit=N    -> first ~N rows of each of the four main entity sets
  limit=None -> follow nextLink to the end for every set (resumable: one file per set,
                the last skiptoken is kept in <set>.state)
"""

import json
from pathlib import Path

from ofd import http

BASE = "https://rpvs.gov.sk/opendatav2/"
# Each set is fetched with $expand so every row carries its Partner (register file number,
# CisloVlozky): without it the beneficial owners, authorised persons and public officials would
# be orphan rows that cannot be tied to the partner company they belong to.
SETS = {
    "PartneriVerejnehoSektora": "Partner,PravnaForma,Adresa",
    "KonecniUzivateliaVyhod": "Partner,PravnaForma,Adresa,StatnaPrislusnost",
    "OpravneneOsoby": "Partner,Adresa",
    "VerejniFunkcionari": "Partner",
}


def _crawl(name, out_dir, limit):
    out = out_dir / (name + ".jsonl")
    state = out_dir / (name + ".state")
    url = BASE + name + "?$expand=" + SETS[name]
    mode = "w"
    n = 0
    if limit is None and state.exists() and out.exists():
        url = state.read_text().strip()
        mode = "a"
        if not url:
            return out, 0
    with open(out, mode, encoding="utf-8") as fh:
        while url:
            d = http.get_json(url)
            for row in d.get("value", []):
                fh.write(json.dumps(row, ensure_ascii=False) + "\n")
                n += 1
            fh.flush()
            url = d.get("@odata.nextLink", "")
            if limit is None:
                state.write_text(url)
            elif n >= limit:
                break
    return out, n


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, total = [], 0
    for s in SETS:
        out, n = _crawl(s, out_dir, limit)
        files.append(str(out))
        total += n
    return {"files": files, "records": total, "notes": "OData sets (with $expand): %s" % ", ".join(SETS)}
