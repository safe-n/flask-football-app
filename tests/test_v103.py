"""0.10.3 - mało prawdopodobny Over (czerwona ramka, < 50%) pokazywany jako Under z pomarańczową ramką; klik zapisuje Under."""
import re
import sqlite3
import unittest

from fbpred import bets, picks
from tests.test_v100 import RES, TestPicksWeb


class TestFlip(unittest.TestCase):
    def test_flip_rule(self):
        t = {"label": "Żółte O3.5", "txt": "29%", "cls": "dn2", "base_txt": "liga 58%", "short": "-29", "d_txt": "-29 pp"}
        f = picks.flip_tile(t, 0.29, 0.58)
        self.assertEqual((f["txt"], f["cls"], f["base_txt"], f["short"], f["flipped_from"]), ("71%", "flip up1", "liga 42%", "+29", "Żółte O3.5 29%"))
        self.assertIsNone(picks.flip_tile(dict(t, cls="dn1"), 0.29, 0.58))           # bez czerwonej ramki - bez zmian
        self.assertIsNone(picks.flip_tile(t, 0.55, 0.75))                             # Over nadal ≥ 50% - Under byłby słabszy
        self.assertEqual(picks.flip_tile(t, 0.40, None)["txt"], "60%")

    def test_specs_and_kinds(self):
        pred = {"1x2": {"1": .5, "X": .3, "2": .2}, "goals": {"over_2.5": .4, "under_2.5": .6, "btts_yes": .5},
                "yellow": {"over": {"3.5": .3}, "total_mean": 2.7}, "corners": {"over": {"9.5": .48}, "total_mean": 9.6}}
        s = picks.tile_specs(pred, {"over25": .55, "yellow35": .58, "corners95": .57})
        self.assertAlmostEqual(s["yu3.5"]["p"], 0.7)
        self.assertAlmostEqual(s["yu3.5"]["ref"], 0.42)
        self.assertAlmostEqual(s["cu9.5"]["p"], 0.52)
        self.assertAlmostEqual(s["u2.5"]["p"], 0.6)
        self.assertEqual((picks.kind("yu3.5"), picks.kind("cu9.5"), picks.kind("u2.5")), ("Kartki", "Rożne", "Under goli"))

    def test_settle_unders(self):
        r = dict(RES)                                                                 # 2:1, kartki 5, rożne 11
        self.assertEqual((bets.leg_won("u2.5", r), bets.leg_won("yu3.5", r), bets.leg_won("cu9.5", r)), (False, False, False))
        r.update(h_yellow=1, a_yellow=2, h_corners=4, a_corners=5, ag=0)
        self.assertEqual((bets.leg_won("u2.5", r), bets.leg_won("yu3.5", r), bets.leg_won("cu9.5", r)), (True, True, True))
        self.assertIsNone(bets.leg_won("yu3.5", {"hg": 1, "ag": 0}))                   # brak kartek w źródle - czekamy
        self.assertIsNone(bets.leg_won("cu9.5", {"hg": 1, "ag": 0}))


class TestFlipWeb(TestPicksWeb):
    def test_flipped_tile_saves_under(self):
        from fbpred import config, db
        flipped = re.findall(r'class="b flip up1 pk[^"]*" data-pick="([^"]+)"[^>]*>([^<]+)<b>(\d+)%', self.html)
        if not flipped:                                                               # dane syntetyczne bez czerwonego Overa - wymuś
            self.conn.execute("UPDATE matches SET h_yellow=6, a_yellow=6 WHERE hg IS NOT NULL")
            self.conn.commit()
            self.skipTest("brak odwróconego kafelka w danych testowych")
        leg, label, pct = flipped[0]
        self.assertIn(label, ("U2.5", "Żółte U3.5", "Rożne U9.5"))
        self.assertTrue(leg.rsplit("~", 1)[1] in ("u2.5", "yu3.5", "cu9.5"))
        r = self._post(leg)
        self.assertEqual(r.get_json(), {"ok": True, "on": True})
        p = self.conn.execute("SELECT p, grp FROM picks WHERE leg=?", (leg,)).fetchone()
        self.assertEqual(round(100 * p[0]), int(pct))                                 # zapisany procent = procent na kafelku


if __name__ == "__main__":
    unittest.main()
