"""Load sources from disk, validate them and assemble the directory as a graph.

A source lives in ``sources/<vertical>/<id>/``:

    source.json   the record: what the data is, how to get it, licence, size, relationships
    fetch.py      the fetcher: fetch(out_dir, limit=None)   (absent for blocked sources)
    test.json     evidence from the last live test (written by ``./ofd test``, never by hand)

Ids are unique across the whole directory; the vertical folder only keeps
``sources/`` browsable (GitHub stops listing a folder at 1,000 entries).
"""

from __future__ import annotations

import datetime as _dt
import hashlib
import json
import math
import re
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple

from . import config, quality

ID_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
JURISDICTION_RE = re.compile(r"^(?:[A-Z]{2}(?:-[A-Z0-9]{1,3})?|EU|Global)$")
REQUIRED = (
    "id",
    "name",
    "vertical",
    "publisher",
    "jurisdiction",
    "homepage",
    "description",
    "formats",
    "access",
    "difficulty",
    "license",
    "size",
    "manual_setup",
    "edges",
    "prior_art",
)
SIZE_KINDS = ("text", "tabular", "mixed")
CORPUS_VALUES = ("core", "supporting", "marginal")
CONFIDENCES = ("low", "medium", "high")
# How a source's text is produced when it does not exist as text upstream.
CONSTRUCTION_METHODS = ("asr", "ocr", "extract", "crawl", "render", "join")
PRIOR_ART_USES = ("yes", "consulted", "no")
STATUSES = ("tested", "needs_setup", "failed", "blocked", "untested")
# "Easy to collect": difficulty 1 or 2 and not blocked.
EASY_LEVELS = (1, 2)
SOURCE_FILES = ("source.json", "test.json", "fetch.py")

_paths: Optional[Dict[str, Path]] = None
_duplicates: Dict[str, List[Path]] = {}


# ---------------------------------------------------------------- files


def taxonomy() -> Dict[str, Any]:
    return json.loads(config.TAXONOMY.read_text(encoding="utf-8"))


def paths(refresh: bool = False) -> Dict[str, Path]:
    """Every source id mapped to its directory. Scanned once per process; ``refresh`` rescans.

    An id found in two verticals maps to the first folder in sorted order; every folder holding it is kept
    in ``duplicates()`` and ``validate`` reports it.
    """
    global _paths
    if _paths is None or refresh:
        found: Dict[str, List[Path]] = {}
        for p in sorted(config.SOURCES.glob("*/*/source.json")):
            found.setdefault(p.parent.name, []).append(p.parent)
        _paths = {sid: folders[0] for sid, folders in found.items()}
        _duplicates.clear()
        _duplicates.update({sid: folders for sid, folders in found.items() if len(folders) > 1})
    return _paths


def duplicates() -> Dict[str, List[Path]]:
    """Ids that exist as a folder in more than one vertical, with every folder."""
    paths()
    return dict(_duplicates)


def source_ids() -> List[str]:
    return sorted(paths())


def source_dir(source_id: str) -> Path:
    try:
        return paths()[source_id]
    except KeyError:
        raise KeyError("unknown source id: %s" % source_id) from None


def rel_dir(source_id: str) -> str:
    """The source's directory relative to the repo root, with forward slashes."""
    return source_dir(source_id).relative_to(config.ROOT).as_posix()


def _read_json(path: Path) -> Optional[Dict[str, Any]]:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def load_source(source_id: str) -> Dict[str, Any]:
    data = _read_json(source_dir(source_id) / "source.json")
    if data is None:
        raise ValueError("%s/source.json is missing or not valid JSON" % rel_dir(source_id))
    return data


def load_test(source_id: str) -> Optional[Dict[str, Any]]:
    return _read_json(source_dir(source_id) / "test.json")


def fetch_path(source_id: str) -> Path:
    return source_dir(source_id) / "fetch.py"


