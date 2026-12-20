# Adding a source

A source is one dataset from one publisher, described well enough that a stranger can decide whether to use it and fetch it with one command. This page covers the whole job: the fetcher, the record and the checks.

## Step by step

1. **Confirm it exists and is live.** Open the real pages and endpoints. Do not work from memory: URLs move, programmes close, APIs get versioned.
2. **Look for prior art.** Search the publisher's developer pages, GitHub and PyPI for an official bulk file, an official API or a maintained client. Prefer, in this order: official bulk files, official API, a route a maintained client documents, your own crawl. Record what you found in `prior_art`. Read licences: learn endpoints from anything, but do not copy code from GPL, AGPL or unlicensed projects.
3. **Check it is not here already.** `./ofd search` with the publisher's name, the dataset's name and the site's domain. If it exists under any id, improve that record instead.
4. **Scaffold.** `./ofd new <id> --vertical <vertical>`. Ids are lowercase kebab-case with the publisher first: `fdic-failed-banks`, `uk-companies-house-bulk`.
5. **Write `fetch.py`** (contract below).
6. **Test.** `./ofd test <id>`, then open the files in `.samples/<id>/` and check they hold real records, not an error page, a login wall or an empty shell.
7. **Fill in `source.json`** from what you measured (fields below).
8. **Build and check.** `./ofd build && ./ofd check`.

Good examples to read first: [`fdic-bankfind-institutions`](../sources/banking/fdic-bankfind-institutions) (a paged API), [`federal-register`](../sources/regulation/federal-register) (bulk files plus an API, resumable by date) and [`sec-form-d-data-sets`](../sources/private-markets/sec-form-d-data-sets) (one member of a remote zip read through HTTP Range).

## The fetcher

```python
"""Fetch <id>: one line on what this downloads and from where."""

from pathlib import Path

from ofd import http


def fetch(out_dir, limit=None):
    """limit=N: a sample, about N records or files. limit=None: the full dataset."""
    out_dir = Path(out_dir)
    ...
    return {"files": [...], "records": n, "notes": "..."}
```

- **One code path.** Sample mode makes the same requests and does the same parsing as the full run, just fewer of them. No separate toy sampler.
- **The full run is real.** Correct pagination, iteration over dates or partitions, and resumable when the dataset is large (skip files that already exist).
- **Use `ofd.http`.** `http.get_json`, `http.get_text`, `http.get(url, max_bytes=N)`, `http.download(url, dest, max_bytes=N)`, `http.content_length(url)` and `http.open_remote_zip(url)` (reads one member of a huge zip through Range requests). They space requests per host, retry with backoff and send the project's User-Agent. `http.Session()` gives the same calls with a cookie jar. If a publisher documents a rate limit, declare it: `http.set_min_interval("example.org", 1.0)`.
- **Use the kit when the platform is a common one.** `ofd.kit` has helpers for EDGAR indexes, Hugging Face datasets, Socrata and CKAN portals, archive.org and others. Three fetchers with the same helper means the helper belongs there.
- **Samples stay small.** Use `max_bytes` or `open_remote_zip`; never download gigabytes to take a sample. Aim for under 20 MB and two minutes.
- **Write raw data** as the publisher serves it: their files, JSON lines, CSV, XML. Parsing is for whoever uses the data.
- **Standard library only.** If a format needs a third-party parser, save the raw file and say so in `fetch.full_fetch_notes`.

Run it with `./ofd fetch <id> --limit 5`; `./ofd test <id>` does the same in a subprocess and records the evidence.

### When a source needs a person

Code here never creates accounts, requests keys, accepts terms or solves bot checks. Ask for the key instead:

```python
from ofd import config

key = config.require("FRED_API_KEY", "Free key: https://fred.stlouisfed.org/docs/api/api_key.html")
```

`config.require` raises `NeedsSetup`, and the test records status `needs_setup`. Then set `manual_setup.required` to `true`, list the variable in `manual_setup.env` and write `manual_setup.steps` as numbered instructions a person can follow in five minutes: the URL, what to click, which plan is free, where the key appears, the `.env` line to add and the command that verifies it. Still write the complete fetcher against the documented API, so that it works the moment the key is added. If a keyless route exists (a bulk file, a public mirror), use that and stay fully tested.

sec.gov and bls.gov ask for a contact address in the User-Agent. `ofd.http` adds it from `OFD_CONTACT` for those hosts; your fetcher does nothing special, and never contains an address itself.

### When a source cannot be fetched

If automated access is impossible or forbidden (a paywall, terms that prohibit scraping, a bot wall, data released only on request), catalogue it anyway: it is part of the map. Set `fetch.declared` to `"blocked"`, explain in `fetch.blocked_reason`, rate it difficulty 5 and say what a person could do (the licence to buy, the form to file). A blocked source has no `fetch.py`; `./ofd validate` enforces that.

## The record

