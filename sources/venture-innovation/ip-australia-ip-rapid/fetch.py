"""Fetch ip-australia-ip-rapid: IP RAPID (IP Australia's weekly open data, successor of IPGOD): patents, trade marks, designs, plant breeder's rights.

CKAN package https://data.gov.au/data/api/3/action/package_show?id=iprapid lists IPRAPID.zip (about 1.4 GB) holding six CSVs
(about 9.7 GB uncompressed): application, application_classification, application_description, application_events,
application_links, party_activity, covering all four IP right types (the right type is a column).

fetch(out_dir, limit=None)
  limit=N    -> sample: the first N rows of each CSV member, read from the remote zip by HTTP Range
  limit=None -> download IPRAPID.zip (resumable) plus the data dictionary PDF
"""

from pathlib import Path

from ofd import http

PACKAGE = "https://data.gov.au/data/api/3/action/package_show"


def _resources():
    pkg = http.get_json(PACKAGE, params={"id": "iprapid"})["result"]
    zips = [r for r in pkg["resources"] if r["url"].lower().endswith(".zip")]
    pdfs = [r for r in pkg["resources"] if r["url"].lower().endswith(".pdf")]
    return zips[0]["url"], (pdfs[0]["url"] if pdfs else None)


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    zurl, pdf = _resources()
    files, rows = [], 0
    if limit is None:
        dest = out_dir / "iprapid.zip"
        if not dest.exists():
            http.download(zurl, dest, timeout=600)
        files.append(str(dest))
        if pdf and not (out_dir / "data-dictionary.pdf").exists():
            http.download(pdf, out_dir / "data-dictionary.pdf")
            files.append(str(out_dir / "data-dictionary.pdf"))
        return {"files": files, "records": 0, "notes": "full IPRAPID.zip"}
    z = http.open_remote_zip(zurl)
    for member in z.namelist():
        if not member.lower().endswith(".csv"):
            continue
        dest = out_dir / (Path(member).stem + "_head.csv")
        n = 0
        with z.open(member) as src, open(dest, "wb") as dst:
            for line in src:
                dst.write(line)
                n += 1
                if n > limit:
                    break
        rows += n - 1
        files.append(str(dest))
    return {"files": files, "records": rows, "notes": "%d members sampled" % len(files)}
