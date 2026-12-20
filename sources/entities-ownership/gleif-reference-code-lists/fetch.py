"""Fetch gleif-reference-code-lists: GLEIF's reference vocabularies behind the LEI data, from the
public GLEIF API (api.gleif.org/api/v1, keyless, JSON:API, page[size] up to 500):

  registration-authorities  business registries worldwide, RA codes (RA000001...), jurisdiction, URL
  entity-legal-forms        ISO 20275 Entity Legal Form codes by jurisdiction, local and transliterated names
  lei-issuers               the ~40 accredited LOUs that issue LEIs
  countries, regions        ISO 3166-1 / 3166-2 names used in LEI records

RA codes are the key linking an LEI's registeredAt/registeredAs fields to the national company
registers (Companies House, Handelsregister, ...), and ELF codes explain legal-form abbreviations.

fetch(out_dir, limit=None)
  limit=N    -> first N rows of each list (one page request each)
  limit=None -> every page of every list, one JSONL per list
"""

import json
from pathlib import Path

from ofd import http

BASE = "https://api.gleif.org/api/v1/"
LISTS = ["registration-authorities", "entity-legal-forms", "lei-issuers", "countries", "regions"]


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, total = [], 0
    for name in LISTS:
        out = out_dir / (name + ".jsonl")
        size = min(limit, 500) if limit else 500
        page, n = 1, 0
        with open(out, "w", encoding="utf-8") as fh:
            while True:
                d = http.get_json(BASE + name, params={"page[size]": size, "page[number]": page})
                for row in d.get("data", []):
                    fh.write(json.dumps(row, ensure_ascii=False) + "\n")
                    n += 1
                last = d.get("meta", {}).get("pagination", {}).get("lastPage", 1)
                if limit or page >= last:
                    break
                page += 1
        files.append(str(out))
        total += n
    return {"files": files, "records": total, "notes": ", ".join(LISTS)}
