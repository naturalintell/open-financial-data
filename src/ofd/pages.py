"""The pages of the site: front page, explorer, source, category, collection and document pages.

Everything here is a pure function of the graph (:func:`ofd.catalog.build_graph`), so
``./ofd serve`` can answer with a page built that moment and ``./ofd site`` can write the
same page to a file. The words of the front page and the explorer live in
``viewer/home.html`` and ``viewer/browse.html``; ``[[name]]`` marks what is filled in here.
"""

from __future__ import annotations

import json
import re
from collections import Counter
from typing import Any, Callable, Dict, Iterable, List, Optional, Sequence, Tuple

from . import brand, catalog, config, render
from .brand import esc, icon
from .tokens import human, human_bytes

Node = Dict[str, Any]

STATUS = {
    "tested": ("ok", "Tested live"),
    "needs_setup": ("key", "Free key needed"),
    "failed": ("bad", "Failing"),
    "blocked": ("off", "No download"),
    "untested": ("off", "Untested"),
}
LICENSE = {
    "yes": ("ok", "Open", "You may republish the data."),
    "conditional": ("mid", "Conditions", "You may republish some of it, or under conditions. Read the notes."),
    "unknown": ("off", "Unclear", "The publisher does not say. Ask before you republish."),
    "no": ("bad", "Private use", "You may use the data but not republish it."),
}
KIND = {"text": "Text", "tabular": "Tables", "mixed": "Text and tables"}
PLACE = {
    "Global": "Worldwide",
    "EU": "European Union",
    "US": "United States",
    "GB": "United Kingdom",
}
KEYS = (  # what a join key is called, and the words that name it in a record's identifiers
    ("CIK", r"\bcik\b", "SEC company number"),
    ("LEI", r"\blei\b", "Legal entity identifier"),
    ("ISIN", r"\bisin\b", "Security, worldwide"),
    ("CUSIP", r"\bcusip\b", "Security, US"),
    ("Ticker", r"\bticker\b", "Listed share"),
    ("FIPS", r"\bfips\b", "US state and county"),
    ("RSSD", r"\brssd\b", "Federal Reserve bank ID"),
    ("EIN", r"\bein\b", "US tax number"),
    ("NAICS", r"\bnaics\b", "Industry"),
    ("DOI", r"\bdoi\b", "Research paper"),
)


def compact(n: float) -> str:
    """``288.9 TB`` and ``50 TB``, not ``50.0 TB``."""
    return human_bytes(n).replace(".0 ", " ")


def words(n: float) -> str:
    text = human(n).replace(".0", "")
    return text.replace("T", " trillion").replace("B", " billion").replace("M", " million") if text[-1:] in "TBM" else text


def number(n: Any) -> str:
    return format(int(n or 0), ",")


def flag(jurisdiction: Any) -> str:
    """The flag of a two-letter place code, as an emoji; a globe for sources that cover the world."""
    place = catalog.country_of(jurisdiction) or ""
    if len(place) == 2 and place.isalpha() and place.isupper():
        return "".join(chr(0x1F1E6 + ord(c) - 65) for c in place)
    return "🌐"


def short_name(name: Any, limit: int = 0) -> str:
    """A source's name without the long parenthesis some carry at the end."""
    text = " ".join(str(name or "").split())
    if len(text) > 58:
        text = re.sub(r"\s*\([^()]{12,}\)?$", "", text) or text
    return render.shorten(text, limit) if limit else text


