"""Fetch us-code-popular-names: OLRC Table of Acts Cited by Popular Name.

One HTML page lists every popular and statutory name of an Act of Congress (e.g. "Dodd-Frank Wall
Street Reform and Consumer Protection Act") with its Public Law number, Statutes at Large citation
and the U.S. Code section where the short title is classified. This is the name -> Public Law -> USC
bridge for the whole statute graph. A PDF edition is also published.

fetch(out_dir, limit=None)
  limit=N    -> sample: first N MB of the HTML page
  limit=None -> full page (about 8 MB) plus the PDF edition and the explanation page
"""

from pathlib import Path

from ofd import http

BASE = "https://uscode.house.gov/popularnames/"


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    dest = out_dir / "popularnames.html"
    cap = limit * 1_000_000 if limit else None
    if not dest.exists():
        http.download(BASE + "popularnames.html", dest, max_bytes=cap, timeout=300)
    files = [str(dest)]
    if not limit:
        for n in ("popularnames.pdf", "popularnamesexplanation.html"):
            d = out_dir / n
            if not d.exists():
                http.download(BASE + n, d, timeout=300)
            files.append(str(d))
    b = dest.read_bytes()
    n = b.count(b"popular-name-table-entry")
    return {"files": files, "records": n, "notes": "%d popular-name entries in %d bytes" % (n, len(b))}
