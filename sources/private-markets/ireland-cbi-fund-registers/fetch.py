"""Fetch ireland-cbi-fund-registers: Central Bank of Ireland registers of Alternative Investment Funds,
AIF Managers and UCITS (the funds/managers domiciled in Ireland, Europe's largest AIF hub).

registers.centralbank.ie/DownloadsPage.aspx is an ASP.NET WebForms page: each register is a link that fires
__doPostBack('<control id>',''), and the response is the register as a PDF (Content-Disposition attachment).
The fetcher GETs the page, reads every link's postback target and title, then POSTs the hidden form fields
(__VIEWSTATE etc.) back with __EVENTTARGET set. No cookies or login are needed (verified).

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the first N AIF / AIFM / UCITS registers on the page
  limit=None -> every fund-related register (AIF companies, CCFs, ILPs, AIFMs incl. branches, UCITS), as PDFs
Re-run weekly/monthly: titles carry an 'as at <date>' stamp and the PDFs are overwritten per run date.
"""

import html as _html
import re
from pathlib import Path

from ofd import http

PAGE = "https://registers.centralbank.ie/DownloadsPage.aspx"
KEEP = re.compile(r"Alternative Investment|AIF|UCITS|Investment Limited Partnership|Common Contractual|Designated Investment", re.I)
SKIP = re.compile(r"^\s*(&#43;|\+)\s", re.I)


def _slug(text):
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:90]


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    page = http.get_text(PAGE)
    hidden = {}
    for m in re.finditer(r'<input[^>]*type="hidden"[^>]*>', page):
        n = re.search(r'name="([^"]*)"', m.group(0))
        v = re.search(r'value="([^"]*)"', m.group(0))
        if n:
            hidden[n.group(1)] = _html.unescape(v.group(1)) if v else ""
    targets = []
    for m in re.finditer(r"<a\s[^>]*href=\"javascript:__doPostBack\((?:'|&#39;)([^'&]+)(?:'|&#39;)[^>]*>(.*?)</a>", page, re.S):
        title = _html.unescape(re.sub(r"<[^>]+>", "", m.group(2))).strip()
        if title and KEEP.search(title) and not SKIP.match(title):
            targets.append((m.group(1), title))
    if limit is not None:
        targets = targets[:limit]
    files = []
    for target, title in targets:
        form = dict(hidden)
        form.update({"__EVENTTARGET": target, "__EVENTARGUMENT": ""})
        r = http.request(PAGE, data=form, method="POST", timeout=180)
        if not r.content.startswith(b"%PDF"):
            continue  # a postback that returned the page again, not a register file
        dest = out_dir / (_slug(title) + ".pdf")
        dest.write_bytes(r.content)
        files.append(str(dest))
    return {"files": files, "records": len(files), "notes": "%d register PDFs of %d fund-related links" % (len(files), len(targets))}
