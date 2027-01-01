"""The ``./ofd`` command line. Every read command takes ``--json``."""

from __future__ import annotations

import argparse
import ast
import importlib.util
import inspect
import json
import os
import re
import sys
import sysconfig
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

from . import __version__, catalog, config, harness, http, quality, render
from .tokens import human, human_bytes

SOURCE_TEMPLATE: Dict[str, Any] = {
    "id": "",
    "name": "",
    "vertical": "",
    "publisher": "",
    "jurisdiction": "US",
    "homepage": "",
    "description": "",
    "data_types": [],
    "formats": [],
    "identifiers": [],
    "update_frequency": "",
    "coverage": {"start": "", "end": "present"},
    "access": {"method": "bulk", "auth": "none", "rate_limit": "", "endpoints": []},
    "difficulty": {"level": 1, "notes": ""},
    "license": {"name": "", "url": "", "redistribution": "unknown", "notes": ""},
    "size": {
        "records_estimate": 0,
        "bytes_estimate": 0,
        "tokens_estimate": 0,
        "kind": "tabular",
        "corpus_value": "supporting",
        "unique_fraction": 1.0,
        "overlaps_with": [],
        "method": "",
        "confidence": "low",
    },
    "manual_setup": {"required": False, "steps": [], "env": []},
    "prior_art": [],
    "prior_art_searched": "",
    "fetch": {"sample_limit": 20, "full_fetch_notes": ""},
    "edges": [],
    "leads": [],
}

FETCH_TEMPLATE = '''"""Fetch {id}.

fetch(out_dir, limit=None) downloads the dataset into out_dir.
  limit=N     sample mode: stop after about N records or files (./ofd test, ./ofd fetch --limit N)
  limit=None  the full dataset, resumable where possible
"""
from pathlib import Path

from ofd import http


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    raise NotImplementedError("write the fetcher: see docs/adding-a-source.md")
    return {{"files": [], "records": 0, "notes": ""}}
'''

GRADES = [grade for grade, _ in quality.GRADES]


def _fail(message: str) -> NoReturn:  # type: ignore[name-defined]  # noqa: F821
    sys.exit("ofd: " + message)


def _known(source_id: str) -> str:
    if source_id not in catalog.paths():
        close = [i for i in catalog.source_ids() if source_id in i][:5]
        _fail("unknown source id: %s%s" % (source_id, " (did you mean: %s?)" % ", ".join(close) if close else " (try ./ofd search)"))
    return source_id


# ---------------------------------------------------------------- reading the directory


def cmd_stats(args: argparse.Namespace) -> int:
    g = catalog.build_graph()
    st = g["stats"]
    if args.json:
        print(json.dumps(st, indent=1))
        return 0
    h = render.headline(st)
    labels = {v["id"]: v["label"] for v in g["taxonomy"]["verticals"]}
    av, easy = st["available"], st["easy"]
    print(
        "%s sources in %d verticals and %d countries; %s typed links between them"
        % ("{:,}".format(h["sources"]), h["verticals"], h["countries"], "{:,}".format(h["edges"]))
    )
    print(
        "fetchers %s   tested live %s   need a key %d   failing %d   blocked %d (catalogued, no fetcher)"
        % ("{:,}".format(h["fetchers"]), "{:,}".format(h["tested"]), h["needs_setup"], h["failed"], h["blocked"])
    )
    print()
    print("Mapped, across the %s sources that are not blocked (estimates):" % "{:,}".format(h["available_sources"]))
    print("  raw data   about %s" % human_bytes(h["bytes"]))
    print(
        "  tokens     about %s unique and non-marginal (raw sum before de-duplication: %s)" % (human(h["tokens"]), human(av["tokens_raw"]))
    )
    print("  by kind    " + "   ".join("%s %s" % (k, human(av["tokens_by_kind"].get(k, 0))) for k in catalog.SIZE_KINDS))
    print(
        "  largest    %s holds %s (%d%%); everything else is %s"
        % (
            labels.get(h["top_vertical"], h["top_vertical"]),
            human(h["top_vertical_tokens"]),
            round(100 * h["top_vertical_tokens"] / h["tokens"]) if h["tokens"] else 0,
            human(h["tokens_ex_top"]),
        )
    )
    print("  confidence " + "   ".join("%s %s" % (k, human(av["tokens_by_confidence"].get(k, 0))) for k in ("high", "medium", "low")))
    print("  difficulty " + "   ".join("d%s %s" % (k, human(v)) for k, v in sorted(av["tokens_by_difficulty"].items())))
    print()
    print(
        "Easy text (prose at difficulty 1-2): %s tokens; %s from sources tested live with a medium or high confidence estimate; "
        "%s needs transcription, OCR or extraction first"
        % (human(easy["tokens_by_kind"].get("text", 0)), human(easy["text_measured"]), human(easy["text_constructed"]))
    )
    print("quality: " + "  ".join("%s=%d" % (grade, st["by_grade"].get(grade, 0)) for grade in GRADES))
    print()
    for v, count in sorted(st["by_vertical"].items(), key=lambda kv: -kv[1]):
        print(
            "  %-36s %4d sources  %8s  %8s tokens"
            % (labels.get(v, v), count, human_bytes(av["bytes_by_vertical"].get(v, 0)), human(av["tokens_by_vertical"].get(v, 0)))
        )
    if st["broken"]:
        print("broken source.json: " + ", ".join(st["broken"]))
    return 0


