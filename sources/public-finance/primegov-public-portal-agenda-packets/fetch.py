"""Fetch primegov-public-portal-agenda-packets: agendas, full agenda packets (staff reports, budgets, contracts, ordinances), minutes and
journals of cities that publish through CivicPlus PrimeGov public portals (https://<client>.primegov.com).

Keyless JSON API used by the portal itself (found by reading the portal's network calls):
  GET https://<client>.primegov.com/api/v2/PublicPortal/ListArchivedMeetings?year=YYYY   -> meetings with documentList[], videoUrl
  GET https://<client>.primegov.com/api/v2/PublicPortal/ListUpcomingMeetings
  GET https://<client>.primegov.com/Public/CompiledDocument?meetingTemplateId=<templateId>&compileOutputType=1   -> the PDF
  documentList items with compileOutputType 1 are PDFs (templateName: Agenda, Packet, Minutes, Summary Minutes, Journal ...); type 3 is the
  HTML rendition (~1 KB stub) and is skipped.

fetch(out_dir, limit=None)
  limit=N    -> sample: client 'cityofpaloalto', year 2023, first N PDF documents among Agenda/Packet/Minutes templates (PDFs over 3 MB skipped)
  limit=None -> every client in CLIENTS, every year from START_YEAR to now, all PDF documents; resumable per file
"""

import datetime as dt
import json
import sys
from pathlib import Path

from ofd import http

# Verified to answer keyless in Dec 2026; extend with any <name>.primegov.com whose ListArchivedMeetings returns JSON.
CLIENTS = ["cityofpaloalto", "sanmateo", "lacity"]
START_YEAR = 2015
KEEP = ("agenda", "packet", "minutes", "journal", "motions")
MAX_PDF = 150_000_000  # packets run up to ~100 MB; a cut-off PDF is unreadable, so anything larger is skipped, never kept truncated


def _meetings(client, year):
    r = http.get("https://%s.primegov.com/api/v2/PublicPortal/ListArchivedMeetings?year=%d" % (client, year), timeout=120)
    if not r.content.strip().startswith(b"["):
        return []
    return r.json()


def _docs(client, meetings):
    for m in meetings:
        for d in m.get("documentList") or []:
            if (
                d.get("compileOutputType") == 1
                and any(k in (d.get("templateName") or "").lower() for k in KEEP)
                and "cancel" not in (d.get("templateName") or "").lower()
            ):
                yield m, d


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    written, n = [], 0
    clients, years = (["cityofpaloalto"], [2023]) if limit is not None else (CLIENTS, range(dt.date.today().year, START_YEAR - 1, -1))
    for client in clients:
        cdir = out_dir / client
        cdir.mkdir(exist_ok=True)
        for y in years:
            meetings = _meetings(client, y)
            if not meetings:
                continue
            idx = cdir / ("meetings_%d.json" % y)
            idx.write_text(json.dumps(meetings), encoding="utf-8")
            written.append(str(idx))
            for m, d in _docs(client, meetings):
                dest = cdir / ("%d_m%s_t%s_%s.pdf" % (y, m["id"], d["templateId"], d["templateName"].lower().replace(" ", "-")))
                if not dest.exists():
                    try:
                        res = http.download(
                            "https://%s.primegov.com/Public/CompiledDocument" % client,
                            dest,
                            params={"meetingTemplateId": d["templateId"], "compileOutputType": 1},
                            max_bytes=3_000_000 if limit is not None else MAX_PDF,
                        )
                    except Exception as e:  # noqa: BLE001  one bad document must not abort a multi-day run
                        print("pdf failed", client, y, d["templateId"], repr(e)[:160], file=sys.stderr)
                        continue
                    if res.get("truncated"):  # sample mode: skip big packets; full mode: over MAX_PDF
                        Path(dest).unlink()
                        continue
                written.append(str(dest))
                n += 1
                if limit is not None and n >= limit:
                    return {"files": written, "records": n, "notes": "%d PDFs from %s %d" % (n, client, y)}
    return {"files": written, "records": n, "notes": "%d PDFs" % n}
