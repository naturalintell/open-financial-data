"""Fetch estonia-ariregister-open-data: Estonian e-Business Register (e-Äriregister) open data.

Daily-updated JSON/XML/CSV zips on avaandmed.ariregister.rik.ee: general data, register cards, persons
on the register card (board members, procurators), persons outside the card, shareholders (osanikud),
beneficial owners (kasusaajad), commercial pledges, business restrictions (maarused), plus annual-report
data (company-level general data, EMTAK sales, geographic sales, report line items 2019-).

The publisher states "downloading open data requires acceptance of the license terms". We never accept
terms for the user, so the fetcher refuses to run until the human has read the terms and set
ARIREGISTER_TERMS_ACCEPTED=yes in .env (see manual_setup in source.json).

fetch(out_dir, limit=None)
  limit=N    -> sample mode: first N lines of each JSON dataset, streamed out of the remote zips by Range
  limit=None -> every JSON zip plus the annual-report zips (resumable)
"""

import io
import re
from pathlib import Path

from ofd import config, http

PAGE = "https://avaandmed.ariregister.rik.ee/en/downloading-open-data"
BASE = "https://avaandmed.ariregister.rik.ee"


def _links():
    html = http.get_text(PAGE)
    links = re.findall(r'href="(/sites/default/files/[^"]+\.zip)"', html)
    keep = [l for l in links if ".json.zip" in l or "aruannete" in l or "myygitulu" in l]
    return sorted(set(keep))


def fetch(out_dir, limit=None):
    config.require(
        "ARIREGISTER_TERMS_ACCEPTED",
        "Read the licence terms linked from %s; if you accept them, add ARIREGISTER_TERMS_ACCEPTED=yes to .env." % PAGE,
    )
    if config.get("ARIREGISTER_TERMS_ACCEPTED", "").lower() != "yes":
        raise config.NeedsSetup("ARIREGISTER_TERMS_ACCEPTED", "Set ARIREGISTER_TERMS_ACCEPTED=yes after accepting the terms at %s" % PAGE)
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    links = _links()
    if not links:
        raise http.FetchError("no zip links found on " + PAGE)
    files, rows = [], 0
    for rel in links:
        url = BASE + rel
        name = Path(rel).name
        if limit is None:
            dest = out_dir / name
            if not dest.exists():
                http.download(url, dest)
            files.append(str(dest))
            continue
        if ".json.zip" not in name:
            continue
        z = http.open_remote_zip(url)
        member = z.namelist()[0]
        dest = out_dir / (name.replace(".zip", "") + ".sample.json")
        n = 0
        with z.open(member) as src, open(dest, "w", encoding="utf-8") as fh:
            for line in io.TextIOWrapper(src, encoding="utf-8", errors="replace"):
                fh.write(line)
                n += 1
                if n >= limit:
                    break
        rows += n
        files.append(str(dest))
    return {"files": files, "records": rows or None, "notes": "%d datasets" % len(files)}