class Catalogue:
    """The graph with the lookups every page needs."""

    def __init__(self, g: Dict[str, Any]):
        self.g = g
        self.nodes: List[Node] = catalog.real_nodes(g)
        self.by_id = {n["id"]: n for n in self.nodes}
        self.head = render.headline(g["stats"])
        self.verticals = [v for v in g["taxonomy"]["verticals"] if any(n.get("vertical") == v["id"] for n in self.nodes)]
        self.vertical = {v["id"]: v for v in self.verticals}
        self.groups = g["taxonomy"].get("groups") or [{"id": "", "label": "All"}]
        self.count = Counter(n.get("vertical") for n in self.nodes)
        self.field = {v["id"]: v.get("group", "") for v in self.verticals}
        self.fields = {g["id"]: [v for v in self.verticals if v.get("group", "") == g["id"]] for g in self.groups}
        self.featured = [sid for sid in render.featured() if sid in self.by_id]
        rank = {sid: i for i, sid in enumerate(self.featured)}
        self.nodes.sort(key=lambda n: (rank.get(n["id"], 9999), -n["quality"]["score"], -float(n["counted_tokens"] or 0), n["id"]))
        self.known = [self.by_id[sid] for sid in self.featured]
        self.incoming: Dict[str, List[Dict[str, Any]]] = {}
        for e in g["edges"]:
            self.incoming.setdefault(e["target"], []).append(e)

    def label(self, vertical: Any) -> str:
        return self.vertical.get(vertical, {}).get("label") or str(vertical or "")

    def short(self, vertical: Any) -> str:
        return self.vertical.get(vertical, {}).get("short") or self.label(vertical)


# ---------------------------------------------------------------- pieces


def license_mark(n: Node) -> str:
    kind, label, _ = LICENSE.get((n.get("license") or {}).get("redistribution"), LICENSE["unknown"])
    return '<span class="lic %s">%s</span>' % (kind, esc(label))


def status_mark(n: Node) -> str:
    kind, label = STATUS.get(n["status"], STATUS["untested"])
    return '<span class="st %s">%s</span>' % (kind, esc(label))


def size_text(n: Node) -> str:
    size = float((n.get("size") or {}).get("bytes_estimate") or 0)
    return compact(size) if size else "—"


def source_address(n: Node) -> str:
    return "sources/%s/%s/" % (n["vertical"], n["id"])


ROW_HEAD = (
    '<div class="row head"><span></span><span>Source</span><span class="row-s">Size</span><span>License</span><span>Access</span></div>'
)


def row(n: Node, about: bool = False, on: bool = False) -> str:
    """One source in a list. ``viewer/explorer.js`` draws the same row: change both together."""
    return (
        '<a class="row%s" href="{{root}}%s" data-id="%s"><span class="row-f" title="%s">%s</span><span '
        'class="row-t"><b>%s</b><span>%s</span></span>'
        '<span class="row-s">%s</span>%s%s</a>'
        % (
            " on" if on else "",
            source_address(n),
            n["id"],
            esc(place(n)),
            flag(n.get("jurisdiction")),
            esc(short_name(n.get("name") or n["id"])),
            esc(render.shorten(n.get("description"), 150) if about else n.get("publisher") or ""),
            size_text(n),
            license_mark(n),
            status_mark(n),
        )
    )


def place(n: Node) -> str:
    code = str(n.get("jurisdiction") or "")
    return PLACE.get(code, code)


def command(lines: Sequence[str], copy: str = "") -> str:
    """A shell command to copy."""
    copy = copy or "\n".join(lines)
    text = "\n".join(re.sub(r"(\s+#.*)$", r"<i>\1</i>", esc(line)) for line in lines)
    return (
        '<div class="cmd"><pre><code>%s</code></pre><button type="button" data-copy="%s" aria-label="Copy the command">%s</button></div>'
        % (
            text,
            esc(copy),
            icon("copy"),
        )
    )


def day(stamp: Any) -> str:
    """``2026-12-20T...`` as ``Dec 20, 2026``."""
    m = re.match(r"(\d{4})-(\d\d)-(\d\d)", str(stamp or ""))
    if not m:
        return ""
    months = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
    return "%s %d, %s" % (months[int(m.group(2)) - 1], int(m.group(3)), m.group(1))


