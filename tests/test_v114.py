"""0.10.14 - doradca kuponu: oczekiwane trafienia, najsłabsze typy, podział na mniejsze kupony, skuteczność w rodzajach typów."""
import unittest

import numpy as np

from fbpred import betmarkets as bm, picks
from tests.test_v100 import TestPicksWeb, _leg, _mem


class TestAdvise(unittest.TestCase):
    def test_numbers_and_split(self):
        conn = _mem()
        ps = [0.8, 0.75, 0.7, 0.65, 0.6, 0.55, 0.5, 0.45]
        for i, p in enumerate(ps):
            picks.add(conn, _leg("btts" if i % 2 else "1", f"H{i}", f"A{i}"), "t", p, fav=True)
        a = picks.advise(picks.draft(conn))
        self.assertEqual(a["n"], 8)
        self.assertAlmostEqual(a["p_all"], float(np.prod(ps)))
        self.assertAlmostEqual(a["exp_hits"], sum(ps))
        self.assertTrue(a["warn"])
        self.assertEqual([l["p"] for l in a["weakest"]], [0.45, 0.5, 0.55])
        self.assertAlmostEqual(a["weakest"][0]["bez"], np.prod(ps) / 0.45)
        self.assertEqual([len(g["legs"]) for g in a["split"]], [4, 4])
        self.assertAlmostEqual(a["split"][0]["p"], 0.8 * 0.75 * 0.7 * 0.65)
        self.assertGreater(a["p_any_group"], a["split"][0]["p"])

    def test_same_match_split_and_skill(self):
        conn = _mem()
        picks.add(conn, _leg("1"), "1", 0.7, fav=True)
        picks.add(conn, _leg("o2.5"), "Over", 0.6)                                     # ten sam mecz A–B
        picks.add(conn, _leg("btts", "C", "D"), "BTTS", 0.6)
        a = picks.advise(picks.draft(conn))
        self.assertTrue(a["same_match"])
        for g in a["split"]:                                                           # jeden mecz = jedna grupa
            ms = [l["mecz"] for l in g["legs"]]
            self.assertEqual(len(ms), len(set(ms)))
        hist = picks.load(conn).copy()
        hist.loc[:, "status"] = ["hit", "miss", "hit"]
        a = picks.advise(picks.draft(conn), hist)
        sk = {l["grp"]: l["skill"] for l in a["legs"]}
        self.assertEqual(sk["BTTS"]["n"], 1)
        self.assertEqual(sk["BTTS"]["hit"], 1)
        self.assertIsNone(picks.advise(picks.draft(conn).head(1)))                    # jeden typ - bez doradcy


class TestAdviseWeb(TestPicksWeb):
    def test_page(self):
        for i, m in enumerate(self.up[:3]):
            picks.add(self.conn, bm.leg_id("E0", self.tom, m["home"], m["away"], "1"), "1 – gospodarz wygra", 0.6 + i / 20, fav=True)
        page = self.c.get("/picks?league=E0").get_data(as_text=True)
        self.assertIn("🧭 Doradca kuponu", page)
        self.assertIn("Najbardziej obniżają szansę", page)
        self.assertIn("Twoja skuteczność", page)
        picks.confirm(self.conn)
        page = self.c.get("/picks?league=E0").get_data(as_text=True)
        self.assertEqual(page.count("🧭 Doradca kuponu"), 1)                           # zatwierdzony kupon w grze


if __name__ == "__main__":
    unittest.main()
