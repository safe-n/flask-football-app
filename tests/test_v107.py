"""0.10.7 - Zestawienie -> zatwierdzony kupon w Moich typach (szanse z serwera, kursy z Zestawienia)."""
import unittest

from fbpred import betmarkets as bm, picks
from tests.test_v100 import TestPicksWeb, _leg, _mem
from tests.pagejs import with_js


class TestAddCoupon(unittest.TestCase):
    def test_confirm_only_given_ids(self):
        conn = _mem()
        picks.add(conn, _leg("X", "D1", "D2"), "X", 0.3)                              # inny typ wisi w szkicu
        cid, skipped = picks.add_coupon(conn, [{"id": _leg("1"), "rynek": "1", "p": 0.6, "kurs": 1.7, "fav": True},
                                               {"id": _leg("o2.5", "C", "D"), "rynek": "Over", "p": 0.5}])
        self.assertEqual(skipped, [])
        c = picks.coupons(conn)[0]
        self.assertEqual((c["id"], c["n"]), (cid, 2))
        self.assertEqual(len(picks.draft(conn)), 1)                                    # szkic nietknięty
        self.assertEqual(picks.kind("1", True), conn.execute("SELECT grp FROM picks WHERE key='1'").fetchone()[0])
        cid2, skipped = picks.add_coupon(conn, [{"id": _leg("1"), "rynek": "1", "p": 0.6, "mecz": "A – B"},
                                                {"id": _leg("X", "D1", "D2"), "rynek": "X", "p": 0.3, "kurs": 3.2}])
        self.assertEqual(len(skipped), 1)
        self.assertIn("już na kuponie nr", skipped[0])
        self.assertEqual(conn.execute("SELECT coupon, kurs FROM picks WHERE key='X'").fetchone(), (cid2, 3.2))
        with self.assertRaises(ValueError):
            picks.add_coupon(conn, [{"id": _leg("1"), "rynek": "1", "p": 0.6}])


class TestFromCouponWeb(TestPicksWeb):
    def test_api(self):
        a, b = self.up[0], self.up[1]
        legs = [bm.leg_id("E0", self.tom, a["home"], a["away"], "d_either"), bm.leg_id("E0", self.tom, b["home"], b["away"], "1X")]
        for _ in range(60):
            r = self.c.post("/api/picks/from-coupon", json={"legs": legs + ["zly"], "odds": ["1,55", ""]})
            if r.status_code != 202:
                break
        j = r.get_json()
        self.assertTrue(j["ok"], j)
        self.assertEqual(j["n"], 2)
        self.assertEqual(len(j["pominiete"]), 1)                                       # zły identyfikator zgłoszony
        rows = self.conn.execute("SELECT key, kurs, coupon, grp FROM picks ORDER BY id").fetchall()
        self.assertEqual([(r[0], r[2]) for r in rows], [("d_either", j["kupon"]), ("1X", j["kupon"])])
        self.assertEqual(rows[0][3], "Remisy w połowach")
        self.assertIn("Zapisz jako kupon w Moich typach", with_js(self.c.get("/coupon?league=E0").get_data(as_text=True)))
        page = self.c.get("/picks?league=E0").get_data(as_text=True)
        self.assertIn(f"Kupon nr {j['kupon']}", page)
        self.assertIn("z Zestawienia", page)
        self.assertEqual(self.c.post("/api/picks/from-coupon", json={"legs": ["zly"]}).status_code, 400)


class TestEmptyNote(unittest.TestCase):
    def test_note_nan_after_import(self):
        conn = _mem()
        picks.add(conn, _leg("1"), "1", 0.6)
        picks.confirm(conn)                                                            # bez notatki
        new = _mem()
        picks.import_coupons(new, picks.export_coupons(conn)[0])
        picks.import_text(new, picks.export_text(conn)[0])
        self.assertEqual(picks.coupons(new)[0]["note"], "")


if __name__ == "__main__":
    unittest.main()
