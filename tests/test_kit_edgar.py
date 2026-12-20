"""Unit tests for ofd.kit.edgar: the pure functions only, no network."""

import datetime as dt
import re
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from ofd import http
from ofd.kit import edgar

HEADER = "Form Type   Company Name                                                     CIK         Date Filed  File Name"
RULE = "-" * len(HEADER)


def old_row(form, company, cik, date, path):
    """A row in the layout the header describes: form 12 wide, company 62, CIK 12, date 12."""
    return "%-12s%-62s%-12s%-12s%s" % (form, company, cik, date, path)


def wide_row(form, company, cik, date, path, extra=12):
    """The newer layout: the form column is wider than the header says and every later column shifts right."""
    return "%-*s%-62s%-12s%-12s%s" % (12 + extra, form, company, cik, date, path)


OLD = "\n".join(
    [
        "Description:           Master Index of EDGAR Dissemination Feed by Form Type",
        "",
        HEADER,
        RULE,
        old_row("10-K", "ACME CORP", "1234", "2024-02-01", "edgar/data/1234/0001234-24-000001.txt"),
        old_row("10-K/A", "A VERY LONG COMPANY NAME INC", "99", "2024-02-02", "edgar/data/99/0000099-24-000002.txt"),
        old_row("8-K", "BETA LLC", "5", "2024-02-03", "edgar/data/5/0000005-24-000003.txt"),
    ]
)
WIDE = "\n".join(
    [
        HEADER,
        RULE,
        wide_row("10-K", "ACME CORP", "1234", "2024-02-01", "edgar/data/1234/0001234-24-000001.txt"),
        wide_row("ABS-15G/A", "GAMMA TRUST 2020-1", "77", "2024-02-04", "edgar/data/77/0000077-24-000004.txt", extra=30),
        "this line has no path and is skipped",
    ]
)


class QuarterTests(unittest.TestCase):
    def test_current_quarter_boundaries(self):
        cases = {
            (2024, 1, 1): (2024, 1),
            (2024, 3, 31): (2024, 1),
            (2024, 4, 1): (2024, 2),
            (2024, 6, 30): (2024, 2),
            (2024, 7, 1): (2024, 3),
            (2024, 10, 1): (2024, 4),
            (2024, 12, 31): (2024, 4),
        }
        for (y, m, d), want in cases.items():
            self.assertEqual(edgar.current_quarter(dt.date(y, m, d)), want)

    def test_newest_first_crosses_year_boundary(self):
        got = list(edgar.quarters_newest_first((2023, 3), today=dt.date(2024, 2, 10)))
        self.assertEqual(got, [(2024, 1), (2023, 4), (2023, 3)])

    def test_start_is_inclusive_and_single_quarter(self):
        self.assertEqual(list(edgar.quarters_newest_first((2024, 2), today=dt.date(2024, 5, 1))), [(2024, 2)])

    def test_start_in_the_future_is_empty(self):
        self.assertEqual(list(edgar.quarters_newest_first((2030, 1), today=dt.date(2024, 5, 1))), [])

    def test_full_range_count(self):
        got = list(edgar.quarters_newest_first((1993, 1), today=dt.date(2024, 12, 31)))
        self.assertEqual(len(got), 32 * 4)
        self.assertEqual(got[0], (2024, 4))
        self.assertEqual(got[-1], (1993, 1))
        self.assertEqual(len(set(got)), len(got))

    def test_candidate_urls(self):
        urls = edgar.candidate_urls("https://x/%dq%d.zip", (2023, 4), today=dt.date(2024, 2, 1))
        self.assertEqual(urls, ["https://x/2024q1.zip", "https://x/2023q4.zip"])


