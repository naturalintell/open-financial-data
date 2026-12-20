"""Fetch fed-distributional-financial-accounts: Federal Reserve Distributional Financial Accounts (DFA), quarterly household wealth by percentile and group.

https://www.federalreserve.gov/releases/z1/dataviz/download/zips/dfa.zip : 27 csv/txt files (levels and shares, by wealth percentile, income, age, generation, education,
race; plus *-detail files with asset and liability categories) and data dictionaries. The public-code zip is also saved.

fetch(out_dir, limit=None)
  limit=N    -> sample: dfa.zip, extracting the member files, truncating each csv to N rows
  limit=None -> dfa.zip and dfa_public_code.zip saved whole, every member extracted
"""

import io
import zipfile
from pathlib import Path

from ofd import http

BASE = "https://www.federalreserve.gov/releases/z1/dataviz/download/zips/"


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, rows = [], 0
    raw = http.get(BASE + "dfa.zip").content
    if limit is None:
        (out_dir / "dfa.zip").write_bytes(raw)
        code = out_dir / "dfa_public_code.zip"
        http.download(BASE + "dfa_public_code.zip", code)
        files += [str(out_dir / "dfa.zip"), str(code)]
    z = zipfile.ZipFile(io.BytesIO(raw))
    for name in z.namelist():
        text = z.read(name).decode("utf-8-sig", errors="replace")
        lines = text.splitlines()
        if limit is not None and name.endswith(".csv"):
            lines = lines[: limit + 1]
        dest = out_dir / name
        dest.write_text("\n".join(lines) + "\n", encoding="utf-8")
        files.append(str(dest))
        if name.endswith(".csv"):
            rows += len(lines) - 1
    return {"files": files, "records": rows, "notes": "%d members of dfa.zip" % len(z.namelist())}
