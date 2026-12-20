"""Fetch sec-18k-sovereign-filings: Form 18-K annual reports of foreign governments and their agencies on EDGAR.

Sovereigns and sub-sovereigns that sell debt in the US (Mexico, Israel, Chile, Colombia, Korea Development Bank,
Province of Ontario, Italy, Japan Finance Corp ...) file Form 18-K annually and amendments (18-K/A), with exhibits that
hold the country's public finance, external debt, balance of payments and debt-service tables. Their offerings appear
as 424B prospectuses and FWPs under the same CIKs.

The quarterly full-index form.idx lists every filing; rows whose form type starts with 18-K are kept in
index/18k-<yyyy>Q<q>.tsv, and each complete submission text file is saved to filings/<cik>_<accession>.txt.

fetch(out_dir, limit=None)
  limit=N    -> sample: the newest quarter that has 18-K rows, first N filings
  limit=None -> every quarter since 1993 Q1, every 18-K / 18-K/A filing (resumable: existing files skipped)

Needs OFD_CONTACT in .env (sec.gov requires a contact email in the User-Agent; the http helper adds it).
"""

from pathlib import Path

from ofd import http
from ofd.kit import edgar

IDX = "https://www.sec.gov/Archives/edgar/full-index/%d/QTR%d/form.idx"


def _rows(text):
    for line in text.splitlines():
        if line.startswith("18-K"):
            ftype = line[:12].strip()
            rest = line[12:]
            parts = rest.rsplit(None, 3)  # company name, cik, date, file name
            if len(parts) == 4:
                yield ftype, parts[0].strip(), parts[1], parts[2], parts[3]


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    (out_dir / "index").mkdir(parents=True, exist_ok=True)
    (out_dir / "filings").mkdir(parents=True, exist_ok=True)
    files, n = [], 0
    for y, q in edgar.quarters_newest_first((1993, 1)):
        idx = out_dir / "index" / ("18k-%dQ%d.tsv" % (y, q))
        if idx.exists():
            rows = [tuple(l.split("\t")) for l in idx.read_text(encoding="utf-8").splitlines() if l]
        else:
            try:
                text = http.get_text(IDX % (y, q), timeout=300)
            except http.FetchError:
                continue
            rows = list(_rows(text))
            idx.write_text("\n".join("\t".join(r) for r in rows) + ("\n" if rows else ""), encoding="utf-8")
        if not rows:
            continue
        files.append(str(idx))
        for ftype, name, cik, date, path in rows:
            if limit is not None and n >= limit:
                return {"files": files, "records": n, "notes": "sample from %dQ%d" % (y, q)}
            dest = out_dir / "filings" / ("%s_%s.txt" % (cik, Path(path).stem))
            if not dest.exists():
                http.download("https://www.sec.gov/Archives/" + path, dest, resume=False, timeout=300)
            files.append(str(dest))
            n += 1
        if limit is not None and n >= limit:
            break
    return {"files": files, "records": n, "notes": "18-K family filings downloaded"}