def _select(args: argparse.Namespace) -> List[Dict[str, Any]]:
    rows = []
    for n in catalog.real_nodes(catalog.build_graph()):
        size = n.get("size") or {}
        if args.vertical and n.get("vertical") != args.vertical:
            continue
        if getattr(args, "status", None) and n["status"] != args.status:
            continue
        if args.kind and size.get("kind") != args.kind:
            continue
        if args.max_difficulty and ((n.get("difficulty") or {}).get("level") or 9) > args.max_difficulty:
            continue
        if args.min_grade and GRADES.index(n["quality"]["grade"]) > GRADES.index(args.min_grade.upper()):
            continue
        if args.jurisdiction and not str(n.get("jurisdiction") or "").startswith(args.jurisdiction):
            continue
        if args.redistribution and (n.get("license") or {}).get("redistribution") != args.redistribution:
            continue
        rows.append(n)
    keys: Dict[str, Callable[[Dict[str, Any]], Any]] = {
        "quality": lambda n: (-n["quality"]["score"], -float(n["counted_tokens"]), n["id"]),
        "tokens": lambda n: (-float(n["counted_tokens"]), n["id"]),
        "size": lambda n: (-float((n.get("size") or {}).get("bytes_estimate") or 0), n["id"]),
        "id": lambda n: n["id"],
    }
    return sorted(rows, key=keys[args.sort])


def _print_rows(rows: List[Dict[str, Any]], as_json: bool) -> None:
    if as_json:
        for n in rows:
            print(json.dumps(render.row_of(n), ensure_ascii=False))
        return
    for n in rows:
        size = n.get("size") or {}
        print(
            "%-11s %s %3d  d%s  %-7s %9s %8s  %-11s %-22s %s"
            % (
                n["status"],
                n["quality"]["grade"],
                n["quality"]["score"],
                (n.get("difficulty") or {}).get("level", "?"),
                size.get("kind", "?"),
                human_bytes(size.get("bytes_estimate") or 0),
                human(n["counted_tokens"]),
                (n.get("license") or {}).get("redistribution", "?"),
                n.get("vertical"),
                n["id"],
            )
        )


def cmd_list(args: argparse.Namespace) -> int:
    rows = _select(args)
    _print_rows(rows, args.json)
    if not args.json:
        print("%d source(s). Columns: status, quality, difficulty, kind, size, tokens, redistribution, vertical, id" % len(rows))
    return 0


