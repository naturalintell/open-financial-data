"""Fetch circle-usdc-eurc-reserve-attestations: Circle's monthly independent reserve examination reports for USDC and EURC.

https://www.circle.com/transparency lists, in server-rendered HTML, every monthly "Examination Report" PDF (the
Big Four accountant's attestation that reserves exceed tokens in circulation, with the reserve schedule) for USDC
(from 2021) and EURC/Euro Coin (from 2022), hosted on Circle's HubSpot CDN. The fetcher parses all PDF links from the
page and downloads them raw. Text extraction from the PDFs is a later stage (no PDF parser in the standard library).

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the N most recent report PDFs of USDC and of EURC each, plus the page
  limit=None -> every PDF linked from the page (resumable: existing files skipped)
"""

import json
import re
from pathlib import Path
from urllib.parse import unquote

from ofd import http

PAGE = "https://www.circle.com/transparency"
MONTHS = ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"]


def _sortkey(url):
    name = unquote(url).lower()
    y = re.search(r"(20\d\d)", name)
    m = next((i for i, mo in enumerate(MONTHS) if re.search(mo, name.rsplit("/", 1)[-1])), 0)
    return (int(y.group(1)) if y else 0, m)


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    page = http.get_text(PAGE, max_bytes=10_000_000)
    (out_dir / "transparency.html").write_text(page, encoding="utf-8")
    urls = sorted(set(re.findall(r'https://[^"\\ ]+?\.pdf', page)), key=_sortkey, reverse=True)
    groups = {"usdc": [], "eurc": []}
    for u in urls:
        groups["eurc" if re.search(r"euro?c|euro%20coin", u, re.I) else "usdc"].append(u)
    chosen = groups["usdc"] + groups["eurc"] if limit is None else groups["usdc"][:limit] + groups["eurc"][:limit]
    files, manifest, total = [], [], 0
    for u in chosen:
        name = unquote(u.rsplit("/", 1)[-1]).replace(" ", "_")
        dest = out_dir / ("eurc" if u in groups["eurc"] else "usdc") / name
        if not dest.exists():
            http.download(u, dest)
        size = dest.stat().st_size
        files.append(str(dest))
        total += size
        manifest.append({"url": u, "file": str(dest.relative_to(out_dir)), "bytes": size})
    (out_dir / "manifest.jsonl").write_text("".join(json.dumps(m) + "\n" for m in manifest), encoding="utf-8")
    return {
        "files": files[:25] + [str(out_dir / "manifest.jsonl")],
        "records": len(files),
        "notes": "%d PDFs (%.1f MB): %d USDC and %d EURC links on the page"
        % (len(files), total / 1e6, len(groups["usdc"]), len(groups["eurc"])),
    }
