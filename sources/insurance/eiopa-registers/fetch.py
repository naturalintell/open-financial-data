"""Fetch eiopa-registers: EIOPA Register of Insurance Undertakings (CSV export of the public search).

register.eiopa.europa.eu serves an ASP.NET/SharePoint form. There is no static file, but the form has an
"Export" link that returns the whole result set as CSV. This fetcher does what a browser does without
JavaScript: GET the page, POST the Search button with the activity filter, then POST the Export link
using the hidden VIEWSTATE fields from the search response.

Columns: name, NCA, home country, identification code, LEI, official name, cross-border status (domestic,
EEA FPS, EEA branch...), host country, local name, registration and operation dates, address, website.
One row per undertaking per host-country relationship. Updated weekly (Fridays).

fetch(out_dir, limit=None)
  limit=N    -> sample mode: only the active undertakings export (the first of two states)
  limit=None -> active and non-active undertakings
"""

import html
import re
from pathlib import Path

from ofd import http

URL = "https://register.eiopa.europa.eu/registers/register-of-insurance-undertakings"
STATES = [("active", "1"), ("non_active", "0")]


def _form(page):
    """All hidden inputs, text inputs and the selected value of each select, as a dict."""
    fields = {}
    for m in re.finditer(r"<input[^>]*>", page):
        tag = m.group(0)
        name = re.search(r'name="([^"]*)"', tag)
        kind = re.search(r'type="([^"]*)"', tag)
        val = re.search(r'value="([^"]*)"', tag)
        if name and kind and kind.group(1) in ("hidden", "text"):
            fields[name.group(1)] = html.unescape(val.group(1)) if val else ""
    for m in re.finditer(r'<select name="([^"]*)"[^>]*>(.*?)</select>', page, re.S):
        opt = re.search(r'<option selected="selected" value="([^"]*)"', m.group(2)) or re.search(r'<option[^>]*value="([^"]*)"', m.group(2))
        fields[m.group(1)] = html.unescape(opt.group(1)) if opt else ""
    return fields


def _prefix(fields):
    for k in fields:
        if k.endswith("$ddlActivity"):
            return k[: -len("ddlActivity")]
    raise RuntimeError("EIOPA register form layout changed: no ddlActivity field")


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, rows = [], 0
    for label, code in STATES if limit is None else STATES[:1]:
        dest = out_dir / ("insurance_undertakings_%s.csv" % label)
        if not dest.exists():
            page = http.get(URL, timeout=300).text
            f = _form(page)
            p = _prefix(f)
            f[p + "ddlActivity"] = code
            f["__EVENTTARGET"] = p + "btnSearch"
            f[p + "btnSearch"] = "Search"
            result = http.request(URL, data=f, method="POST", timeout=300).text
            f2 = _form(result)
            f2["__EVENTTARGET"] = p + "lkbtnExport"
            resp = http.request(URL, data=f2, method="POST", timeout=300)
            if b'"International Name"' not in resp.content[:200]:
                raise RuntimeError("EIOPA register export did not return CSV (content-type %s)" % resp.headers.get("content-type"))
            dest.write_bytes(resp.content)
        rows += max(dest.read_bytes().count(b"\n") - 1, 0)
        files.append(str(dest))
    return {"files": files, "records": rows, "notes": "export lines minus header (a quoted field may contain a newline)"}
