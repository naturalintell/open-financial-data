"""Fetch coinmetrics-community-data: Coin Metrics free Community-tier network data, one CSV per asset.

github.com/coinmetrics/data holds csv/<asset>.csv for about 2,250 assets: daily network and market metrics
(active addresses, transaction counts, fees, issuance, hash rate, supply, exchange flows, MVRV, reference rates...)
regenerated daily from the Coin Metrics API community tier.

The file list comes from the GitHub git-tree API (one call), the files from raw.githubusercontent.com.
(The same content is also one zip: https://github.com/coinmetrics/data/archive/refs/heads/master.zip)

fetch(out_dir, limit=None)
  limit=N    -> sample mode: btc, eth and the next N-2 CSV files in the tree
  limit=None -> every csv/*.csv file (resumable: existing files skipped)
"""

from pathlib import Path

from ofd import http

TREE = "https://api.github.com/repos/coinmetrics/data/git/trees/master"
RAW = "https://raw.githubusercontent.com/coinmetrics/data/master/"


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    (out_dir / "csv").mkdir(parents=True, exist_ok=True)
    tree = http.get_json(TREE, params={"recursive": "1"}, headers={"Accept": "application/vnd.github+json"})
    entries = [(t["path"], t["size"]) for t in tree["tree"] if t["path"].startswith("csv/") and t["path"].endswith(".csv")]
    entries.sort()
    if limit is not None:
        first = [e for e in entries if e[0] in ("csv/btc.csv", "csv/eth.csv")]
        entries = first + [e for e in entries if e not in first][: max(0, limit - len(first))]
    files, rows, total = [], 0, 0
    for path, size in entries:
        dest = out_dir / path
        if not (dest.exists() and dest.stat().st_size == size):
            http.download(RAW + path, dest)
        files.append(str(dest))
        total += size
        rows += max(0, sum(1 for _ in open(dest, "rb")) - 1)
    (out_dir / "readme_license.txt").write_text(
        http.get_text("https://raw.githubusercontent.com/coinmetrics/data/master/README.md"), encoding="utf-8"
    )
    return {
        "files": files + [str(out_dir / "readme_license.txt")],
        "records": rows,
        "notes": "%d asset CSVs, %.1f MB; tree lists %d csv files in total"
        % (len(entries), total / 1e6, len([t for t in tree["tree"] if t["path"].startswith("csv/")])),
    }