def has_fetch(source_id: str) -> bool:
    return fetch_path(source_id).exists()


# ---------------------------------------------------------------- derived facts


def status_of(source: Dict[str, Any], test: Optional[Dict[str, Any]]) -> str:
    """One of STATUSES, from the declared block (if any) and the last live test."""
    declared = (source.get("fetch") or {}).get("declared")
    if test:
        s = test.get("status")
        if s == "passed":
            return "tested"
        if s in ("needs_setup", "failed", "blocked"):
            return "blocked" if (s == "failed" and declared == "blocked") else s
    return "blocked" if declared == "blocked" else "untested"


def counted_tokens(source: Dict[str, Any]) -> float:
    """Tokens this source adds to any total: raw estimate x unique share, zero if marginal.

    The raw ``tokens_estimate`` over-counts in two ways a total must not: content
    catalogued under two sources (``unique_fraction`` < 1), and bulk that is not
    financial content at all, such as server access logs (``corpus_value`` marginal).
    """
    size = source.get("size") or {}
    if size.get("corpus_value") == "marginal":
        return 0.0
    return float(size.get("tokens_estimate") or 0) * quality.unique_fraction(size)


def country_of(jurisdiction: Any) -> str:
    """The country (or EU / Global) of a jurisdiction code: 'US-NY' -> 'US'."""
    return str(jurisdiction or "").split("-")[0]


# ---------------------------------------------------------------- validation