def facts(n: Node) -> str:
    """The table of facts beside a source."""
    _size, lic, acc, cov = n.get("size") or {}, n.get("license") or {}, n.get("access") or {}, n.get("coverage") or {}
    test, q = n.get("test") or {}, n["quality"]
    rows: List[Tuple[str, str]] = [
        ("License", "%s<small>%s</small>" % (license_mark(n), esc(render.shorten(lic.get("name"), 90)))),
        (
            "Size",
            "%s%s"
            % (size_text(n), "<small>%s tokens of text and tables</small>" % human(n["counted_tokens"]) if n["counted_tokens"] else ""),
        ),
        ("Covers", esc(render.shorten(" to ".join(str(x) for x in (cov.get("start"), cov.get("end")) if x) or "Not stated", 80))),
        ("Files", esc(", ".join(str(f) for f in n.get("formats") or []) or "Not stated")),
        ("Updates", esc(render.shorten(n.get("update_frequency") or "Not stated", 90))),
        (
            "Access",
            {
                "none": "No key needed",
                "api_key": "Free API key",
                "registration": "Free registration",
                "contact_email": "Your email in <code>.env</code>, which sec.gov and bls.gov ask for",
            }.get(acc.get("auth"), esc(acc.get("auth") or "")),
        ),
    ]
    if n["status"] == "tested":
        rows.append(
            (
                "Last test",
                "%s<small>%s in %d file%s, %s s</small>"
                % (
                    day(test.get("tested_at")),
                    compact(test.get("total_bytes") or 0),
                    test.get("n_files") or 0,
                    "" if test.get("n_files") == 1 else "s",
                    test.get("duration_s"),
                ),
            )
        )
    else:
        rows.append(("Status", status_mark(n)))
    rows.append(("Quality", "%s<small>%d out of 100</small>" % (q["grade"], q["score"])))
    return '<dl class="facts" data-part="facts">%s</dl>' % "".join("<div><dt>%s</dt><dd>%s</dd></div>" % kv for kv in rows)


def get_it(n: Node) -> str:
    """The command that downloads a source, or why there is none."""
    if not n.get("has_fetch"):
        why = (n.get("fetch") or {}).get("blocked_reason") or "This source cannot be downloaded by a program."
        return '<p class="note" data-part="cmd">%s</p>' % esc(render.shorten(why, 260))
    sample = (n.get("fetch") or {}).get("sample_limit") or 5
    return '<div data-part="cmd">%s</div>' % command(["./ofd fetch %s --limit %s" % (n["id"], sample)])


def panel(c: Catalogue, n: Node) -> str:
    """A source as the explorer shows it beside the list. ``explorer.js`` puts the same pieces together from the source's page."""
    return (
        '<h2><a href="{{root}}%s">%s</a></h2><p class="pub">%s %s</p><p class="lede">%s</p>%s%s'
        '<p class="panel-more"><a href="{{root}}%s">Full page</a><a href="%s">Publisher\'s site</a></p>'
        % (
            source_address(n),
            esc(short_name(n.get("name"))),
            flag(n.get("jurisdiction")),
            esc(n.get("publisher")),
            esc(render.shorten(n.get("description"), 260)),
            get_it(n),
            facts(n),
            source_address(n),
            esc(n.get("homepage")),
        )
    )


def side(c: Catalogue) -> str:
    """The list of categories, in their groups."""
    out = ['<a class="cat on" href="{{root}}browse/" data-cat=""><span>All sources</span><b>%s</b></a>' % number(len(c.nodes))]
    for group in c.groups:
        members = [v for v in c.verticals if v.get("group", "") == group["id"]]
        if members:
            out.append('<p class="cat-group">%s</p>' % esc(group["label"]))
        out += [
            '<a class="cat f-%s" href="{{root}}sources/%s/" data-cat="%s">%s<span>%s</span><b>%s</b></a>'
            % (
                group["id"],
                v["id"],
                v["id"],
                icon(v.get("icon") or "database"),
                esc(v.get("short") or v["label"]),
                number(c.count[v["id"]]),
            )
            for v in members
        ]
    return "".join(out)


