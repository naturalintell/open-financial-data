"""Markdown to HTML, for the small dialect this project writes: headings, paragraphs, pipe
tables, flat lists, fenced code, inline code, links, images and bold. It is not a general
Markdown implementation.
"""

from __future__ import annotations

import html
import re
from typing import Callable, Dict, List, Optional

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
            shell = ' class="shell"' if stripped[3:].strip() in ("bash", "sh") else ""
            out.append("<pre><code%s>%s</code></pre>" % (shell, html.escape("\n".join(lines[i + 1 : j]), quote=False)))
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


def anchors(fragment: str) -> str:
    """The same HTML with an ``id`` on every second- and third-level heading, spelled the way GitHub spells it."""

    def mark(m: re.Match[str]) -> str:
        text = html.unescape(re.sub(r"<[^>]+>", "", m.group(2))).lower()
        slug = re.sub(r"[^\w\- ]", "", text).strip().replace(" ", "-")
        return '<h%s id="%s">%s</h%s>' % (m.group(1), html.escape(slug), m.group(2), m.group(1))

    return re.sub(r"<h([23])>(.*?)</h\1>", mark, fragment)


def sections(markdown: str) -> Dict[str, str]:
    """The text under each second-level heading, by its title. What comes before the first one is under ``""``."""
    found: Dict[str, str] = {}
    title, lines, fenced = "", [], False  # type: str, List[str], bool
    for line in markdown.splitlines():
        if line.startswith("```"):
            fenced = not fenced
        if line.startswith("## ") and not fenced:
            found[title] = "\n".join(lines).strip()
            title, lines = line[3:].strip(), []
        else:
            lines.append(line)
    found[title] = "\n".join(lines).strip()
    return found
