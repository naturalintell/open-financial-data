"""Fetch patentsview: PatentsView disambiguated patent tables from the USPTO Open Data Portal (ODP) Bulk Data API.

PatentsView, now hosted by the USPTO on ODP, publishes disambiguated tables of US patents and pre-grant publications: inventors, assignees and locations with persistent IDs, CPC/USPC/WIPO classes, citations, examiner, government-interest statements, plus the sorted-roles beta and annualised CSVs. The long-text files (PVGPATTXT, PVPGPUBTXT) duplicate the full-text products and are excluded by default.

Products (ODP bulk-data product identifiers): PVGPATDIS, PVPGPUBDIS, PVSORTED, PVANNUAL.

API (verified live without a key: api.uspto.gov answers 401/403, so the request shape below follows the
official docs https://data.uspto.gov/apis/bulk-data/product and the MIT-licensed client pyUSPTO):
  GET https://api.uspto.gov/api/v1/datasets/products/{productIdentifier}?includeFiles=true&offset=&limit=
        header X-API-KEY  ->  bulkDataProductBag[0].productFileBag.fileDataBag[] with fileName, fileSize,
        fileDataFromDate, fileDataToDate, fileDownloadURI
  GET fileDownloadURI (same header) streams the file.

Needs USPTO_API_KEY in .env: ODP issues keys only to USPTO.gov accounts verified through ID.me.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: newest file of PVGPATDIS; the first ~N records of its first zip member are
                read from the head of the stream and saved as PVGPATDIS_head.<ext>
  limit=None -> every file of every product above, saved as-is under <product>/ (resumable: files that
                already exist are skipped)
"""

from ofd.kit import uspto

PRODUCTS = [
    "PVGPATDIS",
    "PVPGPUBDIS",
    "PVSORTED",
    "PVANNUAL",
]  # long text (PVGPATTXT, PVPGPUBTXT) intentionally left out: duplicates of the full-text bulk products
SAMPLE_PRODUCT = "PVGPATDIS"
RECORD_MARK = None
BYTES_PER_RECORD = 6000
KEY_HELP = (
    "Free key: sign in at https://data.uspto.gov with a USPTO.gov account, verify it with ID.me, "
    "then open Manage API Key (https://data.uspto.gov/apikey). Add USPTO_API_KEY=... to .env."
)


def fetch(out_dir, limit=None):
    return uspto.fetch(out_dir, limit, PRODUCTS, SAMPLE_PRODUCT, KEY_HELP, RECORD_MARK, BYTES_PER_RECORD)