def explorer(c: Catalogue, rows: int, selected: str = "") -> str:
    """The explorer, already filled in so that it reads without a script."""
    chosen = c.by_id.get(selected)

    def select(name: str, label: str, options: Iterable[Tuple[str, str]]) -> str:
        items = "".join('<option value="%s">%s</option>' % (esc(v), esc(t)) for v, t in options)
        return '<label class="pick"><span class="vh">%s</span><select data-f="%s"><option value="">%s</option>%s</select>%s</label>' % (
            label.split(":")[0],
            name,
            label,
            items,
            icon("chevron-down"),
        )

    places = Counter(catalog.country_of(n.get("jurisdiction")) for n in c.nodes)
    picks = "".join(
        (
            select("license", "Any license", [(k, LICENSE[k][1]) for k in ("yes", "conditional", "unknown", "no")]),
            select("place", "Any country", [(p, "%s %s" % (flag(p), PLACE.get(p, p))) for p, _ in places.most_common() if p]),
            select("kind", "Text and tables", KIND.items()),
            select("status", "Any access", [(k, STATUS[k][1]) for k in ("tested", "needs_setup", "failed", "blocked")]),
            select("sort", "Best first", [("bytes", "Largest first"), ("tokens", "Most text first"), ("name", "By name")]),
        )
    )
    return (
        '<div class="ex" data-explorer data-total="%d"><div class="ex-side">%s<p class="credit">%s</p></div><div '
        'class="ex-main"><div class="ex-bar">'
        '<label class="search">%s<span class="vh">Search the sources</span><input type="search" placeholder="Search %s sources" '
        'autocomplete="off" spellcheck="false"></label>'
        '<div class="picks">%s</div><p class="ex-count"><span data-count>%s sources</span><a href="{{root}}map/">See them on a '
        "map</a></p></div>"
        '%s<div class="rows" data-rows>%s</div></div><aside class="ex-panel" data-panel aria-live="polite">%s</aside></div>'
        % (
            len(c.nodes),
            side(c),
            brand.maker("A work of "),
            icon("search"),
            number(len(c.nodes)),
            picks,
            number(len(c.nodes)),
            ROW_HEAD,
            "".join(row(n, on=n is chosen) for n in c.nodes[:rows]),
            panel(c, chosen) if chosen else "",
        )
    )


def index_json(c: Catalogue) -> str:
    """What the explorer searches and lists: one short array per source, in the default order."""
    known = set(c.featured)
    fields = ["id", "name", "publisher", "vertical", "place", "flag", "status", "license", "kind", "bytes", "tokens", "known", "text"]
    rows = [
        [
            n["id"],
            short_name(n.get("name") or n["id"]),
            n.get("publisher") or "",
            n["vertical"],
            catalog.country_of(n.get("jurisdiction")),
            flag(n.get("jurisdiction")),
            n["status"],
            (n.get("license") or {}).get("redistribution") or "unknown",
            (n.get("size") or {}).get("kind"),
            int(float((n.get("size") or {}).get("bytes_estimate") or 0)),
            int(n.get("counted_tokens") or 0),
            int(n["id"] in known),
            " ".join(
                [render.shorten(n.get("description"), 160)] + [str(x) for x in (n.get("data_types") or []) + (n.get("identifiers") or [])]
            ),
        ]
        for n in c.nodes
    ]
    return json.dumps(
        {
            "version": c.g.get("version", ""),
            "fields": fields,
            "verticals": {v["id"]: v.get("short") or v["label"] for v in c.verticals},
            "rows": rows,
        },
        ensure_ascii=False,
        separators=(",", ":"),
    )


# ---------------------------------------------------------------- whole pages


def template(name: str, slots: Dict[str, str]) -> str:
    """A page body from ``viewer/`` with its ``[[slots]]`` filled in. A slot nobody fills is an error, not a blank."""
    text = (config.VIEWER / name).read_text(encoding="utf-8")
    text = re.sub(r"\[\[icon:([\w-]+)\]\]", lambda m: icon(m.group(1)), text)
    return re.sub(r"\[\[([\w:-]+)\]\]", lambda m: slots[m.group(1)], text)


def browse(c: Catalogue, root: str, base_url: str = "") -> str:
    h = c.head
    body = template(
        "browse.html",
        {"sources": number(h["sources"]), "explorer": explorer(c, 60, (c.featured or [""])[min(1, max(0, len(c.featured) - 1))])},
    )
    description = (
        "Search and filter %s public financial data sources by category, country, license and size, with the command that downloads each."
        % number(h["sources"])
    )
    return brand.page(
        "Browse %s financial datasets | %s" % (number(h["sources"]), brand.NAME),
        description,
        body,
        root,
        "browse/",
        base_url,
        current="browse/",
        scripts=["explorer.js"],
        icons=("check",),
        cls="fixed with-foot",
        foot=True,
    )


