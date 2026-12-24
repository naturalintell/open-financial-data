"""Text extraction helpers for the Hugging Face build: HTML, XML and PDF to plain text.

Standard library only. PDF text needs the `pdftotext` program (Poppler) on PATH.
"""

import hashlib
import html as _html
import re
import subprocess
from html.parser import HTMLParser
from pathlib import Path

_VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source", "track", "wbr"}
_SKIP = {"script", "style", "noscript", "nav", "form", "button", "svg", "iframe", "select", "footer", "aside", "figure"}
_PARA = {"p", "div", "section", "article", "table", "ul", "ol", "dl", "blockquote", "pre", "main", "header"}
_HEAD = {"h1", "h2", "h3", "h4", "h5", "h6"}


class _Extractor(HTMLParser):
    """Collects the text under the first element that `want` accepts, minus anything `drop` accepts."""

    def __init__(self, want=None, drop=None):
        super().__init__(convert_charrefs=True)
        self.want, self.drop = want, drop
        self.on = want is None
        self.depth = 0  # nesting of the container's own tag name
        self.tag = None
        self.skip_tag, self.skip_depth = None, 0
        self.out = []
        self.done = False
        self.cell = 0  # inside a table cell paragraphs stay on one line

    def handle_starttag(self, tag, attrs):
        if self.done:
            return
        a = dict(attrs)
        if self.skip_tag:
            if tag == self.skip_tag and tag not in _VOID:
                self.skip_depth += 1
            return
        if not self.on:
            if self.want(tag, a):
                self.on, self.tag, self.depth = True, tag, 1
            return
        if self.tag and tag == self.tag:
            self.depth += 1
        if tag in _SKIP or (self.drop and self.drop(tag, a)):
            if tag not in _VOID:
                self.skip_tag, self.skip_depth = tag, 1
            return
        if tag == "br":
            self.out.append("\n")
        elif tag == "sup":
            self.out.append("\x02")
        elif tag == "li" and not self.cell:
            self.out.append("\n- ")
        elif tag in ("td", "th"):
            self.cell += 1
            self.out.append(" ")
        elif self.cell and tag != "tr":
            self.out.append(" ")
        elif tag in _HEAD:
            self.out.append("\n\n")
        elif tag in _PARA or tag in ("tr", "dt", "dd", "hr"):
            self.out.append("\n\n" if tag in _PARA else "\n")

    def handle_endtag(self, tag):
        if self.done:
            return
        if self.skip_tag:
            if tag == self.skip_tag:
                self.skip_depth -= 1
                if self.skip_depth == 0:
                    self.skip_tag = None
            return
        if not self.on:
            return
        if tag in ("td", "th"):
            self.cell = max(0, self.cell - 1)
            self.out.append(" |")
        elif tag == "table":
            self.cell = 0
            self.out.append("\n\n")
        elif self.cell and tag != "tr":
            self.out.append(" ")
        elif tag in _HEAD or tag in _PARA:
            self.out.append("\n\n")
        elif tag == "sup":
            self.out.append("\x03")
        elif tag in ("tr", "li", "dt", "dd"):
            self.out.append("\n")
        if self.tag and tag == self.tag:
            self.depth -= 1
            if self.depth == 0:
                self.done = True

    def handle_data(self, data):
        if self.on and not self.skip_tag and not self.done:
            self.out.append(re.sub(r"\s+", " ", data))  # HTML whitespace, line breaks included, is one space


def by(tag=None, id=None, cls=None):
    """A matcher for `want` and `drop`: tag name, exact id, or a word that appears in the class attribute."""

    def match(t, a):
        if tag and t != tag:
            return False
        if id and a.get("id") != id:
            return False
        return not cls or cls in (a.get("class") or "").split()

    return match


def any_of(*matchers):
    return lambda t, a: any(m(t, a) for m in matchers)


# The lookbehind starts a match only at the start of a run, so a long run without "@" is scanned once, not once per character.
_EMAIL = re.compile(r"(?<![A-Za-z0-9._%+-])[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+")


def mask_emails(text):
    """Replace email addresses with [email]: the documents are public, the mailboxes need not be."""
    return _EMAIL.sub("[email]", text) if "@" in text else text


