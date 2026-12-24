"""Fetch archive-org-us-treasury-and-regulator-annual-reports: US Comptroller of the Currency, Treasury Secretary, Federal Reserve, FDIC and SEC annual reports at the Internet Archive, one OCR text per volume.

Internet Archive full text (the OCR file <identifier>_djvu.txt) for every item matching one advancedsearch query.
No keys are needed. archive.org asks clients to stay polite, so the shared helper throttles per host.

  query: (title:("annual report of the comptroller of the currency") OR title:("report of the secretary of the treasury on the state of the finances") OR title:("annual report of the secretary of the treasury") OR title:("annual report of the federal reserve board") OR title:("annual report of the federal deposit insurance corporation") OR title:("annual report of the securities and exchange commission") OR title:("report of the comptroller of the currency")) AND mediatype:texts

fetch(out_dir, limit=None)
  limit=N    -> N items spread evenly across the date-sorted result list (so the sample spans eras), each text capped at 2 MB
  limit=None -> every matching item's OCR text, plus index.jsonl with the search metadata (resumable: existing files skipped)
"""

from ofd.kit import archive_org

QUERY = '(title:("annual report of the comptroller of the currency") OR title:("report of the secretary of the treasury on the state of the finances") OR title:("annual report of the secretary of the treasury") OR title:("annual report of the federal reserve board") OR title:("annual report of the federal deposit insurance corporation") OR title:("annual report of the securities and exchange commission") OR title:("report of the comptroller of the currency")) AND mediatype:texts AND NOT title:("puerto rico")'


def fetch(out_dir, limit=None):
    return archive_org.fetch_ocr_text(out_dir, limit, QUERY, even_sample=False, skip_status=(401, 403, 404))  # 401: lending-library item
