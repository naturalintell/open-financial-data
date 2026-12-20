"""Fetch ia-interstate-commerce-commission-reports: Interstate Commerce Commission annual reports, decisions and railway statistics (Internet Archive OCR, 1887-1930s)

Internet Archive full text (the OCR file <identifier>_djvu.txt) for every item matching one advancedsearch query.
No keys are needed. archive.org asks clients to stay polite, so the shared helper throttles per host.

  query: title:("interstate commerce commission") AND title:(report OR reports OR decisions OR statistics OR valuation OR "annual report" OR "commission reports") AND mediatype:texts AND NOT title:("v." OR hearing OR hearings OR "u.s." OR labor OR "treatise" OR "bibliography") AND NOT collection:(us-supreme-court OR microfiche)

fetch(out_dir, limit=None)
  limit=N    -> N items spread evenly across the date-sorted result list (so the sample spans eras), each text capped at 2 MB
  limit=None -> every matching item's OCR text, plus index.jsonl with the search metadata (resumable: existing files skipped)
"""

from ofd.kit import archive_org

QUERY = 'title:("interstate commerce commission") AND title:(report OR reports OR decisions OR statistics OR valuation OR "annual report" OR "commission reports") AND mediatype:texts AND NOT title:("v." OR hearing OR hearings OR "u.s." OR labor OR "treatise" OR "bibliography") AND NOT collection:(us-supreme-court OR microfiche)'


def fetch(out_dir, limit=None):
    return archive_org.fetch_ocr_text(out_dir, limit, QUERY)
