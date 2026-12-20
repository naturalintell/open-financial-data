"""Fetch gutenberg-econ-law-books: Project Gutenberg public-domain books on economics, finance, business, labour and law.

Source: the official catalogue https://www.gutenberg.org/cache/epub/feeds/pg_catalog.csv (all ~80k books) filtered on
Library of Congress subject headings that start with an economics, finance, banking, commerce, accounting, money,
taxation, insurance, labour, socialism, capitalism, business, trade or law term, excluding fiction, juvenile,
drama, poetry and humour headings; plain-text books from
https://www.gutenberg.org/cache/epub/<id>/pg<id>.txt (the path Project Gutenberg documents for robots).
  catalog.csv       the full official catalogue
  selection.jsonl   the filtered rows
  texts/pg<id>.txt  the book text with the Project Gutenberg header/footer left in place
fetch(out_dir, limit=None)
  limit=N    -> sample: first N selected books (by id) downloaded
  limit=None -> every selected book, resumable (existing files skipped). For anything bigger than this subset use a
                mirror (rsync aleph.gutenberg.org::gutenberg) rather than the main site.
"""

import csv
import json
import re
from pathlib import Path

from ofd import http

http.set_min_interval("gutenberg.org", 1.0)
CATALOG = "https://www.gutenberg.org/cache/epub/feeds/pg_catalog.csv"
TEXT = "https://www.gutenberg.org/cache/epub/{id}/pg{id}.txt"
HEAD = re.compile(
    r"^(Economics|Finance|Banks and banking|Banking|Commerce|Accounting|Money|Taxation|Insurance|Stock exchange|Stocks|"
    r"Political economy|Labor|Labour|Business|Trade|Capitalism|Socialism|Law|Corporations|Investments|Credit|Wages|"
    r"Tariff|Industries|Bankruptcy|Contracts|Debts)\b",
    re.I,
)


# Drop novels, plays, poetry and children's books that merely mention money or trade as a subject.
EXCLUDE = re.compile(r"Fiction|Juvenile|Drama|Poetry|Stories|Humor|Humour|Comic|Satire|Fables|Novel", re.I)


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    (out_dir / "texts").mkdir(parents=True, exist_ok=True)
    cat = out_dir / "catalog.csv"
    if not cat.exists():
        http.download(CATALOG, str(cat))
    rows = [
        r
        for r in csv.DictReader(open(cat, encoding="utf-8", newline=""))
        if r["Type"] == "Text" and not EXCLUDE.search(r["Subjects"]) and any(HEAD.match(s.strip()) for s in r["Subjects"].split(";"))
    ]
    rows.sort(key=lambda r: int(r["Text#"]))
    sel = out_dir / "selection.jsonl"
    with open(sel, "w", encoding="utf-8") as fh:
        for r in rows:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")
    files = [str(sel)]
    got = 0
    for r in rows:
        if limit is not None and got >= limit:
            break
        dest = out_dir / "texts" / ("pg%s.txt" % r["Text#"])
        if not dest.exists():
            try:
                http.download(TEXT.format(id=r["Text#"]), str(dest))
            except http.FetchError:
                continue
        files.append(str(dest))
        got += 1
    return {"files": files, "records": got, "notes": "%d catalogue rows selected; %d texts downloaded" % (len(rows), got)}
