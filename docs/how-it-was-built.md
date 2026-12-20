# How it was built

Most of this catalogue was written by AI coding agents, directed and checked by people. You should know that before you rely on it, and you should know what was done to make it reliable anyway.

## The process

1. **Sourcing.** The space of public financial data was split into slices (company filings, banking, macro, courts and so on). For each slice an agent researched publishers, looked for existing public scrapers and official bulk routes, wrote a fetcher, ran it against the live source and filled in the record from what it measured. Datasets an agent noticed and did not add were recorded as leads, and later rounds followed those leads.
2. **Live testing.** A fetcher counts as `tested` only when the harness has run it against the real source in sample mode and it returned data. The harness, not the author of the fetcher, writes `test.json`: file sizes, a content preview, timing, or the error. A source that could not be made to work is recorded as `failed`, `needs_setup` or `blocked`, with the reason.
3. **Audit.** A second pass went through the directory by vertical: re-derived token estimates from fresh measurements, settled overlaps between sources (`unique_fraction`), re-read licence pages, and withdrew fetchers for sources whose terms turned out to forbid automated collection.
4. **Publication.** For this public repository the code was restructured, duplicated fetcher logic was moved into a tested shared library, and every fetcher was run again. The `tested_at` date in each `test.json` says when.

## What that does and does not guarantee

**Reasonably solid**

- That a `tested` fetcher returned real data from the publisher on the date in its `test.json`.
- That the access rules were followed: no fetcher creates accounts, disguises itself or works around a block. `./ofd check` enforces the mechanical part (no browser strings, no third-party imports, no fetcher for a blocked source); the rest is checked in review.
- The structure: every record validates against one schema, and the generated pages are rebuilt from the records.

**Less solid**

- **Size estimates.** They are derived from samples and stated with their arithmetic, but most of the total rests on low-confidence figures. Some will be wrong by a large factor. See [methodology](methodology.md).
- **Licences.** `license.redistribution` is a reading of a terms page by an agent, sometimes reviewed by a person. It is not legal advice, and terms change.
- **Full runs.** Tests are sample runs. Many full collections have never been run end to end. Pagination and resumption were written with care and exercised on samples, and a few will still break at scale.
- **Descriptions and relationships.** Accurate when written, to the best of our checking. Publishers rename, move and discontinue things.
- **Freshness.** Sites change. A fetcher that passed on its test date can fail today.

## How to check for yourself

```bash
./ofd show <id>               # the record, its score and what holds it back
./ofd test <id>               # run it now; test.json records what happened
./ofd fetch <id> --limit 5    # look at real files
```

Every claim about a source is in its `source.json`, in plain text, next to the code that fetches it. If something is wrong, [open an issue](https://github.com/naturalintell/open-financial-data/issues) or a pull request. A correction to a licence or a size estimate is as valuable as a new source.

## Why publish it this way

Because the alternative is a list of links. Finding public financial data is not the hard part; knowing whether you can use it, how big it is and whether the download still works is. Agents made it possible to answer those questions for well over a thousand sources. People keeping the answers honest is what will make the result worth using.
