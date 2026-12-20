"""Fetch fca-regulatory-sandbox-cohorts: UK FCA Regulatory Sandbox firms and innovation-service pages.

  accepted_firms.jsonl   one record per sandbox firm: name, description of the test, cohort(s), parsed from the
                         table on https://www.fca.org.uk/firms/innovation/regulatory-sandbox/accepted-firms
  html/<page>.html       the raw sandbox pages (overview, eligibility, stablecoins cohort, green fintech challenge,
                         other pages linked under /firms/innovation/)

fetch(out_dir, limit=None)
  limit=N    -> sample mode: first N firm records and the first N pages
  limit=None -> all firms and all /firms/innovation/ pages linked from the sandbox pages
"""

import html as htmlmod
import json
import re
from pathlib import Path

from ofd import http

HOST = "https://www.fca.org.uk"
ACCEPTED = "/firms/innovation/regulatory-sandbox/accepted-firms"
SEEDS = [
    "/firms/innovation/regulatory-sandbox",
    "/firms/innovation/regulatory-sandbox/eligibility-criteria",
    "/firms/innovation/regulatory-sandbox/stablecoins-cohort",
    "/firms/innovation/green-fintech-challenge",
]
LINK = re.compile(r'href="(/firms/innovation/[a-z0-9/-]+)"')
CELL = re.compile(r"(?s)<td[^>]*>(.*?)</td>")
ROW = re.compile(r"(?s)<tr[^>]*>(.*?)</tr>")


def _text(s):
    return re.sub(r"\s+", " ", htmlmod.unescape(re.sub(r"<[^>]+>", " ", s))).strip()


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    (out_dir / "html").mkdir(parents=True, exist_ok=True)
    page = http.get_text(HOST + ACCEPTED)
    (out_dir / "html" / "accepted-firms.html").write_text(page, encoding="utf-8")
    firms = []
    for row in ROW.findall(page):
        cells = [_text(c) for c in CELL.findall(row)]
        if len(cells) == 3:
            firms.append({"firm": cells[0], "description": cells[1], "cohorts": cells[2]})
    if limit is not None:
        firms = firms[:limit]
    firms_file = out_dir / "accepted_firms.jsonl"
    firms_file.write_text("".join(json.dumps(f, ensure_ascii=False) + "\n" for f in firms), encoding="utf-8")
    files = [str(firms_file), str(out_dir / "html" / "accepted-firms.html")]
    queue, seen = list(SEEDS), set(SEEDS) | {ACCEPTED}
    n = 0
    while queue and (limit is None or n < limit):
        path = queue.pop(0)
        try:
            body = http.get_text(HOST + path)
        except http.FetchError:
            continue
        dest = out_dir / "html" / (path.strip("/").replace("/", "_") + ".html")
        dest.write_text(body, encoding="utf-8")
        files.append(str(dest))
        n += 1
        if len(seen) < 80:
            for m in LINK.findall(body):
                if m not in seen and not m.endswith("/print"):
                    seen.add(m)
                    queue.append(m)
    return {"files": files, "records": len(firms), "notes": "%d sandbox firm rows, %d pages" % (len(firms), n)}
