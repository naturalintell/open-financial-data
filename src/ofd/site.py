"""``./ofd site``: the directory as a static website.

Writes the viewer with its data as plain files, plus one HTML page for every
generated Markdown page (each vertical, source and collection) and for the docs,
so the catalogue can be read and indexed without JavaScript. Any static host can
serve the folder.

The HTML pages are the Markdown pages converted by :func:`to_html`, a converter
for the small dialect this project writes: headings, paragraphs, pipe tables,
flat lists, fenced code, inline code, links, images and bold. It is not a
general Markdown implementation.
"""

from __future__ import annotations

import html
import json
import posixpath
import re
import shutil
import urllib.parse
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

from . import catalog, config, render

Resolver = Callable[[str], str]

_INLINE = re.compile(
    r"(?P<code>(?P<ticks>`+) ?(?P<body>.+?) ?(?P=ticks)(?!`))"
    r"|(?P<link>\[(?P<text>(?:\\.|!\[[^\]]*\]\([^)\s]+\)|[^\]\\])+)\]\((?P<href>[^)\s]+)\))"
    r"|(?P<image>!\[(?P<alt>[^\]]*)\]\((?P<src>[^)\s]+)\))"
    r"|(?P<bold>\*\*(?P<strong>.+?)\*\*)"
    r"|(?P<escape>\\(?P<char>[\\`*_{}\[\]()#+.!|<>~$-]))"
)
_LIST_ITEM = re.compile(r"^(?:[-*]|\d+\.)\s+(.*)$")
_HEADING = re.compile(r"^(#{1,4})\s+(.*)$")


def inline(text: str, resolve: Resolver) -> str:
    """One line of Markdown as HTML. ``resolve`` maps a link target to its address on the site."""
    out, pos = [], 0
    for m in _INLINE.finditer(text):
        out.append(html.escape(text[pos : m.start()], quote=False))
        if m.group("code"):
            out.append("<code>%s</code>" % html.escape(m.group("body").replace("\\|", "|"), quote=False))
        elif m.group("image"):
            out.append('<img src="%s" alt="%s" loading="lazy">' % (html.escape(resolve(m.group("src"))), html.escape(m.group("alt"))))
        elif m.group("link"):
            href, label = resolve(m.group("href")), inline(m.group("text"), resolve)
            scheme = re.match(r"^([a-zA-Z][a-zA-Z0-9+.-]*):", href)
            safe = not scheme or scheme.group(1).lower() in ("http", "https", "mailto")
            out.append('<a href="%s">%s</a>' % (html.escape(href), label) if safe else label)
        elif m.group("bold"):
            out.append("<strong>%s</strong>" % inline(m.group("strong"), resolve))
        else:
            out.append(html.escape(m.group("char"), quote=False))
        pos = m.end()
    out.append(html.escape(text[pos:], quote=False))
    return "".join(out)


def _cells(row: str) -> List[str]:
    """Split a pipe-table row on unescaped pipes that are not inside a code span."""
    cells, cur, ticks, i = [], [], False, 0
    row = row.strip()
    while i < len(row):
        ch = row[i]
        if ch == "\\" and i + 1 < len(row):
            cur.append(row[i : i + 2])
            i += 2
            continue
        if ch == "`":
            ticks = not ticks
        if ch == "|" and not ticks:
            cells.append("".join(cur).strip())
            cur = []
        else:
            cur.append(ch)
        i += 1
    cells.append("".join(cur).strip())
    return cells[1:-1] if row.startswith("|") and row.endswith("|") else cells