def map_page(c: Catalogue, root: str, base_url: str = "") -> str:
    body = template(
        "map.html", {"maker": brand.maker("A work of "), "sources": number(c.head["sources"]), "links": number(c.head["edges"])}
    )
    description = (
        "Every source as a dot, grouped by category and sized by how much text and data it holds, with the %s links between them."
        % number(c.head["edges"])
    )
    title = "Map of %s financial data sources | %s" % (number(c.head["sources"]), brand.NAME)
    return brand.page(title, description, body, root, "map/", base_url, scripts=["map.js"], cls="fixed", foot=False)


# ---------------------------------------------------------------- category, collection, source and document pages


def band(trail: Sequence[Tuple[str, str]], inner: str, field: str = "", sign: str = "") -> str:
    """The colored top of a page: where it is, its title and what it is about. ``sign`` is an icon in the field's color."""
    return '<div class="band%s"><div class="wrap">%s<div class="band-in">%s<div>%s</div></div></div></div>' % (
        " f-" + field if field else "",
        crumbs(trail) if trail else "",
        '<span class="sign">%s</span>' % icon(sign) if sign else "",
        inner,
    )


def crumbs(trail: Sequence[Tuple[str, str]]) -> str:
    return '<nav class="crumbs" aria-label="Breadcrumb">%s</nav>' % "".join(
        '<a href="{{root}}%s">%s</a>' % (address, esc(label)) for label, address in trail
    )


def crumbs_ld(trail: Sequence[Tuple[str, str]], here: str, base_url: str) -> Dict[str, Any]:
    items = [("Home", ""), *list(trail), (here, "")]
    found = []
    for i, (label, address) in enumerate(items, 1):
        item: Dict[str, Any] = {"@type": "ListItem", "position": i, "name": label}
        if i < len(items):
            item["item"] = "%s/%s" % (base_url.rstrip("/"), address)
        found.append(item)
    return {"@type": "BreadcrumbList", "itemListElement": found}


def list_page(
    c: Catalogue,
    address: str,
    title: str,
    intro: str,
    nodes: List[Node],
    trail: Sequence[Tuple[str, str]],
    description: str,
    root: str,
    base_url: str = "",
    current: str = "",
    after: str = "",
    link: str = "",
    field: str = "",
    sign: str = "",
) -> str:
    """A category or a collection: what it is, then every source in it."""
    open_nodes = [n for n in nodes if n["status"] != "blocked"]
    size = sum(float((n.get("size") or {}).get("bytes_estimate") or 0) for n in open_nodes)
    summary = "%s sources, about %s. %s can be downloaded with one command." % (
        number(len(nodes)),
        compact(size),
        number(sum(1 for n in nodes if n.get("has_fetch") and n["status"] in ("tested", "needs_setup"))),
    )
    about = '<h1>%s</h1><div class="intro-text">%s<p class="muted">%s%s</p></div>' % (
        esc(title),
        intro,
        esc(summary),
        ' <a href="{{root}}%s">Search and filter them</a>' % link if link else "",
    )
    rows = ROW_HEAD + "".join(row(n, about=True) for n in nodes)
    body = '%s<div class="wrap page"><div class="list">%s</div>%s</div>' % (band(trail, about, field, sign), rows, after)
    ld = [
        crumbs_ld(trail, title, base_url),
        {
            "@type": "CollectionPage",
            "name": title,
            "description": description,
            "url": "%s/%s" % (base_url.rstrip("/"), address),
            "mainEntity": {
                "@type": "ItemList",
                "numberOfItems": len(nodes),
                "itemListElement": [
                    {
                        "@type": "ListItem",
                        "position": i,
                        "name": short_name(n.get("name")),
                        "url": "%s/%s" % (base_url.rstrip("/"), source_address(n)),
                    }
                    for i, n in enumerate(nodes[:30], 1)
                ],
            },
        },
    ]
    return brand.page("%s | %s" % (title, brand.NAME), description, body, root, address, base_url, ld if base_url else [], current)