def cmd_plan(args: argparse.Namespace) -> int:
    """Sources whose fetcher is ready to run in full, best first."""
    ready = ("tested", "needs_setup") if args.include_setup else ("tested",)
    rows = [n for n in _select(args) if n.get("has_fetch") and n["status"] in ready and n["counted_tokens"] > 0]
    _print_rows(rows, args.json)
    if not args.json:
        print(
            "%d source(s) ready to collect: about %s to download, %s tokens. Run each with ./ofd fetch <id>."
            % (
                len(rows),
                human_bytes(sum(float((n.get("size") or {}).get("bytes_estimate") or 0) for n in rows)),
                human(sum(n["counted_tokens"] for n in rows)),
            )
        )
    return 0


def cmd_show(args: argparse.Namespace) -> int:
    g = catalog.build_graph()
    n = catalog.source_detail(g, args.id)
    if n is None:
        _known(args.id)
    assert n is not None
    if args.json:
        print(json.dumps(n, indent=1, ensure_ascii=False))
        return 0
    if n.get("ghost"):
        print("%s: not listed yet (referenced by %s)" % (n["id"], ", ".join(n["wanted_by"])))
        return 0
    size, lic, q, diff = n.get("size") or {}, n.get("license") or {}, n["quality"], n.get("difficulty") or {}
    print("%s\n%s  ·  %s  ·  %s  ·  %s" % (n.get("name"), n["id"], n.get("publisher"), n.get("jurisdiction"), n.get("vertical")))
    print("\n%s\n" % n.get("description"))
    print("status      %s" % n["status"])
    print("quality     %s %d  (%s)" % (q["grade"], q["score"], ", ".join("%s %s" % kv for kv in q["parts"].items())))
    if q["reasons"]:
        print("            held back by: " + "; ".join(q["reasons"]))
    print("difficulty  %s  %s" % (diff.get("level"), diff.get("notes", "")))
    print("license     %s (redistribution: %s)" % (lic.get("name"), lic.get("redistribution")))
    print(
        "size        %s, %s tokens counted (%s raw; %s, %s, confidence %s)"
        % (
            human_bytes(size.get("bytes_estimate") or 0),
            human(n["counted_tokens"]),
            human(size.get("tokens_estimate") or 0),
            size.get("kind"),
            size.get("corpus_value"),
            size.get("confidence"),
        )
    )
    print("            %s" % size.get("method", ""))
    setup = n.get("manual_setup") or {}
    if setup.get("required"):
        print("setup       " + " | ".join(setup.get("steps") or []))
    if n.get("construction"):
        print("constructed %s: %s" % (n["construction"].get("method"), n["construction"].get("summary", "")))
    if n.get("has_fetch"):
        print(
            "fetch       ./ofd fetch %s --limit %s    (sample)      ./ofd fetch %s    (full)"
            % (n["id"], (n.get("fetch") or {}).get("sample_limit") or 5, n["id"])
        )
    else:
        print("fetch       none: " + str((n.get("fetch") or {}).get("blocked_reason", "")))
    print("page        %s/README.md" % n["path"])
    for e in n["outgoing_edges"]:
        print("  -> %-13s %-46s %s" % (e["type"], e["target"], e.get("via") or ""))
    for e in n["incoming_edges"]:
        print("  <- %-13s %-46s %s" % (e["type"], e["source"], e.get("via") or ""))
    return 0


def search(words: List[str]) -> List[Dict[str, Any]]:
    """Sources matching every word, best match first. Ids, names and URLs outrank descriptions."""
    words = [w.lower() for w in words]
    hits = []
    for sid in catalog.source_ids():
        try:
            s = catalog.load_source(sid)
        except ValueError:
            continue
        strong = " ".join(
            [
                sid,
                str(s.get("name", "")),
                str(s.get("publisher", "")),
                str(s.get("homepage", "")),
                " ".join(map(str, (s.get("access") or {}).get("endpoints") or [])),
            ]
        ).lower()
        weak = " ".join(
            [str(s.get("description", "")), " ".join(map(str, s.get("data_types") or [])), " ".join(map(str, s.get("identifiers") or []))]
        ).lower()
        if all(w in strong or w in weak for w in words):
            score = sum(3 if w in sid else 2 if w in strong else 1 for w in words)
            hits.append(
                (
                    -score,
                    sid,
                    {
                        "id": sid,
                        "vertical": s.get("vertical"),
                        "name": s.get("name"),
                        "publisher": s.get("publisher"),
                        "homepage": s.get("homepage"),
                    },
                )
            )
    return [h[2] for h in sorted(hits, key=lambda h: h[:2])]


