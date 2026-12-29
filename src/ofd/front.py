"""The front page: the picture of all sources, the fields, six real records, the comparison and how to use it.

The words live in ``viewer/home.html``; ``[[name]]`` marks what is filled in here. ``viewer/samples.json`` holds the
six records under "A look inside", copied from the dataset on Hugging Face.
"""

from __future__ import annotations

import json
from collections import Counter
from typing import Any, Dict, List, Sequence, Tuple

from . import brand, config, dots
from .brand import esc, icon
from .pages import ROW_HEAD, Catalogue, Node, command, compact, day, number, row, short_name, source_address, template, words

RIVALS = (  # other bodies of financial text, by the tokens their makers report; all checked December 2026
    ("BloombergGPT's FinPile", 363e9, "Closed", "https://arxiv.org/abs/2303.17564"),
    ("BeanCounter", 159e9, "Open", "https://arxiv.org/abs/2409.17827"),
    ("Stanford's EDGAR filings", 152e9, "Open", "https://arxiv.org/abs/2606.18192"),
    ("Open-FinLLMs", 52e9, "Open", "https://arxiv.org/abs/2408.11878"),
)
QUESTIONS = (
    (
        "Is the data free?",
        "Yes, for {fetchers} of the {sources} sources, and the code and the catalog are open source. {setup} of those ask you to "
        "register for a free key first; "
        "their pages say how. The other {blocked} are listed so that the picture is complete: they are paywalled, or their terms "
        "forbid automatic download.",
    ),
    (
        "Where is the data stored?",
        "With its publishers: the SEC, central banks, statistical offices, courts, exchanges. The code downloads it from them to "
        "your computer. "
        "A ready-made sample of the openly licensed sources is on Hugging Face as Parquet files.",
    ),
    (
        "Can I republish the data or train a model on it?",
        "It depends on the source, so each one states its license. {open} of them allow you to republish the data, {conditional} "
        "allow it under conditions, "
        "and the rest are unclear or for your own use only. This is our reading of the terms, not legal advice.",
    ),
    (
        "What formats does it come in?",
        "The publisher's own: CSV, JSON, XML, Parquet, PDF, HTML or ZIP. The download code saves the files as published and changes "
        "nothing.",
    ),
    (
        "Does the download code work?",
        "{tested} of the {fetchers} downloaders returned real data in their last live test, and every page shows the date and the "
        "result. {failed} are failing at the moment and say so.",
    ),
    (
        "How do you know the sizes?",
        "They are estimates. Each page shows the arithmetic, and content that repeats another source is left out of the token counts.",
    ),
)


TRIES = ("10-K", "mortgage", "FOMC", "order book", "inflation", "sanctions", "patents")


def sky(c: Catalogue) -> str:
    """Every source as a dot, colored by field. ``viewer/home.js`` names the dot under the pointer: ``data-rows`` gives
    each dot's place in ``data/index.json``."""
    place = {n["id"]: i for i, n in enumerate(c.nodes)}
    field = {v["id"]: g["id"] for g in c.groups for v in c.fields[g["id"]]}
    members = {g["id"]: [] for g in c.groups}  # type: Dict[str, List[Tuple[str, float]]]
    for n in c.nodes:
        members[field[n["vertical"]]].append((n["id"], float((n.get("size") or {}).get("bytes_estimate") or 0)))
    found = dots.picture(list(members.items()))
    if not found:
        return ""
    left, top = min(x - r for x, _, r, _ in found.values()) - 12, min(y - r for _, y, r, _ in found.values()) - 34
    right, bottom = max(x + r for x, _, r, _ in found.values()) + 12, max(y + r for _, y, r, _ in found.values()) + 8
    groups = []
    for group in c.groups:
        if group["id"] not in found:
            continue
        x, y, reach, spots = found[group["id"]]
        x, y, arc = x - left, y - top, reach + 8
        groups.append(
            '<g class="f-%s" data-rows="%s">%s</g><path id="arc-%s" fill="none" d="M%.1f %.1fA%.1f %.1f 0 0 1 %.1f %.1f"/>'
            '<a href="{{root}}sources/#%s"><text><textPath href="#arc-%s" startOffset="50%%">%s <tspan>%s</tspan></textPath></text></a>'
            % (
                group["id"],
                ",".join(str(place[sid]) for _, _, _, sid in spots),
                "".join('<circle cx="%.1f" cy="%.1f" r="%.1f"/>' % (dx - left, dy - top, r) for dx, dy, r, _ in spots),
                group["id"],
                x - arc,
                y,
                arc,
                arc,
                x + arc,
                y,
                group["id"],
                group["id"],
                esc(group["label"]),
                number(len(spots)),
            )
        )
    label = "%s sources as dots, in a ball for each field" % number(len(c.nodes))
    return '<svg viewBox="0 0 %.0f %.0f" role="group" aria-label="%s">%s</svg>' % (right - left, bottom - top, label, "".join(groups))


