import unittest

import tests  # noqa: F401
from ofd import quality
from tests.support import record


class Quality(unittest.TestCase):
    def test_parts_add_up_to_100(self):
        self.assertEqual(sum(points for _, points in quality.PARTS), 100)

    def test_grades(self):
        self.assertEqual([quality.grade_of(s) for s in (100, 90, 89, 75, 60, 45, 44, 0)], ["A", "A", "B", "B", "C", "D", "E", "E"])

    def test_best_case_scores_an_a(self):
        best = record(
            "x", size={"kind": "text", "confidence": "high"}, description="d" * 120, prior_art=[{"name": "n", "url": "u", "used": "yes"}]
        )
        q = quality.score(best, "tested", n_links=6)
        self.assertEqual(q["grade"], "A")
        self.assertLessEqual(q["score"], 100)
        self.assertEqual(set(q["parts"]), {name for name, _ in quality.PARTS})
        for name, points in quality.PARTS:
            self.assertLessEqual(q["parts"][name], points)

    def test_blocked_and_failed_are_capped(self):
        best = record("x", size={"kind": "text", "confidence": "high"})
        self.assertLessEqual(quality.score(best, "blocked", 6)["score"], quality.BLOCKED_CAP)
        self.assertLessEqual(quality.score(best, "failed", 6)["score"], quality.FAILED_CAP)

    def test_status_orders_the_score(self):
        r = record("x")
        scores = [quality.score(r, s, 4)["score"] for s in ("tested", "needs_setup", "untested", "failed")]
        self.assertEqual(scores, sorted(scores, reverse=True))

    def test_overlap_marginal_and_licence_cost_points(self):
        base = quality.score(record("x"), "tested", 4)["score"]
        self.assertLess(quality.score(record("x", size={"unique_fraction": 0.1, "overlaps_with": ["y"]}), "tested", 4)["score"], base)
        self.assertLess(quality.score(record("x", size={"corpus_value": "marginal"}), "tested", 4)["score"], base)
        self.assertLess(quality.score(record("x", license={"redistribution": "no"}), "tested", 4)["score"], base)
        self.assertLess(quality.score(record("x", difficulty={"level": 4}), "tested", 4)["score"], base)

    def test_reasons_say_what_holds_a_source_back(self):
        q = quality.score(record("x", license={"redistribution": "unknown"}), "untested", 0)
        self.assertTrue(q["reasons"])
        self.assertTrue(all(isinstance(r, str) and r for r in q["reasons"]))

    def test_unique_fraction_is_clamped(self):
        self.assertEqual(quality.unique_fraction({}), 1.0)
        self.assertEqual(quality.unique_fraction({"unique_fraction": 7}), 1.0)
        self.assertEqual(quality.unique_fraction({"unique_fraction": -1}), 0.0)
        self.assertEqual(quality.unique_fraction({"unique_fraction": "half"}), 1.0)


if __name__ == "__main__":
    unittest.main()
