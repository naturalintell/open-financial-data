"""Fetch kpss-patent-values: Kogan-Papanikolaou-Seru-Stoffman (QJE 2017) patent values, extended to 2025.

GitHub repo KPSS2017/Technological-Innovation-Resource-Allocation-and-Growth-Extended-Data holds three zipped CSVs
(file names carry the update year; the GitHub contents API is used to find the current ones):
  KPSS_<year>.zip                     patent_num, permno, issue_date, filing_date, xi_nominal, xi_real, cites
  Match_patent_permco_permno_<year>.zip   patent_num, permco, permno (CRSP firm match)
  Match_patent_cpc_<year>.zip         patent_num, cpc (full CPC classes)

fetch(out_dir, limit=None)
  limit=N    -> sample: the first N rows of each CSV, read from the head of the remote zips by HTTP Range
  limit=None -> download the three zips (about 160 MB) resumably
"""

from pathlib import Path

from ofd import http

REPO = "KPSS2017/Technological-Innovation-Resource-Allocation-and-Growth-Extended-Data"
CONTENTS = "https://api.github.com/repos/%s/contents" % REPO
RAW = "https://raw.githubusercontent.com/%s/master/%%s" % REPO


def _zips():
    try:
        names = [x["name"] for x in http.get_json(CONTENTS) if x["name"].endswith(".zip")]
    except http.FetchError:  # unauthenticated GitHub API rate limit: fall back to the 2025 names
        names = ["KPSS_2025.zip", "Match_patent_permco_permno_2025.zip", "Match_patent_cpc_2025.zip"]
    return names


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, rows = [], 0
    for name in _zips():
        url = RAW % name
        if limit is None:
            dest = out_dir / name
            if not dest.exists():
                http.download(url, dest, timeout=300)
            files.append(str(dest))
            continue
        z = http.open_remote_zip(url)
        member = z.namelist()[0]
        dest = out_dir / (member[:-4] + "_head.csv")
        n = 0
        with z.open(member) as src, open(dest, "wb") as dst:
            for line in src:
                dst.write(line)
                n += 1
                if n > limit:
                    break
        rows += n - 1
        files.append(str(dest))
    return {"files": files, "records": rows, "notes": "%d files" % len(files)}
