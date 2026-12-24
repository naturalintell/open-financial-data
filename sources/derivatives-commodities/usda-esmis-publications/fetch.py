"""Fetch usda-esmis-publications: USDA ESMIS report library (NASS, ERS, WAOB) beyond the WASDE.

ESMIS (esmis.nal.usda.gov, formerly the Cornell USDA library) lists every release of each USDA statistical report:
  https://esmis.nal.usda.gov/publication/<slug>?date=YYYY-MM  (month menu in the page; table of release files)
Release files are static: /sites/default/release-files/<id>/<name>.txt (plain-text edition), plus .pdf/.xls/.zip.
Publications fetched (slug): crop-production, crop-progress, grain-stocks, acreage, prospective-plantings, hogs-and-pigs,
cattle, cattle-feed, livestock-slaughter, milk-production, cold-storage, agricultural-prices, cotton-ginnings,
cotton-system-consumption-and-stocks, rice-stocks, farm-labor, poultry-slaughter, chickens-and-eggs, broiler-hatchery,
dairy-products, egg-products, peanut-stocks-and-processing, peanut-prices, north-american-potatoes,
fats-and-oils-oilseed-crushings-production-consumption-and-stocks, grain-crushings-and-co-products-production,
weekly-weather-and-crop-bulletin. WASDE is a separate source (usda-wasde) and is not fetched here.
Per release the plain-text edition is saved; releases with only a PDF are skipped (PDF extraction is a later stage).
Adapted from the structure used by the usda-wasde fetcher in this repo.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the N newest months of the first 4 publications
  limit=None -> every month of every publication (about 15,000 releases, resumable by file)
"""

import re
from pathlib import Path

from ofd import http

BASE = "https://esmis.nal.usda.gov"
SLUGS = [
    "crop-production",
    "crop-progress",
    "grain-stocks",
    "acreage",
    "prospective-plantings",
    "hogs-and-pigs",
    "cattle",
    "cattle-feed",
    "livestock-slaughter",
    "milk-production",
    "cold-storage",
    "agricultural-prices",
    "cotton-ginnings",
    "cotton-system-consumption-and-stocks",
    "rice-stocks",
    "farm-labor",
    "poultry-slaughter",
    "chickens-and-eggs",
    "broiler-hatchery",
    "dairy-products",
    "egg-products",
    "peanut-stocks-and-processing",
    "peanut-prices",
    "north-american-potatoes",
    "fats-and-oils-oilseed-crushings-production-consumption-and-stocks",
    "grain-crushings-and-co-products-production",
    "weekly-weather-and-crop-bulletin",
]
ROW = re.compile(r'<time datetime="(\d{4}-\d{2}-\d{2})[^"]*">.*?</td>(.*?)</tr>', re.S)
HREF = re.compile(r'href="(/sites/default/release-files/[^"]+\.txt)"')


def _months(slug):
    html = http.get_text("%s/publication/%s" % (BASE, slug), retries=3)
    return sorted(set(re.findall(r'<option value="(\d{4}-\d{2})"', html)), reverse=True)


def _releases(slug, month):
    html = http.get_text("%s/publication/%s" % (BASE, slug), params={"date": month}, retries=3)
    body = html.split("<tbody>", 1)[-1].split("</tbody>", 1)[0]
    out = []
    for day, cell in ROW.findall(body):
        out.extend((day, p) for p in HREF.findall(cell))
    return out


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, nbytes, missing = [], 0, 0
    for slug in SLUGS[:4] if limit else SLUGS:
        months = _months(slug)
        for month in months[:limit] if limit else months:
            for day, path in _releases(slug, month):
                dest = out_dir / slug / ("%s_%s" % (day, path.rsplit("/", 1)[-1]))
                if not (dest.exists() and dest.stat().st_size > 0):
                    try:
                        http.download(BASE + path, dest, retries=2)
                    except http.FetchError as e:
                        if e.status not in (403, 404, 410):  # a release listed but never posted, or since withdrawn
                            raise
                        missing += 1
                        continue
                files.append(str(dest))
                nbytes += dest.stat().st_size
    return {"files": files[:40], "records": len(files), "notes": "%d text releases, %d bytes; %d listed releases missing on the server" % (len(files), nbytes, missing)}
