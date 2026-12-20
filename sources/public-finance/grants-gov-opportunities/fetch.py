"""Fetch grants-gov-opportunities: the Grants.gov XML database extract (every federal grant opportunity).

https://www.grants.gov/xml-extract lists the last seven daily extracts, each a zip of one XML file that
holds the *whole* opportunity database (forecasted, posted, closed and archived opportunities, with
synopsis text, eligibility, CFDA/Assistance Listing numbers, award ceiling/floor and dates). The page is
parsed for the newest link; older days are redundant, so only the newest is fetched.

  limit=N    -> sample mode: the first N MB of the XML member, read through HTTP Range from the zip
  limit=None -> the newest extract zip, downloaded whole (about 80 MB, 320 MB unzipped)
"""

import re
from pathlib import Path

from ofd import http

PAGE = "https://www.grants.gov/xml-extract"
LINK = re.compile(r"https://prod-grants-gov-chatbot\.s3\.amazonaws\.com/extracts/(GrantsDBExtract\d{8}v\d+\.zip)")


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    names = sorted(set(LINK.findall(http.get_text(PAGE))))
    if not names:
        raise http.FetchError("no extract links on %s (layout changed?)" % PAGE, None, PAGE)
    name = names[-1]
    url = "https://prod-grants-gov-chatbot.s3.amazonaws.com/extracts/" + name
    if limit is None:
        dest = out_dir / name
        if not dest.exists():
            http.download(url, dest)
        return {"files": [str(dest)], "records": 0, "notes": "full extract %s" % name}
    z = http.open_remote_zip(url)
    member = z.infolist()[0]
    dest = out_dir / member.filename
    with z.open(member) as src:
        data = src.read(limit * 1024 * 1024)
    cut = data.rfind(b"</OpportunitySynopsisDetail_1_0>")
    data = data[: cut + len(b"</OpportunitySynopsisDetail_1_0>")] + b"\n</Grants>\n"
    dest.write_bytes(data)
    n = data.count(b"<OpportunitySynopsisDetail_1_0>") + data.count(b"<OpportunityForecastDetail_1_0>")
    return {
        "files": [str(dest)],
        "records": n,
        "notes": "first %d MB of %s (%d bytes uncompressed in full)" % (limit, name, member.file_size),
    }
