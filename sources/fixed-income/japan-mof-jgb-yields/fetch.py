"""Fetch japan-mof-jgb-yields: Japan Ministry of Finance JGB benchmark interest rates (par yields, 1Y-40Y).

  historical/jgbcme_all.csv  daily par yields 1974-09-24 to the previous month end (about 1.2 MB)
  jgbcme.csv                 current-month daily yields
Both are keyless CSV on www.mof.go.jp. The header rows are English ("Interest Rate", "Date,1Y,2Y,...").

fetch(out_dir, limit=None)
  limit is ignored for the file choice (two small files); with limit=N the history file is cut after N lines.
  limit=None -> both files in full.
"""

from pathlib import Path

from ofd import http

BASE = "https://www.mof.go.jp/english/policy/jgbs/reference/interest_rate/"
FILES = {"jgbcme_all.csv": "historical/jgbcme_all.csv", "jgbcme_current_month.csv": "jgbcme.csv"}


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, rows = [], 0
    for name, path in FILES.items():
        resp = http.get(BASE + path)
        text = resp.content.decode("utf-8-sig", errors="replace") if b"Date" in resp.content[:400] else None
        if text is None:
            text = resp.content.decode("cp932", errors="replace")
        if "Date,1Y" not in text:
            raise http.FetchError("unexpected content at %s" % (BASE + path), resp.status, BASE + path)
        lines = text.splitlines()
        if limit is not None and name == "jgbcme_all.csv":
            lines = lines[: limit + 2]
        dest = out_dir / name
        dest.write_text("\n".join(lines) + "\n", encoding="utf-8")
        files.append(str(dest))
        rows += max(0, len(lines) - 2)
    return {"files": files, "records": rows, "notes": "daily par yield rows"}
