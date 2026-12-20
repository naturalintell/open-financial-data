"""Fetch uk-local-authority-finance-outturn: England local authority revenue and financing statistics (MHCLG).

The GOV.UK collection "Local authority revenue expenditure and financing" (about 85 statistical releases) attaches the
revenue outturn and budget returns of every English council (RO, RA, RS forms: service expenditure and income by
service line, reserves, council tax requirement, financing), as CSV, XLSX and ODS. GOV.UK's Content API (keyless)
lists each release's attachments:
  https://www.gov.uk/api/content/government/collections/local-authority-revenue-expenditure-and-financing
  https://www.gov.uk/api/content<release base_path>   -> details.attachments[].url (assets.publishing.service.gov.uk)
The multi-year "Revenue Outturn time series data" CSV (24 MB, every authority and service line over all years) is the
main machine-readable file; the rest are per-release spreadsheets, kept raw.

  limit=N    -> sample mode: the first N data attachments (CSV first, then spreadsheets), first 1 MB of CSVs, whole
                files for spreadsheets up to 3 MB
  limit=None -> every csv/xlsx/xls/ods/zip attachment of every release in the collection, resumable
"""

from pathlib import Path

from ofd import http

API = "https://www.gov.uk/api/content"
COLLECTION = "/government/collections/local-authority-revenue-expenditure-and-financing"
EXTS = ("csv", "xlsx", "xls", "ods", "zip")


def _attachments(limit_docs=None):
    docs = http.get_json(API + COLLECTION)["links"]["documents"]
    out = []
    for d in docs[:limit_docs]:
        try:
            page = http.get_json(API + d["base_path"])
        except http.FetchError:
            continue
        for a in page.get("details", {}).get("attachments", []):
            url = a.get("url", "")
            if url.rsplit(".", 1)[-1].lower() in EXTS and url.startswith("http"):
                out.append((url, a.get("file_size") or 0))
    out.sort(key=lambda t: (not t[0].lower().endswith(".csv"), t[1]))  # CSVs first
    return out


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    items = _attachments(limit_docs=12 if limit is not None else None)
    if not items:
        raise http.FetchError("no attachments found in collection", None, API + COLLECTION)
    if limit is not None:
        # sample: the real time-series CSV plus the smallest spreadsheets
        csvs = [i for i in items if i[0].lower().endswith(".csv")]
        small = [i for i in items if not i[0].lower().endswith(".csv") and 0 < i[1] <= 3_000_000]
        items = (csvs + small)[:limit]
    files = []
    for url, size in items:
        dest = out_dir / url.rsplit("/", 2)[-2][:8] / url.rsplit("/", 1)[1]
        if limit is not None or not dest.exists():
            cap = (1 << 20) if (limit is not None and url.lower().endswith(".csv")) else None
            info = http.download(url, dest, max_bytes=cap, resume=False)
            if info["truncated"]:
                b = dest.read_bytes()
                dest.write_bytes(b[: b.rfind(b"\n") + 1])
        files.append(str(dest))
    rows = sum(Path(f).read_bytes().count(b"\n") for f in files if f.endswith(".csv")) if limit is not None else 0
    return {"files": files, "records": rows, "notes": "%d attachments" % len(files)}