def to_html(markdown: str, resolve: Optional[Resolver] = None) -> str:
    """Convert a page written in this project's Markdown dialect to an HTML fragment."""
    resolve = resolve or (lambda target: target)
    lines = markdown.splitlines()
    out: List[str] = []
    i = 0
    while i < len(lines):
        line = lines[i]
        stripped = line.strip()
        if not stripped or stripped.startswith("<!--"):
            i += 1
            continue
        if stripped.startswith("```"):
            j = i + 1
            while j < len(lines) and not lines[j].strip().startswith("```"):
                j += 1
            out.append("<pre><code>%s</code></pre>" % html.escape("\n".join(lines[i + 1 : j]), quote=False))
            i = j + 1
            continue
        m = _HEADING.match(stripped)
        if m:
            level = len(m.group(1))
            out.append("<h%d>%s</h%d>" % (level, inline(m.group(2), resolve), level))
            i += 1
            continue
        if stripped.startswith("|") and i + 1 < len(lines) and re.match(r"^\|[\s:|-]+\|$", lines[i + 1].strip()):
            head = _cells(stripped)
            rows = []
            i += 2
            while i < len(lines) and lines[i].strip().startswith("|"):
                rows.append(_cells(lines[i]))
                i += 1
            table = ["<table>"]
            if any(head):
                table.append("<thead><tr>%s</tr></thead>" % "".join("<th>%s</th>" % inline(c, resolve) for c in head))
            table.append("<tbody>")
            table += ["<tr>%s</tr>" % "".join("<td>%s</td>" % inline(c, resolve) for c in row) for row in rows]
            table.append("</tbody></table>")
            out.append("".join(table))
            continue
        m = _LIST_ITEM.match(stripped)
        if m:
            tag = "ol" if stripped[0].isdigit() else "ul"
            items = []
            while i < len(lines):
                m = _LIST_ITEM.match(lines[i].strip())
                if not m:
                    break
                items.append("<li>%s</li>" % inline(m.group(1), resolve))
                i += 1
            out.append("<%s>%s</%s>" % (tag, "".join(items), tag))
            continue
        para = [stripped]  # the first line is always consumed, even if it starts with "#" or "|" without being a heading or table
        i += 1
        while i < len(lines):
            s = lines[i].strip()
            if not s or s.startswith(("```", "#", "|", "<!--")) or _LIST_ITEM.match(s):
                break
            para.append(s)
            i += 1
        out.append("<p>%s</p>" % inline(" ".join(para), resolve))
    return "\n".join(out)


# ------------------------------------------------------------------ site layout


def site_path(repo_path: str) -> str:
    """Where a repo Markdown page lives on the site. Every page is a folder index, so its address ends in a slash on any host."""
    if repo_path == "README.md":
        return "about/index.html"
    if repo_path.endswith("/README.md"):
        return repo_path[: -len("README.md")] + "index.html"
    return repo_path[:-3] + "/index.html"


def resolver(page: str, pages: Dict[str, str]) -> Resolver:
    """Link rewriting for the page at repo path ``page``: site pages stay on the site, everything else goes to GitHub."""
    here = posixpath.dirname(site_path(page))

    def resolve(target: str) -> str:
        if re.match(r"^[a-z][a-z0-9+.-]*:", target) or target.startswith("#"):
            return target
        path, _, anchor = target.partition("#")
        full = posixpath.normpath(posixpath.join(posixpath.dirname(page), path)) if path else page
        if full.startswith(".."):
            return target
        for candidate in (full, full.rstrip("/") + "/README.md"):
            if candidate in pages:
                rel = posixpath.relpath(pages[candidate], here or ".")
                rel = rel[: -len("index.html")] if rel.endswith("index.html") else rel
                return (rel or "./") + ("#" + anchor if anchor else "")
        if full.startswith("docs/assets/"):
            return posixpath.relpath(full, here or ".")
        kind = "tree" if path.endswith("/") or (config.ROOT / full).is_dir() else "blob"
        return "%s/%s/main/%s%s" % (config.PROJECT_URL, kind, full, "#" + anchor if anchor else "")

    return resolve


