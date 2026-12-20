import contextlib
import io
import json
import unittest

import tests  # noqa: F401
from ofd import catalog, cli, render
from tests.support import add_source, record, repo


def run(*argv):
    """Run the command line in this process. Returns (exit code, stdout)."""
    out = io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
        try:
            code = cli.main(list(argv))
        except SystemExit as e:
            code = e.code if isinstance(e.code, int) else 1
    return code, out.getvalue()


class Search(unittest.TestCase):
    def test_search_ranks_id_and_name_matches_first(self):
        with repo():
            self.assertEqual([n["id"] for n in cli.search(["rulebook"])], ["example-text"])
            self.assertEqual(cli.search(["example", "paywalled"])[0]["id"], "example-blocked")
            self.assertEqual({n["id"] for n in cli.search(["example.org"])}, {"example-bulk", "example-text", "example-blocked"})
            self.assertEqual(cli.search(["no-such-thing-anywhere"]), [])

    def test_search_command(self):
        with repo():
            code, out = run("search", "rulebook")
            self.assertEqual(code, 0)
            self.assertIn("example-text", out)
            code, out = run("search", "rulebook", "--json")
            self.assertEqual([row["id"] for row in json.loads(out)], ["example-text"])


class Commands(unittest.TestCase):
    def test_show_stats_list_plan_leads_schema(self):
        with repo():
            code, out = run("show", "example-bulk")
            self.assertEqual(code, 0)
            self.assertIn("Example bulk files", out)
            self.assertIn("CC0", out)
            self.assertEqual(json.loads(run("show", "example-bulk", "--json")[1])["id"], "example-bulk")
            self.assertNotEqual(run("show", "no-such-source")[0], 0)

            stats = json.loads(run("stats", "--json")[1])
            self.assertEqual(stats["sources"], 3)
            self.assertIn("3", run("stats")[1])

            rows = [json.loads(line) for line in run("list", "--json")[1].splitlines()]
            self.assertEqual(len(rows), 3)
            rows = [json.loads(line) for line in run("list", "--status", "tested", "--json")[1].splitlines()]
            self.assertEqual([r["id"] for r in rows], ["example-bulk"])
            rows = [json.loads(line) for line in run("list", "--kind", "text", "--max-difficulty", "2", "--json")[1].splitlines()]
            self.assertEqual([r["id"] for r in rows], ["example-text"])

            plan = [json.loads(line)["id"] for line in run("plan", "--json")[1].splitlines()]
            self.assertNotIn("example-blocked", plan)

            leads = json.loads(run("leads", "--json")[1])
            self.assertIn("not-catalogued-yet", json.dumps(leads))
            self.assertEqual(json.loads(run("schema")[1])["type"], "object")

    def test_fetch_writes_into_data(self):
        with repo() as root:
            code, out = run("fetch", "example-bulk", "--limit", "2")
            self.assertEqual(code, 0, out)
            self.assertEqual(len(list((root / "data" / "example-bulk").iterdir())), 2)
            self.assertNotEqual(run("fetch", "example-blocked")[0], 0)
            self.assertNotEqual(run("fetch", "no-such-source")[0], 0)

    def test_fetch_reports_a_network_failure_as_one_line_not_a_traceback(self):
        failing = "from ofd import http\n\n\ndef fetch(out_dir, limit=None):\n    raise http.FetchError('network error for https://example.org/', None)\n"
        with repo() as root:
            (root / "sources" / "banking" / "example-bulk" / "fetch.py").write_text(failing, encoding="utf-8")
            err = io.StringIO()
            with contextlib.redirect_stderr(err), contextlib.redirect_stdout(io.StringIO()):
                code = cli.main(["fetch", "example-bulk", "--limit", "1"])
        self.assertEqual(code, 1)
        self.assertIn("ofd: network error for https://example.org/", err.getvalue())
        self.assertNotIn("Traceback", err.getvalue())

    def test_main_makes_the_standard_streams_tolerant_of_unencodable_text(self):
        class Stream(io.StringIO):
            seen = None

            def reconfigure(self, **kw):
                self.seen = kw

        out, err = Stream(), Stream()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            cli.main([])
        self.assertEqual((out.seen, err.seen), ({"errors": "replace"}, {"errors": "replace"}))

    def test_new_scaffolds_a_source_that_loads_and_refuses_duplicates(self):
        with repo() as root:
            self.assertEqual(run("new", "acme-filings", "--vertical", "company-filings")[0], 0)
            folder = root / "sources" / "company-filings" / "acme-filings"
            self.assertTrue((folder / "source.json").exists() and (folder / "fetch.py").exists())
            self.assertEqual(json.loads((folder / "source.json").read_text())["id"], "acme-filings")
            catalog.paths(refresh=True)
            self.assertIsNone(cli.fetcher_problems("acme-filings"))
            self.assertNotEqual(run("new", "acme-filings", "--vertical", "banking")[0], 0)
            self.assertNotEqual(run("new", "Bad_Id", "--vertical", "banking")[0], 0)
            self.assertNotEqual(run("new", "other", "--vertical", "no-such-vertical")[0], 0)

    def test_validate_and_check(self):
        with repo() as root:
            self.assertEqual(run("validate", "--quiet")[0], 0)
            code, out = run("check")
            self.assertEqual(code, 1)
            self.assertIn("out of date", out)
            render.write(catalog.build_graph(), with_graph=False)
            code, out = run("check")
            self.assertEqual((code, out.splitlines()[-1]), (0, "ok"))
            self.assertEqual(run("build", "--check")[0], 0)

            add_source(root, record("broken", license={"redistribution": "maybe"}))
            catalog.paths(refresh=True)
            code, out = run("validate", "broken")
            self.assertEqual(code, 1)
            self.assertIn("license.redistribution", out)

    def test_check_catches_a_fetcher_that_does_not_import_or_has_the_wrong_signature(self):
        with repo() as root:
            folder = root / "sources" / "banking" / "example-bulk"
            (folder / "fetch.py").write_text("def fetch(out_dir):\n    return {}\n", encoding="utf-8")
            self.assertIn("limit", cli.fetcher_problems("example-bulk"))
            (folder / "fetch.py").write_text("import no_such_module_anywhere\n", encoding="utf-8")
            self.assertIn("no_such_module_anywhere", cli.fetcher_problems("example-bulk"))
            (folder / "fetch.py").write_text("X = 1\n", encoding="utf-8")
            self.assertTrue(cli.fetcher_problems("example-bulk"))
            self.assertEqual(run("check")[0], 1)

    def test_check_catches_an_overlap_with_an_unknown_source(self):
        with repo() as root:
            add_source(root, record("orphan", size={"unique_fraction": 0.5, "overlaps_with": ["never-existed"]}))
            catalog.paths(refresh=True)
            render.write(catalog.build_graph(), with_graph=False)
            code, out = run("check")
            self.assertEqual(code, 1)
            self.assertIn("never-existed", out)


