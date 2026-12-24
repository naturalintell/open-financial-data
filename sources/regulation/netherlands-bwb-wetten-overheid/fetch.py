"""Fetch netherlands-bwb-wetten-overheid: Dutch consolidated national legislation (BWB, wetten.overheid.nl).

  index:   SRU service https://zoekservice.overheid.nl/sru/Search?x-connection=BWB   (one record per
           version/'toestand' of every regulation, with identifier, title, type, authority, legal area, dates)
  text:    https://repository.officiele-overheidspublicaties.nl/bwb/{BWBR...}/{date}_{n}/xml/{BWBR...}_{date}_{n}.xml
           (full consolidated XML of that version)

For each regulation (BWBR id) the fetcher keeps the version with the latest validity start date among the
records seen and downloads its XML. Output: index.jsonl (all version records as compact JSON) and
xml/{BWBR...}.xml (the latest version).

fetch(out_dir, limit=None)
  limit=N    -> sample mode: read the first N index records, download the latest version of each distinct regulation seen
  limit=None -> read the whole index (about 150 pages of 1,000) and download the latest version of every regulation
                (resumable: existing xml files are skipped)
"""

import json
import re
from pathlib import Path

from ofd import http

SRU = "https://zoekservice.overheid.nl/sru/Search"
PAGE = 1000


def _tag(block, name):
    m = re.search(r"<(?:[a-z]+:)?%s>([^<]*)<" % re.escape(name), block)
    return m.group(1).strip() if m else None


def _records(start, size):
    xml = http.get_text(
        SRU,
        params={
            "version": "1.2",
            "operation": "searchRetrieve",
            "x-connection": "BWB",
            "query": "cql.allRecords=1",
            "startRecord": start,
            "maximumRecords": size,
        },
    )
    total = int(re.search(r"<numberOfRecords>(\d+)<", xml).group(1))
    out = []
    for rec in re.findall(r"<record>.*?</record>", xml, flags=re.S):
        out.append(
            {
                "id": _tag(rec, "identifier"),
                "title": _tag(rec, "title"),
                "type": _tag(rec, "type"),
                "authority": _tag(rec, "authority"),
                "creator": _tag(rec, "creator"),
                "start": _tag(rec, "geldigheidsperiode_startdatum"),
                "end": _tag(rec, "geldigheidsperiode_einddatum"),
                "areas": [a.strip() for a in re.findall(r"rechtsgebied>([^<]*)<", rec) if a.strip()],
                "toestand_url": _tag(rec, "locatie_toestand"),
            }
        )
    return total, out


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    (out_dir / "xml").mkdir(parents=True, exist_ok=True)
    latest, rows, start = {}, [], 1
    while True:
        size = min(PAGE, limit - len(rows)) if limit else PAGE
        total, recs = _records(start, size)
        rows.extend(recs)
        for r in recs:
            cur = latest.get(r["id"])
            if r["toestand_url"] and (cur is None or (r["start"] or "") > (cur["start"] or "")):
                latest[r["id"]] = r
        start += len(recs)
        if not recs or start > total or (limit and len(rows) >= limit):
            break
    (out_dir / "index.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
    files, n = [str(out_dir / "index.jsonl")], 0
    for bid, r in latest.items():
        dest = out_dir / "xml" / (bid + ".xml")
        if not dest.exists():
            try:
                http.download(r["toestand_url"], dest, retries=2)
            except http.FetchError as e:
                if e.status in (404, 400, 301, 410):  # some index entries point at files the repository no longer serves (one redirects to itself)
                    continue
                raise
        n += 1
        if len(files) < 20:
            files.append(str(dest))
    return {"files": files, "records": n, "notes": "%d index records read, %d regulations downloaded (latest version)" % (len(rows), n)}