class ParseFormIndexTests(unittest.TestCase):
    def test_header_layout(self):
        rows = list(edgar.parse_form_index(OLD))
        self.assertEqual([r["form"] for r in rows], ["10-K", "10-K/A", "8-K"])
        self.assertEqual(
            rows[0],
            {"form": "10-K", "company": "ACME CORP", "cik": "1234", "date": "2024-02-01", "path": "edgar/data/1234/0001234-24-000001.txt"},
        )
        self.assertEqual(rows[1]["company"], "A VERY LONG COMPANY NAME INC")
        self.assertEqual(rows[1]["cik"], "99")

    def test_wider_form_column_shifts_every_column(self):
        rows = list(edgar.parse_form_index(WIDE))
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0]["form"], "10-K")
        self.assertEqual(rows[0]["company"], "ACME CORP")
        self.assertEqual(rows[0]["cik"], "1234")
        self.assertEqual(rows[0]["date"], "2024-02-01")
        self.assertEqual(rows[1]["form"], "ABS-15G/A")
        self.assertEqual(rows[1]["company"], "GAMMA TRUST 2020-1")
        self.assertEqual(rows[1]["cik"], "77")
        self.assertEqual(rows[1]["path"], "edgar/data/77/0000077-24-000004.txt")

    def test_path_is_the_last_edgar_data_mention(self):
        # a company name that contains the path prefix must not confuse the shift
        row = old_row("10-K", "edgar/data/ HOLDINGS", "8", "2024-01-05", "edgar/data/8/0000008-24-000001.txt")
        rows = list(edgar.parse_form_index("\n".join([HEADER, RULE, row])))
        self.assertEqual(rows[0]["company"], "edgar/data/ HOLDINGS")
        self.assertEqual(rows[0]["path"], "edgar/data/8/0000008-24-000001.txt")

    def test_missing_header_raises(self):
        with self.assertRaises(ValueError):
            list(edgar.parse_form_index("nothing here\n"))

    def test_header_only_is_empty(self):
        self.assertEqual(list(edgar.parse_form_index(HEADER + "\n" + RULE + "\n")), [])


class FormMatchTests(unittest.TestCase):
    def test_prefix_and_exact(self):
        self.assertTrue(edgar.form_matches("10-K405", prefixes=("10-K",)))
        self.assertFalse(edgar.form_matches("8-K", prefixes=("10-K",)))
        self.assertTrue(edgar.form_matches("144", forms=("144", "144/A")))
        self.assertFalse(edgar.form_matches("144X", forms=("144", "144/A")))

    def test_empty_prefixes_match_nothing(self):
        self.assertFalse(edgar.form_matches("anything", prefixes=(), forms=()))

    def test_whitespace_is_stripped(self):
        self.assertTrue(edgar.form_matches("15  ", forms=("15",)))

    def test_matching_lines_regex(self):
        text = "\n".join(
            [
                HEADER,
                RULE,
                old_row("ABS-15G", "ISSUER ONE", "10", "2024-01-02", "edgar/data/10/0000010-24-000001.txt"),
                old_row("ABS-15G/A", "ISSUER TWO", "11", "2024-01-03", "edgar/data/11/0000011-24-000002.txt"),
                old_row("10-D", "ISSUER THREE", "12", "2024-01-04", "edgar/data/12/0000012-24-000003.txt"),
                "ABS-15G   NAME-RUNS-INTO-CIK 123456789012 20240105 edgar/data/12/x.txt",
            ]
        )
        got = edgar.matching_lines(text, {"ABS-15G", "ABS-15G/A"})
        self.assertEqual(len(got), 3)
        self.assertTrue(got[0].startswith("ABS-15G "))
        m = edgar.FORM_ROW.match(got[2])
        self.assertEqual(m.group(3), "123456789012")


class SpacedFormTests(unittest.TestCase):
    def test_form_types_with_a_space_match(self):
        text = "\n".join(
            [
                old_row("SC 13D", "HOLDER ONE", "10", "2024-01-02", "edgar/data/10/0000010-24-000001.txt"),
                old_row("SC 13D/A", "HOLDER TWO", "11", "2024-01-03", "edgar/data/11/0000011-24-000002.txt"),
                old_row("NT 10-K", "LATE CO", "12", "2024-01-04", "edgar/data/12/0000012-24-000003.txt"),
                old_row("10-K405", "OLD CO", "13", "2024-01-05", "edgar/data/13/0000013-24-000004.txt"),
            ]
        )
        self.assertEqual(len(edgar.matching_lines(text, {"SC 13D", "NT 10-K"})), 2)
        self.assertEqual(len(edgar.matching_lines(text, {"SC 13D", "SC 13D/A"})), 2)
        self.assertEqual(edgar.matching_lines(text, {"10-K"}), [])
        self.assertEqual(edgar.form_row(text.splitlines()[2], {"NT 10-K"}).group(5), "edgar/data/12/0000012-24-000003.txt")


