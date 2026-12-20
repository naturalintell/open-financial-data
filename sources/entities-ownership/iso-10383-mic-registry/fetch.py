"""Fetch iso-10383-mic-registry: the ISO 10383 Market Identifier Code (MIC) registry, published
by the ISO 10383 Registration Authority (SWIFT) on iso20022.org.

One CSV (~590 KB, ~2,900 rows): every trading venue, SI, APA, CCP, and market segment with MIC,
operating MIC, legal entity name, LEI, market category, country, city, status and dates.
fetch(out_dir, limit=None): the file is small, both modes download it whole; sample mode trims to
the first `limit` rows.
"""

from pathlib import Path

from ofd import http

URL = "https://www.iso20022.org/sites/default/files/ISO10383_MIC/ISO10383_MIC.csv"


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    raw = http.get(URL).content
    text = raw.decode("utf-8-sig", "replace")
    if not text.startswith('"MIC"'):
        raise http.FetchError("unexpected MIC file header", None, URL)
    lines = text.splitlines()
    n = len(lines) - 1
    if limit is not None:
        lines = lines[: limit + 1]
    dest = out_dir / "ISO10383_MIC.csv"
    dest.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return {"files": [str(dest)], "records": n, "notes": "full registry has %d rows" % n}
