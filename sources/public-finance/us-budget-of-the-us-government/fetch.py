"""Fetch us-budget-of-the-us-government: the President's Budget (OMB) from the GovInfo BUDGET collection, FY1996-present.

Each fiscal year has ~9 packages: BUD (Budget of the US Government), APP (Appendix, agency-by-agency budget
authority), PER (Analytical Perspectives), MSR (Mid-Session Review), TAB (Historical Tables), DOD, FCS (federal credit
supplement: loan programmes and guarantees), BALANCES, OBJCLASS, CROSSCUT. Package ids are read from GovInfo's
per-year sitemaps (keyless), and the PDF of each is downloaded from /content/pkg/<id>/pdf/<id>.pdf.

fetch(out_dir, limit=None)
  limit=N    -> sample: the first N real PDFs from the newest years, only PDFs under 6 MB, whole
  limit=None -> every package of every year (resumable: existing files skipped); about 2 GB of PDF
"""

import re
from pathlib import Path

from ofd import http

INDEX = "https://www.govinfo.gov/sitemap/BUDGET_sitemap_index.xml"
SITEMAP = "https://www.govinfo.gov/sitemap/BUDGET_%s_sitemap.xml"
PDF = "https://www.govinfo.gov/content/pkg/%s/pdf/%s.pdf"


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    (out_dir / "pdf").mkdir(parents=True, exist_ok=True)
    years = sorted(set(re.findall(r"BUDGET_(\d{4})_sitemap", http.get_text(INDEX))), reverse=True)
    if not years:
        raise RuntimeError("no BUDGET sitemaps found (GovInfo changed?)")
    files, n = [], 0
    manifest = []
    for y in years:
        if limit is not None and n >= limit:
            break
        pkgs = re.findall(r"app/details/(BUDGET-\d{4}-[A-Z]+)", http.get_text(SITEMAP % y))
        for p in dict.fromkeys(pkgs):
            if limit is not None and n >= limit:
                break
            dest = out_dir / "pdf" / (p + ".pdf")
            if not dest.exists():
                try:
                    if limit is not None and (http.content_length(PDF % (p, p)) or 0) > 6_000_000:
                        continue  # sample mode takes whole small PDFs only: a truncated PDF cannot be text-extracted
                    http.download(PDF % (p, p), dest, resume=False, timeout=300)
                except http.FetchError:
                    continue
                if dest.read_bytes()[:5] != b"%PDF-":  # GovInfo serves an HTML stub for packages not yet published
                    dest.unlink()
                    continue
            files.append(str(dest))
            manifest.append(p)
            n += 1
    (out_dir / "packages.txt").write_text("\n".join(manifest) + "\n", encoding="utf-8")
    files.append(str(out_dir / "packages.txt"))
    return {"files": files, "records": n, "notes": "%d package PDFs; " % n}
