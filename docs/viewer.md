# The viewer

```bash
./ofd serve          # http://localhost:4747
```

Browse it online at [natural.inc/open-financial-data](https://natural.inc/open-financial-data), or run it from your checkout with the command above. It is a single HTML page with no build step. Run locally, it reads `sources/` live, so a record you edit shows up within a few seconds.

![Overview: what the directory maps](assets/viewer-overview.png)

## Three views

- **Overview.** The headline figures, the commands to get a first sample, what the tokens are made of, how many fetchers pass, every vertical, the quality grades and the largest sources of prose. Click a vertical or a grade to see its sources.
- **Sources.** Every source in a sortable table. Click a column heading to sort by it.
- **Graph.** One dot per source, grouped by vertical and sized by tokens. Colour the dots by content, fetcher status, quality, difficulty or redistribution. Click a dot to see what it relates to, or a vertical's name to zoom in.

![Graph: one dot per source, grouped by vertical](assets/viewer-graph.png)

The filter bar above the table and the graph narrows both: vertical, fetcher status, content, difficulty, redistribution and quality grade. The search box matches ids, names, publishers, descriptions and identifiers (`/` focuses it).

## A source

Click any source for its panel: status, quality score and what holds it back, size with the arithmetic, licence notes, endpoints, setup steps if a key is needed, the commands to fetch it, the fetcher's code, a preview of the last sample, and its relationships in both directions.

![A source: licence, size, quality, fetch commands](assets/viewer-source.png)

The address bar keeps the view and the selected source (`#sources/fomc-documents`), so links can be shared.

## As a static site

```bash
./ofd site --out site --base-url https://example.org/open-financial-data
```

writes the same viewer with its data as static files, plus one plain HTML page per source and per vertical and a sitemap. For search engines, the front page gets a canonical address, a schema.org `DataCatalog` block and plain links to every vertical and collection, and each source's page gets a schema.org `Dataset` block that names the publisher as creator and the publisher's page as the original. Any static host can serve the folder. `--base-url` sets the address used in canonical links and the sitemap; it defaults to the hosted copy's address.

## The hosted copy

[natural.inc/open-financial-data](https://natural.inc/open-financial-data) is this export, published by the maintainers at [Natural Intelligence](https://natural.inc). That is why the viewer and the pages follow the look of natural.inc: white paper, one ink, Cormorant Garamond, hairline rules, with colour kept for data and for the Hugging Face logo.

Anyone can change the viewer: edit `viewer/index.html` (or the page template in `src/ofd/site.py`), check it with `./ofd serve`, and open a pull request. Nothing in this repository deploys the site. After a change is merged, a maintainer publishes it by hand from their own machine:

```bash
./ofd site --out ../natural-intelligence/public/open-financial-data
```

```bash
cd ../natural-intelligence && npx wrangler deploy
```

The first command writes the export into the `public/` folder of the natural.inc site's checkout; it empties only a folder that an earlier export wrote. The second publishes that site and needs the maintainers' Cloudflare account, so a contributor cannot run it and does not need to. Because the site sits in a sub-folder of natural.inc, the export writes no `robots.txt`: the one at the root of natural.inc should name `https://natural.inc/open-financial-data/sitemap.xml`.

## What it loads

The page's controls (dropdowns, the search box, the side panel) are [Shoelace](https://shoelace.style) web components, loaded from the jsDelivr CDN at a pinned version, and the typeface is Cormorant Garamond from Google Fonts. Everything else is plain HTML, CSS and JavaScript in `viewer/index.html`. The star button asks api.github.com for the repository's star count and shows none if GitHub does not answer. The data comes only from the machine that serves the page: `data/version.json`, `data/graph.json`, and `data/source/<id>.json` and `data/code/<id>.txt` when you open a source.

The viewer therefore needs a network connection the first time it loads. Without one the data still arrives in a fallback typeface, but the controls stay empty and the page says so. To run it fully offline, copy Shoelace's `cdn/` folder next to `viewer/index.html` and point the two URLs at the top of the file to it.
