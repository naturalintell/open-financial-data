"""Fetch legistar-event-agendas-and-minutes: the agenda and minutes PDFs of every council, committee and board meeting
of US cities and counties on Granicus Legistar, through the keyless Legistar Web API.

  GET https://webapi.legistar.com/v1/<client>/events?$filter=EventDate ge datetime'YYYY-01-01' and EventDate lt datetime'YYYY+1-01-01'
      -> one row per meeting: EventBodyName, EventDate, EventAgendaFile, EventMinutesFile (PDF on legistar2.granicus.com), EventVideoPath, EventInSiteURL
  <client> is the subdomain of <client>.legistar.com. Clients that need a token return an empty body or 'Access Denied' and are skipped.
Matters (legislation records) and their attachment PDFs are NOT fetched here: that is legistar-municipal-legislation.

fetch(out_dir, limit=None)
  limit=N    -> sample: client 'seattle', newest year with minutes files; the first N meetings that have minutes, agenda + minutes PDFs
  limit=None -> every client in CLIENTS, every year from START_YEAR to now: events JSON per client-year and all agenda/minutes PDFs (resumable)
PDF to text afterwards: pdftotext -layout (poppler, GPL, separate binary).
"""

import datetime as dt
import json
import sys
from pathlib import Path

from ofd import http

API = "https://webapi.legistar.com/v1/%s/events"
# Answered keyless in Dec 2026. Full list: every <name>.legistar.com whose /bodies answers (about 120 hosts appear in Common Crawl CC-MAIN-2026-47).
# (boston, sanjose, nashville, stpaul, longbeach, fresno, milwaukee, pittsburgh were added after a 2023 events probe showed keyless access and agenda PDF links.)
CLIENTS = [
    "seattle",
    "oakland",
    "kingcounty",
    "columbus",
    "denver",
    "a2gov",
    "alexandria",
    "baltimore",
    "bellevue",
    "broward",
    "carrboro",
    "alameda",
    "lacounty",
    "phoenix",
    "boston",
    "sanjose",
    "nashville",
    "stpaul",
    "longbeach",
    "fresno",
    "milwaukee",
    "pittsburgh",
]
START_YEAR = 2005
MAX_PDF = 20_000_000


def _events(client, y):
    flt = "EventDate ge datetime'%d-01-01' and EventDate lt datetime'%d-01-01'" % (y, y + 1)
    url = API % client + "?%24filter=" + flt.replace(" ", "+").replace("'", "%27")
    r = http.get(url, timeout=120)
    if not r.content.strip().startswith(b"["):
        return None
    return r.json()


def _pdf(url, dest):
    if dest.exists():
        return True
    try:
        http.download(url, dest, max_bytes=MAX_PDF)
        return True
    except Exception as e:  # noqa: BLE001
        print("pdf failed", url, repr(e)[:160], file=sys.stderr)
        return False


def _do_year(client, y, jdir, pdir, cap=None):
    ev = _events(client, y)
    if ev is None:
        return None, 0
    if cap:
        ev = [e for e in ev if e.get("EventMinutesFile")][:cap]
    n = failed = 0
    for e in ev:
        for key, tag in (("EventAgendaFile", "A"), ("EventMinutesFile", "M")):
            if e.get(key):
                if _pdf(e[key], pdir / ("%s_%d_%s_%s.pdf" % (client, y, e["EventId"], tag))):
                    n += 1
                else:
                    failed += 1
    # The events JSON is the "year done" marker: written last, and only when every PDF arrived, so a rerun retries a broken year.
    if not failed or cap:
        (jdir / ("%s_%d.json" % (client, y))).write_text(json.dumps(ev), encoding="utf-8")
    return len(ev), n


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    jdir, pdir = out_dir / "events", out_dir / "pdf"
    jdir.mkdir(parents=True, exist_ok=True)
    pdir.mkdir(parents=True, exist_ok=True)
    this = dt.date.today().year
    if limit is not None:
        for y in range(this, 2015, -1):
            probe = _events("seattle", y) or []
            if any(e.get("EventMinutesFile") for e in probe):
                ne, npdf = _do_year("seattle", y, jdir, pdir, cap=limit)
                return {
                    "files": [str(p) for p in sorted(out_dir.rglob("*")) if p.is_file()],
                    "records": npdf,
                    "notes": "seattle %d: %d meetings, %d PDFs" % (y, ne, npdf),
                }
        raise RuntimeError("no Seattle year with minutes found")
    notes, total = [], 0
    for client in CLIENTS:
        for y in range(this, START_YEAR - 1, -1):
            if (jdir / ("%s_%d.json" % (client, y))).exists() and y != this:
                continue
            ne, npdf = _do_year(client, y, jdir, pdir)
            if ne is None:
                notes.append("%s: no keyless access" % client)
                break
            total += npdf
    return {"files": [], "records": total, "notes": "; ".join(notes)}
