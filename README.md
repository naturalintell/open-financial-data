<h1 align="center">Open Financial Data</h1>

<p align="center">
  <a href="https://github.com/naturalintell/open-financial-data/stargazers"><img alt="GitHub stars" src="https://img.shields.io/github/stars/naturalintell/open-financial-data?style=flat&label=Stars&logo=github&color=2a6fdb"></a>
  <a href="https://huggingface.co/datasets/naturalinc/open-financial-data"><img alt="Hugging Face downloads" src="https://img.shields.io/badge/dynamic/json?url=https%3A%2F%2Fhuggingface.co%2Fapi%2Fdatasets%2Fnaturalinc%2Fopen-financial-data&query=%24.downloads&label=Hugging%20Face%20downloads&logo=huggingface&color=ffd21e"></a>
  <a href="LICENSE"><img alt="Code: MIT" src="https://img.shields.io/badge/Code-MIT-0f9d8a"></a>
  <a href="LICENSE-DATA"><img alt="Catalog: CC BY 4.0" src="https://img.shields.io/badge/Catalog-CC%20BY%204.0-7a52cc"></a>
  <a href="pyproject.toml"><img alt="Python 3.9 or newer, no dependencies" src="https://img.shields.io/badge/Python-3.9%2B%2C%20no%20dependencies-e8622c?logo=python&logoColor=white"></a>
  <a href="https://x.com/naturalintelinc"><img alt="Follow @naturalintelinc on X" src="https://img.shields.io/badge/Follow-%40naturalintelinc-15181e?logo=x"></a>
</p>

<!-- headline:start -->
<p align="center">
  <b>The largest open financial dataset.</b><br>
  1,479 public sources in 50 countries: 288.9 TB of raw data and 9.2 trillion tokens.<br>
  Each one lists its license, its size and how to get it. 1,326 come with Python code that downloads the data.
</p>
<!-- headline:end -->

<p align="center">
  <a href="https://natural.inc/open-financial-data/"><b>Browse the website</b></a> &nbsp;·&nbsp;
  <a href="https://huggingface.co/datasets/naturalinc/open-financial-data"><img alt="" src="viewer/huggingface.svg" height="17" align="top"> <b>Hugging Face</b></a> &nbsp;·&nbsp;
  <a href="docs/using-the-data.md"><b>Docs</b></a> &nbsp;·&nbsp;
  <a href="#contributing"><b>Contribute</b></a>
</p>

<p align="center">
  A work of
  <a href="https://natural.inc"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/assets/natural-intelligence-light.png"><img alt="" src="docs/assets/natural-intelligence.png" height="18" align="top"></picture> <b>Natural Intelligence</b></a>
</p>

<p align="center">
  <a href="https://natural.inc/open-financial-data/"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/assets/fields-dark.png"><img alt="The sources in six fields: companies, markets, banking and property, economy and government, law and politics, research and climate" src="docs/assets/fields-light.png" width="880"></picture></a>
</p>

<p align="center">
  <a href="https://natural.inc/open-financial-data/browse/"><img alt="The website: every source in one searchable list, with its size, license and whether its download works" src="docs/assets/browse.png" width="900"></a>
</p>

## Get data in two minutes

```bash
git clone https://github.com/naturalintell/open-financial-data
cd open-financial-data
./ofd search mortgage                                   # find a source
./ofd show hmda-loan-application-register               # license, size, coverage
./ofd fetch hmda-loan-application-register --limit 5    # a small sample
```

The files land in `data/`, as the publisher serves them. Leave out `--limit` for everything. It needs Python 3.9 or newer and nothing else; on Windows, write `python ofd`.