# The pages follow the look of natural.inc, where they are hosted: white paper, one ink,
# Cormorant Garamond, hairline rules. The mark is viewer/logo.png, the company's ink-wash logo.
# GitHub's mark and star, from Octicons (MIT).
GITHUB = (
    '<svg class="gh" viewBox="0 0 16 16" aria-hidden="true"><path d="M8 0C3.58 0 0 3.58 0 8c0 3.54 2.29 6.53 5.47 7.59.4.07.55-.17.55-.38 '
    "0-.19-.01-.82-.01-1.49-2.01.37-2.53-.49-2.69-.94-.09-.23-.48-.94-.82-1.13-.28-.15-.68-.52-.01-.53.63-.01 1.08.58 1.23.82.72 1.21 "
    "1.87.87 2.33.66.07-.52.28-.87.51-1.07-1.78-.2-3.64-.89-3.64-3.95 0-.87.31-1.59.82-2.15-.08-.2-.36-1.02.08-2.12 0 0 .67-.21 "
    "2.2.82.64-.18 1.32-.27 2-.27.68 0 1.36.09 2 .27 1.53-1.04 2.2-.82 2.2-.82.44 1.1.16 1.92.08 2.12.51.56.82 1.27.82 2.15 0 "
    "3.07-1.87 3.75-3.65 3.95.29.25.54.73.54 1.48 0 1.07-.01 1.93-.01 2.2 0 .21.15.46.55.38A8.013 8.013 0 0 0 16 "
    '8c0-4.42-3.58-8-8-8z"/></svg>'
)
STAR = (
    '<svg viewBox="0 0 16 16" aria-hidden="true"><path d="M8 .25a.75.75 0 0 1 .673.418l1.882 3.815 4.21.612a.75.75 0 0 1 .416 '
    "1.279l-3.046 2.97.719 4.192a.751.751 0 0 1-1.088.791L8 12.347l-3.766 1.98a.75.75 0 0 1-1.088-.79l.72-4.194L.818 6.374a.75.75 "
    '0 0 1 .416-1.28l4.21-.611L7.327.668A.75.75 0 0 1 8 .25Z"/></svg>'
)
BUTTON = GITHUB + '<span>Star on GitHub</span><span class="count">' + STAR + "</span>"

CSS = """
:root{color-scheme:light;--paper:#fff;--ink:#1b1d20;--ink-2:#45484c;--ink-3:#666a6e;--line:#cdcecf;--line-2:#e6e7e7;--fill:#f7f7f7;
--serif:'Cormorant Garamond','Iowan Old Style','Palatino Linotype',Palatino,Georgia,serif}
*{box-sizing:border-box}
body{margin:0;background:var(--paper);color:var(--ink);font:500 20px/1.55 var(--serif);font-variant-numeric:lining-nums;
-webkit-font-smoothing:antialiased;text-rendering:optimizeLegibility}
a{color:inherit;text-decoration:underline;text-decoration-thickness:1px;text-underline-offset:.2em;text-decoration-color:rgba(27,29,32,.45)}
a:hover,a:focus-visible{text-decoration-color:var(--ink)}
header{border-bottom:1px solid var(--line)}
header nav{max-width:1180px;margin:0 auto;padding:12px 28px;display:flex;flex-wrap:wrap;gap:8px 24px;align-items:center}
main,footer{max-width:960px;margin:0 auto;padding:0 28px}
header nav a{text-decoration:none;color:var(--ink-3);font-size:12.5px;font-weight:600;letter-spacing:.16em;text-transform:uppercase}
header nav a:hover{color:var(--ink)}
header nav a.brand{display:inline-flex;align-items:center;color:var(--ink)}
header nav a.brand img{width:30px;height:30px;display:block;border:0}
header nav a.title{color:var(--ink);font-size:22px;font-weight:500;letter-spacing:0;text-transform:none;line-height:1;
margin-left:-10px;margin-right:auto}
a.star{display:inline-flex;align-items:center;gap:9px;padding:6px 14px;background:var(--ink);color:#fff;border:1px solid var(--ink);
border-radius:2px;font-size:17px;font-weight:600;line-height:1.4;letter-spacing:0;text-transform:none;text-decoration:none;white-space:nowrap}
a.star:hover,a.star:focus-visible{background:#000;color:#fff}
a.star svg{width:14px;height:14px;fill:currentColor}
a.star svg.gh{width:18px;height:18px}
a.star .count{display:inline-flex;align-items:center;padding-left:11px;border-left:1px solid rgba(255,255,255,.4)}
main{padding-top:56px;padding-bottom:72px}
h1{font-size:44px;font-weight:400;line-height:1.15;margin:0 0 22px;text-wrap:balance}
h2{font-size:30px;font-weight:500;line-height:1.2;margin:52px 0 14px;padding-top:20px;border-top:1px solid var(--line)}
h3{font-size:23px;font-weight:600;margin:32px 0 8px}
p{margin:0 0 16px} ul,ol{margin:0 0 16px;padding-left:26px} li{margin:4px 0} strong{font-weight:600}
main>p,main>ul,main>ol{max-width:44em}
code{font:400 14.5px/1.5 ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;background:var(--fill);padding:1px 5px;border-radius:2px;
overflow-wrap:anywhere}
pre{background:var(--fill);border:1px solid var(--line-2);padding:14px 16px;border-radius:2px;overflow-x:auto;margin:0 0 18px}
pre code{background:none;padding:0}
table{border-collapse:collapse;width:100%;margin:0 0 20px;font-size:18px;display:block;overflow-x:auto;
font-variant-numeric:lining-nums tabular-nums}
th,td{text-align:left;vertical-align:top;padding:9px 16px 9px 0;border-bottom:1px solid var(--line-2)}
th{color:var(--ink-3);font-size:12.5px;font-weight:600;letter-spacing:.16em;text-transform:uppercase;white-space:nowrap;
border-bottom-color:var(--line)}
img{max-width:100%;height:auto;border:1px solid var(--line)}
.ask{margin-top:64px;padding-top:36px;border-top:1px solid var(--line);text-align:center}
.ask p{margin:0 auto 20px;max-width:34em;font-size:22px;line-height:1.45;text-wrap:balance}
.ask a.star{padding:10px 22px;font-size:20px}
footer{border-top:1px solid var(--line);color:var(--ink-2);font-size:17px;padding-top:22px;padding-bottom:44px}
@media (max-width:860px){h1{font-size:35px}}
"""

