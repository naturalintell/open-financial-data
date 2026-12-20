"""Fetch dhs-uflpa-entity-list: DHS Uyghur Forced Labor Prevention Act (UFLPA) Entity List.

https://www.dhs.gov/uflpa-entity-list publishes three tables of entities whose goods are presumed (rebuttably)
to be made with forced labor and are barred from US import: Section 2(d)(2)(B)(i) Xinjiang producers,
(ii) entities working with the Xinjiang government on labor transfers, and (v) entities that export
products from the high-priority sectors (cotton, tomatoes, polysilicon, aluminum, PVC, steel, ...).
Each row is name with aliases and an effective date. The raw page is saved with a parsed jsonl.

fetch(out_dir, limit=None): limit caps parsed rows written; the page is always fetched whole (about 140 KB).
"""

import html
import json
import re
from pathlib import Path

from ofd import http

URL = "https://www.dhs.gov/uflpa-entity-list"
SECTIONS = ["2(d)(2)(B)(i)", "2(d)(2)(B)(ii)", "2(d)(2)(B)(v)"]


def _clean(s):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s))).strip()


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    page = http.get_text(URL)
    (out_dir / "uflpa-entity-list.html").write_text(page, encoding="utf-8")
    tables = re.findall(r"(?s)<table.*?</table>", page)
    rows = []
    for ti, tb in enumerate(tables):
        for tr in re.findall(r"(?s)<tr.*?</tr>", tb)[1:]:
            cells = [_clean(c) for c in re.findall(r"(?s)<t[dh][^>]*>(.*?)</t[dh]>", tr)]
            if len(cells) >= 2 and cells[0]:
                rows.append(
                    {
                        "table": ti + 1,
                        "statute_section": SECTIONS[ti] if ti < len(SECTIONS) else None,
                        "entity": cells[0],
                        "effective_date": cells[1],
                    }
                )
    if len(rows) < 50:
        raise http.FetchError("only %d entity rows parsed; page layout may have changed" % len(rows), None, URL)
    if limit:
        rows = rows[:limit]
    dest = out_dir / "uflpa_entities.jsonl"
    dest.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
    return {"files": [str(dest), str(out_dir / "uflpa-entity-list.html")], "records": len(rows), "notes": "%d tables" % len(tables)}
