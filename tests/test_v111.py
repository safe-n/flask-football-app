"""0.10.11 - usuwanie pozycji: 🗑 w szkicu i w zatwierdzonym kuponie (dopóki typ w grze); kafelek nie usuwa z kuponu."""
import unittest

from fbpred import betmarkets as bm, db, picks
from tests.test_v100 import RES, TestPicksWeb, _leg, _mem


class TestRemove(unittest.TestCase):
    def test_rules(self):
        conn = _mem()
        picks.add(conn, _leg("1"), "1", 0.6)
        picks.add(conn, _leg("o2.5", "C", "D"), "Over", 0.5)
        picks.add(conn, _leg("btts", "E", "F"), "BTTS", 0.5)
        cid = picks.confirm(conn)
        with self.assertRaises(picks.Locked):
            picks.remove(conn, leg=_leg("1"))                                         # klik kafelka - nie
        picks.remove(conn, pick_id=1, from_coupon=True)                                # przycisk 🗑 - tak
        self.assertEqual(picks.coupons(conn)[0]["n"], 2)
        picks.set_status(conn, 2, "hit")
        with self.assertRaises(picks.Locked):
            picks.remove(conn, pick_id=2, from_coupon=True)                            # rozliczony - zostaje
        picks.remove(conn, pick_id=3, from_coupon=True)
        self.assertEqual([c["n"] for c in picks.coupons(conn)], [1])
        self.assertEqual(picks.coupons(conn)[0]["id"], cid)


class TestRemoveWeb(TestPicksWeb):
    def test_button(self):
        a, b = self.up[0], self.up[1]
        la = bm.leg_id("E0", self.tom, a["home"], a["away"], "1")
        picks.add(self.conn, la, "1 – gospodarz wygra", 0.6)
        picks.add(self.conn, bm.leg_id("E0", self.tom, "Nott'm Forest", b["away"], "1"), "1", 0.5)
        picks.add(self.conn, bm.leg_id("E0", self.tom, b["home"], b["away"], "o2.5"), "Over 2.5 goli", 0.6)
        page = self.c.get("/picks?league=E0").get_data(as_text=True)
        self.assertEqual(page.count(">Usuń</button>"), 3)
        self.assertIn('data-confirm="Usunąć typ: Nott&#39;m Forest', page)   # apostrof nie psuje atrybutu
        cid = picks.confirm(self.conn)
        r = self.c.post("/picks/1/delete?league=E0")
        self.assertIn("Usuni%C4%99to", r.headers["Location"])
        self.assertEqual(len(picks.legs(self.conn)), 2)
        db.upsert_matches(self.conn, [{**b, "status": "FT", **RES}])
        page = self.c.get("/picks?league=E0").get_data(as_text=True)                   # Over rozliczony -> bez „Usuń”
        self.assertEqual(page.count(">Usuń</button>"), 1)
        r = self.c.post("/picks/3/delete?league=E0")
        self.assertIn("rozliczony", r.headers["Location"].replace("%20", " ").encode().decode())
        self.assertEqual(self._post(la).status_code, 200)                              # usunięty typ można znów kliknąć


if __name__ == "__main__":
    unittest.main()