TEMPLATE = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title}</title>
<meta name="description" content="{description}">
<meta name="theme-color" content="#ffffff">
<link rel="icon" href="{root}favicon.png" type="image/png" sizes="96x96">
<link rel="icon" href="{root}favicon.svg" type="image/svg+xml">
<link rel="apple-touch-icon" href="{root}apple-touch-icon.png">
<meta property="og:type" content="article">
<meta property="og:site_name" content="Open Financial Data">
<meta property="og:title" content="{title}">
<meta property="og:description" content="{description}">
<meta name="twitter:card" content="summary_large_image">
{head}<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Cormorant+Garamond:wght@400;500;600&amp;display=swap" rel="stylesheet">
<link rel="stylesheet" href="{root}site.css">
</head>
<body>
<header><nav>
<a class="brand" href="https://natural.inc/" title="Natural Intelligence">
<img src="{root}logo.png" alt="Natural Intelligence" width="30" height="30"></a>
<a class="title" href="{root}">Open Financial Data</a>
<a href="{root}">Viewer</a>
<a href="{root}sources/">Verticals</a>
<a href="{root}collections/">Collections</a>
<a href="{root}docs/methodology/">Methodology</a>
<a class="star" href="{repo}" title="Star the project on GitHub">{star}</a>
</nav></header>
<main>
{body}
<div class="ask">
<p>The most comprehensive open directory of financial datasets. Free and open source.</p>
<a class="star" href="{repo}">{star}</a>
</div>
</main>
<footer>Sizes are estimates. Data stays with its publishers. A project of <a href="https://natural.inc/">Natural Intelligence</a>,
open source on <a href="{repo}">GitHub</a>.</footer>
</body>
</html>
"""


def json_ld(data: Dict[str, Any]) -> str:
    """A schema.org block for the page head. ``</`` cannot close the script early."""
    return '<script type="application/ld+json">%s</script>\n' % json.dumps(data, ensure_ascii=False).replace("</", "<\\/")


CATALOG_NAME = "Open Financial Data"
ISO_DATE = re.compile(r"^\d{4}(-\d{2}(-\d{2})?)?$")


def dataset_ld(node: Dict[str, Any], address: str, base_url: str, vertical: str) -> Dict[str, Any]:
    """schema.org/Dataset for one catalogued source: the publisher's dataset, described here, hosted there."""
    description = " ".join(str(node.get("description") or "").split())
    if len(description) < 50:  # the vocabulary wants a real sentence
        description = "%s, published by %s. %s" % (node.get("name", ""), node.get("publisher", ""), description)
    data: Dict[str, Any] = {
        "@context": "https://schema.org",
        "@type": "Dataset",
        "name": node.get("name", ""),
        "description": description[:4900],
        "url": address,
        "keywords": [k for k in (vertical, "financial data", "financial dataset") if k],
        "includedInDataCatalog": {"@type": "DataCatalog", "name": CATALOG_NAME, "url": base_url.rstrip("/") + "/"},
    }
    if node.get("publisher"):
        data["creator"] = {"@type": "Organization", "name": node["publisher"]}
    if str(node.get("homepage") or "").startswith("http"):
        data["sameAs"] = node["homepage"]
    licence = node.get("license") or {}
    if str(licence.get("url") or "").startswith("http"):
        data["license"] = licence["url"]
    elif licence.get("name"):
        data["license"] = licence["name"]
    coverage = node.get("coverage") or {}
    start, end = str(coverage.get("start") or ""), str(coverage.get("end") or "")
    if ISO_DATE.match(start):
        data["temporalCoverage"] = "%s/%s" % (start, end if ISO_DATE.match(end) else "..")
    if node.get("jurisdiction"):
        data["spatialCoverage"] = str(node["jurisdiction"])
    return data


