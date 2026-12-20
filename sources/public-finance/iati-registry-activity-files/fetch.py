"""Fetch iati-registry-activity-files: every IATI dataset registered with the IATI Registry, via the official
IATI Bulk Data Service (https://bulk-data.iatistandard.org/).

The Bulk Data Service keeps a cached copy of every registered dataset (about 15,000 files from about 1,500
publishers: development banks, bilaterals, UN agencies, NGOs) and publishes one ZIP of all of them plus JSON indices:
  https://bulk-data.iatistandard.org/iati-data.zip          (about 0.8 GB zipped, 13.3 GB of XML inside)
  https://bulk-data.iatistandard.org/datasets-minimal       (dataset index, JSON)
  https://bulk-data.iatistandard.org/reporting-orgs         (publisher index, JSON)
Inside the zip: iati-data/datasets/<publisher>/<dataset>.xml. Activities with budgets, transactions (commitments,
disbursements, loans), sector and recipient-country codes, results and documents.

fetch(out_dir, limit=None)
  limit=N    -> sample: the publisher index plus N activity XML files from development-bank publishers, read out of
                the remote zip with HTTP Range requests (smallest above 20 kB first, each under 2 MB)
  limit=None -> the whole zip (resumable) plus the three JSON indices. Unzipping is a later stage.
"""

from pathlib import Path

from ofd import http

BASE = "https://bulk-data.iatistandard.org/"
ZIP = BASE + "iati-data.zip"
PRIORITY = ["asdb", "afdb", "ifcwbg", "ebrd", "eib", "ifad", "dfc", "caribank", "isdb", "caf", "gcf", "imf", "millenniumchallenge", "fcdo"]


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files = []
    if limit is None:
        for name in ("datasets-minimal", "datasets-full", "reporting-orgs"):
            dest = out_dir / (name + ".json")
            if not dest.exists():
                http.download(BASE + name, dest, timeout=300)
            files.append(str(dest))
        dest = out_dir / "iati-data.zip"
        if not dest.exists():
            http.download(ZIP, dest, timeout=1800)
        files.append(str(dest))
        return {"files": files, "records": len(files), "notes": "full bulk zip and three indices"}
    dest = out_dir / "reporting-orgs.json"
    if not dest.exists():
        http.download(BASE + "reporting-orgs", dest, timeout=300)
    files.append(str(dest))
    z = http.open_remote_zip(ZIP)
    cand = []
    for i in z.infolist():
        parts = i.filename.split("/")
        if (
            len(parts) == 4
            and parts[1] == "datasets"
            and parts[3].endswith(".xml")
            and 20000 < i.file_size < 2_000_000
            and parts[2] in PRIORITY
        ):
            cand.append(i)
    cand.sort(key=lambda i: i.file_size)
    n = 0
    for i in cand[:limit]:
        dest = out_dir / "xml" / i.filename.split("/", 2)[2].replace("/", "__")
        if not dest.exists():
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(z.read(i.filename))
        files.append(str(dest))
        n += 1
    return {
        "files": files,
        "records": n,
        "notes": "%d dataset XML files read from %d priority-publisher candidates in the remote zip (%d members total)"
        % (n, len(cand), len(z.infolist())),
    }
