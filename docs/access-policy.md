# Access policy

This project downloads public data on a user's behalf. It should behave the way a publisher would want a careful client to behave. These rules apply to every fetcher and to the shared client, and a change that breaks one is a bug.

## What fetchers do

- **Identify themselves.** Every request carries one User-Agent that names this project and links to it: `open-financial-data/<version> (+https://github.com/naturalintell/open-financial-data)`. It never imitates a browser. Hosts that ask automated clients for a contact address (sec.gov and download.bls.gov) get the user's own address from `OFD_CONTACT`, in the form the SEC documents, and no other host sees it.
- **Go slowly.** Requests to a host are spaced out, across all fetchers running on the machine. Documented rate limits are declared in the fetcher and respected. 429 and 5xx responses are retried with backoff, honouring `Retry-After`.
- **Prefer the front door.** In order: official bulk files, official APIs, documented endpoints, and only then page-by-page collection.
- **Take only what was asked for.** A sample is small. A full run is resumable, so an interrupted run does not start again from zero.

## What fetchers never do

- Create accounts, request API keys, accept terms of service or click through consent on someone's behalf.
- Solve or avoid CAPTCHAs and other bot checks.
- Send a browser User-Agent, rotate identities or proxies, or otherwise disguise what they are.
- Work around an access control: a login, a paywall, a geographic block, a block on automated clients.
- Carry an email address, a name or any other personal detail in code, URLs or requests.

A source that needs a key or a registration is marked `needs_setup`, with steps for a person to follow. The person obtains the key; the fetcher only reads it from `.env`.

Part of this is enforced by code. `./ofd check`, which runs on every pull request, refuses a fetcher that contains a browser User-Agent string, sets a User-Agent of its own, or imports anything outside the standard library and `ofd`; and a source declared `blocked` may not ship a fetcher at all. The rest is checked in review.

## When a publisher says no

If the publisher's terms forbid automated collection, or the site blocks automated clients, the source is marked `blocked`. It stays in the catalogue, with the reason and what a person can do instead (buy a licence, file a request), and it ships **no fetcher**. `./ofd validate` rejects a blocked source that has a `fetch.py`.

If the honest User-Agent is refused by a host, the fetcher fails and the source is recorded as failing. Nobody changes the User-Agent to get through.

`robots.txt` is read when a source is added and reflected in its status and notes. The client does not fetch it on every run; a fetcher targets specific, documented files and endpoints, not a crawl of the site.

## Mirrors and archives

Some fetchers read a public copy instead of the publisher's own site: a dataset its authors posted on Hugging Face, a crawl in Common Crawl, a capture in the Internet Archive's Wayback Machine. This is recorded on the source (`access.endpoints`, `prior_art`, the licence notes), so you can always see where the bytes come from.

Two cases need care, and the rule differs:

- **The publisher's site turns away automated clients with a bot filter, and its terms do not forbid automated collection.** Most of these are US government sites whose content is in the public domain; a few are sites that no longer exist. Here a fetcher may read the Internet Archive's copy. It makes no request to the publisher at all. About a dozen sources work this way, and each says so in its record and at the top of its fetcher. Whether you may reuse what you get is a separate question, answered by the source's licence fields.
- **The publisher's terms forbid automated collection, or reserve the content against this kind of use.** A mirror does not change that. The source is `blocked`, whether or not a copy exists somewhere.

This is a judgement call and we would rather make it in the open. If you think a source is in the first group and belongs in the second, open an issue: that is a bug.

## Licences

Each record summarises the publisher's terms and says whether redistribution is allowed. The project hosts no data, so the question of redistribution is the user's: check `license.redistribution` and read the linked terms before publishing what you collect. See [methodology](methodology.md#licences).

## Personal data

Financial records can contain personal data: court dockets, insider filings, property records, professional registers. Publication by an authority does not remove the obligations that come with processing it. The licence notes flag sources where this is prominent. The sample excerpt kept in each `test.json` is cut to a few lines and has email addresses masked, so the repository itself republishes as little of it as possible. Datasets that are mainly about private individuals' debts, evictions, family or medical matters are out of scope.

## If you are a publisher

If a fetcher here troubles your service, or we have misread your terms, please [open an issue](https://github.com/naturalintell/open-financial-data/issues) or use the private channel in [SECURITY.md](../SECURITY.md). We will mark the source blocked and remove the fetcher.