def category(c: Catalogue, vertical: Dict[str, Any], root: str, base_url: str = "") -> str:
    nodes = [n for n in c.nodes if n["vertical"] == vertical["id"]]
    title = vertical.get("title") or "%s data" % vertical["label"]
    near = [v for v in c.verticals if v.get("group") == vertical.get("group") and v["id"] != vertical["id"]]
    after = ""
    if near:
        after = '<section class="next"><h2>Related categories</h2><p class="near f-%s">%s</p></section>' % (
            c.field[vertical["id"]],
            "".join(
                '<a href="{{root}}sources/%s/">%s%s</a>' % (v["id"], icon(v.get("icon") or "database"), esc(v.get("short") or v["label"]))
                for v in near
            ),
        )
    names = ", ".join(short_name(n.get("name"), 40) for n in nodes[:2])
    description = render.shorten(
        "%d public sources of %s, each with its license, size and download code. Includes %s."
        % (len(nodes), title[0].lower() + title[1:] if not title[:2].isupper() else title, names),
        158,
    )
    return list_page(
        c,
        "sources/%s/" % vertical["id"],
        title,
        "<p>%s</p>" % esc(vertical.get("about") or ""),
        nodes,
        [("Categories", "sources/")],
        description,
        root,
        base_url,
        "sources/",
        after,
        "browse/?category=%s" % vertical["id"],
        c.field[vertical["id"]],
        vertical.get("icon") or "database",
    )


def categories(c: Catalogue, root: str, base_url: str = "") -> str:
    out = []
    for group in c.groups:
        items = "".join(
            '<li><a href="{{root}}sources/%s/">%s<h3>%s<span>%s</span></h3><p>%s</p></a></li>'
            % (v["id"], icon(v.get("icon") or "database"), esc(v["label"]), number(c.count[v["id"]]), esc(v.get("about") or ""))
            for v in c.fields[group["id"]]
        )
        if items:
            out.append(
                '<section class="cats f-%s" id="%s"><h2>%s</h2><ul>%s</ul></section>'
                % (group["id"], group["id"], esc(group["label"]), items)
            )
    about = '<h1>Financial data by category</h1><div class="intro-text"><p>%s public sources in %d categories.</p></div>' % (
        number(c.head["sources"]),
        len(c.verticals),
    )
    body = '%s<div class="wrap page">%s</div>' % (band([], about), "".join(out))
    description = (
        "%s public financial data sources in %d categories: company filings, stocks, bonds, banking, macro, crypto, real estate, "
        "law and more." % (number(c.head["sources"]), len(c.verticals))
    )
    return brand.page("Financial data by category | %s" % brand.NAME, description, body, root, "sources/", base_url, current="sources/")


def collections_page(c: Catalogue, collections: Sequence[Tuple[Dict[str, Any], List[Node]]], root: str, base_url: str = "") -> str:
    items = "".join(
        '<li><a href="{{root}}collections/%s/"><h3>%s<span>%s</span></h3><p>%s</p></a></li>'
        % (spec["slug"], esc(spec["title"]), number(len(nodes)), esc(spec.get("for", "")))
        for spec, nodes in collections
    )
    about = '<h1>Collections</h1><div class="intro-text"><p>Hand-picked lists for common needs.</p></div>'
    body = '%s<div class="wrap page"><section class="cats plain"><ul>%s</ul></section></div>' % (band([], about), items)
    description = (
        "Curated lists of open financial datasets: where to start, SEC EDGAR, text for LLM training, market and tick data, "
        "alternative data, macro and law."
    )
    return brand.page(
        "Collections of open financial datasets | %s" % brand.NAME,
        description,
        body,
        root,
        "collections/",
        base_url,
        current="collections/",
    )


def fit(name: str, about: str, limit: int = 65) -> str:
    """The fullest title that search engines still show whole; a long name stands alone."""
    choices = ("%s: %s | %s" % (name, about, brand.NAME), "%s: %s" % (name, about), "%s | %s" % (name, brand.NAME))
    return next((t for t in choices if len(t) <= limit), render.shorten(name, limit))


