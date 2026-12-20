"""0.10.13 - kalibracja rynków: p' = sigmoid(a + b*logit(p)) na liniach sprawdzonych w backteście."""
import json
import unittest
from pathlib import Path

import numpy as np

from fbpred import params
from fbpred.predictor import MatchPredictor
from fbpred.synthetic import generate


class TestMarketCalib(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        df = generate(n_seasons=2, seed=5, league="E0", start_year=2023)
        cls.df = df[df.hg.notna()]

    def test_file_and_skip(self):
        j = json.loads((Path(params.__file__).resolve().parent.parent / "params" / "market_calib.json").read_text(encoding="utf-8"))
        for k in ("over25", "btts", "draw_2h", "yellow", "corners"):
            a, b = j["rynki"][k]
            self.assertTrue(0.3 < b < 1.0, k)                                       # model był zbyt pewny siebie
        self.assertIsNotNone(params.market_calib("E0"))
        self.assertIsNone(params.market_calib("I1"))                                  # Serie A pominięta
        self.assertIn("tak", params.describe("E0")["kalibracja_rynkow"])

    def test_applied_only_on_checked_lines(self):
        mc = {"over25": [0.08, 0.88], "btts": [0.087, 0.721], "draw_2h": [-0.284, 0.623], "yellow": [0.071, 0.763], "corners": [0.068, 0.629]}
        raw = MatchPredictor(self.df)
        cal = MatchPredictor(self.df, market_calib=mc)
        teams = sorted(set(self.df.home))
        for h, a in ((teams[0], teams[1]), (teams[2], teams[3])):
            r, c = raw.predict(h, a), cal.predict(h, a)
            sig = lambda ab, p: 1 / (1 + np.exp(-(ab[0] + ab[1] * np.log(p / (1 - p)))))
            self.assertAlmostEqual(c["goals"]["btts_yes"], sig(mc["btts"], r["goals"]["btts_yes"]), places=3)
            self.assertAlmostEqual(c["goals"]["btts_yes"] + c["goals"]["btts_no"], 1, places=3)
            self.assertAlmostEqual(c["goals"]["over_2.5"] + c["goals"]["under_2.5"], 1, places=3)
            self.assertEqual(c["goals"]["over_1.5"], r["goals"]["over_1.5"])          # niesprawdzone linie bez zmian
            self.assertEqual(c["1x2"], r["1x2"])
            if "yellow" in r:
                self.assertEqual(c["yellow"]["over"]["4.5"], r["yellow"]["over"]["4.5"])
                self.assertAlmostEqual(c["yellow"]["over"]["3.5"], sig(mc["yellow"], r["yellow"]["over"]["3.5"]), places=3)
            if "corners" in r:
                self.assertAlmostEqual(c["corners"]["over"]["9.5"], sig(mc["corners"], r["corners"]["over"]["9.5"]), places=3)
            if "halves" in r:
                self.assertAlmostEqual(c["halves"]["draw_2h"], sig(mc["draw_2h"], r["halves"]["draw_2h"]), places=3)
            self.assertTrue(c.get("market_calib"))

    def test_shrinks_extremes(self):
        sig = lambda ab, p: 1 / (1 + np.exp(-(ab[0] + ab[1] * np.log(p / (1 - p)))))
        y = [0.071, 0.763]
        self.assertLess(sig(y, 0.83), 0.83)                                           # 83% -> ok. 80% (naprawdę 73%)
        self.assertGreater(sig(y, 0.27), 0.27)                                        # 27% -> ok. 34% (naprawdę 36%)


if __name__ == "__main__":
    unittest.main()