def validate(source_id: str, tax: Optional[Dict[str, Any]] = None) -> Tuple[List[str], List[str]]:
    """Return (errors, warnings) for one source directory."""
    tax = tax or taxonomy()
    errors: List[str] = []
    warnings: List[str] = []
    try:
        s = load_source(source_id)
    except ValueError as e:
        return [str(e)], []

    if not isinstance(s, dict):
        return ["source.json must be a JSON object"], []

    def block(name: str) -> Dict[str, Any]:
        """A nested object field; a missing one is empty, one of the wrong type is an error and also empty."""
        value = s.get(name)
        if value is None:
            return {}
        if not isinstance(value, dict):
            errors.append("%s must be an object" % name)
            return {}
        return value

    if source_id in duplicates():
        errors.append(
            "id exists in more than one vertical: %s"
            % ", ".join(sorted(p.relative_to(config.ROOT).as_posix() for p in duplicates()[source_id]))
        )
    for key in REQUIRED:
        if key not in s:
            errors.append("missing field: %s" % key)
    if s.get("id") != source_id:
        errors.append("id %r does not match directory name %r" % (s.get("id"), source_id))
    if not ID_RE.match(source_id):
        errors.append("id must be lowercase kebab-case")
    if not isinstance(s.get("vertical"), str) or s["vertical"] not in {v["id"] for v in tax["verticals"]}:
        errors.append("vertical %r not in taxonomy.json" % s.get("vertical"))
    elif source_dir(source_id).parent.name != s["vertical"]:
        errors.append("lives in sources/%s/ but its vertical is %r: move the folder" % (source_dir(source_id).parent.name, s["vertical"]))
    if not JURISDICTION_RE.match(str(s.get("jurisdiction") or "")):
        errors.append("jurisdiction must be an ISO 3166 code (US, GB, US-NY), EU or Global")

    access = block("access")
    if access.get("method") not in tax["access_methods"]:
        errors.append("access.method must be one of %s" % tax["access_methods"])
    if access.get("auth") not in tax["auth"]:
        errors.append("access.auth must be one of %s" % tax["auth"])

    difficulty = block("difficulty")
    level = difficulty.get("level")
    if isinstance(level, bool) or not isinstance(level, int) or level not in (1, 2, 3, 4, 5):
        errors.append("difficulty.level must be an integer 1-5")
    if not difficulty.get("notes"):
        warnings.append("difficulty.notes is empty")

    lic = block("license")
    if not lic.get("name"):
        errors.append("license.name is required (use 'Unknown' and explain in notes if unclear)")
    if lic.get("redistribution") not in tax["redistribution"]:
        errors.append("license.redistribution must be one of %s" % tax["redistribution"])

    size = block("size")
    for key in ("records_estimate", "bytes_estimate", "tokens_estimate", "unique_fraction"):
        number = size.get(key)
        if isinstance(number, float) and not math.isfinite(number):
            errors.append("size.%s must be a finite number, not NaN or Infinity" % key)
    tokens = size.get("tokens_estimate")
    if isinstance(tokens, bool) or not isinstance(tokens, (int, float)) or not math.isfinite(tokens) or tokens <= 0:
        errors.append("size.tokens_estimate must be a positive number")
    if not size.get("method"):
        errors.append("size.method must explain how the estimate was derived")
    if size.get("kind") not in SIZE_KINDS:
        errors.append("size.kind must be one of %s (what the tokens mostly are)" % (SIZE_KINDS,))
    uf = size.get("unique_fraction", 1.0)
    if isinstance(uf, bool) or not isinstance(uf, (int, float)) or not 0 <= uf <= 1:
        errors.append("size.unique_fraction must be a number between 0 and 1")
    elif uf < 1 and not size.get("overlaps_with"):
        errors.append("size.overlaps_with must list the source ids that already hold the overlapping content")
    if "corpus_value" not in size:
        warnings.append("size.corpus_value missing (core, supporting or marginal); counted as supporting")
    elif size.get("corpus_value") not in CORPUS_VALUES:
        errors.append("size.corpus_value must be one of %s" % (CORPUS_VALUES,))
    if size.get("confidence") not in CONFIDENCES:
        errors.append("size.confidence must be low, medium or high")

    setup = block("manual_setup")
    if not isinstance(setup.get("required"), bool):
        errors.append("manual_setup.required must be true or false")
    if setup.get("required") and not setup.get("steps"):
        errors.append("manual_setup.steps must list exact steps when required is true")
    if access.get("auth") not in ("none", None) and not setup.get("required"):
        warnings.append("access.auth is %r but manual_setup.required is false" % access.get("auth"))

    edges = s.get("edges")
    if not isinstance(edges, list):
        errors.append("edges must be a list")
        edges = []
    for i, e in enumerate(edges):
        if not isinstance(e, dict) or not e.get("to") or not e.get("type"):
            errors.append("edges[%d] needs 'to' and 'type'" % i)
            continue
        if not isinstance(e["type"], str) or e["type"] not in tax["edge_types"]:
            errors.append("edges[%d].type %r not in taxonomy.json" % (i, e["type"]))
        if e["to"] == source_id:
            errors.append("edges[%d] points at itself" % i)
        if not ID_RE.match(str(e["to"])):
            errors.append("edges[%d].to %r is not a kebab-case id" % (i, e["to"]))
        if e["type"] == "joins_on" and not e.get("via"):
            warnings.append("edges[%d] joins_on without 'via' identifier" % i)
    if not edges:
        warnings.append("no edges: every source should relate to at least one other")

    fetch = block("fetch")
    declared = fetch.get("declared")
    if declared not in (None, "blocked"):
        errors.append("fetch.declared may only be 'blocked'")
    if declared == "blocked":
        if not fetch.get("blocked_reason"):
            errors.append("fetch.blocked_reason is required when fetch.declared is 'blocked'")
        if has_fetch(source_id):
            errors.append("a blocked source must not ship a fetch.py: remove it, or remove fetch.declared")
    elif not has_fetch(source_id):
        errors.append("fetch.py is missing (or set fetch.declared='blocked' with fetch.blocked_reason)")

    leads = s.get("leads")
    if leads is not None and not isinstance(leads, list):
        errors.append("leads must be a list")
        leads = []
    for lead in leads or []:
        if not isinstance(lead, dict) or not lead.get("name"):
            errors.append("each lead needs at least a name")

    con = s.get("construction")
    if con is not None:
        if not isinstance(con, dict) or con.get("method") not in CONSTRUCTION_METHODS:
            errors.append("construction.method must be one of %s" % (CONSTRUCTION_METHODS,))
        elif not con.get("steps") or not con.get("inputs"):
            errors.append("construction needs 'inputs' (what fetch.py downloads) and 'steps' (exact commands that turn them into text)")
        elif con.get("method") == "render" and size.get("kind") == "text":
            errors.append(
                "construction.method 'render' turns structured rows into sentences: size.kind must stay tabular or mixed, not text"
            )

    prior = s.get("prior_art")
    if not isinstance(prior, list):
        errors.append("prior_art must be a list of existing public scrapers and clients (may be empty)")
        prior = []
    for i, p in enumerate(prior):
        if not isinstance(p, dict) or not p.get("name") or not p.get("url"):
            errors.append("prior_art[%d] needs 'name' and 'url'" % i)
        elif p.get("used") not in PRIOR_ART_USES:
            errors.append("prior_art[%d].used must be one of %s" % (i, PRIOR_ART_USES))
    if not prior and not s.get("prior_art_searched"):
        errors.append("prior_art is empty: set prior_art_searched to say where you looked (GitHub, PyPI, ...)")
    return errors, warnings


