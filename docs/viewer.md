# The website

[natural.inc/open-financial-data](https://natural.inc/open-financial-data/) shows everything in this repository as a site. Run the same site from your own copy:

```bash
./ofd serve          # http://localhost:4747
```

It reads `sources/` live, so a record you edit shows up within a few seconds.

![Every source in one list](assets/browse.png)

## The pages

| Address | What it is |
|---|---|
| `/` | The front page: search, a picture with one dot per source, a look inside the data, how to use it |
| `/browse/` | Every source in one list with search and filters. The address keeps your search, so it can be shared |
| `/map/` | One dot per source, grouped by category |
| `/sources/<category>/` | One category |
| `/sources/<category>/<id>/` | One source: license, size, how to get it, related sources, the download code |
| `/collections/<name>/` | A hand-picked cut across categories |
| `/docs/<name>/` | These documents |

Press `/` in the list to search and the arrow keys to move through it.

Old links still work: `#sources/fomc-documents` and `#graph` on the front page lead to the new addresses.

## Changing it

There is no build step and nothing to install.

| File | What it holds |
|---|---|
| `src/ofd/front.py` | The front page |
| `src/ofd/dots.py` | Where each dot of its picture goes |
| `src/ofd/pages.py` | Every other page |
| `src/ofd/brand.py` | The name, the links, the header, the footer and what search engines read |
| `src/ofd/site.py` | Addresses, the sitemap and the export |
| `viewer/home.html`, `browse.html`, `map.html` | The three pages that are not lists or documents |
| `viewer/style.css` | The look |
| `viewer/samples.json` | The records shown under "A look inside", copied from the Hugging Face dataset |
| `viewer/site.js`, `home.js`, `explorer.js`, `map.js` | Copy buttons and star count, the front page, the list, the map |

Look at the result with `./ofd serve` and open a pull request.

The look is the same on the site, in the README and on Hugging Face:

- **Six colors, one for each field:** companies blue, markets orange, banking and property green, economy and government gold, law and politics red, research and climate violet. A category keeps its field's color on every page. They are the `.f-*` classes in `viewer/style.css`, checked for contrast and color blindness.
- **Dots:** one per source, larger for more data. They come from the records, so they change when a source is added.
- **Type:** Source Serif for titles, Public Sans for text. Blue is for links.
- **No logo of its own.** Each page says that it is a work of Natural Intelligence.

The pictures in `docs/assets/` and the link preview `viewer/share.png` are screenshots with figures in them. Take them again when the figures have moved.

## As static files

```bash
./ofd site --out site --base-url https://example.org/open-financial-data
```

This writes every page as plain HTML, with the data as JSON, a sitemap and an `llms.txt`. Any static host can serve the folder. Each source's page carries a schema.org `Dataset` block that names the publisher as the creator, which is how dataset search engines find it.

## Publishing

Nothing in this repository deploys the site. After a change is merged, a maintainer publishes it by hand:

```bash
./ofd site --out ../natural-intelligence/public/open-financial-data
```

```bash
cd ../natural-intelligence && npx wrangler deploy
```

The first command writes into the checkout of natural.inc and empties only a folder that an earlier export wrote. The second needs the maintainers' Cloudflare account. Because the site sits in a folder of natural.inc, the export writes no `robots.txt`; the one at the root of natural.inc should name `https://natural.inc/open-financial-data/sitemap.xml`.

## What it loads

Everything comes from the machine that serves the page, fonts included. The one exception is the number of stars, which the page asks api.github.com for; without an answer it shows none.
