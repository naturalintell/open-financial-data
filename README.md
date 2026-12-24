# Open Financial Data

<!-- headline:start -->
**The most comprehensive open directory of financial datasets.** 1,478 public data sources in 50 countries, each with its licence, size and Python fetch code. About 288.9 TB and 9.2T tokens mapped.
<!-- headline:end -->

SEC filings, market data, macro, central banks, regulation, courts and more, in one format. Standard-library Python: clone and fetch.

**[Browse the directory](https://natural.inc/open-financial-data)** · **[Dataset on Hugging Face](https://huggingface.co/datasets/naturalinc/open-financial-data)** · **[Star the repo](https://github.com/naturalintell/open-financial-data)** if it saves you time.

[![Dataset on Hugging Face](https://img.shields.io/badge/Hugging%20Face-dataset-FFD21E?logo=huggingface)](https://huggingface.co/datasets/naturalinc/open-financial-data)
[![GitHub stars](https://img.shields.io/github/stars/naturalintell/open-financial-data?style=flat&label=stars&color=f97316&logo=github)](https://github.com/naturalintell/open-financial-data/stargazers)
[![Code: MIT](https://img.shields.io/badge/code-MIT-2ea44f)](LICENSE)
[![Catalogue: CC BY 4.0](https://img.shields.io/badge/catalogue-CC%20BY%204.0-8250df)](LICENSE-DATA)
[![Python 3.9+, no dependencies](https://img.shields.io/badge/python-3.9%2B%2C%20no%20dependencies-3776AB?logo=python&logoColor=white)](pyproject.toml)

[![The directory as a graph: one dot per source, grouped by vertical](docs/assets/viewer-graph.png)](https://natural.inc/open-financial-data)

## Get data in two minutes

```bash
git clone https://github.com/naturalintell/open-financial-data
cd open-financial-data
./ofd search fomc                          # find sources
./ofd show fomc-documents                  # licence, size, how it is fetched
./ofd fetch fomc-documents --limit 5       # a sample, straight from federalreserve.gov
```

Real files land in `data/fomc-documents/`. Drop `--limit` for the whole dataset; runs resume. Needs Python 3.9 or newer. On Windows, write `python ofd`.

## What is in it

<!-- stats:start -->
| | |
|---|---|
| **Sources** | **1,478** in 24 verticals and 50 countries |
| **Python fetchers** | **1,325**: 1,238 pass a live test, 66 need a free key, 21 failing |
| **Blocked** | 153 (paywalled, or forbidden by the publisher's terms); no fetcher |
| **Raw data** | about **288.9 TB** |
| **Tokens** | about **9.2T**, of which **2.8T** is prose (filings, rules, speeches, research, news) |
| **Relationships** | 12,306 typed links between sources |
<!-- stats:end -->

- **Sizes are estimates.** Each source shows its arithmetic and a confidence level ([methodology](docs/methodology.md)).
- **The data is not in this repo.** You download from each publisher, under its terms.

## Browse

| | |
|---|---|
| **[By vertical](sources/README.md)** | 24 folders: company filings, banking, macro, regulation, real estate and more |
| **[Collections](collections/README.md)** | Cuts across verticals: [start here](collections/start-here.md), [SEC EDGAR](collections/sec-edgar.md), [financial text for LLMs](collections/financial-text-for-llms.md), [market and tick data](collections/market-and-tick-data.md), [alternative data](collections/alternative-data.md), [macro and central banks](collections/macro-and-central-banks.md), [legal and regulatory text](collections/legal-and-regulatory-text.md) |
| **In the viewer** | [natural.inc/open-financial-data](https://natural.inc/open-financial-data), or `./ofd serve` locally ([what it shows](docs/viewer.md)) |
| **As data** | [`catalog/sources.csv`](catalog/sources.csv) for a spreadsheet, [`catalog/index.jsonl`](catalog/index.jsonl) for scripts, `./ofd list --json` for anything else |

## What a source looks like

Every source is a folder, [`sources/<vertical>/<id>/`](sources/central-banks/fomc-documents):

```
README.md      a page for people (generated)
source.json    the record: publisher, licence, access, size estimate, difficulty, relationships
fetch.py       the fetcher: fetch(out_dir, limit=None)
test.json      evidence from its last live test: files, bytes, a preview, timing or the error
```

The record says:

- **Can I use it?** The licence, and whether redistribution is allowed.
- **How hard is it?** Difficulty 1 (open bulk files) to 5 (blocked).
- **How big is it?** Records, bytes and tokens, with the arithmetic.
- **Does the fetcher work?** `tested` means it returned real data from the live source. The evidence is in `test.json`.
- **What does it connect to?** Typed links to other sources, and the identifiers the data carries.

Sources a script cannot collect (paywalled, forbidden by the publisher's terms, request-only) are `blocked`: catalogued with the reason, no fetcher.

## Use it

```bash
./ofd list --vertical central-banks --max-difficulty 2     # filter
./ofd list --kind text --redistribution yes --sort size    # prose you may redistribute, largest first
./ofd plan --json                                          # everything ready to collect, one JSON object per line
./ofd stats                                                # the figures above, in full
```

From Python:

```python
import sys

sys.path.insert(0, "src")
from ofd import catalog, harness

record = catalog.load_source("sec-10k-annual-reports")
print(record["license"]["name"], record["size"]["tokens_estimate"])
harness.run("fomc-documents", "data/fomc-documents", limit=5)
```

Fetchers write the data as the publisher serves it. Parsing is yours.

## Keys and contact addresses

Most sources need nothing. Those that need a free key or registration are listed with steps in [catalog/setup.md](catalog/setup.md). Keys go in `.env` (start from [`.env.example`](.env.example)).

sec.gov and download.bls.gov ask for a contact email: set `OFD_CONTACT` in `.env`. It is sent to those hosts only.

## How fetchers behave

[One small HTTP client](src/ofd/http.py) makes every request. It identifies itself honestly, spaces requests per host, backs off on 429 and 5xx, and resumes downloads. Fetchers never create accounts, accept terms, solve CAPTCHAs or work around access controls ([access policy](docs/access-policy.md)).

## How it compares

- **Awesome lists** link out. [awesome-public-datasets](https://github.com/awesomedata/awesome-public-datasets) has about 150 finance and economics entries and [awesome-quant](https://github.com/wilsonfreitas/awesome-quant) about 120 data sources (December 2026). This has ten times as many, each with licence, size and tested code.
- **[DBnomics](https://db.nomics.world/) and FRED** host macro series behind one API. Both are catalogued here. This is wider (filings, text, markets, law) and hosts nothing.
- **Client libraries** (OpenBB, pandas-datareader, edgartools) cover a few dozen providers well. This covers the long tail.

Know a more comprehensive open directory? [Open an issue](https://github.com/naturalintell/open-financial-data/issues) and we will say so here.

## Contributing

[Star the repo](https://github.com/naturalintell/open-financial-data) so others find it. To add a source (`./ofd leads` lists thousands of candidates):

```bash
./ofd search <publisher>                 # make sure it is not here already
./ofd new <id> --vertical <vertical>     # scaffold source.json and fetch.py
./ofd test <id>                          # run it live; writes test.json
./ofd check                              # records, fetchers and generated pages all in order
```

Rules: [CONTRIBUTING.md](CONTRIBUTING.md). Walkthrough: [docs/adding-a-source.md](docs/adding-a-source.md). Fixes to fetchers, licences and size estimates are welcome too.

## How it was built

AI coding agents, under human direction, researched publishers, wrote fetchers and ran them against the live sources. Nothing is `tested` without a recorded live run. Estimates can be wrong and licences are our reading, not legal advice: see [how it was built](docs/how-it-was-built.md).

## Licence

Code: [MIT](LICENSE). Catalogue: [CC BY 4.0](LICENSE-DATA). The datasets belong to their publishers, under their own terms. The Natural Intelligence logo is not licensed.

Not investment advice.
