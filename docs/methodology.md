# How the numbers work

The README leads with a few large figures. This page says exactly what they mean, how they are computed and how far to trust them. `./ofd stats` prints all of them; `./ofd stats --json` gives the raw values.

## What is counted

A **source** is one dataset from one publisher: a folder under `sources/`. The headline figures cover the sources that are **not blocked**, because those are the ones you can actually fetch. Blocked sources are catalogued (so the map is complete) and excluded from the size and token totals.

**Raw data (bytes)** is the sum of `size.bytes_estimate`: the uncompressed size of each full dataset as the publisher serves it. It is a plain sum. Where two sources hold the same content (a mirror and its original), the bytes are counted twice, because you would download them twice.

**Tokens** are an estimate of how much content there is, in the unit language models use: roughly four characters of English, fewer for numbers and markup. For each source:

```
counted tokens = tokens_estimate x unique_fraction      (zero if corpus_value is "marginal")
```

- `tokens_estimate` is the token count of the usable content of the whole dataset: raw text for CSV, JSON and XML; visible text for HTML; extracted text for PDF.
- `unique_fraction` (0 to 1) is the share not already held by another catalogued source. A derived dataset, a mirror, or a parsed extract of filings that are also catalogued raw is not counted twice: the derived one gets a low fraction and names the originals in `overlaps_with`. The more complete, more primary source keeps 1.0.
- `corpus_value` is `core` (financial content in its own right), `supporting` (reference data that makes core data usable) or `marginal` (technically public bulk that is not financial content: server access logs, raw hashes, images). Marginal sources stay on the map and count zero.

So the token total is de-duplicated and the byte total is not. `./ofd stats` shows both the counted and the raw token sums.

## Three caveats that matter

**1. These are estimates.** Every record states its arithmetic in `size.method`: a real count (the API's record total, the size of the bulk files, the publisher's own statistics) times a quantity measured on a live sample (bytes per record, bytes per token). Each carries a `confidence`:

| Confidence | Meaning |
|---|---|
| high | The total was measured, not extrapolated: a full download counted, or the publisher states it. |
| medium | A real count times a mean measured on a reasonable sample. |
| low | A small sample, a count taken from documentation, or a structure too varied to sample well. |

Most of the token total comes from low-confidence estimates, because the largest sources are the hardest to sample. `./ofd stats` prints the split. Treat the total as an order of magnitude.

**2. Crypto dominates the tokens.** Public blockchains are tables with billions of rows, and a row of hashes and integers tokenises badly: many tokens, little meaning. One source, the multi-chain blockchain archive, is a large share of the entire total on its own. If what you want is language, look at the `text` figure; if you want market data, look at bytes.

**3. Tokens of tables are not tokens of prose.** `size.kind` says what the content mostly is:

| Kind | Content |
|---|---|
| `text` | Prose: filings, rules, opinions, speeches, papers, news. |
| `mixed` | Prose and tables together. |
| `tabular` | Rows: prices, ticks, loan records, on-chain data, statistics. |

Templated sentences generated from rows stay `tabular`. Only what a person wrote or said counts as text.

## For scale

Two published corpora of financial text, for comparison with the `text` figure:

- [BeanCounter](https://arxiv.org/abs/2409.17827), an open corpus built from SEC filings: about 159 billion tokens.
- [FinPile](https://arxiv.org/abs/2303.17564), the closed corpus behind BloombergGPT: about 363.5 billion tokens.

Those are collected, cleaned datasets. The figures here are estimates of what is available at the publishers, before any cleaning. They are not the same kind of number.

## Status

| Status | Meaning |
|---|---|
| `tested` | `./ofd test` ran the fetcher against the live source in sample mode and it returned real data. |
| `needs_setup` | The fetcher is written and waits on a key or registration only a person can obtain. |
| `failed` | The last live test did not return data. The error is in `test.json`. |
| `blocked` | No automated route is possible or permitted. No fetcher is shipped. |
| `untested` | Catalogued; the fetcher has not been run by the harness. |

A test is a sample run: it proves the route works and the parsing holds on real data, not that a full multi-terabyte collection will complete. `test.json` records the date, so you can see how fresh the evidence is. Publishers change their sites; a fetcher that passed last month can fail today. `./ofd test <id>` tells you in seconds.

## Quality score

Each source gets a score out of 100, computed from its record and its last live test. It is not stored; `./ofd show <id>` prints it with the reasons.

| Part | Points | From |
|---|---|---|
| Content value | 30 | `corpus_value`, `kind`, `unique_fraction` |
| Ease of access | 25 | difficulty, whether a manual step is needed |
| Verification | 20 | live test status, confidence of the size estimate |
| Licence | 15 | `license.redistribution` |
| Documentation | 10 | relationships, prior art, coverage, description |

Grades: A 90 and above, B 75, C 60, D 45, E below. Blocked sources are capped at 39 and failing ones at 44. The score ranks sources for someone collecting data; it says nothing about the quality of the publisher's data.

## Difficulty

From 1 (open bulk files) to 5 (blocked), rated for the full collection, not the sample. The rubric is in [adding a source](adding-a-source.md#difficulty). "Easy" in `./ofd stats` means difficulty 1 or 2 and not blocked.

## Licences

`license.redistribution` is our reading of the publisher's terms: `yes`, `conditional` (attribution, non-commercial or share-alike: the notes say which), `no` or `unknown`. It is a starting point, not legal advice. Public availability is not a licence. Read the terms linked from the source before you redistribute anything.

## Found a wrong number?

Open an issue with the source id and what you measured. Corrections to estimates and licences are among the most valuable contributions the project gets.