def cmd_search(args: argparse.Namespace) -> int:
    found = search(args.words)
    if args.json:
        print(json.dumps(found, indent=1, ensure_ascii=False))
        return 0
    for f in found[: args.max]:
        print("%-48s %-24s %s" % (f["id"], f["vertical"], f["name"]))
    print("%d match(es)%s" % (len(found), ", showing %d (--max to see more)" % args.max if len(found) > args.max else ""))
    return 0


def cmd_leads(args: argparse.Namespace) -> int:
    g = catalog.build_graph()
    wanted = [{"id": n["id"], "wanted_by": n["wanted_by"]} for n in g["nodes"] if n.get("ghost")]
    if args.json:
        print(json.dumps({"wanted": wanted, "leads": g["leads"]}, indent=1, ensure_ascii=False))
        return 0
    print("# Wanted: ids that existing sources link to, not listed yet")
    for w in wanted:
        print("%-46s wanted by %s" % (w["id"], ", ".join(w["wanted_by"])))
    print("\n# Leads: %d datasets noticed while building other sources" % len(g["leads"]))
    for lead in g["leads"]:
        print("%-52s from %-36s %s" % (str(lead.get("name", ""))[:52], lead.get("from", ""), lead.get("url", "")))
    return 0


def cmd_schema(args: argparse.Namespace) -> int:
    print(json.dumps(catalog.json_schema(), indent=2))
    return 0


# ---------------------------------------------------------------- running fetchers


def cmd_fetch(args: argparse.Namespace) -> int:
    """Run one fetcher: the whole dataset into data/<id>/, or a sample with --limit."""
    sid = _known(args.id)
    src = catalog.load_source(sid)
    if not catalog.has_fetch(sid):
        _fail("%s has no fetcher: %s" % (sid, (src.get("fetch") or {}).get("blocked_reason") or "it is blocked"))
    out = Path(args.out) if args.out else config.DATA / sid
    lic = src.get("license") or {}
    mode = "a sample (limit %d)" % args.limit if args.limit else "the full dataset"
    print(
        "Fetching %s of %s from %s\n  into %s\n  license: %s (redistribution: %s)"
        % (mode, sid, src.get("publisher"), out, lic.get("name"), lic.get("redistribution")),
        file=sys.stderr,
    )
    notes = (src.get("fetch") or {}).get("full_fetch_notes")
    if not args.limit and notes:
        print("  note: %s" % notes, file=sys.stderr)
    try:
        result = harness.run(sid, out, args.limit)
    except config.NeedsSetup as e:
        steps = (src.get("manual_setup") or {}).get("steps") or []
        print("\n%s needs a manual step first: set %s in .env.%s" % (sid, e.var, " " + e.how if e.how else ""), file=sys.stderr)
        for i, step in enumerate(steps, 1):
            print("  %d. %s" % (i, step), file=sys.stderr)
        return harness.EXIT_NEEDS_SETUP
    except KeyboardInterrupt:
        print("\nStopped. Run the same command again to resume.", file=sys.stderr)
        return 130
    except http.FetchError as e:
        print("ofd: %s" % e, file=sys.stderr)
        return 1
    files = sorted(p for p in out.rglob("*") if p.is_file() and not p.name.endswith(".part"))
    total = sum(p.stat().st_size for p in files)
    if args.json:
        print(json.dumps({"id": sid, "out": str(out), "files": len(files), "bytes": total, "result": result}, default=str))
        return 0
    print("\nDone: %d file%s, %s in %s" % (len(files), "" if len(files) == 1 else "s", human_bytes(total), out))
    names = [p.relative_to(out).as_posix()[:60] for p in files[:8]]
    for name, p in zip(names, files):
        print("  %-*s %10s" % (max(map(len, names)), name, human_bytes(p.stat().st_size)))
    if len(files) > 8:
        print("  ... and %d more" % (len(files) - 8))
    if result.get("notes"):
        print("notes: %s" % result["notes"])
    return 0


