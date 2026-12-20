"""Fetch netherlands-officiele-bekendmakingen: the Dutch official publications (officielebekendmakingen.nl) through the
open SRU search service and the FRBR repository, no key.

  Search   https://repository.overheid.nl/sru?version=1.2&operation=searchRetrieve&x-connection=oep&maximumRecords=1000
           &startRecord=N&query=c.product-area==officielepublicaties AND w.publicatienaam==<series> AND dt.date>=A AND dt.date<B
  Content  <gzd:url> / <gzd:itemUrl manifestation="xml|html|pdf"> of each record, e.g.
           https://repository.overheid.nl/frbr/officielepublicaties/stcrt/2020/stcrt-2020-63248/1/xml/stcrt-2020-63248.xml

Series fetched (publicatienaam): Staatscourant (Government Gazette: regulations, subsidy schemes, authority decisions, notices),
Staatsblad (laws and royal decrees), Tractatenblad (treaties), Waterschapsblad (water board regulations and levies) and
Kamerstuk (parliamentary papers: bills, budget and Voorjaarsnota, reports, letters). Gemeenteblad (4.8M municipal notices,
mostly permit announcements) and Handelingen (plenary verbatim, see nl-tweede-kamer-verslagen) are not fetched.

Records that exist only as PDF (about 40 percent of Staatscourant, a third of Kamerstuk) are skipped: the XML or HTML manifestation
is the corpus text.

Output: obm/<series>/<year>/<identifier>.<xml|html>

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the N newest text records of each series (5 series)
  limit=None -> every month window from the newest back to 1995 for every series (resumable: existing files skipped)
"""

import datetime as dt
import re
from pathlib import Path

from ofd import http

SRU = "https://repository.overheid.nl/sru"
SERIES = ["Staatsblad", "Tractatenblad", "Staatscourant", "Kamerstuk", "Waterschapsblad"]
START_YEAR = 1995


def _months():
    today = dt.date.today()
    y, m = today.year, today.month
    while y >= START_YEAR:
        yield dt.date(y, m, 1), dt.date(y + (m == 12), (m % 12) + 1, 1)
        y, m = (y, m - 1) if m > 1 else (y - 1, 12)


def _records(series, first, last):
    start = 1
    q = "c.product-area==officielepublicaties AND w.publicatienaam==%s AND dt.date>=%s AND dt.date<%s" % (
        series,
        first.isoformat(),
        last.isoformat(),
    )
    while True:
        xml = http.get_text(
            SRU,
            params={
                "version": "1.2",
                "operation": "searchRetrieve",
                "x-connection": "oep",
                "maximumRecords": 1000,
                "startRecord": start,
                "query": q,
            },
            timeout=180,
        )
        recs = xml.split("<sru:record>")[1:]
        total = int((re.search(r"numberOfRecords>(\d+)", xml) or [0, 0])[1])
        for r in recs:
            ident = (re.search(r"<dcterms:identifier>([^<]*)", r) or [0, None])[1]
            items = dict((m, u) for m, u in re.findall(r'<gzd:itemUrl manifestation="(\w+)">([^<]*)', r))
            url = (re.search(r"<gzd:url>([^<]*)", r) or [0, None])[1]
            if url and url.endswith(".xml") and "/metadata" not in url:
                items.setdefault("xml", url)
            yield ident, items
        start += 1000
        if not recs or start > total:
            return


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    files, n, nbytes, skipped = [], 0, 0, 0
    for series in SERIES:
        got = 0
        for first, last in _months():
            if limit is not None and got >= limit:
                break
            for ident, items in _records(series, first, last):
                if limit is not None and got >= limit:
                    break
                kind = "xml" if "xml" in items else ("html" if "html" in items else None)
                if not kind or not ident:
                    skipped += 1
                    continue
                dest = out_dir / "obm" / series / str(first.year) / ("%s.%s" % (ident, kind))
                if not dest.exists():
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    http.download(items[kind], dest)
                got += 1
                n += 1
                nbytes += dest.stat().st_size
                if len(files) < 20:
                    files.append(str(dest))
    return {"files": files, "records": n, "notes": "%d text records, %.2f MB; %d PDF-only records skipped" % (n, nbytes / 1e6, skipped)}