| Field | Meaning |
|---|---|
| `id` | Same as the folder name. |
| `name`, `publisher`, `homepage` | As the publisher writes them. |
| `jurisdiction` | ISO 3166 country code (`US`, `GB`), optionally with a subdivision (`US-NY`); or `EU`; or `Global`. |
| `vertical` | One id from [`taxonomy.json`](../taxonomy.json). The folder must match. |
| `description` | Two or three sentences: what one record is, what the dataset covers, why it matters. |
| `data_types`, `formats` | Free text lists. |
| `identifiers` | Join keys present in the data: CIK, LEI, RSSD, CUSIP, ISIN, FIPS, NAICS, EIN, docket numbers. |
| `update_frequency`, `coverage.start`, `coverage.end` | |
| `access.method` | `bulk`, `api`, `scrape`, `portal` or `request`. |
| `access.auth` | `none`, `api_key`, `registration`, `paid` or `contact_email`. |
| `access.rate_limit`, `access.endpoints` | The real limits and URL patterns. |
| `difficulty.level`, `difficulty.notes` | 1 to 5 (rubric below) and why. |
| `license.name`, `.url`, `.redistribution`, `.notes` | From the actual terms page. `redistribution` is `yes`, `conditional` (say which condition: attribution, non-commercial, share-alike), `no` or `unknown`. Do not assume public domain outside US federal works. |
| `size` | `records_estimate`, `bytes_estimate` (uncompressed), `tokens_estimate`, `kind`, `corpus_value`, `unique_fraction`, `overlaps_with`, `method`, `confidence`. See [methodology](methodology.md). |
| `manual_setup` | `required`, `env`, `steps`. |
| `prior_art` | A list of `{name, url, license, used, notes}`. `used` is `yes` (the fetcher downloads from it or follows its documented route), `consulted` or `no`. If you found nothing, leave the list empty and say where you looked in `prior_art_searched`. |
| `fetch` | `sample_limit` (a sensible sample size), `full_fetch_notes` (how big and slow the full run is), and for blocked sources `declared` and `blocked_reason`. |
| `construction` | Only when the text has to be built from the download (OCR, transcription, extraction): see below. |
| `edges` | Relationships to other sources: see below. |
| `leads` | Related datasets you noticed and did not add: `{name, url, why}`. Be generous; this is how the directory grows. |

`./ofd schema` prints the JSON Schema; `./ofd validate` is the authority.

### Difficulty

1. Trivial: open bulk files or a keyless API, no limits that matter.
2. Easy: a free API key, or simple pagination and rate limits.
3. Moderate: per-entity crawling, very many requests, PDF or XBRL parsing, or a registration that needs approval.
4. Hard: JavaScript-rendered pages, session or cookie flows, strict rate limits.
5. Very hard or blocked: bot protection, a paywall, terms that forbid scraping, a manual or freedom-of-information request.

Rate the full collection, not the sample. A source whose sample is easy and whose full crawl is forty million page requests is not a 1.

### Size

Derive it; do not guess. `./ofd test` writes `bytes_per_token` and `total_bytes` for your sample into `test.json`. Multiply out from something real: the API's record count, `http.content_length` of the bulk files, the publisher's own statistics, the number of files times a measured mean. State the arithmetic in `size.method` in a sentence or two, and set `confidence` honestly. A candid low-confidence estimate is fine; an inflated one is not. [Methodology](methodology.md) explains `kind`, `corpus_value` and `unique_fraction`, which decide how the source counts toward totals.

### Constructed sources

Some valuable text does not exist as a dataset: hearings exist as audio, old reports as scans. A source may be a recipe that turns public raw material into text, provided the raw material can be fetched and the recipe is exact:

```json
"construction": {
  "method": "asr | ocr | extract | crawl | render | join",
  "summary": "one sentence: what is turned into what",
  "inputs": ["what fetch.py downloads"],
  "steps": ["the exact commands that turn the inputs into text, in order"],
  "tools": ["open-source tools used, with licence"],
  "compute": "rough cost of the full build"
}
```

`fetch.py` still follows the contract: it downloads the inputs, and the test must pass on them. Where the construction needs only the standard library, do it in `fetch.py`. Where it needs a model or a binary (speech recognition, OCR), give the commands in `steps`; do not add dependencies. `tokens_estimate` is for the constructed text, from a measured quantity (hours of audio times a words-per-hour rate checked against a real transcript, pages times measured text per page). `render` turns rows into sentences, which adds no information, so `size.kind` stays `tabular` or `mixed`. Leave out raw material about private individuals.

### Edges

Each edge is `{to, type, via, note}` from this source to another source id:

| Type | Meaning |
|---|---|
| `joins_on` | Shares an identifier; `via` names it. |
| `part_of` | A subset of a larger system. |
| `derived_from` | Built from the target. |
| `governs` | This law or rule mandates or regulates the target dataset. |
| `implements` | This regulation or guidance implements the target law. |
| `influences` | Activity here shapes what appears in the target (lobbying and bills, rules and filings). |
| `reports_on` | Describes entities or events recorded in the target. |
| `complements` | The same subject from another angle or jurisdiction. |
| `supersedes` | Replaces the target. |

Aim for four or more, and reach across verticals: which rule mandates this filing, which regulator enforces it, which identifier links it to company filings. An edge to an id that does not exist yet is allowed: it appears in `./ofd leads` as wanted.

## Quality score

`./ofd show <id>` prints a score out of 100 and a grade, computed from the record and the last live test: content value 30, ease of access 25, verification 20, licence 15, documentation 10. You do not set it. Raise it by fixing what is listed under "held back by", never by overstating a field.
