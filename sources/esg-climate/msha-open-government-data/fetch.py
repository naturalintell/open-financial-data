"""Fetch msha-open-government-data: US Mine Safety and Health Administration open data (mines, inspections,
violations with proposed penalties, accidents, contested cases, production hours, dust/noise samples).

All files are static pipe-delimited text inside zips under https://arlweb.msha.gov/OpenGovernmentData/DataSets/,
discovered from the index page https://arlweb.msha.gov/OpenGovernmentData/OGIMSHA.asp (zips + *_Definition_File.txt).

fetch(out_dir, limit=None)
  limit=N    -> sample mode: first N data rows of the first member of every zip, read via HTTP Range
                (zips are NOT downloaded), plus the small definition files
  limit=None -> every zip and definition file saved as-is (resumable)
"""

import io
import re
from pathlib import Path
from urllib.parse import quote, urljoin

from ofd import http

INDEX = "https://arlweb.msha.gov/OpenGovernmentData/OGIMSHA.asp"
ROOT = "https://arlweb.msha.gov/OpenGovernmentData/"


def list_files():
    page = http.get_text(INDEX)
    hrefs = re.findall(r'href="([^"]*DataSets/[^"]+\.(?:zip|txt))"', page, re.I)
    urls = sorted({urljoin(ROOT, quote(h, safe="/:%()")) for h in hrefs})
    return [u for u in urls if "DustData-1986-2016" not in u]  # that archive is not served (no size, no Range)


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, rows = [], 0
    for url in list_files():
        name = url.rsplit("/", 1)[1]
        if url.endswith(".txt") or limit is None:
            dest = out_dir / name
            if not dest.exists():
                http.download(url, dest)
            files.append(str(dest))
            continue
        z = http.open_remote_zip(url)
        member = z.namelist()[0]
        dest = out_dir / name[:-4] / Path(member).name
        dest.parent.mkdir(parents=True, exist_ok=True)
        with z.open(member) as src, open(dest, "w", encoding="utf-8") as fh:
            for i, line in enumerate(io.TextIOWrapper(src, encoding="latin-1", errors="replace")):
                if i > limit:
                    break
                fh.write(line)
                rows += 1 if i else 0
        files.append(str(dest))
    return {"files": files[:30], "records": rows, "notes": "%d files" % len(files)}
