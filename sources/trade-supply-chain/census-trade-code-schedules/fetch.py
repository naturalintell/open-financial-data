"""Fetch census-trade-code-schedules: US Census Bureau Foreign Trade classification schedules.

  - Schedule B (current year): concordance files iconcord.txt (10-digit HTS import codes with SIC, NAICS,
    end-use, SITC and related codes) and econcord.txt (10-digit Schedule B export codes), plus layouts
  - Schedule B history 1990-2011 zips (archived annual editions)
  - Schedule C (country codes with ISO) and Schedule D (customs district and port codes)

The year folder in the Schedule B URL changes yearly, so the link is scraped from the index page.
limit is ignored except to skip the Schedule B history zips (all files together are under 100 MB).
"""

import re
from pathlib import Path

from ofd import http

ROOT = "https://www.census.gov"
B_INDEX = ROOT + "/foreign-trade/schedules/b/index.html"
SMALL = {
    "schedule_c_country.txt": ROOT + "/foreign-trade/schedules/c/country.txt",
    "schedule_d_districts_ports.txt": ROOT + "/foreign-trade/schedules/d/dist.txt",
}
HIST = ["1990_1995", "1996_2001", "2002_2006", "2007_2011"]


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files = []
    html = http.get_text(B_INDEX)
    m = re.search(r'href="(/foreign-trade/schedules/b/\d{4}/sbsdf\.zip)"', html)
    if not m:
        raise http.FetchError("current Schedule B zip link not found", None, B_INDEX)
    z = out_dir / "sbsdf_current.zip"
    if not z.exists():
        http.download(ROOT + m.group(1), z, resume=False)
    files.append(str(z))
    for name, url in SMALL.items():
        dest = out_dir / name
        if not dest.exists():
            http.download(url, dest, resume=False)
        txt = dest.read_text(errors="replace")
        if "Code" not in txt[:600]:
            raise http.FetchError("unexpected content in %s" % name, None, url)
        files.append(str(dest))
    if not limit:
        for h in HIST:
            dest = out_dir / ("%s_SCHEDULEB.zip" % h)
            if not dest.exists():
                http.download("%s/foreign-trade/schedules/b/Pre2012/%s_SCHEDULEB.zip" % (ROOT, h), dest)
            files.append(str(dest))
    # unpack current concordance text so it is readable in place (sample and full)
    import zipfile

    with zipfile.ZipFile(z) as zf:
        for n in zf.namelist():
            (out_dir / ("current_" + n)).write_bytes(zf.read(n))
    rows = sum(1 for _ in open(out_dir / "current_iconcord.txt", errors="replace"))
    return {
        "files": files,
        "records": rows,
        "notes": "current HTS import concordance rows; schedules C and D; history zips only in full mode",
    }
