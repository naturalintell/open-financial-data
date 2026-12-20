"""Fetch irs-form-990: IRS TEOS Form 990-series e-file XML bulk downloads.

The IRS lists every monthly zip (and a per-year index CSV) on
https://www.irs.gov/charities-non-profits/form-990-series-downloads. Each zip holds one
<OBJECT_ID>_public.xml per return (990, 990-EZ, 990-PF, 990-T). index_YYYY.csv maps
EIN / tax period / return type / name to OBJECT_ID and the zip (XML_BATCH_ID).

  limit=N    -> sample mode: the newest zip is opened with HTTP Range (no full download; the newest zip that
                accepts ranged requests), the first N XML members are extracted whole, plus the first 200 kB of the newest
                year's index CSV.
  limit=None -> the full run: every year's index CSV and every zip (2017-present; 2017 and 2018 are found by probing names), saved as-is under
                zips/<year>/ (resumable: finished files are skipped). About 35 GB of zips.
"""

import re
from pathlib import Path

from ofd import http

PAGE = "https://www.irs.gov/charities-non-profits/form-990-series-downloads"
ZIP_RE = re.compile(r"https://apps\.irs\.gov/pub/epostcard/990/xml/(\d{4})/([\w.\-]+\.zip)")
INDEX = "https://apps.irs.gov/pub/epostcard/990/xml/%s/index_%s.csv"
limit_legacy = [False]  # set by fetch(): legacy probing is only needed for the full run


def _legacy():
    """2017 and 2018 zips are still on apps.irs.gov but no longer linked from the page (probed by name)."""
    out = []
    for year in ("2018", "2017"):
        for name in ["%s_TEOS_XML_CT1.zip" % year] + ["download990xml_%s_%d.zip" % (year, i) for i in range(1, 15)]:
            try:
                http.head("https://apps.irs.gov/pub/epostcard/990/xml/%s/%s" % (year, name))
            except http.FetchError as e:
                if e.status in (302, 403, 404):
                    continue
                raise
            out.append((year, name))
    return out


def _zips():
    html = http.get_text(PAGE)
    found = set(ZIP_RE.findall(html))
    if limit_legacy[0]:
        found |= set(_legacy())
    found = sorted(found, key=lambda t: (t[0], t[1]), reverse=True)
    return [("https://apps.irs.gov/pub/epostcard/990/xml/%s/%s" % (y, n), y, n) for y, n in found]


def _rangeable(url):
    """True if the server answers a ranged GET for url (it refuses them for some of the large zips)."""
    try:
        http.get(url, max_bytes=1, retries=0)
        return True
    except http.FetchError:
        return False


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    limit_legacy[0] = limit is None
    zips = _zips()
    if not zips:
        raise http.FetchError("no zip links found on %s (page layout changed?)" % PAGE, None, PAGE)
    files, records = [], 0
    if limit is not None:
        # open_remote_zip needs Range support; the IRS serves it for smaller zips only, so take the newest that has it
        url, year, name = next((z for z in zips[:40] if _rangeable(z[0])), zips[0])
        idx = out_dir / ("index_%s.sample.csv" % year)
        idx.write_bytes(http.get(INDEX % (year, year), max_bytes=200_000).content)
        files.append(str(idx))
        z = http.open_remote_zip(url)
        for info in z.infolist()[:limit]:
            dest = out_dir / "xml" / info.filename
            dest.parent.mkdir(exist_ok=True)
            dest.write_bytes(z.read(info))
            files.append(str(dest))
            records += 1
        return {
            "files": files,
            "records": records,
            "notes": "%d XML returns from %s; zip has %d members" % (records, name, len(z.infolist())),
        }
    for year in sorted({y for _, y, _ in zips}):
        dest = out_dir / "index" / ("index_%s.csv" % year)
        if not dest.exists():
            http.download(INDEX % (year, year), dest)
        files.append(str(dest))
    for url, year, name in zips:
        dest = out_dir / "zips" / year / name
        if not dest.exists():
            http.download(url, dest)
        files.append(str(dest))
    return {
        "files": files[:50],
        "records": 0,
        "notes": "%d zips + %d indexes (records live inside the zips)" % (len(zips), len(files) - len(zips)),
    }