Or load a ready-made sample from [Hugging Face](https://huggingface.co/datasets/naturalinc/open-financial-data):

```python
from datasets import load_dataset

fomc = load_dataset("naturalinc/open-financial-data", "fomc-documents", split="train")
```

## What you can do

<table>
<tr>
<td width="42%" valign="top">
<h3>Search everything at once</h3>
<p>Filings, prices, rates, mortgages, court records, crypto trades and more, from regulators, central banks, exchanges and archives. Filter by license, country, content and access.</p>
<p><a href="https://natural.inc/open-financial-data/browse/">Search the sources</a></p>
</td>
<td><a href="https://natural.inc/open-financial-data/browse/?q=mortgage&license=yes"><img alt="A search for mortgage among openly licensed sources" src="docs/assets/search.png"></a></td>
</tr>
<tr>
<td valign="top">
<h3>Download with one command</h3>
<p>Each downloader is a short Python file that talks to the publisher directly. It resumes where it stopped and keeps to the publisher's rate limits. The result of its last live test is on its page.</p>
<p><a href="docs/using-the-data.md">Using the data</a></p>
</td>
<td><img alt="Terminal: ofd fetch fomc-documents, six files saved" src="docs/assets/download.png"></td>
</tr>
<tr>
<td valign="top">
<h3>Know what you may use</h3>
<p>Every source states its license, whether you may republish it, how big it is and how that was worked out, what it covers and how often it changes.</p>
<p><a href="https://natural.inc/open-financial-data/sources/credit/hmda-loan-application-register/">See an example</a></p>
</td>
<td align="center"><a href="https://natural.inc/open-financial-data/sources/credit/hmda-loan-application-register/"><img alt="Facts about one source: open license, 53 GB, 2018 to 2025, no key needed, last test" src="docs/assets/license.png" width="290"></a></td>
</tr>
<tr>
<td valign="top">
<h3>See how it connects</h3>
<p>Sources that share companies, dates or identifiers are linked to each other, so you can go from a lender to its regulator's filings.</p>
<p><a href="https://natural.inc/open-financial-data/map/">Open the map</a></p>
</td>
<td><a href="https://natural.inc/open-financial-data/map/"><img alt="Map: one dot per source, grouped by category" src="docs/assets/map.png"></a></td>
</tr>
</table>

**Working with a coding agent?** Open the repository in Claude Code, Codex or Cursor and say what you need. [AGENTS.md](AGENTS.md) tells it how to search, download and check licenses.

## What is in it

<!-- stats:start -->
| | |
|---|---|
| **Sources** | **1,479** in 24 categories and 50 countries |
| **Raw data** | about **288.9 TB** |
| **Tokens** | about **9.2T**, of which **2.8T** is text: filings, rules, speeches, research, news |
| **Python downloaders** | **1,326**: 1,239 passed their last live test, 66 need a free key, 21 are failing |
| **Listed only** | 153: paywalled, or closed to automatic download by the publisher's terms |
| **Links between sources** | 12,311 |
<!-- stats:end -->

Sizes are estimates, and each page shows its arithmetic ([how](docs/methodology.md)). The data itself is not in this repository: you download it from each publisher, under its terms.

| Start with | |
|---|---|
| [Start here](collections/start-here.md) | Open license, no key, tested live |
| [SEC EDGAR](collections/sec-edgar.md) | 10-K, 10-Q, 8-K, 13F, insider trades, XBRL, funds |
| [Financial text for LLMs](collections/financial-text-for-llms.md) | Filings, rules, rulings, speeches, research |
| [Market and tick data](collections/market-and-tick-data.md) | Prices, trades, quotes, order books, futures and options |
| [Alternative data](collections/alternative-data.md) | Lobbying, patents, contracts, shipping, complaints |
| [Macro and central banks](collections/macro-and-central-banks.md) | National accounts, prices, rates, policy documents |
| [Legal and regulatory text](collections/legal-and-regulatory-text.md) | Statutes, rules, enforcement, court opinions |

Or browse [all categories](sources/README.md), [`catalog/sources.csv`](catalog/sources.csv) as a spreadsheet, or [`catalog/index.jsonl`](catalog/index.jsonl) from a script.

## How it compares

<img alt="Tokens of text: Open Financial Data 2.8 trillion, BloombergGPT's FinPile 363 billion, BeanCounter 159 billion, Stanford's EDGAR filings 152 billion, Open-FinLLMs 52 billion" src="docs/assets/compare.png" width="760">

Tokens of text. Ours is an estimate of what the listed sources hold, and the data stays with its publishers. The others are collected corpora, as reported by their makers: [FinPile](https://arxiv.org/abs/2303.17564), [BeanCounter](https://arxiv.org/abs/2409.17827), [Stanford's EDGAR filings](https://arxiv.org/abs/2606.18192) (still growing, to about 550 billion) and [Open-FinLLMs](https://arxiv.org/abs/2408.11878). Checked December 2026.

- **Lists of links**: [awesome-public-datasets](https://github.com/awesomedata/awesome-public-datasets) has about 150 finance and economics entries and [awesome-quant](https://github.com/wilsonfreitas/awesome-quant) about 120 data sources. This has about ten times as many, each with a license, a size and code that was run.
- **[DBnomics](https://db.nomics.world/) and FRED** serve economic series through one API. Both are listed here, next to filings, text, markets and law.
- **Client libraries** such as OpenBB, pandas-datareader and edgartools cover a few dozen providers in depth. This covers the long tail.

Know a larger open one? [Tell us](https://github.com/naturalintell/open-financial-data/issues) and we will say so here.

## Good to know

- **Keys.** Most sources need none. The ones that need a free key are listed, with steps, in [catalog/setup.md](catalog/setup.md). Keys go in `.env`; copy [`.env.example`](.env.example) to start.
- **Your email address.** sec.gov and bls.gov ask programs to say who is calling. Put it in `.env` as `OFD_CONTACT`. It is sent to those two and nowhere else.
- **Manners.** Downloaders identify themselves honestly and never accept terms, solve CAPTCHAs or work around access controls ([access policy](docs/access-policy.md)). Sources that forbid automatic download are listed without one.
- **How it was made.** AI coding agents, directed by people, researched the publishers, wrote the downloaders and ran them against the live sources ([how it was built](docs/how-it-was-built.md)). Estimates can be wrong, and licenses are our reading, not legal advice.

## Contributing

If this saves you time, [star the repository](https://github.com/naturalintell/open-financial-data) so that others find it.

New sources and fixes are welcome. `./ofd leads` lists thousands of datasets still to be added.

```bash
./ofd search <publisher>                 # is it here already?
./ofd new <id> --vertical <vertical>     # start a record and a downloader
./ofd test <id>                          # run it live
./ofd check                              # everything in order
```

Read [CONTRIBUTING.md](CONTRIBUTING.md) first, then [adding a source](docs/adding-a-source.md).

## License

Code: [MIT](LICENSE). Catalog: [CC BY 4.0](LICENSE-DATA). The datasets belong to their publishers, under their own terms. The Natural Intelligence logo is not licensed. Nothing here is investment advice.

<p align="center">
  <br>
  <a href="https://natural.inc"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/assets/natural-intelligence-light.png"><img alt="Natural Intelligence" src="docs/assets/natural-intelligence.png" height="36"></picture></a><br>
  A work of Natural Intelligence<br>
  <a href="https://natural.inc">Website</a> · <a href="https://x.com/naturalintelinc">X</a> · <a href="https://github.com/naturalintell">GitHub</a> · <a href="https://huggingface.co/naturalinc">Hugging Face</a>
</p>