def directory(c: Catalogue) -> str:
    """Every category under its field, with its number of sources."""
    out = []
    for group in c.groups:
        members = c.fields[group["id"]]
        items = "".join(
            '<li><a href="{{root}}sources/%s/">%s<span>%s</span><b>%s</b></a></li>'
            % (v["id"], icon(v.get("icon") or "database"), esc(v.get("short") or v["label"]), number(c.count[v["id"]]))
            for v in members
        )
        if items:
            total = sum(c.count[v["id"]] for v in members)
            out.append(
                '<div class="field f-%s"><h3>%s<span>%s</span></h3><ul>%s</ul></div>'
                % (group["id"], esc(group["label"]), number(total), items)
            )
    return '<div class="dir">%s</div>' % "".join(out)


def bars(c: Catalogue) -> str:
    """The text in this dataset next to other financial corpora, to scale."""
    own = c.head["text_tokens"]
    rows = [(brand.NAME, own, "Open", ""), *sorted(RIVALS, key=lambda r: -r[1])]
    return '<div class="bars">%s</div>' % "".join(
        '<div%s><span>%s</span><b>%s</b><span class="muted">%s</span><span class="bar"><i style="width:%.2f%%"></i></span></div>'
        % (
            ' class="own"' if not link else "",
            '<a href="%s">%s</a>' % (link, esc(name)) if link else esc(name),
            words(n),
            state,
            100 * n / own,
        )
        for name, n, state, link in rows
    )


# ---------------------------------------------------------------- a look inside


def _columns(values: Sequence[Tuple[Any, float]], unit: str, named: Sequence[Any]) -> str:
    """Upright bars, one per year, with the years in ``named`` written underneath."""
    width, height, gap = 320.0, 176.0, 2.0
    step, top = width / len(values), max(v for _, v in values)
    parts = []
    for i, (year, value) in enumerate(values):
        tall = max(1.0, height * max(0.0, value) / top)
        x, w = i * step + gap / 2, step - gap
        r = min(2.5, tall, w / 2)
        parts.append(
            '<path d="M%.1f %.1fv%.1fq0 -%.1f %.1f -%.1fh%.1fq%.1f 0 %.1f %.1fv%.1fz"><title>%s: %s</title></path>'
            % (x, 16 + height, -(tall - r), r, r, r, w - 2 * r, r, r, r, tall - r, year, unit % value)
        )
        if year in named:
            side = "start" if i == 0 else "end" if i == len(values) - 1 else "middle"
            at = x if i == 0 else x + w if i == len(values) - 1 else x + w / 2
            parts.append('<text x="%.1f" y="212" text-anchor="%s">%s</text>' % (at, side, year))
    return '<svg class="plot" viewBox="0 0 320 216" aria-hidden="true">%s</svg>' % "".join(parts)


