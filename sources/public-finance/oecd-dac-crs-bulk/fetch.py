"""Fetch oecd-dac-crs-bulk: OECD DAC Creditor Reporting System (CRS) activity-level aid, by the routes that are open.

The official bulk files (webfs-dcd.oecd.org CRS.parquet, yearly zips) and the SDMX data API sit behind a Cloudflare
challenge and are NOT fetched. Three open routes are used instead:
  1. webfs.oecd.org/crs-iati-xml/Donors/*.zip: OECD's own CRS-to-IATI conversion, one zip per donor/agency with the
     2018 and 2019 flows as IATI 2.03 XML (activities with sector, recipient, loan terms, transactions).
     (Recipients/*.zip is the same data cut by recipient and is not fetched.)
  2. OECD code lists and codebooks on webfs.oecd.org (DAC-CRS-CODES, CRS codebook, Lookup/DAC-CRS-CODES.xml).
  3. Zenodo record 18498599 (CC BY 4.0, third party): CRS project-level flows 2000-2022 merged, 5.0M projects, English
     descriptions (some machine-translated), one 3.3 GB parquet. Saved as the raw parquet in full mode only.

fetch(out_dir, limit=None)
  limit=N    -> sample: the code lists plus the N donor zips closest to 300 KB, and a 4-byte probe of the Zenodo parquet
                (checks the PAR1 magic and records its size and md5 in zenodo_probe.json)
  limit=None -> every donor zip, the code lists and the whole Zenodo parquet (resumable: existing files skipped,
                partial parquet download resumes from crs_en.parquet.part)
"""

import json
import re
from pathlib import Path
from urllib.parse import quote, unquote

from ofd import http

WEBFS = "https://webfs.oecd.org"
DONORS = WEBFS + "/crs-iati-xml/Donors/"
REF = [
    "/crs-iati-xml/Lookup/DAC-CRS-CODES.xml",
    "/oda/DataCollection/Resources/DAC-CRS-CODES.xlsx",
    "/oda/DataCollection/Resources/DAC-tables-CRS-codebook.xlsx",
]
ZENODO = "https://zenodo.org/api/records/18498599"


def _donor_zips():
    html = http.get_text(DONORS, timeout=120)
    rows = re.findall(r'(\d+)\s+<A HREF="(/crs-iati-xml/Donors/[^"]+\.zip)"', html)
    if not rows:
        raise RuntimeError("OECD crs-iati-xml donor listing format changed")
    return sorted(((int(sz), href) for sz, href in rows))


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    (out_dir / "donors").mkdir(parents=True, exist_ok=True)
    (out_dir / "reference").mkdir(parents=True, exist_ok=True)
    files = []
    for path in REF:
        dest = out_dir / "reference" / Path(unquote(path)).name
        if not dest.exists():
            http.download(WEBFS + quote(path, safe="/%"), dest, resume=False)
        files.append(str(dest))
    zips = _donor_zips()
    if limit is not None:  # sample: the N zips closest to 300 KB, so they hold real multi-year activity data
        zips = sorted(sorted(zips, key=lambda r: abs(r[0] - 300_000))[:limit])
    for _, href in zips:
        dest = out_dir / "donors" / Path(unquote(href)).name
        if not dest.exists():
            http.download(WEBFS + quote(href, safe="/%()"), dest, resume=False, timeout=300)
        files.append(str(dest))
    rec = http.get_json(ZENODO, timeout=60)
    f = rec["files"][0]
    url = f["links"]["self"]
    probe = {
        "zenodo_record": ZENODO,
        "title": rec["metadata"]["title"],
        "license": rec["metadata"].get("license"),
        "file": f["key"],
        "bytes": f["size"],
        "checksum": f.get("checksum"),
        "url": url,
    }
    if limit is None:
        dest = out_dir / f["key"]
        if not dest.exists():
            http.download(url, dest, timeout=600)
        files.append(str(dest))
    else:
        probe["magic"] = http.get(url, max_bytes=4).content[:4].decode("latin-1")
        assert probe["magic"] == "PAR1", "Zenodo CRS parquet probe failed: %r" % probe["magic"]
    (out_dir / "zenodo_probe.json").write_text(json.dumps(probe, indent=1), encoding="utf-8")
    files.append(str(out_dir / "zenodo_probe.json"))
    return {
        "files": files,
        "records": len(zips),
        "notes": "%d donor zips (CRS-IATI XML 2018-19) + code lists; Zenodo parquet %s"
        % (len(zips), "downloaded" if limit is None else "probed only"),
    }