class FilingFolderNameTests(unittest.TestCase):
    def test_safe_name(self):
        for ok in ("a.htm", "d-1.txt"):
            self.assertTrue(edgar.safe_name(ok), ok)
        for bad in ("", "../x.htm", "a/b.htm", "a\\b.htm", "x..htm", "/etc/passwd", None, 5):
            self.assertFalse(edgar.safe_name(bad), bad)

    def test_hostile_names_in_a_listing_are_skipped(self):
        names = ["../evil.htm", "sub/x.htm", "a\\b.htm", "", "good.htm"]
        listing = {"directory": {"item": [{"name": n} for n in names]}}
        fetched = []

        def fake_download(url, dest, **kw):
            fetched.append(url)
            Path(dest).write_text("x")

        row = {"path": "edgar/data/5/0000005-24-000001.txt", "cik": "5"}
        with tempfile.TemporaryDirectory() as tmp:
            with mock.patch.object(http, "get_json", return_value=listing), mock.patch.object(http, "download", fake_download):
                folder, n = edgar.save_filing_folder(row, Path(tmp))
            self.assertEqual(n, 1)
            self.assertEqual(sorted(p.name for p in folder.iterdir()), ["_filing.json", "good.htm"])
            self.assertTrue((folder / "good.htm").exists())
        self.assertEqual([u.rsplit("/", 1)[-1] for u in fetched], ["good.htm"])


def _err(status):
    return http.FetchError("HTTP %d" % status, status, "u")


class RefusalTests(unittest.TestCase):
    """A 403 is a refusal, not an unpublished quarter; only 404 (and the running quarter's 403) mean not published."""

    def test_not_published(self):
        today = dt.date(2026, 5, 1)  # 2026 Q2
        self.assertTrue(edgar.not_published(404, 2020, 1, today))
        self.assertTrue(edgar.not_published(403, 2026, 2, today))
        self.assertTrue(edgar.not_published(403, 2026, 3, today))
        self.assertFalse(edgar.not_published(403, 2026, 1, today))
        self.assertFalse(edgar.not_published(403, 2012, 4, today))
        self.assertFalse(edgar.not_published(500, 2026, 2, today))

    def test_refused_past_quarter_raises_and_caches_nothing(self):
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(http, "get", side_effect=_err(403)):
            with self.assertRaises(http.FetchError):
                edgar.quarter_form_lines(2020, 1, {"10-K"}, Path(tmp))
            self.assertFalse((Path(tmp) / "index").exists())

    def test_missing_past_quarter_is_empty_and_not_cached(self):
        with (
            tempfile.TemporaryDirectory() as tmp,
            mock.patch.object(http, "get", side_effect=_err(404)),
            mock.patch.object(http, "get_json", side_effect=_err(404)),
        ):
            self.assertEqual(edgar.quarter_form_lines(2020, 1, {"10-K"}, Path(tmp)), [])
            self.assertFalse((Path(tmp) / "index" / "rows_2020Q1.txt").exists())

    def test_header_only_index_is_not_cached_when_daily_files_give_nothing(self):
        header = mock.Mock(content=(HEADER + "\n" + RULE + "\n").encode())
        with (
            tempfile.TemporaryDirectory() as tmp,
            mock.patch.object(http, "get", return_value=header),
            mock.patch.object(http, "get_json", side_effect=_err(404)),
        ):
            self.assertEqual(edgar.quarter_form_lines(2020, 1, {"10-K"}, Path(tmp)), [])
            self.assertFalse((Path(tmp) / "index").exists())

    def test_a_real_index_is_cached(self):
        rows = [old_row("10-K", "CO %d" % i, str(i), "2020-02-01", "edgar/data/%d/%07d-20-000001.txt" % (i, i)) for i in range(60)]
        index = mock.Mock(content="\n".join([HEADER, RULE, *rows]).encode())
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(http, "get", return_value=index):
            # gzip.decompress fails on plain text, which form_index_text treats as "already decoded"
            self.assertEqual(len(edgar.quarter_form_lines(2020, 1, {"10-K"}, Path(tmp))), 60)
            self.assertTrue((Path(tmp) / "index" / "rows_2020Q1.txt").exists())

    def test_whole_fetchers_do_not_swallow_a_403(self):
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(http, "get", side_effect=_err(403)):
            with self.assertRaises(http.FetchError):
                edgar.fetch_submissions_by_prefix(tmp, None, (2020, 1), prefixes=("10-K",))
            with self.assertRaises(http.FetchError):
                edgar.fetch_submissions_by_form(tmp, None, (2020, 1), forms=("144",))

    def test_whole_fetchers_skip_404_quarters(self):
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(http, "get", side_effect=_err(404)):
            self.assertEqual(edgar.fetch_submissions_by_prefix(tmp, None, (2025, 1), prefixes=("10-K",))["records"], 0)


