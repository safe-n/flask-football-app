"""0.10.5 - kursy w zatwierdzonym kuponie: uzupełnianie/poprawa naraz, do chwili rozliczenia typu."""
import sqlite3
import unittest

from fbpred import betmarkets as bm, db, picks
from tests.test_v100 import RES, TestPicksWeb, _leg, _mem


class TestCouponOdds(unittest.TestCase):
    def test_parse(self):
        self.assertEqual((picks.parse_kurs("1,85"), picks.parse_kurs(" 2 "), picks.parse_kurs("")), (1.85, 2.0, None))
        for bad in ("abc", "0,9", "1"):
            with self.assertRaises(ValueError):
                picks.parse_kurs(bad)

    def test_bulk_and_lock_after_settle(self):
        conn = _mem()
        picks.add(conn, _leg("1"), "1", 0.7, kurs=1.4)
        picks.add(conn, _leg("yu3.5", "C", "D"), "Żółte under", 0.71)
        picks.add(conn, _leg("cu9.5", "E", "F"), "Rożne under", 0.58)
        cid = picks.confirm(conn)
        n, bad = picks.set_coupon_odds(conn, cid, {1: "1,4", 2: "1,35", 3: "xx"})
        self.assertEqual(n, 1)                                                     # 1.4 bez zmian, 1.35 nowy
        self.assertEqual(len(bad), 1)
        self.assertIn("to nie kurs", bad[0])
        picks.set_coupon_odds(conn, cid, {3: "1.66"})
        c = picks.coupons(conn)[0]
        self.assertAlmostEqual(c["odds"], 1.4 * 1.35 * 1.66)                          # komplet kursów -> AKO
        self.assertEqual(c["kind"], "AKO")
        picks.set_status(conn, 1, "hit")
        n, bad = picks.set_coupon_odds(conn, cid, {1: "2,0"})
        self.assertEqual(n, 0)
        self.assertIn("już rozliczony", bad[0])
        with self.assertRaises(picks.Locked):
            picks.set_kurs(conn, 1, 2.0)
        picks.set_coupon_odds(conn, cid, {2: ""})                                   # puste pole kasuje kurs
        self.assertIsNone(conn.execute("SELECT kurs FROM picks WHERE id=2").fetchone()[0])


class TestCouponOddsWeb(TestPicksWeb):
    def test_form(self):
        a, b = self.up[0], self.up[1]
        picks.add(self.conn, bm.leg_id("E0", self.tom, a["home"], a["away"], "1"), "1 – gospodarz wygra", 0.62)
        picks.add(self.conn, bm.leg_id("E0", self.tom, b["home"], b["away"], "yu3.5"), "Żółte kartki under 3.5", 0.71)
        cid = picks.confirm(self.conn)
        page = self.c.get("/picks?league=E0").get_data(as_text=True)
        self.assertIn(f'action="/picks/coupon/{cid}/kursy?league=E0"', page)
        self.assertIn("Uzupełnij kursy", page)
        ids = [r[0] for r in self.conn.execute("SELECT id FROM picks ORDER BY id")]
        r = self.c.post(f"/picks/coupon/{cid}/kursy?league=E0", data={f"kurs_{ids[0]}": "1,52", f"kurs_{ids[1]}": "1,35"})
        self.assertEqual(r.status_code, 302)
        self.assertIn(f"#kupon{cid}", r.headers["Location"])
        self.assertEqual([r[0] for r in self.conn.execute("SELECT kurs FROM picks ORDER BY id")], [1.52, 1.35])
        page = self.c.get("/picks?league=E0").get_data(as_text=True)
        self.assertIn("AKO 2.05", page)                                             # 1.52 × 1.35
        self.assertIn("Popraw kursy", page)
        self.assertIn("2.05", self.c.get(f"/picks/print/{cid}").get_data(as_text=True))
        db.upsert_matches(self.conn, [{**m, "status": "FT", **RES} for m in (a, b)])
        page = self.c.get("/picks?league=E0").get_data(as_text=True)                # po rozliczeniu formularza nie ma
        self.assertNotIn(f'action="/picks/coupon/{cid}/kursy', page)


if __name__ == "__main__":
    unittest.main()
