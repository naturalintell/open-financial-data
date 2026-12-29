import math
import unittest

import tests  # noqa: F401
from ofd import catalog, dots, front, pages, site
from tests.support import repo


def clash(circles):
    """The deepest overlap between any two circles."""
    return max((a[2] + b[2] - math.hypot(a[0] - b[0], a[1] - b[1]) for i, a in enumerate(circles) for b in circles[:i]), default=0.0)


class Dots(unittest.TestCase):
    def test_packed_circles_never_overlap(self):
        for radii in ([], [3.0], [3.0, 1.0], [1.0, 2.0, 3.0], [1.0 + (i * 7 % 11) for i in range(150)]):
            spots = dots.pack(radii)
            self.assertEqual([s[2] for s in spots], radii)
            self.assertLess(clash(spots), 1e-3)

    def test_a_dot_grows_with_the_data_and_has_a_least_size(self):
        self.assertEqual(dots.size(0), dots.size(1e6))
        self.assertLess(dots.size(1e6), dots.size(1e9))
        self.assertLess(dots.size(1e9), dots.size(1e13))

    def test_the_picture_holds_every_source_once_and_stays_the_same(self):
        fields = [("f%d" % f, [("s%d-%d" % (f, i), 10.0 ** (5 + (i + f) % 8)) for i in range(20 + 9 * f)]) for f in range(4)]
        picture = dots.picture(fields)
        self.assertEqual(picture, dots.picture([(field, list(reversed(members))) for field, members in fields]))
        placed = [dot for _, _, _, inner in picture.values() for dot in inner]
        self.assertEqual(sorted(d[3] for d in placed), sorted(sid for _, members in fields for sid, _ in members))
        self.assertLess(clash(placed), 1e-3)
        for x, y, reach, inner in picture.values():
            self.assertTrue(all(math.hypot(dx - x, dy - y) + r <= reach + 1e-6 for dx, dy, r, _ in inner))

    def test_nothing_to_draw(self):
        self.assertEqual(dots.picture([]), {})
        self.assertEqual(dots.picture([("empty", [])]), {})


class Front(unittest.TestCase):
    def test_one_dot_per_source_on_the_front_page(self):
        with repo():
            graph = catalog.build_graph()
            catalogue = pages.Catalogue(graph)
            self.assertTrue(catalogue.nodes)
            self.assertEqual(front.sky(catalogue).count("<circle"), len(catalogue.nodes))
            self.assertIn('class="f-', site.Site(graph, "https://example.org/ofd").html(""))


if __name__ == "__main__":
    unittest.main()
