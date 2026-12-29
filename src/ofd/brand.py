"""The look every page of the site shares: names, links, icons, page head, header and footer.

This is an open dataset, not a product: no logo of its own and no slogans. Its look comes from
the data, with one color for each of the six fields of finance. Every page says that it is a
work of Natural Intelligence, with the company's logo and addresses. The style sheet is ``viewer/style.css``;
the icon sheet sits next to it.
"""

from __future__ import annotations

import html
import json
import re
from functools import lru_cache
from typing import Any, Dict, List, Optional, Sequence, Tuple

from . import config

NAME = "Open Financial Data"
CLAIM = "The largest open financial dataset"
GITHUB = config.PROJECT_URL
HUGGING_FACE = "https://huggingface.co/datasets/naturalinc/open-financial-data"

MAKER = "Natural Intelligence"
MAKER_SITE = "https://natural.inc/"
MAKER_LINKS = (
    ("Website", MAKER_SITE),
    ("X", "https://x.com/naturalintelinc"),
    ("GitHub", "https://github.com/naturalintell"),
    ("Hugging Face", "https://huggingface.co/naturalinc"),
)


def esc(text: Any) -> str:
    return html.escape(str(text if text is not None else ""))


def icon(name: str, cls: str = "") -> str:
    """An icon from ``viewer/icons.svg``. :func:`sprite` puts the drawing itself into the page."""
    return '<svg class="i%s" aria-hidden="true"><use href="#i-%s"/></svg>' % (" " + cls if cls else "", name)


@lru_cache(maxsize=1)
def _symbols() -> Dict[str, str]:
    path = config.VIEWER / "icons.svg"
    if not path.exists():
        return {}
    return {
        m.group(1): m.group(0).replace('id="%s"' % m.group(1), 'id="i-%s"' % m.group(1), 1)
        for m in re.finditer(r'<symbol id="([\w-]+)".*?</symbol>', path.read_text(encoding="utf-8"), re.S)
    }


def sprite(page: str, extra: Sequence[str] = ()) -> str:
    """The drawings of the icons ``page`` uses, once each, so that no icon arrives late."""
    used = set(re.findall(r'href="#i-([\w-]+)"', page)) | set(extra)
    found = "".join(drawing for name, drawing in _symbols().items() if name in used)
    return '<svg width="0" height="0" style="position:absolute" aria-hidden="true">%s</svg>' % found if found else ""


def json_ld(data: Any) -> str:
    """A schema.org block for the page head. ``</`` cannot close the script early."""
    return '<script type="application/ld+json">%s</script>\n' % json.dumps(data, ensure_ascii=False).replace("</", "<\\/")


def maker_ld() -> Dict[str, Any]:
    return {
        "@type": "Organization",
        "name": MAKER,
        "url": MAKER_SITE,
        "sameAs": [address for _, address in MAKER_LINKS if address != MAKER_SITE],
    }


NAV = (
    ("Browse", "browse/"),
    ("Categories", "sources/"),
    ("Collections", "collections/"),
    ("Docs", "docs/using-the-data/"),
)


def star() -> str:
    """The link to the repository. ``viewer/site.js`` fills in the live count of stars."""
    return '<a class="star" href="%s" aria-label="Star on GitHub">%sStar<span class="n" data-stars hidden></span></a>' % (
        GITHUB,
        icon("github"),
    )


def maker(prefix: str = "", light: bool = False) -> str:
    """The company's logo and name, linked. ``light`` is the logo for dark ground."""
    return '<a class="maker" href="%s">%s<img src="{{root}}natural-intelligence%s.png" alt="" width="22" height="22"><b>%s</b></a>' % (
        MAKER_SITE,
        "<span>%s</span>" % esc(prefix) if prefix else "",
        "-light" if light else "",
        MAKER,
    )


def header(current: str = "") -> str:
    """The name, the pages, Hugging Face and the star. On a narrow screen the pages move into a menu that opens without a script."""
    links = "".join(
        '<a href="{{root}}%s"%s>%s</a>' % (address, ' aria-current="page"' if address == current else "", label) for label, address in NAV
    )
    logo = '<img src="{{root}}huggingface.svg" alt="" width="24" height="22">'
    return (
        '<a class="skip" href="#main">Skip to content</a><header class="top"><div class="wrap">'
        '<a class="name" href="{{root}}">%s</a><nav aria-label="Main">%s</nav>'
        '<div class="acts"><a class="hf" href="%s" aria-label="Hugging Face" title="Hugging Face">%s</a>%s'
        '<details class="more"><summary aria-label="Menu">%s%s</summary><nav aria-label="Menu">%s<a href="%s">%sHugging Face</a>'
        '<a href="%s">%sGitHub</a></nav></details></div></div></header>'
        % (NAME, links, HUGGING_FACE, logo, star(), icon("menu"), icon("x"), links, HUGGING_FACE, logo, GITHUB, icon("github"))
    )


