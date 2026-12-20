"""Fetch ia-railroad-annual-and-commission-reports: US and Canadian railroad company annual reports and state railroad commissioner reports (Internet Archive OCR, 1850s-1930s)

Internet Archive full text (the OCR file <identifier>_djvu.txt) for every item matching one advancedsearch query.
No keys are needed. archive.org asks clients to stay polite, so the shared helper throttles per host.

  query: (title:("annual report") AND title:(railroad OR railway) AND mediatype:texts AND date:[1850-01-01 TO 1935-12-31]) OR (title:("railroad commissioners" OR "railway commissioners" OR "railroad commission" OR "railroad and warehouse commission") AND mediatype:texts AND NOT title:("v." OR hearing OR hearings))

fetch(out_dir, limit=None)
  limit=N    -> N items spread evenly across the date-sorted result list (so the sample spans eras), each text capped at 2 MB
  limit=None -> every matching item's OCR text, plus index.jsonl with the search metadata (resumable: existing files skipped)
"""

from ofd.kit import archive_org

QUERY = '(title:("annual report") AND title:(railroad OR railway) AND mediatype:texts AND date:[1850-01-01 TO 1935-12-31]) OR (title:("railroad commissioners" OR "railway commissioners" OR "railroad commission" OR "railroad and warehouse commission") AND mediatype:texts AND NOT title:("v." OR hearing OR hearings))'


def fetch(out_dir, limit=None):
    return archive_org.fetch_ocr_text(out_dir, limit, QUERY)
