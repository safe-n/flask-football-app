"""0.10.4 - wydruk jednego kuponu z Moich typów (szkic albo zatwierdzony): mecz, typ, szansa, łączna szansa, kurs."""
import unittest

from fbpred import betmarkets as bm, db, picks
from tests.test_v100 import RES, TestPicksWeb


class TestCouponPrint(TestPicksWeb):
    def test_print(self):
        a, b = self.up[0], self.up[1]
        la = bm.leg_id("E0", self.tom, a["home"], a["away"], "1")
        lb = bm.leg_id("E0", self.tom, b["home"], b["away"], "u2.5")
        picks.add(self.conn, la, "1 – gospodarz wygra", 0.62)
        picks.add(self.conn, lb, "Under 2.5 goli", 0.55, kurs=1.9)
        self.assertEqual(self.c.get("/picks/print/szkic").status_code, 200)
        page = self.c.get("/picks?league=E0").get_data(as_text=True)
        self.assertIn('href="/picks/print/szkic?league=E0&auto=1"', page)
        h = self.c.get("/picks/print/szkic").get_data(as_text=True)
        for t in ("Kupon (szkic)", f"{a['home']} – {a['away']}", "1 – gospodarz wygra", "62%", "Under 2.5 goli", "55%", "34%", "2.93"):
            self.assertIn(t, h)                                               # 0.62 × 0.55 = 34%, uczciwy kurs 2.93
        self.assertNotIn("window.print();},300", h)
        cid = picks.confirm(self.conn, "sobota")
        h = self.c.get(f"/picks/print/{cid}?auto=1").get_data(as_text=True)
        self.assertIn(f"Kupon nr {cid}", h)
        self.assertIn("sobota", h)
        self.assertIn("window.print();},300", h)                              # auto=1 od razu otwiera okno druku
        self.assertNotIn("wynik</th>", h)
        db.upsert_matches(self.conn, [{**a, "status": "FT", **RES}])
        self.c.get("/picks")                                                  # rozliczenie
        h = self.c.get(f"/picks/print/{cid}").get_data(as_text=True)
        self.assertIn("✓ wszedł", h)
        self.assertEqual(self.c.get("/picks/print/999").status_code, 404)
        self.assertEqual(self.c.get("/picks/print/szkic").status_code, 404)   # pusty szkic
        self.assertEqual(self.c.get("/picks/print/abc").status_code, 404)


if __name__ == "__main__":
    unittest.main()
