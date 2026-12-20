"""Fetch sec-form-adv-brochures: SEC bulk archives of Form ADV Part 2A brochures (PDF) plus mapping CSVs.

Two index pages: 2007-2019 (82 zips, "Form ADV Part 2 Data Archive") and 2020-2024 (monthly zips + mapping CSV,
"Form ADV Data"). From 2025 the SEC points to the IAPD site (adviserinfo.sec.gov) instead of bulk files.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the newest mapping CSV, plus N PDFs read out of the newest brochure zip with
                HTTP Range requests (the 400 MB zip is not downloaded)
  limit=None -> every brochure zip and mapping CSV on both pages (about 60 GB), resumable

Needs OFD_CONTACT in .env (sec.gov requires a contact email in the User-Agent).
"""

from pathlib import Path

from ofd import http
from ofd.kit import edgar

NEW = "https://www.sec.gov/foia-services/frequently-requested-documents/form-adv-data"
OLD = "https://www.sec.gov/foia/form-adv-part-2-data-archive"
PATTERN = r"(adv[-_]brochure[^/]*\.(zip|csv))$"


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    new = edgar.page_links(NEW, PATTERN)
    old = edgar.page_links(OLD, r"adv-brochures-[^/]*\.zip$") if limit is None else []
    files, n_pdf = [], 0
    if limit is None:
        for u in new + old:
            files.append(str(edgar.save_download(u, out_dir)))
        return {"files": files, "records": len(files), "notes": "%d archives" % len(files)}
    maps = [u for u in new if u.lower().endswith(".csv")]
    zips = [u for u in new if u.lower().endswith(".zip")]
    if maps:
        files.append(str(edgar.save_download(maps[0], out_dir)))
    if zips:
        z = http.open_remote_zip(zips[0])
        for name in z.namelist():
            if not name.lower().endswith(".pdf"):
                continue
            dest = out_dir / "sample_pdfs" / Path(name).name
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(z.read(name))
            files.append(str(dest))
            n_pdf += 1
            if n_pdf >= limit:
                break
    return {"files": files, "records": n_pdf, "notes": "PDFs sampled from %s" % (zips[0] if zips else "n/a")}