def tidy(text):
    """Normalise whitespace: single spaces, no trailing space, at most one blank line."""
    text = text.replace("\r", "\n").replace("\xa0", " ").replace("\u200b", "").replace("\ufeff", "")
    text = re.sub(r"[ \t\f\v]+", " ", text)
    text = re.sub(r" ?\n ?", "\n", text)
    text = re.sub(r"\n- \n+", "\n- ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def html_to_text(html, want=None, drop=None):
    """Plain text of an HTML page or fragment. Returns '' when `want` matches nothing."""
    p = _Extractor(want, drop)
    try:
        p.feed(html)
        p.close()
    except Exception:
        pass
    text = re.sub(r"\x02\s*(\d{1,3})\s*\x03", r"[\1]", "".join(p.out))
    text = text.replace("\x02", "").replace("\x03", "").replace("[email\xa0protected]", "[email]").replace("[email protected]", "[email]")
    text = re.sub(r"(?m)(?:[ \t]*\|)+[ \t]*$", "", text)  # a row ends without a separator
    return tidy(text)


def first(pattern, s, flags=re.S | re.I):
    m = re.search(pattern, s, flags)
    return tidy(re.sub(r"<[^>]+>", " ", _unescape(m.group(1)))) if m else ""


def _unescape(s):
    return _html.unescape(s)


def unescape(s):
    """Decode HTML entities, twice for the double-encoded titles some indexes carry."""
    return _html.unescape(_html.unescape(s or ""))


def strip_lead(text, drop):
    """Remove leading paragraphs that are page furniture: any paragraph in `drop` (compared case-insensitively)."""
    drop = {d.strip().lower() for d in drop if d and d.strip()}
    paras = text.split("\n\n")
    while paras and (paras[0].strip().lower() in drop or not paras[0].strip()):
        paras.pop(0)
    return "\n\n".join(paras)


# ---------------------------------------------------------------- PDF


def _reflow(page):
    """Join the hard-wrapped lines of each paragraph; undo end-of-line hyphenation."""
    paras = []
    for block in re.split(r"\n\s*\n", page):
        lines = [ln.strip() for ln in block.split("\n") if ln.strip()]
        if not lines:
            continue
        # Many PDFs have no blank line between paragraphs: a short line that ends a sentence closes one,
        # and so does a speaker label ("CHAIR POWELL.") at the start of the next line.
        widths = sorted(len(ln) for ln in lines)
        full = widths[int(len(widths) * 0.9)] if len(lines) >= 6 else 0
        buf, prev = lines[0], lines[0]
        for ln in lines[1:]:
            ends = prev.endswith((".", "?", "!", ":", ".”", '."', ".)")) and len(prev) < 0.8 * full
            if (ends and (ln[:1].isupper() or ln[:1].isdigit() or ln[:1] in '“"(•')) or _SPEAKER.match(ln):
                paras.append(buf)
                buf = ln
            elif buf.endswith("-") and len(buf) > 1 and buf[-2].isalpha() and ln[:1].islower():
                buf = buf[:-1] + ln
            else:
                buf += " " + ln
            prev = ln
        paras.append(buf)
    return paras


_SPEAKER = re.compile(
    r"(?:(?:MR|MS|MRS|DR)\. [A-Z][A-Z’'\-]+|(?:VICE )?CHAIR(?:MAN|WOMAN)? [A-Z][A-Z’'\-]+|[A-Z][A-Z’'\-]+ [A-Z][A-Z’'\-]+)\. "
)


_PAGENO = re.compile(r"^(?:page\s+)?[-–—\s]*\d{1,4}[-–—\s]*(?:of\s+\d{1,4})?$", re.I)


def pdf_to_text(path, cache_dir=None, timeout=300):
    """Text of a PDF's text layer, reflowed into paragraphs. '' when the PDF has no usable text layer."""
    path = Path(path)
    cached = None
    if cache_dir:
        st = path.stat()
        key = hashlib.sha1(("%s|%d|%d" % (path, st.st_size, int(st.st_mtime))).encode()).hexdigest()
        cached = Path(cache_dir) / (key + ".txt")
        if cached.exists():
            return cached.read_text(encoding="utf-8")
    try:
        raw = subprocess.run(
            ["pdftotext", "-enc", "UTF-8", "-q", str(path), "-"],
            capture_output=True,
            timeout=timeout,
            check=False,
        ).stdout.decode("utf-8", "replace")
    except (subprocess.TimeoutExpired, OSError):
        raw = ""
    pages = raw.split("\f")
    # A line that opens or closes most pages is a running header or footer.
    edge = {}
    for pg in pages:
        lines = [ln.strip() for ln in pg.split("\n") if ln.strip()]
        for ln in set(lines[:2] + lines[-2:]):
            key2 = re.sub(r"\d+", "#", ln)
            edge[key2] = edge.get(key2, 0) + 1
    repeated = {k for k, n in edge.items() if n >= max(4, len(pages) // 3) and len(k) < 120}
    paras = []
    for pg in pages:
        kept = []
        for ln in pg.split("\n"):
            s = ln.strip()
            if s and (_PAGENO.match(s) or re.sub(r"\d+", "#", s) in repeated):
                continue
            kept.append(ln)
        paras.extend(_reflow("\n".join(kept)))
    text = tidy("\n\n".join(paras))
    if cached:
        cached.parent.mkdir(parents=True, exist_ok=True)
        cached.write_text(text, encoding="utf-8")
    return text


_WORD = re.compile(r"[A-Za-z]{2,}")


def looks_like_prose(text, min_chars=400):
    """False for empty text layers and bad OCR: too short, too few letters, or too few real-looking words."""
    if len(text) < min_chars:
        return False
    sample = text[:200_000]
    dense = [c for c in sample if not c.isspace()]
    if not dense:
        return False
    letters = sum(c.isalpha() for c in dense) / len(dense)
    tokens = sample.split()
    wordy = sum(1 for t in tokens if _WORD.fullmatch(t.strip(".,;:()[]\"'“”‘’-—%$"))) / max(1, len(tokens))
    return letters >= 0.62 and wordy >= 0.55