class IndexRowTests(unittest.TestCase):
    def test_row_for_wanted_form(self):
        line = old_row("1-A", "SMALL ISSUER", "4321", "2024-03-01", "edgar/data/4321/0004321-24-000009.txt")
        row = edgar.index_row(line, {"1-A"})
        self.assertEqual(
            row,
            {
                "form": "1-A",
                "company": "SMALL ISSUER",
                "cik": "4321",
                "date": "2024-03-01",
                "path": "edgar/data/4321/0004321-24-000009.txt",
            },
        )

    def test_other_form_and_garbage(self):
        line = old_row("8-K", "X", "1", "2024-03-01", "edgar/data/1/0000001-24-000001.txt")
        self.assertIsNone(edgar.index_row(line, {"1-A"}))
        self.assertIsNone(edgar.index_row("1-A        no date or path", {"1-A"}))


class PageUrlTests(unittest.TestCase):
    HTML = (
        '<a href="/files/a_1.zip">a</a> <a href="/files/b.pdf">b</a> '
        '<a href="/files/a_1.zip">dup</a> <a href="https://other.example/c_1.zip">c</a> '
        '<a href="/files/with space_2.zip">d</a>'
    )

    def test_filters_dedupes_and_resolves(self):
        got = edgar.page_urls(self.HTML, "https://www.sec.gov/data/page", r"_\d\.zip$")
        self.assertEqual(
            got,
            ["https://www.sec.gov/files/a_1.zip", "https://other.example/c_1.zip", "https://www.sec.gov/files/withspace_2.zip"],
        )

    def test_file_href_pattern(self):
        found = edgar.FILE_HREF.findall(
            '<a href="/files/x.csv">1</a><a href="https://www.sec.gov/divisions/y.pdf">2</a><a href="/other/z.csv">3</a>'
        )
        self.assertEqual(found, ["/files/x.csv", "https://www.sec.gov/divisions/y.pdf"])

    def test_zip_href_pattern(self):
        self.assertEqual(edgar.ZIP_HREF.findall("<a href='/f/2024q1_x.zip'>"), ["/f/2024q1_x.zip"])

    def test_text_doc_pattern(self):
        self.assertTrue(edgar.TEXT_DOC.search("primary_doc.XML"))
        self.assertFalse(edgar.TEXT_DOC.search("graphic.jpg"))
        self.assertIsNotNone(re.compile(edgar.TEXT_DOC.pattern))


class FakeZip:
    """The part of zipfile.ZipFile that sample_zip_tables uses."""

    def __init__(self, members):
        self.members = members

    def namelist(self):
        return list(self.members)

    def open(self, name):
        import io

        return io.BytesIO(self.members[name].encode("utf-8"))


class SampleZipTests(unittest.TestCase):
    def test_header_plus_limit_rows(self):
        import tempfile
        from pathlib import Path

        z = FakeZip({"dir/SUB.tsv": "h\n1\n2\n3\n4\n", "README.pdf": "x", "NUM.TXT": "h\na\n"})
        with tempfile.TemporaryDirectory() as d:
            files, rows = edgar.sample_zip_tables(z, Path(d) / "q", 2, (".tsv", ".txt"), name_prefix="p__")
            self.assertEqual([Path(f).name for f in files], ["p__SUB.tsv", "p__NUM.TXT"])
            self.assertEqual(Path(files[0]).read_text(), "h\n1\n2\n")  # header + limit rows
            self.assertEqual(rows, 3 + 2)


if __name__ == "__main__":
    unittest.main()
