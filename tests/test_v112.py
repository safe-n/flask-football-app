"""0.10.12 - informacja o seriach H2H (BTTS, Over 2.5, remisy) obok procentu modelu, bez zmiany procentów."""
import unittest

from fbpred import h2h
from tests.test_v100 import TestPicksWeb


def _h(scores):
    return {"matches": [{"hg": a, "ag": b} for a, b in scores]}


class TestTrends(unittest.TestCase):
    def test_valencia_espanyol(self):
        t = h2h.trends(_h([(3, 2), (2, 2), (1, 1), (1, 1), (2, 2)]), 0.48, 0.43, 0.28)
        self.assertEqual(t, "H2H: obie strzeliły 5/5 (model 48%) · remis 4/5 (model 28%)")   # Over 2.5: 2/5 - bez serii

    def test_low_and_none(self):
        self.assertEqual(h2h.trends(_h([(1, 0), (2, 0), (0, 1), (0, 0)]), 0.5, 0.5, 0.3),
                         "H2H: obie strzeliły 0/4 (model 50%) · Over 2.5 0/4 (model 50%)")
        self.assertIsNone(h2h.trends(_h([(2, 1), (1, 0), (0, 2), (3, 1)]), 0.5, 0.5, 0.3))   # brak wyraźnej serii
        self.assertIsNone(h2h.trends(_h([(2, 2), (1, 1), (3, 3)]), 0.5, 0.5, 0.3))           # za mało spotkań
        self.assertEqual(h2h.trends(_h([(2, 2), (1, 1), (3, 3), (2, 1)]), None, None, None),
                         "H2H: obie strzeliły 4/4 · remis 3/4")                                     # Over 3/4 - poniżej progu


class TestTrendsWeb(TestPicksWeb):
    def test_page_renders(self):
        self.assertEqual(self.c.get("/?league=E0").status_code, 200)


if __name__ == "__main__":
    unittest.main()