def _line(months: Sequence[Tuple[str, float]]) -> str:
    """A yield over time, with its first, lowest and latest value written on it."""
    width, base = 320.0, 192.0
    top = max(v for _, v in months)
    at = [(i * width / (len(months) - 1), base - 160 * v / top) for i, (_, v) in enumerate(months)]
    low, last = min(range(len(months)), key=lambda i: months[i][1]), len(months) - 1
    drawn = "M" + "L".join("%.1f %.1f" % p for p in at)
    roof = min(y for x, y in at if x < 34)
    marks = ""
    for i, x, y, side in ((0, 0, roof - 9, "start"), (low, at[low][0] - 9, at[low][1] + 3, "end"), (last, width, at[last][1] - 13, "end")):
        marks += '<circle cx="%.1f" cy="%.1f" r="4.5"/><text class="v" x="%.1f" y="%.1f" text-anchor="%s">%.1f%%</text>' % (
            min(max(at[i][0], 4), width - 4),
            at[i][1],
            x,
            y,
            side,
            months[i][1],
        )
    for i, side in ((0, "start"), (low, "middle"), (last, "end")):
        marks += '<text x="%.1f" y="212" text-anchor="%s">%s</text>' % (at[i][0], side, months[i][0][:4])
    return (
        '<svg class="plot line" viewBox="0 0 320 216" aria-hidden="true"><path class="wash" d="%sL%.0f %.0fL0 %.0fz"/>'
        '<path d="%s"/>%s</svg>' % (drawn, width, base, base, drawn, marks)
    )


def inside(c: Catalogue) -> str:
    """Six real records, one per field, each leading to its source."""
    path = config.VIEWER / "samples.json"
    if not path.exists():
        return ""
    data = json.loads(path.read_text(encoding="utf-8"))
    profit = [(year, value) for year, value in data["companies"]["years"] if value > 0]
    yields, coal = data["markets"]["months"], data["research"]["years"]
    loans = "".join(
        "<tr><td>%s</td><td>$%s</td><td>$%s</td><td>%s%%</td></tr>"
        % (state, number(loan), number(home), ("%.3f" % rate).rstrip("0").rstrip("."))
        for state, loan, home, rate, _ in data["credit"]["loans"]
    )
    duties = "".join("<p>%s</p>" % esc(line) for line in data["law"]["duties"])
    shown = {
        "companies": (
            "NVIDIA's profit reached $%.0f billion" % profit[-1][1],
            "Yearly net income from its 10-K filings, by the year the fiscal year ended.",
            _columns(profit, "$%.1f billion", (profit[0][0], profit[-1][0])),
        ),
        "markets": (
            "The 10-year Treasury yield since %s" % yields[0][0][:4],
            "Monthly average of the US Treasury's daily rates.",
            _line([(m, v) for m, v in yields]),
        ),
        "credit": (
            "Home loans, one row each",
            "The mortgages that US lenders report: amount, home value, rate and more.",
            "<table><tr><th>State</th><th>Loan</th><th>Home value</th><th>Rate</th></tr>%s</table>" % loans,
        ),
        "economy": (
            "The Fed's own words",
            "From the minutes of the meeting that ended %s." % day(data["economy"]["date"]),
            '<blockquote class="paper">%s</blockquote>' % esc(data["economy"]["text"]),
        ),
        "law": (
            "America's first tariff, July 4, 1789",
            "US laws as enacted, from the first Congress on, as text.",
            '<div class="paper old">%s</div>' % duties,
        ),
        "research": (
            "Britain's coal power fell from %.0f%% to %.1f%%" % (max(v for _, v in coal), coal[-1][1]),
            "Share of its electricity made from coal, by year.",
            _columns([(y, v) for y, v in coal], "%.1f%%", (coal[0][0], coal[-1][0])),
        ),
    }
    out = []
    for group in c.groups:
        field = group["id"]
        node = c.by_id.get((data.get(field) or {}).get("source"))
        if field not in shown or node is None:
            continue
        title, about, drawing = shown[field]
        out.append(
            '<article class="peep f-%s"><p class="tag">%s</p><h3>%s</h3><p>%s</p><div class="show">%s</div>'
            '<a href="{{root}}%s">%s</a></article>'
            % (field, esc(group["label"]), esc(title), esc(about), drawing, source_address(node), esc(short_name(node.get("name"), 46)))
        )
    return "".join(out)


