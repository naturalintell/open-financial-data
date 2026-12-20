"""Fetch jkp-global-factor-data: Jensen-Kelly-Pedersen Global Factor Data (jkpfactors.com), 153 characteristic factors.

Public files live at https://data.jkpfactors.com/public/ with names like
  [all_countries]_[all_factors]_[daily]_[vw_cap].zip   (one CSV: location,name,freq,weighting,direction,n_stocks,n_stocks_min,date,ret)
plus public/other/*.csv (NYSE and return cutoffs) and public/availability.json (the file manifest).
all_countries holds every country; the per-country, region and theme files are subsets of it, so they are skipped.

fetch(out_dir, limit=None)
  limit=N    -> sample: manifest, cutoff CSVs, and the first N MB (default 3) of the all_countries monthly vw_cap CSV,
                read through an HTTP Range request on the remote zip
  limit=None -> the six all_countries all_factors zips (monthly and daily x vw_cap, vw, ew), about 1.2 GB zipped / 12 GB CSV
"""

from pathlib import Path

from ofd import http

BASE = "https://data.jkpfactors.com/public"
OTHER = ["nyse_cutoffs.csv", "return_cutoffs.csv", "return_cutoffs_daily.csv"]


def zip_url(region, theme, freq, weight):
    n = "[%s]_[%s]_[%s]_[%s]" % (region, theme, freq, weight)
    return "%s/%s.zip" % (BASE, n.replace("[", "%5B").replace("]", "%5D")), n


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files = []
    man = out_dir / "availability.json"
    if not man.exists():
        http.download(BASE + "/availability.json", man)
    files.append(str(man))
    for o in OTHER:
        d = out_dir / "other" / o
        if not d.exists():
            http.download(BASE + "/other/" + o, d)
        files.append(str(d))
    rows = 0
    if limit is not None:
        url, name = zip_url("all_countries", "all_factors", "monthly", "vw_cap")
        z = http.open_remote_zip(url)
        member = z.namelist()[0]
        dest = out_dir / (name + ".sample.csv")
        with z.open(member) as f:
            data = f.read(max(1, limit) * 1_000_000)
        data = data[: data.rfind(b"\n") + 1]
        dest.write_bytes(data)
        rows = data.count(b"\n") - 1
        files.append(str(dest))
        return {
            "files": files,
            "records": rows,
            "notes": "first %.1f MB of the all_countries monthly vw_cap CSV (member size %.0f MB)"
            % (len(data) / 1e6, z.getinfo(member).file_size / 1e6),
        }
    for freq in ("monthly", "daily"):
        for weight in ("vw_cap", "vw", "ew"):
            url, name = zip_url("all_countries", "all_factors", freq, weight)
            dest = out_dir / (name + ".zip")
            if not dest.exists():
                http.download(url, dest)
            files.append(str(dest))
    return {"files": files, "records": rows, "notes": "%d files" % len(files)}
