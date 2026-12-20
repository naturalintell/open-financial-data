"""Fetch uk-electoral-commission-donations: every donation to UK political parties, MPs and other regulated donees.

One keyless CSV export from the Electoral Commission's PEF search (the export ignores start/rows and returns the whole
register, ~95k rows, ~23 MB). Columns include donor name, donor status (individual/company/trade union...), company
registration number (joins to Companies House), postcode, value, nature of donation and regulated entity.

fetch(out_dir, limit=None)
  limit=N    -> the same export restricted to donations received in the last 21 days (the unrestricted export takes
                minutes to build and the host times out on it), cut after about N rows, always on a row boundary
  limit=None -> the whole register in one download
"""

import datetime
import shutil
import subprocess
from pathlib import Path

from ofd import http

URL = "https://search.electoralcommission.org.uk/api/csv/Donations"
PARAMS = [
    ("start", 0),
    ("rows", 100000),
    ("query", ""),
    ("sort", "AcceptedDate"),
    ("order", "desc"),
    ("et", "pp"),
    ("et", "ppm"),
    ("et", "tp"),
    ("et", "perpar"),
    ("et", "rd"),
    ("date", "Received"),
    ("from", ""),
    ("to", ""),
    ("rptPd", ""),
    ("prePoll", "false"),
    ("postPoll", "true"),
    ("register", "gb"),
    ("register", "ni"),
    ("register", "none"),
]
BYTES_PER_ROW = 260


def _curl(url, dest, max_bytes=None):
    """Fallback for hosts that insist on TLS 1.3 when the local Python is linked to an old LibreSSL (macOS system Python)."""
    if not shutil.which("curl"):
        raise http.FetchError("TLS 1.3 required and curl not available", None, url)
    cmd = ["curl", "-sS", "--fail", "-L", "-A", http.user_agent(url), url]
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE)
    data = proc.stdout.read(max_bytes) if max_bytes else proc.stdout.read()
    if max_bytes:
        proc.kill()
    proc.wait()
    if not max_bytes and proc.returncode != 0:
        raise http.FetchError("curl failed with %s" % proc.returncode, None, url)
    return data


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    import urllib.parse

    params = list(PARAMS)
    if limit is not None:
        today = datetime.date.today()
        window = {"from": (today - datetime.timedelta(days=21)).strftime("%d/%m/%Y"), "to": today.strftime("%d/%m/%Y")}
        params = [(k, window.get(k, v)) for k, v in params]
    url = URL + "?" + urllib.parse.urlencode(params)
    dest = out_dir / "donations.csv"
    cap = None if limit is None else max(20_000, limit * BYTES_PER_ROW)
    try:
        if cap is None:
            http.download(url, dest, timeout=300)
            raw = dest.read_bytes()
        else:
            resp = http.get(url, max_bytes=cap, timeout=300)
            raw = resp.content
    except http.FetchError:
        raw = _curl(url, dest, cap)
    if cap is not None and len(raw) >= cap and b"\n" in raw:
        raw = raw[: raw.rfind(b"\n") + 1]
    dest.write_bytes(raw)
    rows = max(0, raw.count(b"\n") - 1)
    return {"files": [str(dest)], "records": rows, "notes": "%d donation rows (header excluded, approximate for quoted newlines)" % rows}
