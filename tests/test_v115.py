"""0.10.15 - siła rynków w ligach: ⭐ mocny / ▽ słaby rynek (z backtestu), tabelka na stronie Mecze, uwaga w doradcy kuponu."""
import unittest

import numpy as np
import pandas as pd

from fbpred import betmarkets as bm, picks, strength
from tests.test_v100 import TestPicksWeb, _leg, _mem


def _wf(n=400, hit_ou=0.75, hit_cor=0.55, seed=1):
    rng = np.random.default_rng(seed)
    p = np.full(n, 0.7)
    return pd.DataFrame({"league": "E0", "p1": 0.7, "px": 0.2, "p2": 0.1, "y": (rng.random(n) < 0.6) * 0 + (rng.random(n) >= 0.6) * 2,
                         "p_over25": p, "y_over25": (rng.random(n) < hit_ou).astype(float),
                         "p_cor": 1 - p, "y_cor": (rng.random(n) >= hit_cor).astype(float)})   # Under rożnych 70%, wchodzi ~55%


class TestBuild(unittest.TestCase):
    def test_verdicts(self):
        j = strength.build(_wf())
        r = j["ligi"]["E0"]
        self.assertEqual(r["ou25"]["ocena"], "mocny")
        self.assertEqual(r["cor"]["ocena"], "slaby")              # liczy stronę Under (p < 0.5)
        self.assertAlmostEqual(r["cor"]["model"], 0.7)
        self.assertEqual(strength.verdict(50, 0.9), "")            # za mało typów na ⭐
        self.assertEqual(strength.verdict(39, 0.5), "")
        self.assertEqual(strength.verdict(40, 0.62), "slaby")

    def test_lookup_real_file(self):
        s = strength.lookup("P1", "y3.5", p=0.8)
        self.assertEqual(s["ocena"], "mocny")
        self.assertEqual(s["znak"], "⭐")
        self.assertIsNone(strength.lookup("P1", "y3.5", p=0.55))      # ⭐ tylko dla typu >= 65%
        self.assertEqual(strength.lookup("E0", "cu9.5", p=0.4)["ocena"], "slaby")
        self.assertIsNone(strength.lookup("EL", "y3.5", p=0.8))       # liga bez danych
        self.assertIsNone(strength.lookup("E0", "X", p=0.8))
        self.assertEqual(strength.lookup("SP1", "1", fav=True, p=0.7)["ocena"], "mocny")
        self.assertIsNone(strength.lookup("SP1", "1", fav=False, p=0.7))
        self.assertEqual(strength.for_leg(_leg("c9.5"), p=0.7)["ocena"], "slaby")
        self.assertIsNone(strength.for_leg("zly"))
        t = strength.table("E0")
        self.assertEqual(t, sorted(t, key=lambda x: -x["trafnosc"]))


class TestAdviseStrength(unittest.TestCase):
    def test_weak_listed(self):
        conn = _mem()
        picks.add(conn, _leg("c9.5"), "Rożne over 9.5", 0.7)
        picks.add(conn, _leg("d_ht", "C", "D"), "Remis do przerwy", 0.68)
        picks.add(conn, _leg("btts", "E", "F"), "BTTS", 0.6)
        a = picks.advise(picks.draft(conn))
        self.assertEqual([l["label"] for l in a["slabe"]], ["Rożne over 9.5"])
        self.assertEqual(a["mocne"], 1)


class TestStrengthWeb(TestPicksWeb):
    def test_pages(self):
        html = self.c.get("/?league=E0").get_data(as_text=True)
        self.assertIn("⭐ Rynki w tej lidze", html)
        m = self.up[0]
        picks.add(self.conn, bm.leg_id("E0", self.tom, m["home"], m["away"], "c9.5"), "Rożne over 9.5", 0.7)
        picks.add(self.conn, bm.leg_id("E0", self.tom, m["home"], m["away"], "d_ht"), "Remis do przerwy", 0.7)
        page = self.c.get("/picks?league=E0").get_data(as_text=True)
        self.assertIn('class="st slaby"', page)
        self.assertIn('class="st mocny"', page)
        self.assertIn("Słabe rynki w swojej lidze", page)


if __name__ == "__main__":
    unittest.main()