def related(c: Catalogue, n: Node) -> str:
    """The sources this one is linked to: the record's own choices first, then those that point here."""
    seen, items = {n["id"]}, []
    links = [(e.get("to"), e) for e in n.get("edges") or [] if isinstance(e, dict)] + [
        (e["source"], e) for e in c.incoming.get(n["id"], [])
    ]
    for other, e in links:
        node = c.by_id.get(other)
        if node is None or other in seen:
            continue
        seen.add(other)
        note = str(e.get("note") or "") or (str(e["via"]) if e.get("type") == "joins_on" and e.get("via") else "")
        note = "Shares: %s" % note if e.get("type") == "joins_on" and not e.get("note") and note else note
        items.append(
            '<li><a href="{{root}}%s">%s</a>%s</li>'
            % (
                source_address(node),
                esc(short_name(node.get("name"))),
                "<small>%s</small>" % esc(render.shorten(note, 140)) if note else "",
            )
        )
    if not items:
        return ""
    rest = (
        '<details class="fold"><summary>%d more</summary><ul class="rel">%s</ul></details>' % (len(items) - 8, "".join(items[8:]))
        if len(items) > 9
        else ""
    )
    if not rest:
        items = items[:9]
    keys = ""
    if n.get("identifiers"):
        keys = '<p class="muted">Identifiers it carries: %s.</p>' % esc(", ".join(str(i) for i in n["identifiers"]))
    return '<section><h2>Related sources</h2><ul class="rel">%s</ul>%s%s</section>' % ("".join(items[:8] if rest else items), rest, keys)