def catalog_ld(g: Dict[str, Any], base_url: str) -> Dict[str, Any]:
    """schema.org/DataCatalog for the site as a whole."""
    st = g["stats"]
    return {
        "@context": "https://schema.org",
        "@type": "DataCatalog",
        "name": CATALOG_NAME,
        "description": "The most comprehensive open directory of financial datasets: %s public data sources in %d verticals, "
        "each with its licence, a size estimate and tested Python fetch code." % (format(st["sources"], ","), st["verticals"]),
        "url": base_url.rstrip("/") + "/",
        "license": "https://creativecommons.org/licenses/by/4.0/",
        "isAccessibleForFree": True,
        "keywords": ["financial datasets", "financial data sources", "open financial data", "SEC EDGAR", "market data", "macro data"],
        "creator": {"@type": "Organization", "name": "Natural Intelligence", "url": "https://natural.inc/"},
        "sameAs": config.PROJECT_URL,
    }


def _title_and_description(markdown: str) -> Tuple[str, str]:
    """The first heading, and the first prose paragraph that says something, as plain text."""
    title, description = "Open Financial Data", ""

    def plain(s: str) -> str:
        return html.unescape(re.sub(r"<[^>]+>", "", inline(s, lambda t: t)))

    fenced = False
    for line in markdown.splitlines():
        s = line.strip()
        if s.startswith("```"):
            fenced = not fenced
        elif fenced:
            continue
        elif s.startswith("# ") and title == "Open Financial Data":
            title = plain(s[2:])
        elif len(s) > 80 and " · " not in s and not s.startswith(("#", "|", "<!--", "-", "[!", "**")) and not description:
            description = plain(s)
    return title, render.shorten(description, 158)


SOURCE_PAGE = re.compile(r"^sources/[^/]+/([^/]+)/README\.md$")
VERTICAL_PAGE = re.compile(r"^sources/([^/]+)/README\.md$")


