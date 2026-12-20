---
name: add-source
description: Add a new data source to this directory, or repair an existing one - research it, check for prior art, write and live-test fetch.py, fill in source.json. Use when asked to add, catalogue, fix or re-test a dataset, publisher or fetcher in this repo.
---

# Add or repair a data source

Follow [docs/adding-a-source.md](../../../docs/adding-a-source.md) exactly; it is the standard. The short version:

1. Confirm the source is live by opening its real pages and endpoints.
2. Search for official bulk files, an official API and maintained clients. Record them in `prior_art`. Learn routes from anything; copy code only where the licence allows it.
3. `./ofd search <publisher> <dataset> <domain>`. If the dataset is here, improve that record. Otherwise `./ofd new <id> --vertical <vertical>`.
4. Write `fetch.py` to the contract: `fetch(out_dir, limit=None)`, one code path for the sample and the full run, standard library plus `ofd.http`, `ofd.config` and `ofd.kit`.
5. `./ofd test <id>`, then open `.samples/<id>/` and check the files hold real records, not an error page.
6. Fill in `source.json` from what you measured: difficulty for the full collection, the licence from the actual terms page, the size estimate with its arithmetic, four or more edges.
7. `./ofd show <id>` prints the quality score and what holds it back. `./ofd build && ./ofd check` must end with `ok`.

Never create accounts, request keys, accept terms, pass bot checks, imitate a browser or put personal details in code. A source that needs a person is `needs_setup` with exact steps; one whose publisher forbids automated collection is `blocked`, with the reason and no fetcher. `test.json` is written only by `./ofd test`.
