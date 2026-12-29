"""The directory as a website: which page lives where, and ``./ofd site``, which writes them all.

The same :class:`Site` answers ``./ofd serve`` page by page and fills the folder that
``./ofd site`` writes, so what you see locally is what gets published. Every source,
category, collection and document has a page of plain HTML that reads and can be indexed
without a script; the pages themselves are built in :mod:`ofd.pages`. Any static host can
serve the folder.
"""

from __future__ import annotations

import html
import json
import posixpath
import re
import shutil
import urllib.parse
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from . import brand, catalog, config, front, pages, render
from .brand import json_ld  # noqa: F401  (part of this module's interface)
from .markdown import Resolver, anchors, inline, sections, to_html


def site_path(repo_path: str) -> str:
    """Where a repo Markdown page lives on the site. Every page is a folder index, so its address ends in a slash on any host."""
    if repo_path == "README.md":
        return "index.html"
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


CATALOG_NAME = brand.NAME
ISO_DATE = re.compile(r"^\d{4}(-\d{2}(-\d{2})?)?$")


def dataset_ld(node: Dict[str, Any], address: str, base_url: str, vertical: str) -> Dict[str, Any]:
    """schema.org/Dataset for one catalogued source: the publisher's dataset, described here, hosted there."""
    description = " ".join(str(node.get("description") or "").split())
    if len(description) < 50:  # the vocabulary wants a real sentence
        description = "%s, published by %s. %s" % (node.get("name", ""), node.get("publisher", ""), description)
    data: Dict[str, Any] = {
        "@type": "Dataset",
        "name": node.get("name", ""),
        "description": description[:4900],
        "url": address,
        "keywords": [k for k in (vertical, "financial data", "financial dataset") if k],
        "isAccessibleForFree": node.get("status") != "blocked",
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


def _command_blocks(fragment: str) -> str:
    """Fenced shell commands get the copy button that commands have everywhere else."""

    def block(m: re.Match[str]) -> str:
        text = html.unescape(m.group(1))
        return pages.command(text.splitlines(), "\n".join(re.sub(r"\s+#.*$", "", line) for line in text.splitlines()))

    return re.sub(r'<pre><code class="shell">(.*?)</code></pre>', block, fragment, flags=re.S)


class Site:
    """Every page of the site by its address (``""``, ``browse/``, ``sources/banking/fdic-failed-banks/``)."""

    def __init__(self, g: Dict[str, Any], base_url: str = ""):
        self.g, self.base_url = g, base_url.rstrip("/")
        self.c = pages.Catalogue(g)
        self.markdown = markdown_pages(g)
        self.files = {path: site_path(path) for path in self.markdown}
        self.collections = [(spec, render.select(list(self.c.nodes), spec["filter"])) for spec in render.load_collections()]
        self.by_address = {self.address(path): path for path in self.markdown if path != "README.md"}

    def address(self, repo_path: str) -> str:
        return self.files[repo_path][: -len("index.html")]

    def addresses(self) -> List[str]:
        return ["", "browse/", "map/", *sorted(self.by_address)]

    def changed(self, address: str) -> str:
        """The day a source was last tested, for the sitemap."""
        node = self.c.by_id.get(address.rstrip("/").rsplit("/", 1)[-1]) if address.count("/") == 3 else None
        return str(((node or {}).get("test") or {}).get("tested_at") or "")[:10]

    def html(self, address: str) -> Optional[str]:
        """The page at ``address``, or None if there is none."""
        root, base = "../" * address.count("/"), self.base_url
        if address == "":
            return front.home(self.c, self.collections, root, base)
        if address == "browse/":
            return pages.browse(self.c, root, base)
        if address == "map/":
            return pages.map_page(self.c, root, base)
        path = self.by_address.get(address)
        if path is None:
            return None
        parts = address.rstrip("/").split("/")
        if address == "sources/":
            return pages.categories(self.c, root, base)
        if address == "collections/":
            return pages.collections_page(self.c, self.collections, root, base)
        if parts[0] == "collections":
            spec, nodes = next(item for item in self.collections if item[0]["slug"] == parts[1])
            intro = to_html("\n\n".join(spec.get("intro") or []), resolver(path, self.files))
            about = render.shorten(re.sub(r"<[^>]+>", "", html.unescape(intro)), 156)
            return pages.list_page(
                self.c, address, spec["title"], intro, nodes, [("Collections", "collections/")], about, root, base, "collections/"
            )
        if parts[0] == "sources" and len(parts) == 2:
            return pages.category(self.c, self.c.vertical[parts[1]], root, base)
        convert = lambda text: _command_blocks(to_html(text, resolver(path, self.files)))
        if parts[0] == "sources":
            node = self.c.by_id[parts[2]]
            ld = dataset_ld(node, "%s/%s" % (base, address), base, self.c.label(node["vertical"])) if base else None
            return pages.source(self.c, node, sections(self.markdown[path]), convert, ld, root, base)
        title, description = _title_and_description(self.markdown[path])
        title = dict(pages.DOCS).get(path, title)
        listed = {p: self.address(p) for p, _ in pages.DOCS if p in self.files}
        return pages.document(path, address, title, description, anchors(convert(self.markdown[path])), listed, root, base)

    def llms_txt(self) -> str:
        """A short map of the site for language models (https://llmstxt.org)."""
        h, base = self.c.head, self.base_url or "."
        lines = [
            "# %s" % brand.NAME,
            "",
            "> %s: %s public sources in %d countries, about %s of raw data. Each source has a page with its license, size, "
            "coverage and download command. Code: %s"
            % (brand.CLAIM, pages.number(h["sources"]), h["countries"], pages.compact(h["bytes"]), brand.GITHUB),
            "",
            "## Data",
            "",
            "- [Every source as JSON](%s/data/index.json): id, name, publisher, category, country, status, license, size" % base,
            "- [One source in full](%s/data/source/fomc-documents.json): replace the id for any other source" % base,
            "- [Parquet sample on Hugging Face](%s)" % brand.HUGGING_FACE,
            "- [Instructions for coding agents](%s/blob/main/AGENTS.md)" % brand.GITHUB,
            "",
            "## Categories",
            "",
        ]
        lines += ["- [%s](%s/sources/%s/): %s" % (v["label"], base, v["id"], v.get("about", "")) for v in self.c.verticals]
        lines += ["", "## Collections", ""]
        lines += [
            "- [%s](%s/collections/%s/): %s" % (spec["title"], base, spec["slug"], spec.get("for", "")) for spec, _ in self.collections
        ]
        return "\n".join(lines) + "\n"

    def sitemap(self) -> str:
        entries = []
        for address in self.addresses():
            day = self.changed(address)
            place = html.escape("%s/%s" % (self.base_url, address), quote=False)
            entries.append("<url><loc>%s</loc>%s</url>\n" % (place, "<lastmod>%s</lastmod>" % day if day else ""))
        head = '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
        return head + "".join(entries) + "</urlset>\n"


MOVED = """<!doctype html>
<html lang="en"><head><meta charset="utf-8"><title>Moved</title><meta name="robots" content="noindex">
<link rel="canonical" href="%s"><meta http-equiv="refresh" content="0; url=%s"></head>
<body><a href="%s">This page has moved.</a></body></html>
"""


def export(out: Path, base_url: str = "") -> int:
    """Write the static site into ``out`` (emptied first). Returns the number of files written."""
    out = Path(out)
    if out.exists():
        if not (out / ".ofd-site").exists() and any(out.iterdir()):
            raise SystemExit("%s exists and was not written by ./ofd site: refusing to empty it" % out)
        shutil.rmtree(out)
    out.mkdir(parents=True)
    written = 0

    def put(rel: str, text: str) -> None:
        nonlocal written
        target = out / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8")
        written += 1

    def copy(folder: Path, into: str) -> None:
        nonlocal written
        for item in sorted(folder.rglob("*")):
            if item.is_file() and item.suffix != ".html" and not item.name.startswith("."):
                target = out / into / item.relative_to(folder)
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(item, target)
                written += 1

    put(".ofd-site", "written by ./ofd site\n")
    put(".nojekyll", "")
    g = catalog.build_graph()
    g["version"] = catalog.signature()
    site = Site(g, base_url)

    copy(config.VIEWER, "")
    if (config.ROOT / "docs" / "assets").is_dir():
        copy(config.ROOT / "docs" / "assets", "docs/assets")
    for address in site.addresses():
        put(address + "index.html", site.html(address) or "")
    put("about/index.html", MOVED % ((site.base_url or "..") + "/", "../", "../"))  # the README's old page

    put("data/version.json", json.dumps({"version": g["version"], "live": False}))
    put("data/index.json", pages.index_json(site.c))
    put("data/graph.json", json.dumps(catalog.compact_graph(g), ensure_ascii=False))
    for node in site.c.nodes:
        put("data/source/%s.json" % node["id"], json.dumps(catalog.source_detail(g, node["id"]), ensure_ascii=False))
        if node.get("has_fetch"):
            put("data/code/%s.txt" % node["id"], catalog.fetch_path(node["id"]).read_text(encoding="utf-8"))

    put("llms.txt", site.llms_txt())
    # Crawlers read robots.txt only at the root of a host, so a site in a sub-folder does not get one:
    # the host's own robots.txt should name this site's sitemap.
    if not urllib.parse.urlparse(base_url).path.strip("/"):
        put("robots.txt", "User-agent: *\nAllow: /\n" + ("Sitemap: %s/sitemap.xml\n" % site.base_url if base_url else ""))
    if base_url:
        put("sitemap.xml", site.sitemap())
    return written
