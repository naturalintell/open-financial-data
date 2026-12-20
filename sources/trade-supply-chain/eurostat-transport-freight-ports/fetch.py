"""Fetch eurostat-transport-freight-ports: Eurostat freight transport statistics (ports, road, rail, inland waterways, air freight).

Datasets chosen by Eurostat code prefix from the official table of contents:
  mar_*      maritime transport (goods, passengers, vessels by main EU port; quarterly and annual)
  road_go_*  road freight transport (tonnes, tonne-km by type, commodity NST, country pair)
  iww_go_*   inland waterway freight
  rail_go_*  rail freight
  avia_go*   air freight and mail by airport
Each dataset is downloaded as compressed TSV from the SDMX 2.1 dissemination API (wide layout, one column per period).

fetch(out_dir, limit=None)
  limit=N    -> sample: the N highest-priority datasets (mar_go_qm first), each capped at 6 MB of gzip
  limit=None -> every matching dataset (about 280), resumable (existing .tsv.gz are skipped)
"""

import csv
import io
from pathlib import Path

from ofd import http

TOC = "https://ec.europa.eu/eurostat/api/dissemination/catalogue/toc/txt?lang=en"
DATA = "https://ec.europa.eu/eurostat/api/dissemination/sdmx/2.1/data/%s"
PREFIXES = ("mar_", "road_go", "iww_go", "rail_go", "avia_go")
PRIORITY = ["mar_go_qm", "mar_pa_qm", "road_go_ta_tott", "rail_go_total", "iww_go_atygo"]


def _codes():
    raw = http.get_text(TOC)
    rows = list(csv.reader(io.StringIO(raw.lstrip("﻿")), delimiter="\t"))
    out = []
    for r in rows[1:]:
        if len(r) >= 8 and r[2] == "dataset" and r[1].startswith(PREFIXES):
            out.append((r[1], r[-1].strip()))
    if not out:
        raise http.FetchError("no matching datasets in Eurostat TOC", None, TOC)
    codes = sorted({c for c, _ in out}, key=lambda c: (c not in PRIORITY, PRIORITY.index(c) if c in PRIORITY else 0, c))
    return codes


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    codes = _codes()
    if limit:
        codes = codes[:limit]
    files, done = [], 0
    for c in codes:
        dest = out_dir / (c + ".tsv.gz")
        if not dest.exists():
            http.download(
                DATA % c,
                dest,
                params={"format": "TSV", "compressed": "true"},
                max_bytes=6_000_000 if limit else None,
                resume=not limit,
                timeout=900,
            )
        files.append(str(dest))
        done += 1
    return {"files": files[:20], "records": done, "notes": "%d datasets as .tsv.gz of %d matching" % (done, len(codes))}