def page_html(
    repo_path: str,
    markdown: str,
    pages: Dict[str, str],
    base_url: str = "",
    nodes: Optional[Dict[str, Dict[str, Any]]] = None,
    verticals: Optional[Dict[str, str]] = None,
    image: str = "",
) -> str:
    """One Markdown page as HTML. ``nodes`` (id -> record) lets a source's page say what it is to a search engine."""
    target = pages[repo_path]
    root = "../" * target.count("/")
    title, description = _title_and_description(markdown)
    match = SOURCE_PAGE.match(repo_path)
    node = (nodes or {}).get(match.group(1)) if match else None
    if node:
        title += ": dataset, licence and Python fetcher" if node.get("has_fetch") else ": dataset, licence and access notes"
    section = VERTICAL_PAGE.match(repo_path)
    if section and section.group(1) in (verticals or {}):
        title = "%s datasets and data sources" % verticals[section.group(1)]
    elif repo_path == "sources/README.md":
        title = "Financial datasets by vertical"
    if title != "Open Financial Data":
        title += " · Open Financial Data"
    address = target[: -len("index.html")] if target.endswith("index.html") else target
    head = ""
    if base_url:
        full = "%s/%s" % (base_url.rstrip("/"), address)
        head += '<link rel="canonical" href="%s">\n<meta property="og:url" content="%s">\n' % (html.escape(full), html.escape(full))
        if image:
            head += '<meta property="og:image" content="%s">\n' % html.escape(image)
        if node:
            head += json_ld(dataset_ld(node, full, base_url, (verticals or {}).get(str(node.get("vertical")), "")))
    return TEMPLATE.format(
        title=html.escape(title),
        description=html.escape(description),
        head=head,
        root=root,
        repo=config.PROJECT_URL,
        star=BUTTON,
        body=to_html(markdown, resolver(repo_path, pages)),
    )


def viewer_html(text: str, g: Dict[str, Any], pages: Dict[str, str], sources: Dict[str, str], base_url: str, image: str) -> str:
    """The viewer's page as the site's front page: numbers in the title, a canonical address, structured data,
    and plain links to every vertical and collection page so that a crawler can reach them from here."""
    st = g["stats"]
    count = format(st["sources"], ",")
    title = "Open Financial Data: %s financial datasets with fetch code" % count
    description = (
        "The most comprehensive open directory of financial datasets: %s public data sources in %d verticals, each with its "
        "licence, a size estimate and tested Python fetch code. Free and open source." % (count, st["verticals"])
    )
    text = re.sub(r"<title>.*?</title>", lambda m: "<title>%s</title>" % html.escape(title), text, count=1, flags=re.S)
    text = re.sub(
        r'<meta name="description" content="[^"]*">',
        lambda m: '<meta name="description" content="%s">' % html.escape(description),
        text,
        count=1,
    )
    head = ""
    if base_url:
        home = base_url.rstrip("/") + "/"
        head += '<link rel="canonical" href="%s">\n<meta property="og:url" content="%s">\n' % (html.escape(home), html.escape(home))
        if image:
            head += '<meta property="og:image" content="%s">\n' % html.escape(image)
        head += json_ld(catalog_ld(g, base_url))
    text = text.replace("<!-- site:head -->\n", head, 1)

    def links(items: List[Tuple[str, str, str]]) -> str:
        return "".join(
            '<li><a href="%s">%s</a>%s</li>'
            % (html.escape(href), html.escape(label), "<span>%s</span>" % html.escape(note) if note else "")
            for href, label, note in items
        )

    def address(repo_path: str) -> str:
        target = pages[repo_path]
        return target[: -len("index.html")] if target.endswith("index.html") else target

    by_vertical = st.get("by_vertical", {})
    verticals = [
        (address("sources/%s/README.md" % v["id"]), v["label"], "%d datasets" % by_vertical.get(v["id"], 0))
        for v in g["taxonomy"]["verticals"]
        if "sources/%s/README.md" % v["id"] in pages
    ]
    collections = [
        (address(path), _title_and_description(sources[path])[0], "")
        for path in sorted(pages)
        if path.startswith("collections/") and path != "collections/README.md"
    ]
    more = [
        (address(path), label, "")
        for path, label in (
            ("README.md", "About the project"),
            ("sources/README.md", "All verticals"),
            ("docs/methodology.md", "How the numbers work"),
            ("docs/access-policy.md", "Access policy"),
            ("docs/adding-a-source.md", "Adding a source"),
            ("catalog/setup.md", "Sources that need a key"),
        )
        if path in pages
    ]
    block = '<div class="page pages">'
    for heading, items in (("Financial datasets by vertical", verticals), ("Collections", collections), ("Read more", more)):
        if items:
            block += '<div class="card"><h2>%s</h2><ul>%s</ul></div>' % (heading, links(items))
    block += "</div>"
    return text.replace("<!-- site:pages -->", block, 1)


