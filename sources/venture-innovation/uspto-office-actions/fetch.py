"""Fetch uspto-office-actions: patent Office Action full text and research datasets from the USPTO Open Data Portal (ODP) Bulk Data API.

Full text of public USPTO Office Actions (rejections, objections, examiner reasoning) bundled as weekly JSON zips from 2020 (OACT), plus the 2017 Office Action Research Dataset (PTOFFACT, 4.4 million actions mailed 2008-2017 with grounds of rejection). This is the examiner-side counterpart to the patent text itself.

Products (ODP bulk-data product identifiers): OACT, PTOFFACT.

API (verified live without a key: api.uspto.gov answers 401/403, so the request shape below follows the
official docs https://data.uspto.gov/apis/bulk-data/product and the MIT-licensed client pyUSPTO):
  GET https://api.uspto.gov/api/v1/datasets/products/{productIdentifier}?includeFiles=true&offset=&limit=
        header X-API-KEY  ->  bulkDataProductBag[0].productFileBag.fileDataBag[] with fileName, fileSize,
        fileDataFromDate, fileDataToDate, fileDownloadURI
  GET fileDownloadURI (same header) streams the file.

Needs USPTO_API_KEY in .env: ODP issues keys only to USPTO.gov accounts verified through ID.me.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: newest file of OACT; the first ~N records of its first zip member are
                read from the head of the stream and saved as OACT_head.<ext>
  limit=None -> every file of every product above, saved as-is under <product>/ (resumable: files that
                already exist are skipped)
"""

from ofd.kit import uspto

PRODUCTS = ["OACT", "PTOFFACT"]
SAMPLE_PRODUCT = "OACT"
RECORD_MARK = None
BYTES_PER_RECORD = 6000
KEY_HELP = (
    "Free key: sign in at https://data.uspto.gov with a USPTO.gov account, verify it with ID.me, "
    "then open Manage API Key (https://data.uspto.gov/apikey). Add USPTO_API_KEY=... to .env."
)


def fetch(out_dir, limit=None):
    return uspto.fetch(out_dir, limit, PRODUCTS, SAMPLE_PRODUCT, KEY_HELP, RECORD_MARK, BYTES_PER_RECORD)