def json_schema(tax: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """JSON Schema for ``source.json``, generated from the same constants ``validate`` uses."""
    tax = tax or taxonomy()
    text = {"type": "string"}
    strings = {"type": "array", "items": text}
    return {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "title": "Open Financial Data source",
        "description": "One data source. `./ofd validate` is the authority; this schema mirrors it for editors and tools.",
        "type": "object",
        "required": list(REQUIRED),
        "properties": {
            "id": {"type": "string", "pattern": ID_RE.pattern, "description": "Same as the directory name."},
            "name": text,
            "publisher": text,
            "homepage": text,
            "description": text,
            "vertical": {"enum": [v["id"] for v in tax["verticals"]]},
            "jurisdiction": {
                "type": "string",
                "pattern": JURISDICTION_RE.pattern,
                "description": "ISO 3166 country code, optionally with a subdivision (US-NY); EU; or Global.",
            },
            "data_types": strings,
            "formats": strings,
            "identifiers": {"type": "array", "items": text, "description": "Join keys present in the data (CIK, LEI, ISIN, ...)."},
            "update_frequency": text,
            "coverage": {"type": "object", "properties": {"start": text, "end": text}},
            "access": {
                "type": "object",
                "required": ["method", "auth"],
                "properties": {
                    "method": {"enum": tax["access_methods"]},
                    "auth": {"enum": tax["auth"]},
                    "rate_limit": text,
                    "endpoints": strings,
                },
            },
            "difficulty": {
                "type": "object",
                "required": ["level"],
                "properties": {
                    "level": {
                        "enum": [1, 2, 3, 4, 5],
                        "description": "; ".join("%s = %s" % kv for kv in sorted(tax["difficulty"].items())),
                    },
                    "notes": text,
                },
            },
            "license": {
                "type": "object",
                "required": ["name", "redistribution"],
                "properties": {"name": text, "url": text, "redistribution": {"enum": tax["redistribution"]}, "notes": text},
            },
            "size": {
                "type": "object",
                "required": ["tokens_estimate", "kind", "method", "confidence"],
                "properties": {
                    "records_estimate": {"type": "number"},
                    "bytes_estimate": {"type": "number", "description": "Uncompressed size of the full dataset."},
                    "tokens_estimate": {"type": "number", "exclusiveMinimum": 0},
                    "kind": {"enum": list(SIZE_KINDS)},
                    "corpus_value": {"enum": list(CORPUS_VALUES)},
                    "unique_fraction": {"type": "number", "minimum": 0, "maximum": 1},
                    "overlaps_with": {"type": "array", "items": text, "description": "Required when unique_fraction < 1."},
                    "method": {"type": "string", "description": "The arithmetic: a real count x a measured mean."},
                    "confidence": {"enum": list(CONFIDENCES)},
                },
            },
            "manual_setup": {
                "type": "object",
                "required": ["required"],
                "properties": {"required": {"type": "boolean"}, "env": strings, "steps": strings},
            },
            "prior_art": {
                "type": "array",
                "items": {
                    "type": "object",
                    "required": ["name", "url", "used"],
                    "properties": {"name": text, "url": text, "license": text, "used": {"enum": list(PRIOR_ART_USES)}, "notes": text},
                },
            },
            "prior_art_searched": text,
            "fetch": {
                "type": "object",
                "properties": {
                    "sample_limit": {"type": "number"},
                    "sample_limit_meaning": text,
                    "full_fetch_notes": text,
                    "declared": {"enum": ["blocked"]},
                    "blocked_reason": text,
                },
            },
            "construction": {
                "type": "object",
                "required": ["method", "inputs", "steps"],
                "properties": {
                    "method": {"enum": list(CONSTRUCTION_METHODS)},
                    "summary": text,
                    "inputs": strings,
                    "steps": strings,
                    "tools": strings,
                    "compute": text,
                },
            },
            "edges": {
                "type": "array",
                "items": {
                    "type": "object",
                    "required": ["to", "type"],
                    "properties": {
                        "to": {"type": "string", "pattern": ID_RE.pattern},
                        "type": {"enum": sorted(tax["edge_types"])},
                        "via": text,
                        "note": text,
                    },
                },
            },
            "leads": {
                "type": "array",
                "items": {"type": "object", "required": ["name"], "properties": {"name": text, "url": text, "why": text}},
            },
        },
    }


# ---------------------------------------------------------------- the graph


def signature() -> str:
    """A cheap fingerprint of the directory (file names and modification times): changes whenever a source does."""
    sig = hashlib.sha1()
    for extra in (config.TAXONOMY, Path(__file__)):
        sig.update(str(extra.stat().st_mtime_ns).encode())
    for sid, d in paths(refresh=True).items():
        for name in SOURCE_FILES:
            try:
                sig.update(("%s/%s:%d;" % (sid, name, (d / name).stat().st_mtime_ns)).encode())
            except OSError:
                pass
    return sig.hexdigest()[:16]


def _add(table: Dict[str, float], key: Any, amount: float) -> None:
    table[str(key)] = table.get(str(key), 0) + amount


def _totals(nodes: Iterable[Dict[str, Any]]) -> Dict[str, Any]:
    """Counts, bytes and tokens for a set of sources, split the ways the README and viewer show them."""
    out: Dict[str, Any] = {
        "sources": 0,
        "bytes": 0.0,
        "tokens_raw": 0.0,
        "tokens": 0.0,
        "tokens_tested": 0.0,
        "tokens_by_kind": {},
        "tokens_by_vertical": {},
        "tokens_by_difficulty": {},
        "tokens_by_confidence": {},
        "bytes_by_kind": {},
        "bytes_by_vertical": {},
    }
    for n in nodes:
        size = n.get("size") or {}
        c, b = n["counted_tokens"], float(size.get("bytes_estimate") or 0)
        out["sources"] += 1
        out["bytes"] += b
        out["tokens_raw"] += float(size.get("tokens_estimate") or 0)
        out["tokens"] += c
        if n["status"] == "tested":
            out["tokens_tested"] += c
        _add(out["tokens_by_kind"], size.get("kind"), c)
        _add(out["tokens_by_vertical"], n.get("vertical"), c)
        _add(out["tokens_by_difficulty"], (n.get("difficulty") or {}).get("level"), c)
        _add(out["tokens_by_confidence"], size.get("confidence"), c)
        _add(out["bytes_by_kind"], size.get("kind"), b)
        _add(out["bytes_by_vertical"], n.get("vertical"), b)
    return out


def _easy_totals(nodes: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Extra detail for the easy-to-collect subset: what was measured, what was left out and why."""
    out = _totals(nodes)
    out.update(tokens_measured=0.0, text_measured=0.0, text_constructed=0.0, text_by_grade={}, excluded_overlap=0.0, excluded_marginal=0.0)
    for n in nodes:
        size = n.get("size") or {}
        raw, c = float(size.get("tokens_estimate") or 0), n["counted_tokens"]
        if size.get("corpus_value") == "marginal":
            out["excluded_marginal"] += raw
        else:
            out["excluded_overlap"] += raw - c
        is_text = size.get("kind") == "text"
        if is_text:
            _add(out["text_by_grade"], n["quality"]["grade"], c)
            if n.get("construction"):  # the text must first be transcribed, OCRed, extracted or crawled
                out["text_constructed"] += c
        # "Measured": the fetcher ran live and the estimate is not a low-confidence guess.
        if n["status"] == "tested" and size.get("confidence") in ("medium", "high"):
            out["tokens_measured"] += c
            if is_text:
                out["text_measured"] += c
    return out


def build_graph() -> Dict[str, Any]:
    """Every source with its status, quality and counted tokens, plus edges, leads and summary statistics."""
    tax = taxonomy()
    nodes: List[Dict[str, Any]] = []
    edges: List[Dict[str, Any]] = []
    leads: List[Dict[str, Any]] = []
    broken: List[str] = []
    version = hashlib.sha1()
    for sid, d in paths(refresh=True).items():
        try:
            s = load_source(sid)
        except ValueError:
            broken.append(sid)
            continue
        node = dict(s)
        node.update(id=sid, path=d.relative_to(config.ROOT).as_posix(), test=load_test(sid), has_fetch=has_fetch(sid))
        node["status"] = status_of(s, node["test"])
        node["counted_tokens"] = counted_tokens(s)
        nodes.append(node)
        for name in SOURCE_FILES:
            if (d / name).exists():
                version.update(("%s/%s:%d;" % (sid, name, (d / name).stat().st_mtime_ns)).encode())
        for e in s.get("edges") or []:
            if isinstance(e, dict) and e.get("to") and e.get("to") != sid:
                edges.append(
                    {
                        "source": sid,
                        "target": e["to"],
                        "type": e.get("type", "complements"),
                        "via": e.get("via", ""),
                        "note": e.get("note", ""),
                    }
                )
        for lead in s.get("leads") or []:
            if isinstance(lead, dict) and lead.get("name"):
                leads.append(dict(lead, **{"from": sid}))

    known = {n["id"] for n in nodes}
    degree: Dict[str, int] = {}
    wanted: Dict[str, List[str]] = {}
    for e in edges:
        degree[e["source"]] = degree.get(e["source"], 0) + 1
        degree[e["target"]] = degree.get(e["target"], 0) + 1
        if e["target"] not in known:
            wanted.setdefault(e["target"], []).append(e["source"])

    by_status: Dict[str, int] = {}
    by_vertical: Dict[str, int] = {}
    by_grade: Dict[str, int] = {}
    by_kind: Dict[str, int] = {}
    for n in nodes:
        n["links"] = degree.get(n["id"], 0)
        n["quality"] = quality.score(n, n["status"], n["links"])
        _add(by_status, n["status"], 1)
        _add(by_vertical, n.get("vertical") or "?", 1)
        _add(by_grade, n["quality"]["grade"], 1)
        _add(by_kind, (n.get("size") or {}).get("kind"), 1)

    available = [n for n in nodes if n["status"] != "blocked"]
    easy = [n for n in available if (n.get("difficulty") or {}).get("level") in EASY_LEVELS]
    easy_ids = {n["id"] for n in easy}
    countries = {country_of(n.get("jurisdiction")) for n in nodes} - {"", "EU", "Global"}
    stats = {
        "sources": len(nodes),
        "fetchers": sum(1 for n in nodes if n["has_fetch"]),
        "edges": len(edges),
        "wanted": len(wanted),
        "leads": len(leads),
        "verticals": len(by_vertical),
        "countries": len(countries),
        "by_status": by_status,
        "by_vertical": by_vertical,
        "by_grade": by_grade,
        "by_kind": by_kind,
        "quality": {"parts": dict(quality.PARTS), "grades": dict(quality.GRADES), "meaning": quality.MEANING},
        "all": _totals(nodes),  # every catalogued source, blocked ones included
        "available": _totals(available),  # sources that are not blocked: the headline figures
        "easy": _easy_totals(easy),  # difficulty 1-2 and not blocked
        "hard_text_tokens": sum(
            n["counted_tokens"] for n in nodes if (n.get("size") or {}).get("kind") == "text" and n["id"] not in easy_ids
        ),
        "broken": broken,
    }
    ghosts = [
        {"id": gid, "name": gid, "ghost": True, "status": "wanted", "wanted_by": sorted(set(by)), "vertical": None}
        for gid, by in sorted(wanted.items())
    ]
    return {
        "generated_at": _dt.datetime.now(_dt.timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z"),
        "version": version.hexdigest()[:16],
        "taxonomy": tax,
        "stats": stats,
        "nodes": nodes + ghosts,
        "edges": edges,
        "leads": leads,
    }


def real_nodes(graph: Dict[str, Any]) -> List[Dict[str, Any]]:
    """The catalogued sources of a graph, without the 'wanted' placeholders."""
    return [n for n in graph["nodes"] if not n.get("ghost")]


COMPACT_FIELDS = (
    "id",
    "name",
    "vertical",
    "publisher",
    "jurisdiction",
    "status",
    "ghost",
    "wanted_by",
    "quality",
    "counted_tokens",
    "links",
    "has_fetch",
    "identifiers",
    "path",
)


def compact_graph(g: Dict[str, Any]) -> Dict[str, Any]:
    """The graph without the long text: what the viewer needs to draw, filter and search every source."""
    nodes = []
    for n in g["nodes"]:
        c = {k: n[k] for k in COMPACT_FIELDS if k in n}
        if not n.get("ghost"):
            size, lic, acc, setup = n.get("size") or {}, n.get("license") or {}, n.get("access") or {}, n.get("manual_setup") or {}
            c["description"] = str(n.get("description") or "")[:240]
            c["difficulty"] = (n.get("difficulty") or {}).get("level")
            c["size"] = {
                k: size.get(k) for k in ("tokens_estimate", "bytes_estimate", "kind", "corpus_value", "confidence", "unique_fraction")
            }
            c["license"] = {"name": lic.get("name"), "redistribution": lic.get("redistribution")}
            c["access"] = {"method": acc.get("method"), "auth": acc.get("auth")}
            c["setup"] = (setup.get("env") or ["manual step"]) if setup.get("required") else []
            c["constructed"] = (n.get("construction") or {}).get("method")
        nodes.append(c)
    edges = [{"source": e["source"], "target": e["target"], "type": e["type"], "via": e.get("via", "")} for e in g["edges"]]
    return {
        "generated_at": g["generated_at"],
        "version": g["version"],
        "taxonomy": g["taxonomy"],
        "stats": g["stats"],
        "nodes": nodes,
        "edges": edges,
    }


def source_detail(g: Dict[str, Any], source_id: str) -> Optional[Dict[str, Any]]:
    """One node in full, with its relationships in both directions. None if the id is unknown."""
    node = next((n for n in g["nodes"] if n["id"] == source_id), None)
    if node is None:
        return None
    out = dict(node)
    out["incoming_edges"] = [e for e in g["edges"] if e["target"] == source_id]
    out["outgoing_edges"] = [e for e in g["edges"] if e["source"] == source_id]
    return out