def _pick(args: argparse.Namespace) -> List[str]:
    if args.ids:
        return [_known(i) for i in args.ids]
    ids = []
    for sid in catalog.source_ids():
        if args.all:
            ids.append(sid)
            continue
        t = catalog.load_test(sid)
        if (args.untested and t is None) or (args.failed and (t or {}).get("status") == "failed"):
            ids.append(sid)
    if args.vertical:
        ids = [i for i in ids if catalog.source_dir(i).parent.name == args.vertical]
    return ids


def cmd_test(args: argparse.Namespace) -> int:
    if args.retidy:
        changed = sum(harness.retidy(sid) for sid in catalog.source_ids())
        print("%d test.json file(s) rewritten under the current redaction rules; nothing was run" % changed)
        return 0
    ids = _pick(args)
    if not ids:
        _fail("nothing to test: give ids, or --all / --untested / --failed")

    def one(sid: str) -> Dict[str, Any]:
        try:
            return harness.test(sid, limit=args.limit, timeout=args.timeout)
        except Exception as e:  # keep the batch going
            return {"status": "failed", "error": repr(e)}

    counts: Dict[str, int] = {}
    with ThreadPoolExecutor(max_workers=max(1, args.jobs)) as pool:
        for sid, rec in zip(ids, pool.map(one, ids)):
            status = str(rec.get("status"))
            counts[status] = counts.get(status, 0) + 1
            line = "%-11s %-48s" % (status, sid)
            if status == "passed":
                line += " %9s in %d file(s), %.1fs" % (
                    human_bytes(rec.get("total_bytes", 0)),
                    rec.get("n_files", 0),
                    rec.get("duration_s", 0),
                )
                if rec.get("warnings"):
                    line += "  WARN: " + "; ".join(rec["warnings"])
            elif status == "needs_setup":
                line += " set %s in .env" % (rec.get("needs_setup") or {}).get("var")
            elif rec.get("error"):
                line += " " + harness.headline(rec["error"])
            print(line, flush=True)
    print("%d tested: %s" % (len(ids), ", ".join("%s %d" % kv for kv in sorted(counts.items()))))
    return 1 if counts.get("failed") else 0


# ---------------------------------------------------------------- maintaining the directory


def cmd_validate(args: argparse.Namespace) -> int:
    ids = [_known(i) for i in args.ids] or catalog.source_ids()
    tax = catalog.taxonomy()
    report = {sid: dict(zip(("errors", "warnings"), catalog.validate(sid, tax))) for sid in ids}
    bad = sum(1 for r in report.values() if r["errors"])
    if args.json:
        print(
            json.dumps(
                {sid: r for sid, r in report.items() if r["errors"] or (r["warnings"] and not args.quiet)}, indent=1, ensure_ascii=False
            )
        )
        return 1 if bad else 0
    for sid, r in report.items():
        for e in r["errors"]:
            print("ERROR %s: %s" % (sid, e))
        if not args.quiet:
            for w in r["warnings"]:
                print("warn  %s: %s" % (sid, w))
    print("%d sources checked, %d with errors" % (len(ids), bad))
    return 1 if bad else 0


_BROWSER_UA = re.compile(r"Mozilla/|AppleWebKit|Gecko/|Chrome/\d|Safari/\d|Edg/\d")
_UA_LITERAL = re.compile(r"""["']User-Agent["']\s*:\s*f?["']""", re.I)


def _is_stdlib(name: str) -> bool:
    names = getattr(sys, "stdlib_module_names", None)  # Python 3.10+
    if names is not None:
        return name in names
    if name in sys.builtin_module_names:
        return True
    try:
        spec = importlib.util.find_spec(name)
    except (ImportError, ValueError):
        return False
    origin = (spec.origin or "") if spec else ""
    return origin in ("built-in", "frozen") or (origin.startswith(sysconfig.get_paths()["stdlib"]) and "site-packages" not in origin)


def _is_literal_str(node: ast.AST) -> bool:
    return isinstance(node, ast.JoinedStr) or (isinstance(node, ast.Constant) and isinstance(node.value, str))


