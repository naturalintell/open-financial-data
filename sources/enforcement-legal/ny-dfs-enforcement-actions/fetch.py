"""Fetch ny-dfs-enforcement-actions: New York State Department of Financial Services enforcement actions.

Three server-rendered table pages list every action with date, title and category:
  /industry_guidance/enforcement_actions            banking, trusts, money transmitters, virtual currency (BitLicense), ...
  /industry_guidance/enforcement_actions_mortgage   mortgage bankers, brokers, servicers (2011-)
  /industry_guidance/enforcement_actions_Insurance  insurers, agents, health plans
Each row links to a detail page (/industry-guidance/enforcement-discipline/ea<date>-<slug>) or straight to the order PDF under
/system/files/documents/; detail pages link the consent order PDF. Everything is public and keyless.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the N newest rows of the main table (listing + detail page + order PDF)
  limit=None -> all three tables, every detail page and every PDF (resumable; existing files skipped)
"""

import html
import json
import re
from pathlib import Path

from ofd import http

BASE = "https://www.dfs.ny.gov"
LISTS = {
    "banking": "/industry_guidance/enforcement_actions",
    "mortgage": "/industry_guidance/enforcement_actions_mortgage",
    "insurance": "/industry_guidance/enforcement_actions_Insurance",
}
PDF = re.compile(r'href="([^"]+\.pdf)"', re.I)


def _txt(s):
    return html.unescape(re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", s))).strip()


def _rows(page, name):
    out = []
    for tr in re.findall(r"<tr>(.*?)</tr>", page, re.S):
        tds = re.findall(r"<td[^>]*>(.*?)</td>", tr, re.S)
        if len(tds) < 3 or not re.match(r"\d{4}-\d{2}-\d{2}", _txt(tds[0])):
            continue
        links = [html.unescape(x) for x in re.findall(r'href="([^"]+)"', tds[1])]
        out.append({"list": name, "date": _txt(tds[0]), "title": _txt(tds[1]), "category": _txt(tds[2]), "links": links})
    return out


def _abs(u):
    return u if u.startswith("http") else BASE + (u if u.startswith("/") else "/" + u)


def _save(url, dest):
    if not dest.exists():
        dest.parent.mkdir(parents=True, exist_ok=True)
        try:
            http.download(url, dest, retries=2)
        except http.FetchError as e:
            if e.status in (403, 404):
                return False
            raise
    return True


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    rows = []
    for name, path in LISTS.items():
        page = http.get_text(BASE + path)
        (out_dir / ("list-%s.html" % name)).write_text(page, encoding="utf-8")
        rows.extend(_rows(page, name))
        if limit is not None:
            break
    if limit is not None:
        rows = rows[:limit]
    idx = out_dir / "actions.jsonl"
    files, ndocs = [str(idx)], 0
    with open(idx, "w", encoding="utf-8") as fh:
        for r in rows:
            r["pdfs"] = []
            for link in r["links"]:
                url = _abs(link)
                if "dfs.ny.gov" not in url:
                    continue
                slug = re.sub(r"[^A-Za-z0-9._-]+", "_", url.split("dfs.ny.gov/")[1])[-150:]
                if url.lower().endswith(".pdf"):
                    d = out_dir / "docs" / slug
                    if _save(url, d):
                        files.append(str(d))
                        ndocs += 1
                        r["pdfs"].append(url)
                    continue
                d = out_dir / "pages" / (slug + ".html")
                if _save(url, d):
                    if d.read_bytes()[:5] == b"%PDF-":  # some detail URLs serve the order PDF itself
                        pd = out_dir / "docs" / (slug + ".pdf")
                        pd.parent.mkdir(parents=True, exist_ok=True)
                        d.replace(pd)
                        files.append(str(pd))
                        ndocs += 1
                        r["pdfs"].append(url)
                        continue
                    files.append(str(d))
                    for pu in dict.fromkeys(PDF.findall(d.read_text(encoding="utf-8", errors="replace"))):
                        pu = _abs(html.unescape(pu))
                        if "/system/files/documents/" not in pu:
                            continue
                        pd = out_dir / "docs" / re.sub(r"[^A-Za-z0-9._-]+", "_", pu.split("dfs.ny.gov/")[-1])[-150:]
                        if _save(pu, pd):
                            files.append(str(pd))
                            ndocs += 1
                            r["pdfs"].append(pu)
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")
    return {"files": files, "records": len(rows), "notes": "%d order documents downloaded" % ndocs}
