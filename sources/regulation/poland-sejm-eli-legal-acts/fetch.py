"""Fetch poland-sejm-eli-legal-acts: Polish legal acts from the Sejm ELI API (Dziennik Ustaw and Monitor Polski).

  publishers/years: https://api.sejm.gov.pl/eli/acts
  list of a year:   https://api.sejm.gov.pl/eli/acts/{publisher}/{year}        (metadata incl. references, EU directives)
  full text:        https://api.sejm.gov.pl/eli/acts/{publisher}/{year}/{pos}/text.html

Output per publisher and year: meta/{publisher}_{year}.json and text/{publisher}/{year}/{pos}.html

fetch(out_dir, limit=None)
  limit=N    -> sample mode: metadata of Dziennik Ustaw for the newest year and the text of the first N acts
  limit=None -> all publishers, all years, all acts that have an HTML text (resumable: existing files are skipped)
"""

import json
from pathlib import Path

from ofd import http

API = "https://api.sejm.gov.pl/eli/acts"


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    (out_dir / "meta").mkdir(parents=True, exist_ok=True)
    pubs = http.get_json(API)
    files, acts, texts = [], 0, 0
    for pub in pubs:
        code = pub["code"]
        if limit and code != "DU":
            continue
        for year in sorted(pub["years"], reverse=True):
            meta = out_dir / "meta" / ("%s_%d.json" % (code, year))
            if meta.exists():
                data = json.loads(meta.read_text(encoding="utf-8"))
            else:
                # the bare year URL answers 404 for many years; the same listing with an explicit offset is served
                data = http.get_json("%s/%s/%d" % (API, code, year), params={"offset": 0})
                meta.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
            files.append(str(meta))
            for item in data.get("items", []):
                acts += 1
                if not item.get("textHTML"):
                    continue
                dest = out_dir / "text" / code / str(year) / ("%d.html" % item["pos"])
                if not dest.exists():
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    try:
                        http.download("%s/%s/%d/%d/text.html" % (API, code, year, item["pos"]), dest, retries=2)
                    except http.FetchError as e:
                        if e.status in (404, 400):
                            continue
                        raise
                texts += 1
                if len(files) < 20:
                    files.append(str(dest))
                if limit and texts >= limit:
                    return {"files": files[:20], "records": texts, "notes": "sample: %d act texts" % texts}
    return {"files": files[:20], "records": texts, "notes": "%d acts listed, %d texts" % (acts, texts)}
