"""Fetch nih-icite: NIH iCite database snapshot (article-level citation metrics for PubMed, with the NIH Open Citation Collection).

Source: NIH figshare collection 4586573 "iCite Database Snapshots". The newest article lists
  icite_metadata.zip              one CSV (about 31 GB uncompressed, 14 GB zipped): one row per PubMed article
                                  (pmid, doi, title, authors, year, journal, is_research_article, citation_count,
                                  relative_citation_ratio, nih_percentile, human/animal/mol_cell, apt,
                                  is_clinical, cited_by_clin, cited_by, references)
  open_citation_collection.zip    5 GB: citing,referenced PMID pairs
Also usable without a download: https://icite.od.nih.gov/api/pubs?pmids=1,2,3 (up to 1000 per call).

fetch(out_dir, limit=None)
  limit=N    -> sample: the first N CSV rows, read from the head of the remote zip by HTTP Range
  limit=None -> download both zips of the newest snapshot (resumable, ~19 GB)
"""

import json
from pathlib import Path

from ofd import http

COLLECTION = "https://api.figshare.com/v2/collections/4586573/articles?page_size=5"
ARTICLE = "https://api.figshare.com/v2/articles/%s"


def _latest():
    arts = http.get_json(COLLECTION)
    arts.sort(key=lambda a: a.get("published_date", ""), reverse=True)
    art = http.get_json(ARTICLE % arts[0]["id"])
    return art["title"], {f["name"]: f for f in art["files"]}


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    title, files = _latest()
    (out_dir / "snapshot.json").write_text(
        json.dumps({"title": title, "files": {k: {"size": v["size"], "url": v["download_url"]} for k, v in files.items()}}, indent=1),
        encoding="utf-8",
    )
    meta = files["icite_metadata.zip"]
    if limit is not None:
        z = http.open_remote_zip(meta["download_url"])
        name = z.namelist()[0]
        out = out_dir / "icite_metadata_head.csv"
        n = 0
        with z.open(name) as src, open(out, "wb") as dst:
            for line in src:
                dst.write(line)
                n += 1
                if n > limit:  # header + limit rows
                    break
        return {"files": [str(out)], "records": n - 1, "notes": "first %d rows of %s (%s)" % (n - 1, name, title)}
    done = []
    for fname in ("icite_metadata.zip", "open_citation_collection.zip"):
        dest = out_dir / fname
        if not dest.exists():
            http.download(files[fname]["download_url"], dest, timeout=300)
        done.append(str(dest))
    return {"files": done, "records": 0, "notes": "full snapshot " + title}