def footer() -> str:
    def column(title: str, links: Sequence[Tuple[str, str]]) -> str:
        items = "".join('<li><a href="%s">%s</a></li>' % (address, esc(label)) for label, address in links)
        return "<div><h2>%s</h2><ul>%s</ul></div>" % (esc(title), items)

    data = (
        ("Browse all sources", "{{root}}browse/"),
        ("Categories", "{{root}}sources/"),
        ("Collections", "{{root}}collections/"),
        ("Hugging Face", HUGGING_FACE),
        ("GitHub", GITHUB),
    )
    docs = (
        ("Using the data", "{{root}}docs/using-the-data/"),
        ("How sizes are estimated", "{{root}}docs/methodology/"),
        ("Sources that need a key", "{{root}}catalog/setup/"),
        ("Access policy", "{{root}}docs/access-policy/"),
        ("Add a source", "{{root}}docs/adding-a-source/"),
    )
    return (
        '<footer class="foot"><div class="wrap"><div><a class="name" href="{{root}}">%s</a>'
        "<p>Free and open source. The data stays with its publishers, under their terms. Sizes are "
        "estimates.</p>%s</div>%s%s%s</div></footer>"
        % (NAME, maker("A work of", light=True), column("Data", data), column("Docs", docs), column(MAKER, MAKER_LINKS))
    )


SHELL = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title}</title>
<meta name="description" content="{description}">
<meta name="theme-color" content="#ffffff">
<link rel="icon" href="{{{{root}}}}favicon.svg" type="image/svg+xml">
<link rel="icon" href="{{{{root}}}}favicon.png" type="image/png" sizes="96x96">
<link rel="apple-touch-icon" href="{{{{root}}}}apple-touch-icon.png">
<link rel="preload" href="{{{{root}}}}fonts/public-sans.woff2" as="font" type="font/woff2" crossorigin>
<link rel="stylesheet" href="{{{{root}}}}style.css">
<meta property="og:type" content="{kind}">
<meta property="og:site_name" content="Open Financial Data">
<meta property="og:title" content="{title}">
<meta property="og:description" content="{description}">
<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:site" content="@naturalintelinc">
{head}</head>
<body{body_class}>
{sprite}{header}
<main id="main">
{body}
</main>
{footer}
<script src="{{{{root}}}}site.js" defer></script>
{scripts}</body>
</html>
"""


def page(
    title: str,
    description: str,
    body: str,
    root: str,
    address: str = "",
    base_url: str = "",
    ld: Optional[List[Dict[str, Any]]] = None,
    current: str = "",
    scripts: Sequence[str] = (),
    icons: Sequence[str] = (),
    cls: str = "",
    kind: str = "website",
    foot: bool = True,
) -> str:
    """A whole page. ``root`` leads from the page back to the site's first folder; ``address`` is its place under ``base_url``."""
    head = ""
    if base_url:
        full = "%s/%s" % (base_url.rstrip("/"), address)
        image = "%s/share.png" % base_url.rstrip("/")
        head += '<link rel="canonical" href="%s">\n<meta property="og:url" content="%s">\n' % (esc(full), esc(full))
        head += '<meta property="og:image" content="%s">\n<meta property="og:image:width" content="1200">\n' % esc(image)
        head += '<meta property="og:image:height" content="630">\n<meta property="og:image:alt" content="%s: %s">\n' % (NAME, CLAIM.lower())
        head += '<meta name="twitter:image" content="%s">\n' % esc(image)
    for block in ld or []:
        head += json_ld({"@context": "https://schema.org", **block})
    top, bottom = header(current), footer() if foot else ""
    text = SHELL.format(
        title=esc(title),
        description=esc(description),
        head=head,
        kind=kind,
        body_class=' class="%s"' % cls if cls else "",
        sprite=sprite(top + body + bottom, icons),
        header=top,
        body=body,
        footer=bottom,
        scripts="".join('<script src="{{root}}%s" defer></script>\n' % name for name in scripts),
    )
    return text.replace("{{root}}", root)
