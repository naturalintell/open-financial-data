# Contributing

Thank you for helping. The most useful contributions, in rough order:

1. **A new source.** Something public and financial that is not here yet. `./ofd leads` lists thousands of candidates that existing records point at.
2. **A repaired fetcher.** Publishers move things. `./ofd list --status failed` shows what is broken today.
3. **A corrected record.** A licence we misread, a size estimate that is off, a missing relationship, a dead link.
4. **A source that should be blocked.** If a publisher's terms forbid automated collection and we ship a fetcher anyway, that is a bug. Tell us.

Small pull requests are easier to review than large ones. One source per pull request is ideal.

## Setup

```bash
git clone https://github.com/naturalintell/open-financial-data
cd open-financial-data
./ofd check          # everything CI runs, in a few seconds
```

Python 3.9 or newer. There is nothing to install: the project uses the standard library only, and that is a rule (see below).

## Adding or fixing a source

```bash
./ofd search <publisher or dataset or domain>   # is it here already?
./ofd new <id> --vertical <vertical>            # scaffolds sources/<vertical>/<id>/
# write fetch.py, fill in source.json
./ofd test <id>                                 # runs it against the live source, writes test.json
./ofd build                                     # regenerates the pages and indexes
./ofd check                                     # must end with "ok"
```

[docs/adding-a-source.md](docs/adding-a-source.md) walks through every field, the fetcher contract and how to estimate size honestly.

Commit `source.json`, `fetch.py`, `test.json` and the generated files that `./ofd build` changed.

## Rules

These hold for every change. They are what makes the directory trustworthy.

1. **No accounts, keys, terms or CAPTCHAs.** Code in this repo never creates an account, requests an API key, accepts terms, solves a bot check or enters credentials. A source that needs one of these is `needs_setup` with exact steps for a person, or `blocked`.
2. **No disguises, no workarounds.** Fetchers use `ofd.http`, which sends one honest User-Agent. Never imitate a browser or get around an access control. If the publisher's terms forbid automated collection, the source is `blocked` and has no `fetch.py`.
3. **No personal details.** No email address, name or other personal detail in code, URLs, requests or records. The contact address that sec.gov requires comes from `OFD_CONTACT` in the user's own `.env`.
4. **Honest status and size.** `test.json` is written only by `./ofd test`, never by hand. Size estimates state their arithmetic. A source honestly marked `failed` or `blocked` is useful; one wrongly marked `tested` is harmful.
5. **Standard library only, Python 3.9 syntax.** No new dependencies. If a format needs a third-party parser (Parquet, PDF), the fetcher saves the raw file and the record says so.
6. **One source per dataset.** Search before you create. If two records would hold the same content, link them with an edge and set `unique_fraction` on the derived one.
7. **`./ofd check` passes.**

## Code changes

The package is in `src/ofd/`; shared fetcher helpers are in `src/ofd/kit/`. If three fetchers would carry the same helper, it belongs in the kit, with a unit test.

```bash
python3 -m unittest discover -s tests     # unit tests, no network
uvx ruff check . && uvx ruff format --check src tests ofd
```

Unit tests never touch the network. Live behaviour is covered by `./ofd test`, whose results are committed as `test.json`.

## The viewer and the site

The viewer is one file, `viewer/index.html`, and the plain pages come from the template in `src/ofd/site.py`. Change either, look at the result with `./ofd serve` (or `./ofd site --out site` for the pages), and open a pull request like any other.

The public copy at [natural.inc/open-financial-data](https://natural.inc/open-financial-data) is published by the maintainers by hand after a merge; nothing in this repository deploys it, so your pull request cannot change the live site by itself. Keep to its look, which is that of natural.inc: [docs/viewer.md](docs/viewer.md) describes it.

## Review

A maintainer will run your fetcher. Expect questions about the licence and the size estimate: those are the two fields people rely on most and get wrong most often. If your change marks a source `blocked`, link the publisher's terms.

By contributing you agree that your code is released under the [MIT licence](LICENSE) and your catalogue records under [CC BY 4.0](LICENSE-DATA).
