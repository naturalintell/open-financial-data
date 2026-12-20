"""Fetch archive-org-financial-manuals: Public-domain Moody's, Poor's and Manual of Statistics investment manuals (railroads, industrials, utilities, banks), one OCR text per volume.

Internet Archive full text (the OCR file <identifier>_djvu.txt) for every item matching one advancedsearch query.
No keys are needed. archive.org asks clients to stay polite, so the shared helper throttles per host.

  query: (title:("moody's manual") OR title:("manual of investments") OR title:("poor's manual") OR title:("manual of statistics") OR title:("manual of the railroads") OR title:("moody's analyses") OR title:("moody's steam railroads") OR title:("moody's industrial") OR title:("moody's public utilities") OR title:("moody's banks")) AND mediatype:texts AND NOT title:(elementary OR concise OR elementry OR malay OR malaya)

fetch(out_dir, limit=None)
  limit=N    -> N items spread evenly across the date-sorted result list (so the sample spans eras), each text capped at 2 MB
  limit=None -> every matching item's OCR text, plus index.jsonl with the search metadata (resumable: existing files skipped)
"""

from ofd.kit import archive_org

QUERY = '(title:("moody\'s manual") OR title:("manual of investments") OR title:("poor\'s manual") OR title:("manual of statistics") OR title:("manual of the railroads") OR title:("moody\'s analyses") OR title:("moody\'s steam railroads") OR title:("moody\'s industrial") OR title:("moody\'s public utilities") OR title:("moody\'s banks")) AND mediatype:texts AND NOT title:(elementary OR concise OR elementry OR malay OR malaya)'


def fetch(out_dir, limit=None):
    return archive_org.fetch_ocr_text(out_dir, limit, QUERY, even_sample=False, skip_status=(403, 404))