def _is_user_agent_key(node: ast.AST) -> bool:
    node = getattr(node, "value", node) if isinstance(node, getattr(ast, "Index", ())) else node  # Python 3.8 wraps subscripts
    return isinstance(node, ast.Constant) and isinstance(node.value, str) and node.value.lower() == "user-agent"


def _sets_literal_user_agent(node: ast.AST) -> bool:
    """``req.add_header("User-Agent", "x")``, ``conn.putheader("User-Agent", "x")`` or ``h["User-Agent"] = "x"`` with a literal value."""
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr in ("add_header", "putheader"):
        return len(node.args) >= 2 and _is_user_agent_key(node.args[0]) and _is_literal_str(node.args[1])
    if isinstance(node, ast.Assign) and _is_literal_str(node.value):
        return any(isinstance(t, ast.Subscript) and _is_user_agent_key(t.slice) for t in node.targets)
    return False


def policy_problems(code: str) -> Optional[str]:
    """Rules a fetcher's source must keep (docs/access-policy.md), checked without running it."""
    if _BROWSER_UA.search(code):
        return "contains a browser User-Agent string: fetchers identify themselves honestly, through ofd.http"
    if _UA_LITERAL.search(code):
        return "sets its own User-Agent: use ofd.http, or http.user_agent(url) when building a request by hand"
    try:
        tree = ast.parse(code)
    except SyntaxError as e:
        return "does not parse: %s" % e
    for node in ast.walk(tree):
        if _sets_literal_user_agent(node):
            return "sets its own User-Agent: use ofd.http, or http.user_agent(url) when building a request by hand"
        if isinstance(node, ast.Import):
            modules = [alias.name for alias in node.names]
        elif isinstance(node, ast.ImportFrom) and node.level == 0:
            modules = [node.module or ""]
        else:
            continue
        for module in modules:
            top = module.split(".")[0]
            if top != "ofd" and not _is_stdlib(top):
                return "imports %s: fetchers use the standard library and ofd only" % top
    return None


def fetcher_problems(source_id: str) -> Optional[str]:
    """Why a source's fetch.py does not honour the contract, or None when it does."""
    try:
        problem = policy_problems((catalog.source_dir(source_id) / "fetch.py").read_text(encoding="utf-8"))
    except OSError as e:
        return "cannot be read: %r" % (e,)
    if problem:
        return problem
    try:
        module = harness.load_fetcher(source_id)
    except BaseException as e:  # a fetcher that calls sys.exit() on import is a problem too
        return "does not import: %r" % (e,)
    fn = getattr(module, "fetch", None)
    if not callable(fn):
        return "defines no fetch()"
    params = list(inspect.signature(fn).parameters.values())
    if len(params) < 2 or params[1].name != "limit" or params[1].default is not None:
        return "fetch must be declared as fetch(out_dir, limit=None)"
    return None


def cmd_check(args: argparse.Namespace) -> int:
    """Run before a push: every record is valid, every fetcher loads and keeps the access rules, generated files are current."""
    failed = 0
    tax = catalog.taxonomy()
    ids = catalog.source_ids()
    bad = {sid: errs for sid in ids for errs in [catalog.validate(sid, tax)[0]] if errs}
    for sid, errs in bad.items():
        for e in errs:
            print("ERROR %s: %s" % (sid, e))
    print("records     %d checked, %d with errors" % (len(ids), len(bad)))
    failed += len(bad)

    with_fetch = [sid for sid in ids if catalog.has_fetch(sid)]
    broken = 0
    for sid in with_fetch:
        problem = fetcher_problems(sid)
        if problem:
            broken += 1
            print("ERROR %s/fetch.py: %s" % (catalog.rel_dir(sid), problem))
    print("fetchers    %d loaded, %d with errors" % (len(with_fetch), broken))
    failed += broken

    g = catalog.build_graph()
    dangling = sorted(
        {i for n in catalog.real_nodes(g) for i in (n.get("size") or {}).get("overlaps_with") or [] if i not in catalog.paths()}
    )
    for i in dangling:
        print("ERROR size.overlaps_with names an unknown source: %s" % i)
    failed += len(dangling)
    stale = render.stale(g)
    for path in stale[:20]:
        print("STALE %s" % path.relative_to(config.ROOT))
    print("generated   %d file(s) out of date%s" % (len(stale), ": run ./ofd build" if stale else ""))
    failed += len(stale)
    print("ok" if not failed else "%d problem(s)" % failed)
    return 1 if failed else 0