if __name__ == "__main__":
    unittest.main()


class FetcherPolicy(unittest.TestCase):
    """The static half of docs/access-policy.md: what a fetch.py may not contain."""

    GOOD = "import json\nfrom urllib import request\n\nfrom ofd import http\nfrom ofd.kit import edgar\n\n\ndef fetch(out_dir, limit=None):\n    import zipfile\n"

    def test_standard_library_and_ofd_are_fine(self):
        self.assertIsNone(cli.policy_problems(self.GOOD))
        self.assertIsNone(cli.policy_problems("import urllib.request\nH = {'User-Agent': http.USER_AGENT}\n"))

    def test_browser_user_agent_is_refused(self):
        code = self.GOOD + "UA = 'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36'\n"
        self.assertIn("browser User-Agent", cli.policy_problems(code))

    def test_own_user_agent_literal_is_refused(self):
        self.assertIn("sets its own User-Agent", cli.policy_problems(self.GOOD + 'H = {"User-Agent": "my-research-bot"}\n'))

    def test_own_user_agent_by_any_other_route_is_refused(self):
        for line in (
            'req.add_header("User-Agent", "my-bot")',
            'req.add_header("user-agent", "my-bot/1.0")',
            'conn.putheader("USER-AGENT", f"my-bot {x}")',
            'h["User-Agent"] = "my-bot"',
            'headers["user-agent"] = "my-bot"',
        ):
            self.assertIn("sets its own User-Agent", cli.policy_problems(self.GOOD + line + "\n"), line)

    def test_user_agent_from_ofd_is_allowed_everywhere(self):
        for line in (
            'req.add_header("User-Agent", http.USER_AGENT)',
            'req.add_header("User-Agent", http.user_agent(url))',
            'conn.putheader("User-Agent", ua)',
            'h["User-Agent"] = http.user_agent(url)',
            'h["Accept"] = "text/html"',
            'req.add_header("Accept", "x")',
        ):
            self.assertIsNone(cli.policy_problems(self.GOOD + line + "\n"), line)

    def test_third_party_import_is_refused_even_inside_a_function(self):
        self.assertIn("imports requests", cli.policy_problems("def fetch(out_dir, limit=None):\n    import requests\n"))
        self.assertIn("imports bs4", cli.policy_problems("from bs4 import BeautifulSoup\n"))

    def test_check_reports_a_fetcher_that_breaks_the_rules(self):
        with repo() as root:
            path = root / "sources" / "banking" / "example-bulk" / "fetch.py"
            path.write_text(path.read_text() + "\nUA = {'User-Agent': 'Mozilla/5.0'}\n", encoding="utf-8")
            code, out = run("check")
        self.assertEqual(code, 1)
        self.assertIn("browser User-Agent", out)