def source(
    c: Catalogue, n: Node, parts: Dict[str, str], convert: Callable[[str], str], ld: Optional[Dict[str, Any]], root: str, base_url: str = ""
) -> str:
    """The page of one source. ``parts`` are the sections of its generated Markdown page."""
    trail = [("Categories", "sources/"), (c.short(n["vertical"]), "sources/%s/" % n["vertical"])]
    name, fetch, setup, test = short_name(n.get("name") or n["id"]), n.get("fetch") or {}, n.get("manual_setup") or {}, n.get("test") or {}
    get = []
    if n.get("has_fetch"):
        sample = fetch.get("sample_limit") or 5
        first, full = "./ofd fetch %s --limit %s" % (n["id"], sample), "./ofd fetch %s" % n["id"]
        width = max(len(first), len(full)) + 3
        get.append(command([first.ljust(width) + "# a sample", full.ljust(width) + "# everything"], first))
        get.append(
            '<p class="muted">Run it in a <a href="{{root}}docs/using-the-data/">copy of the repository</a>. The files come '
            "straight from the publisher.</p>"
        )
        if setup.get("required"):
            names = ", ".join("<code>%s</code>" % esc(e) for e in setup.get("env") or [])
            get.append(
                "<h3>First, once</h3><p>%s</p>" % ("Add %s to <code>.env</code>:" % names if names else "This source needs a manual step:")
            )
            get.append("<ol>%s</ol>" % "".join("<li>%s</li>" % esc(step) for step in setup.get("steps") or []))
        if n["status"] == "failed":
            get.append(
                '<p class="note">The last live test, on %s, did not return data. The error is in <a '
                'href="%s/blob/main/%s/test.json">test.json</a>.</p>' % (day(test.get("tested_at")), brand.GITHUB, n["path"])
            )
        if fetch.get("full_fetch_notes"):
            get.append("<h3>Downloading everything</h3><p>%s</p>" % esc(fetch["full_fetch_notes"]))
    else:
        get.append('<p class="note">%s</p>' % esc(fetch.get("blocked_reason") or "This source cannot be downloaded by a program."))
        if setup.get("steps"):
            get.append("<h3>What a person can do</h3><ol>%s</ol>" % "".join("<li>%s</li>" % esc(step) for step in setup["steps"]))
    out = ["<section><h2>Get the data</h2>%s</section>" % "".join(get)]
    listed = test.get("files")
    files = [f for f in listed if isinstance(f, dict)] if isinstance(listed, list) else []
    if n["status"] == "tested" and files:
        shown = "".join(
            "<tr><td><code>%s</code></td><td>%s</td></tr>" % (esc(f.get("name")), compact(float(f.get("bytes") or 0))) for f in files[:6]
        )
        more = '<p class="muted">and %d more files</p>' % (len(files) - 6) if len(files) > 6 else ""
        preview = str(test.get("preview") or "").replace("\ufeff", "").strip()
        readable = preview and not preview.lstrip().lower().startswith(("<!doctype", "<html", "%pdf", "pk"))
        out.append(
            '<section><h2>What a sample contains</h2><table class="files">%s</table>%s%s</section>'
            % (shown, more, '<pre class="peek"><code>%s</code></pre>' % esc(preview) if readable else "")
        )
    for title, label in (
        ("How the text is built", ""),
        ("License", ""),
        ("Size and difficulty", "How the size was estimated"),
        ("Endpoints", ""),
    ):
        if parts.get(title):
            text = parts[title].replace("**How the size was estimated.** ", "")
            text = re.sub(r"\*\*Why difficulty (\d)\.\*\*", r"**Difficulty \1 of 5.**", text)
            out.append("<section><h2>%s</h2>%s</section>" % (label or title, convert(text)))
    out.append(related(c, n))
    if n.get("has_fetch"):
        out.append(
            '<details class="fold" data-code="%s"><summary>The download code</summary><pre '
            'class="peek"><code>Loading</code></pre></details>' % n["id"]
        )
    for title in ("Prior art", "Not yet listed"):
        if parts.get(title):
            out.append(
                '<details class="fold"><summary>%s</summary>%s</details>'
                % ({"Not yet listed": "Similar datasets not listed yet"}.get(title, title), convert(parts[title]))
            )
    links = (
        '<ul class="links"><li><a href="%s">Publisher\'s site</a></li><li><a href="%s/tree/main/%s">This entry on GitHub</a></li></ul>'
        % (esc(n.get("homepage")), brand.GITHUB, n["path"])
    )
    about = '<h1>%s</h1><p class="pub">%s %s</p><p class="say">%s</p>' % (
        esc(name),
        flag(n.get("jurisdiction")),
        esc(n.get("publisher")),
        esc(n.get("description")),
    )
    body = (
        '%s<div class="wrap page"><div class="cols"><div class="text">%s</div><aside><div class="box">%s</div>%s</aside></div></div>'
        "<template data-panel>%s</template>"
        % (
            band(trail, about, c.field.get(n["vertical"], ""), c.vertical.get(n["vertical"], {}).get("icon") or "database"),
            "".join(out),
            facts(n),
            links,
            panel(c, n),
        )
    )
    title = fit(name, "download, license and size" if n.get("has_fetch") else "license and access")
    blocks = [ld, crumbs_ld(trail, name, base_url)] if ld else []
    return brand.page(
        title,
        render.shorten(n.get("description"), 156),
        body,
        root,
        source_address(n),
        base_url,
        blocks,
        "sources/",
        icons=("check",),
        kind="article",
    )


DOCS = (
    ("docs/using-the-data.md", "Using the data"),
    ("catalog/setup.md", "Sources that need a key"),
    ("docs/methodology.md", "How sizes are estimated"),
    ("docs/access-policy.md", "Access policy"),
    ("docs/adding-a-source.md", "Adding a source"),
    ("CONTRIBUTING.md", "Contributing"),
    ("docs/how-it-was-built.md", "How it was built"),
    ("docs/viewer.md", "The website"),
    ("catalog/credits.md", "Credits"),
)


def document(
    path: str, address: str, title: str, description: str, body: str, addresses: Dict[str, str], root: str, base_url: str = ""
) -> str:
    """A page of documentation, with the list of the others beside it."""
    menu = "".join(
        '<a href="{{root}}%s"%s>%s</a>' % (addresses[p], ' aria-current="page"' if p == path else "", label)
        for p, label in DOCS
        if p in addresses
    )
    html = '<div class="wrap docs"><nav class="menu" aria-label="Documentation">%s</nav><article class="text">%s</article></div>' % (
        menu,
        body,
    )
    return brand.page(
        "%s | %s" % (title, brand.NAME),
        description,
        html,
        root,
        address,
        base_url,
        current="docs/using-the-data/" if path == DOCS[0][0] else "",
        icons=("check",),
        kind="article",
    )
