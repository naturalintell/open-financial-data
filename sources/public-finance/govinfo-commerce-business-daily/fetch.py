"""Fetch govinfo-commerce-business-daily: Commerce Business Daily (US federal procurement notices), 1996-2001.

GovInfo bulk data keeps one zip per year, https://www.govinfo.gov/bulkdata/CBD/{year}/CBD-{year}.zip, holding one
<pre>-formatted HTML file per daily issue (CBD-1999-11au99.html). Each notice has PART, SUBPART, CLASSCOD, OFFADD
(agency and address), SUBJECT, SOL (solicitation number), POC and DESC fields.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the first N daily issues of the newest year, extracted from the remote zip
                with HTTP Range requests (the zip is not downloaded whole)
  limit=None -> every yearly zip (resumable: existing zips are skipped)
"""

from pathlib import Path

from ofd import http

LIST = "https://www.govinfo.gov/bulkdata/json/CBD"
ZIP = "https://www.govinfo.gov/bulkdata/CBD/%s/CBD-%s.zip"
HDR = {"Accept": "application/json"}


def _years():
    files = http.get_json(LIST, headers=HDR)["files"]
    return sorted((f["name"] for f in files if f.get("folder") and f["name"].isdigit()), reverse=True)


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    years = _years()
    files = []
    if limit is not None:
        year = years[0]
        z = http.open_remote_zip(ZIP % (year, year))
        names = [i.filename for i in z.infolist() if not i.is_dir()][:limit]
        for name in names:
            dest = out_dir / year / name
            if not dest.exists():
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_bytes(z.read(name))
            files.append(str(dest))
        return {"files": files, "records": len(files), "notes": "%d daily issues from CBD-%s.zip" % (len(files), year)}
    for year in years:
        dest = out_dir / ("CBD-%s.zip" % year)
        if not dest.exists():
            http.download(ZIP % (year, year), dest)
        files.append(str(dest))
    return {"files": files, "records": len(files), "notes": "%d yearly zips" % len(files)}