# ---------------------------------------------------------------- the page


def home(c: Catalogue, collections: Sequence[Tuple[Dict[str, Any], List[Node]]] = (), root: str = "", base_url: str = "") -> str:
    h = c.head
    terms = Counter((n.get("license") or {}).get("redistribution") for n in c.nodes if n["status"] != "blocked")
    totals = [
        (number(h["sources"]), "public sources"),
        (str(h["countries"]), "countries"),
        (compact(h["bytes"]), "of raw data"),
        (words(h["text_tokens"]), "tokens of text"),
        (number(h["fetchers"]), "Python downloaders"),
    ]
    figures = {
        "sources": number(h["sources"]),
        "setup": h["needs_setup"],
        "blocked": h["blocked"],
        "open": terms["yes"],
        "conditional": terms["conditional"],
        "tested": number(h["tested"]),
        "fetchers": number(h["fetchers"]),
        "failed": h["failed"],
    }
    questions = [(q, a.format(**figures)) for q, a in QUESTIONS]
    sample = ["git clone %s" % brand.GITHUB, "cd open-financial-data", "./ofd search mortgage", "./ofd fetch fomc-documents --limit 5"]
    python = [
        "from datasets import load_dataset",
        "",
        'fomc = load_dataset("naturalinc/open-financial-data",',
        '                    "fomc-documents", split="train")',
    ]
    ask = ["Read AGENTS.md. Download every Fed and ECB speech since 2000", "and tell me which licenses apply."]
    body = template(
        "home.html",
        {
            "sources": number(h["sources"]),
            "countries": str(h["countries"]),
            "github": brand.GITHUB,
            "hugging_face": brand.HUGGING_FACE,
            "maker": brand.maker("A work of"),
            "tries": " ".join('<a href="{{root}}browse/?q=%s">%s</a>' % (word.replace(" ", "%20"), word) for word in TRIES),
            "sky": sky(c),
            "totals": "".join("<div><dt>%s</dt><dd>%s</dd></div>" % (what, value) for value, what in totals),
            "directory": directory(c),
            "inside": inside(c),
            "text": words(h["text_tokens"]),
            "bars": bars(c),
            "known": ROW_HEAD + "".join(row(n) for n in c.known[:10]),
            "clone": command(sample),
            "python": command(python),
            "ask": command(ask),
            "collections": "".join(
                '<li><a href="{{root}}collections/%s/">%s</a><span>%s</span></li>'
                % (spec["slug"], esc(spec["title"]), esc(spec.get("for", "")))
                for spec, _ in collections
            ),
            "questions": "".join("<div><h3>%s</h3><p>%s</p></div>" % (esc(q), esc(a)) for q, a in questions),
        },
    )
    description = (
        "The largest open financial dataset: %s public sources of SEC filings, market prices, macro, banking, crypto and legal data. "
        "License, size and Python download code." % number(h["sources"])
    )
    ld = [
        {
            "@type": "DataCatalog",
            "name": brand.NAME,
            "description": description,
            "url": base_url.rstrip("/") + "/",
            "license": "https://creativecommons.org/licenses/by/4.0/",
            "isAccessibleForFree": True,
            "keywords": ["financial datasets", "financial data", "SEC filings", "stock market data", "economic data", "alternative data"],
            "creator": brand.maker_ld(),
            "sameAs": [brand.GITHUB, brand.HUGGING_FACE],
        },
        {
            "@type": "FAQPage",
            "mainEntity": [{"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": a}} for q, a in questions],
        },
    ]
    title = "Open Financial Data: %s free financial datasets" % number(h["sources"])
    return brand.page(title, description, body, root, "", base_url, ld, icons=("check",), cls="front", scripts=("home.js",))
