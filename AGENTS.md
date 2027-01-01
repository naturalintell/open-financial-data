# Open Financial Data: agent entry point

Read this first. It is the map of the repo for any coding agent (Claude Code, Codex, Cursor and others). People should start with [README.md](README.md).

## What this repo is

A directory of public financial data sources. One folder per source:

```
sources/<vertical>/<id>/source.json   the record: license, access, size estimate, difficulty, relationships
sources/<vertical>/<id>/fetch.py      the fetcher: fetch(out_dir, limit=None)
sources/<vertical>/<id>/test.json     evidence from the last live test (written by ./ofd test, never by hand)
sources/<vertical>/<id>/README.md     generated page (do not edit)
```

The repo holds the map and the fetch code, not the data. Ids are unique across verticals, so every command takes a bare id.

```
src/ofd/            the package: catalog, quality, http client, test harness, page generator, website, CLI
src/ofd/kit/        helpers shared by fetchers (EDGAR indexes, Hugging Face, Socrata, CKAN, archive.org, ...)
tests/              unit tests, no network
viewer/             the website's front end: templates, one stylesheet, four scripts, no build step (docs/viewer.md)
taxonomy.json       verticals, edge types, difficulty rubric
collections.json    curated cuts; each becomes collections/<slug>.md
catalog/            generated: index.jsonl, sources.csv, setup.md, credits.md
docs/               using-the-data, adding-a-source, methodology, access-policy, how-it-was-built, viewer (the website)
```

## Pick your task

| You were asked to | Read | Then |
|---|---|---|
| Add or repair a source | [docs/adding-a-source.md](docs/adding-a-source.md) | `./ofd search`, `./ofd new`, `./ofd test`, `./ofd build`, `./ofd check` |
| Check estimates, licenses, overlaps | [docs/methodology.md](docs/methodology.md) | edit `source.json`; `./ofd test <id>` after any fetcher change |
| Collect data | "Collecting" below | `./ofd plan`, `./ofd fetch <id>` |
| Change the tooling | `src/ofd/` | `python3 -m unittest discover -s tests`, `./ofd check` |
| Change the website | [docs/viewer.md](docs/viewer.md) | `python3 -m unittest discover -s tests`, `./ofd check` |

## Commands

Everything goes through `./ofd` (Python 3.9+, standard library only, nothing to install). Read commands take `--json`.

```
./ofd search <words>               find sources by id, name, publisher, URL or description
./ofd show <id>                    one source in full, with its quality score and what holds it back
./ofd fetch <id> [--limit N]       run a fetcher into data/<id>/ (a sample with --limit; resumable)
./ofd list [filters]               --vertical --status --kind --max-difficulty --min-grade --redistribution --sort
./ofd plan [filters]               sources ready to collect in full, best first
./ofd stats                        counts, bytes, tokens and their breakdowns
./ofd leads                        wanted ids and known datasets not yet listed
./ofd new <id> --vertical <v>      scaffold a source
./ofd test <id>... | --all         run fetchers live in sample mode and write test.json
./ofd validate [<id>...]           check records against the schema
./ofd build [--check]              regenerate every generated file (or report which are stale)
./ofd check                        run before you push: records valid, fetchers import, generated files current
./ofd serve                        the website at http://localhost:4747
./ofd site --out site              the website as static files (deploying it is the maintainers' job)
```

## Collecting

```
./ofd plan --kind text --max-difficulty 2 --min-grade B     # what to run, best first
./ofd fetch <id>                                            # one source, in full, into data/<id>/
./ofd plan --json                                           # drive it from a script
```

- A fetcher writes raw data as published. Parsing and tokenizing are a later step and not this repo's job.
- `fetch.full_fetch_notes` in each record says how big and slow the full run is. Read it before a large one.
- Sources with `construction` need a further step (OCR, transcription, extraction) after the download.
- `needs_setup` sources need a key or registration from a person: [catalog/setup.md](catalog/setup.md). Keys go in `.env`.
- Check `license.redistribution` before publishing anything collected.

## Rules that always apply

1. Never create accounts, request API keys, accept terms, solve CAPTCHAs or bot checks, or enter credentials. A source that needs one of these is `needs_setup` with exact steps for a person, or `blocked`.
2. Never imitate a browser User-Agent or work around an access control. If the publisher's terms forbid automated collection, the source is `blocked` and has no `fetch.py`.
3. Never put an email address, name or other personal detail in code, URLs or requests. The contact that sec.gov requires comes from `OFD_CONTACT` in `.env`.
4. Be honest about status and size. `test.json` is written only by `./ofd test`. Size estimates state their arithmetic and count only unique, non-marginal content.
5. Standard library only, Python 3.9 syntax. No new dependencies.
6. One source per dataset. `./ofd search` before `./ofd new`; link with an edge instead of making a copy.
7. Never edit generated files by hand (`README.md` under `sources/` and `collections/`, everything in `catalog/` and `schema/`, `.env.example`, the marked blocks in the root README). Change the record or the generator and run `./ofd build`.
8. `./ofd check` ends with `ok` before you finish.

The reasoning behind rules 1 to 3 is in [docs/access-policy.md](docs/access-policy.md).

A skill for adding a source lives in `.claude/skills/add-source/`.

## How the numbers work

Headline figures cover sources that are not blocked. Bytes are a plain sum of `size.bytes_estimate`. A source's tokens count as `tokens_estimate x unique_fraction`, or zero when `size.corpus_value` is `marginal`. The quality score (out of 100, grades A to E) is computed from the record and the last live test, never stored. Details: [docs/methodology.md](docs/methodology.md).