def markdown_pages(g: Dict[str, Any]) -> Dict[str, str]:
    """Repo path -> Markdown, for every page the site carries: generated pages, the README and the docs."""
    found: Dict[str, str] = {}
    for path, text in render.outputs(g).items():
        if path.suffix == ".md":
            found[path.relative_to(config.ROOT).as_posix()] = text
    for extra in [config.ROOT / "CONTRIBUTING.md", *sorted((config.ROOT / "docs").glob("*.md"))]:
        if extra.exists():
            found[extra.relative_to(config.ROOT).as_posix()] = extra.read_text(encoding="utf-8")
    return found


def export(out: Path, base_url: str = "") -> int:
    """Write the static site into ``out`` (emptied first). Returns the number of files written."""
    out = Path(out)
    if out.exists():
        if not (out / ".ofd-site").exists() and any(out.iterdir()):
            raise SystemExit("%s exists and was not written by ./ofd site: refusing to empty it" % out)
        shutil.rmtree(out)
    out.mkdir(parents=True)
    (out / ".ofd-site").write_text("written by ./ofd site\n", encoding="utf-8")
    (out / ".nojekyll").write_text("", encoding="utf-8")
    written = 2

    def put(rel: str, text: str) -> None:
        nonlocal written
        target = out / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8")
        written += 1

    g = catalog.build_graph()
    g["version"] = catalog.signature()

    sources = markdown_pages(g)
    pages = {repo_path: site_path(repo_path) for repo_path in sources}
    assets = config.ROOT / "docs" / "assets"
    preview = assets / "viewer-overview.png"  # the picture a shared link shows
    image = "%s/docs/assets/%s" % (base_url.rstrip("/"), preview.name) if base_url and preview.exists() else ""

    # The viewer and its data.
    for item in sorted(config.VIEWER.iterdir()):
        if item.name == "index.html":
            put(item.name, viewer_html(item.read_text(encoding="utf-8"), g, pages, sources, base_url, image))
        elif item.is_file() and not item.name.startswith("."):
            shutil.copyfile(item, out / item.name)  # the logo, and anything else the page loads from its own folder
            written += 1
    put("data/version.json", json.dumps({"version": g["version"], "live": False}))
    put("data/graph.json", json.dumps(catalog.compact_graph(g), ensure_ascii=False))
    for node in catalog.real_nodes(g):
        put("data/source/%s.json" % node["id"], json.dumps(catalog.source_detail(g, node["id"]), ensure_ascii=False))
        if node.get("has_fetch"):
            put("data/code/%s.txt" % node["id"], catalog.fetch_path(node["id"]).read_text(encoding="utf-8"))

    # One HTML page per Markdown page.
    nodes = {node["id"]: node for node in catalog.real_nodes(g)}
    verticals = {v["id"]: v["label"] for v in g["taxonomy"]["verticals"]}
    for repo_path, text in sources.items():
        put(pages[repo_path], page_html(repo_path, text, pages, base_url, nodes, verticals, image))
    put("site.css", CSS.strip() + "\n")
    if assets.is_dir():
        for item in sorted(assets.iterdir()):
            if item.is_file():
                (out / "docs" / "assets").mkdir(parents=True, exist_ok=True)
                shutil.copyfile(item, out / "docs" / "assets" / item.name)
                written += 1

    # Crawlers read robots.txt only at the root of a host, so a site in a sub-folder does not get one:
    # the host's own robots.txt should name this site's sitemap.
    if not urllib.parse.urlparse(base_url).path.strip("/"):
        put("robots.txt", "User-agent: *\nAllow: /\n" + ("Sitemap: %s/sitemap.xml\n" % base_url.rstrip("/") if base_url else ""))
    if base_url:
        addresses = ["", *sorted(p[: -len("index.html")] if p.endswith("index.html") else p for p in pages.values())]
        urls = "".join(
            "<url><loc>%s/%s</loc></url>\n" % (html.escape(base_url.rstrip("/"), quote=False), html.escape(a, quote=False))
            for a in addresses
        )
        head = '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
        put("sitemap.xml", head + urls + "</urlset>\n")
    return written