def cmd_build(args: argparse.Namespace) -> int:
    g = catalog.build_graph()
    if args.check:
        stale = render.stale(g)
        for path in stale:
            print("STALE %s" % path.relative_to(config.ROOT))
        print("%d generated file(s) out of date%s" % (len(stale), ": run ./ofd build" if stale else ""))
        return 1 if stale else 0
    changed = render.write(g)
    h = render.headline(g["stats"])
    print(
        "%d generated file(s) updated: %s sources, %s fetchers, about %s and %s tokens mapped"
        % (changed, "{:,}".format(h["sources"]), "{:,}".format(h["fetchers"]), human_bytes(h["bytes"]), human(h["tokens"]))
    )
    return 0


def cmd_new(args: argparse.Namespace) -> int:
    if not catalog.ID_RE.match(args.id):
        _fail("id must be lowercase kebab-case, publisher first: sec-form-d, ecb-speeches")
    if args.id in catalog.paths():
        _fail("%s already exists: extend it, or pick another id" % catalog.rel_dir(args.id))
    verticals = [v["id"] for v in catalog.taxonomy()["verticals"]]
    if args.vertical not in verticals:
        _fail("--vertical must be one of: %s" % ", ".join(verticals))
    d = config.SOURCES / args.vertical / args.id
    d.mkdir(parents=True)
    record = dict(SOURCE_TEMPLATE, id=args.id, vertical=args.vertical)
    (d / "source.json").write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
    (d / "fetch.py").write_text(FETCH_TEMPLATE.format(id=args.id), encoding="utf-8")
    print("created %s/{source.json,fetch.py}. Next: docs/adding-a-source.md" % d.relative_to(config.ROOT).as_posix())
    return 0


def cmd_serve(args: argparse.Namespace) -> int:
    from . import server

    server.serve(args.port)
    return 0


def cmd_site(args: argparse.Namespace) -> int:
    from . import site

    out = Path(args.out) if args.out else config.ROOT / "site"
    n = site.export(out, base_url=args.base_url)
    print("%d file(s) written to %s" % (n, out))
    return 0


# ---------------------------------------------------------------- entry point


def parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(
        prog="ofd",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        description="open-financial-data: a directory of public financial data sources, each with a tested fetcher.",
        epilog="Start here:\n  ./ofd search treasury            find sources\n  ./ofd show fomc-documents        everything about one\n"
        "  ./ofd fetch fomc-documents --limit 5    get a sample into data/\n\nDocs: %s" % config.PROJECT_URL,
    )
    ap.add_argument("--version", action="version", version="ofd " + __version__)
    sub = ap.add_subparsers(dest="cmd", metavar="<command>")

    p = sub.add_parser("_run")  # the test subprocess; not for people
    p.add_argument("id")
    p.add_argument("--limit", type=int, default=None)
    p.add_argument("--out", required=True)

    def add(name: str, fn: Callable[[argparse.Namespace], int], help: str, aliases: Optional[List[str]] = None) -> argparse.ArgumentParser:
        p = sub.add_parser(name, help=help, description=help, aliases=aliases or [])
        p.set_defaults(fn=fn)
        return p

    def filters(p: argparse.ArgumentParser, default_sort: str) -> None:
        p.add_argument("--vertical", help="one vertical id, e.g. central-banks")
        p.add_argument("--kind", choices=catalog.SIZE_KINDS, help="what the data mostly is")
        p.add_argument("--max-difficulty", type=int, dest="max_difficulty", metavar="1-5")
        p.add_argument("--min-grade", dest="min_grade", choices=list("ABCDEabcde"))
        p.add_argument("--jurisdiction", help="country code prefix, e.g. US, GB, EU")
        p.add_argument("--redistribution", choices=("yes", "conditional", "no", "unknown"))
        p.add_argument("--sort", choices=("id", "quality", "tokens", "size"), default=default_sort)
        p.add_argument("--json", action="store_true", help="one JSON object per line")

    p = add("search", cmd_search, "find sources by words in the id, name, publisher, URL or description", aliases=["find"])
    p.add_argument("words", nargs="+")
    p.add_argument("--max", type=int, default=40)
    p.add_argument("--json", action="store_true")
    p = add("show", cmd_show, "everything about one source, with relationships in both directions")
    p.add_argument("id")
    p.add_argument("--json", action="store_true")
    p = add("fetch", cmd_fetch, "download one source into data/<id>/ (resumable); --limit N for a sample")
    p.add_argument("id")
    p.add_argument("--limit", type=int, default=None, help="sample mode: stop after about N records or files")
    p.add_argument("--out", default=None, help="directory to write into (default data/<id>/)")
    p.add_argument("--json", action="store_true")
    p = add("list", cmd_list, "list sources, filtered and sorted")
    filters(p, "id")
    p.add_argument("--status", choices=catalog.STATUSES)
    p = add("plan", cmd_plan, "sources ready to collect in full, best first")
    filters(p, "quality")
    p.add_argument("--include-setup", action="store_true", dest="include_setup", help="also list sources waiting on a key")
    p = add("stats", cmd_stats, "counts, sizes, token totals and quality grades")
    p.add_argument("--json", action="store_true")
    p = add("leads", cmd_leads, "datasets known about but not listed yet: where to contribute", aliases=["frontier"])
    p.add_argument("--json", action="store_true")

    p = add("new", cmd_new, "scaffold a source: sources/<vertical>/<id>/{source.json,fetch.py}")
    p.add_argument("id")
    p.add_argument("--vertical", required=True)
    p = add("test", cmd_test, "run fetchers in sample mode against the live sources and write test.json")
    p.add_argument("ids", nargs="*")
    p.add_argument("--all", action="store_true")
    p.add_argument("--untested", action="store_true")
    p.add_argument("--failed", action="store_true")
    p.add_argument("--vertical", help="with --all, --untested or --failed: only this vertical")
    p.add_argument("--limit", type=int, default=None)
    p.add_argument("--jobs", type=int, default=4)
    p.add_argument("--timeout", type=int, default=300)
    p.add_argument(
        "--retidy",
        action="store_true",
        help="run nothing: re-apply the redaction rules (secrets, excerpt length, emails, paths) to every existing test.json",
    )
    p = add("validate", cmd_validate, "check source.json files against the schema")
    p.add_argument("ids", nargs="*")
    p.add_argument("--quiet", action="store_true", help="errors only")
    p.add_argument("--json", action="store_true")
    add("check", cmd_check, "run before you push: records valid, every fetcher loads, generated files current")
    p = add("build", cmd_build, "regenerate the pages, indexes and schema from sources/")
    p.add_argument("--check", action="store_true", help="write nothing; fail if a generated file is out of date")
    p = add("serve", cmd_serve, "browse the directory as a graph at http://localhost:4747")
    p.add_argument("--port", type=int, default=4747)
    p = add("site", cmd_site, "export the viewer and one page per source as a static website")
    p.add_argument("--out", default=None)
    p.add_argument(
        "--base-url",
        dest="base_url",
        default=config.SITE_URL,
        help="public URL of the site, for the sitemap and canonical links (default: %(default)s)",
    )
    add("schema", cmd_schema, "print the JSON Schema of source.json")
    return ap


def main(argv: Optional[List[str]] = None) -> int:
    for stream in (sys.stdout, sys.stderr):  # a Windows console may not encode what a publisher's name contains
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="replace")
    ap = parser()
    args = ap.parse_args(argv)
    if args.cmd == "_run":
        return harness.child_main(args.id, args.out, args.limit)
    if not getattr(args, "fn", None):
        ap.print_help()
        return 2
    try:
        return args.fn(args)
    except BrokenPipeError:  # output piped into head, grep -m and the like
        os.dup2(os.open(os.devnull, os.O_WRONLY), sys.stdout.fileno())
        return 0
