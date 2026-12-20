"""Fetch eiopa-pension-plans-products: EIOPA database of pension plans and products in the EEA (IORP II, Solvency II, UCITS, PEPP...).

register.eiopa.europa.eu serves an ASP.NET/SharePoint form with no static file; its "Export" link returns the whole result set as CSV.
This fetcher does what a browser does without JavaScript (the technique used by eiopa-registers): GET the page, POST the Search
button with no filters, then POST the Export link with the hidden VIEWSTATE fields from the search response.
One CSV for the current set and one for the historical set (plans and products with PPP code, name, provider, country, EU law).

fetch(out_dir, limit=None)
  limit is ignored: two exports (Current, Historical), each a single CSV.
"""

import html
import re
from pathlib import Path

from ofd import http

URL = "https://register.eiopa.europa.eu/registers/database-of-pension-plans-and-products-in-the-eea"


def _form(page):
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
        if k.endswith("$ddlCountry"):
            return k[: -len("ddlCountry")]
    raise RuntimeError("EIOPA register form layout changed: no ddlCountry field")


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, rows = [], 0
    for label in ("Current", "Historical"):
        dest = out_dir / ("pension_plans_products_%s.csv" % label.lower())
        if not dest.exists():
            page = http.get(URL).text
            f = _form(page)
            p = _prefix(f)
            f[p + "rbtnSetOfData"] = label
            f["__EVENTTARGET"] = p + "btnSearch"
            f[p + "btnSearch"] = "Search"
            result = http.request(URL, data=f, method="POST").text
            f2 = _form(result)
            f2[p + "rbtnSetOfData"] = label
            f2["__EVENTTARGET"] = p + "lkbtnExport"
            resp = http.request(URL, data=f2, method="POST")
            head = resp.content[:300]
            if b";" not in head or b"<html" in head.lower():
                raise RuntimeError("EIOPA PPP export did not return CSV (content-type %s)" % resp.headers.get("content-type"))
            dest.write_bytes(resp.content)
        rows += max(dest.read_bytes().count(b"\n") - 1, 0)
        files.append(str(dest))
    return {"files": files, "records": rows, "notes": "export lines minus header"}
