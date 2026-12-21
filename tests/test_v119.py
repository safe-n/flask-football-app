"""0.10.19 - dziennik sygnałów LIVE i Telegram."""
import sqlite3
import unittest
from unittest import mock

from fbpred import config, db, gh_store, live, notify, signals as sig
from tests.test_v100 import TestPicksWeb
from tests.test_v116 import ev


class P:
    teams = ["A", "B", "C", "D"]

    def __init__(self, p=0.85):
        self.p = p

    def predict(self, h, a):
        return {"halves": {"over_0.5_ht": self.p}}


def feed(*evs, error=None):
    rows = live.parse({"events": list(evs)})
    for i, r in enumerate(rows):
        r["id"] = str(i + 1)
    return {"E0": {"rows": rows, "age": 0, "error": error}}


def conn_():
    c = sqlite3.connect(":memory:")
    c.executescript(db.SCHEMA)
    sig.ensure(c)
    return c


NONE = lambda *a: None
T0 = live.start_ts("2026-12-21T20:00Z")


class TestSignals(unittest.TestCase):
    def go(self, c, f, p=0.85, send=None, report=NONE, now=T0 + 1800):
        return sig.tick(c, f, lambda lg: P(p), lambda lg: [], report, send, now)

    def test_once_and_message(self):
        c, sent = conn_(), []
        self.assertEqual(self.go(c, feed(ev("A", "B", clock="5'")), send=sent.append)["nowe"], 0)        # za wcześnie
        for _ in range(2):
            self.go(c, feed(ev("A", "B", clock="28'")), send=sent.append)
        self.assertEqual(len(sent), 1)
        self.assertIn("A – B", sent[0]); self.assertIn("Graj od", sent[0])
        self.assertEqual(c.execute("SELECT minute, sent, result FROM live_signals").fetchall(), [(28.0, 1, "open")])

    def test_no_signal(self):
        c = conn_()
        for f, p in ((feed(ev("A", "B", "1", "0", clock="28'")), .85), (feed(ev("A", "B", clock="43'")), .85), (feed(ev("A", "B", clock="28'")), .6),
                     (feed(ev("A", "B", clock="28'"), error="X"), .85), (feed(ev("A", "Obcy", clock="28'")), .85)):
            self.assertEqual(self.go(c, f, p)["nowe"], 0)

    def test_telegram_failure_hides_token(self):
        def bad(t):
            raise RuntimeError("https://api.telegram.org/botSEKRET/sendMessage")
        c = conn_()
        out = self.go(c, feed(ev("A", "B", clock="28'")), send=bad)
        self.assertEqual((out["nowe"], out["bledy"]), (1, ["Telegram: RuntimeError"]))
        self.assertEqual(c.execute("SELECT sent FROM live_signals").fetchone()[0], 0)

    def settle(self, f, report=NONE, now=T0 + 3000, before=None):
        c = conn_()
        self.go(c, feed(ev("A", "B", clock="28'")))
        if before:
            before(c)
        self.go(c, f, report=report, now=now)
        return c.execute("SELECT result, goals_ht FROM live_signals").fetchone()

    def test_settle(self):
        ht = dict(name="STATUS_HALFTIME", clock="HT")
        h2 = dict(period=2, name="STATUS_SECOND_HALF", clock="60'")
        self.assertEqual(self.settle(feed(ev("A", "B", "1", "0", clock="35'"))), ("open", None))           # gol może cofnąć VAR - czekamy do przerwy
        self.assertEqual(self.settle(feed(ev("A", "B", "1", "0", **ht))), ("hit", 1))
        self.assertEqual(self.settle(feed(ev("A", "B", **ht))), ("miss", 0))
        self.assertEqual(self.settle(feed(ev("A", "B", **h2))), ("miss", 0))
        rep = lambda *m: (lambda lg, i: {"opisy": 5, "znaki": [{"m": x, "s": "home", "t": "goal"} for x in m]})
        self.assertEqual(self.settle(feed(ev("A", "B", "1", "0", **h2)), rep(55)), ("miss", 0))              # gol dopiero po przerwie
        self.assertEqual(self.settle(feed(ev("A", "B", "1", "1", **h2)), rep(40, 55)), ("hit", 1))
        self.assertEqual(self.settle(feed(ev("A", "B", "1", "1", **h2)), rep(55)), ("open", None))           # relacja niezgodna z wynikiem

    def test_settle_from_db_and_void(self):
        def add(c):
            c.execute("INSERT INTO matches (league, date, home, away, hg, ag, hg_ht, ag_ht) VALUES ('E0','2026-12-21','A','B',2,0,1,0)")
        self.assertEqual(self.settle(feed(), now=T0 + 86400, before=add), ("hit", 1))
        self.assertEqual(self.settle(feed(), now=T0 + 15 * 86400), ("void", None))

    def test_summary_roundtrip(self):
        c = conn_()
        for i, (res, k) in enumerate((("hit", 2.0), ("miss", 2.0), ("hit", 1.2), ("open", None), ("void", None))):
            c.execute("INSERT INTO live_signals (id,league,home,away,start,at,p0,minute,p_now,kurs,result) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                      (str(i), "E0", "A", "B", T0, "x", .8, 20, .6, k, res))
        s = sig.summary(c)
        self.assertEqual((s["n"], s["open"], s["z_kursem"]["n"], s["wg_zasady"]["n"]), (3, 1, 3, 2))
        self.assertAlmostEqual(s["z_kursem"]["zysk"], 0.2)
        self.assertAlmostEqual(s["wg_zasady"]["roi"], 0.0)
        text, n = sig.export_text(c)
        d = conn_()
        self.assertEqual((sig.import_text(d, text), sig.export_text(d)), (5, (text, 5)))
        for bad in ("abc", "nan", "inf", "0.5", "999"):
            self.assertRaises(ValueError, sig.set_kurs, c, "0", bad)
        self.assertTrue(sig.set_kurs(c, "0", "1,85"))

    def test_remote_never_shrinks(self):
        c = conn_()
        with mock.patch.object(gh_store, "pull", lambda *a: ("id\n1\n2\n", "s")), mock.patch.object(gh_store, "push") as p:
            self.assertRaises(RuntimeError, gh_store.signals_sync_up, c)
            p.assert_not_called()


class TestLogWeb(TestPicksWeb):
    def test_log(self):
        self.assertIn("Nie ma jeszcze żadnego sygnału", self.c.get("/live/dziennik").get_data(as_text=True))
        sig.ensure(self.conn)
        self.conn.execute("INSERT INTO live_signals (id,league,home,away,start,at,p0,minute,p_now,result) VALUES ('7','E0','A<b>','B',?,'x',.8,20,.6,'hit')", (T0,))
        self.conn.commit()
        self.assertEqual(self.c.post("/live/kurs", json={"id": "7", "kurs": "1,90"}).get_json(), {"ok": True})
        self.assertEqual(self.c.post("/live/kurs", json={"id": "7", "kurs": "x"}).status_code, 400)
        self.assertEqual(self.c.post("/live/kurs", json={"id": "brak", "kurs": "2"}).status_code, 404)
        self.assertEqual(self.c.post("/live/kurs", data={"id": "7", "kurs": "2"}, headers={"Origin": "https://obca.pl"}).status_code, 403)
        self.assertEqual(self.c.post("/live/kurs", data={"id": "7", "kurs": "0"}).status_code, 400)
        html = self.c.get("/live/dziennik").get_data(as_text=True)
        self.assertIn('value="1.90"', html); self.assertIn("Mała próba", html); self.assertNotIn("A<b>", html)

    def test_telegram_button(self):
        self.assertEqual(self.c.post("/live/telegram-test").status_code, 400)
        with mock.patch.object(config, "TELEGRAM_BOT_TOKEN", "SEKRET"), mock.patch.object(config, "TELEGRAM_CHAT_ID", "1"), \
                mock.patch.object(notify, "send_telegram", side_effect=RuntimeError("botSEKRET")):
            r = self.c.post("/live/telegram-test")
            self.assertEqual(r.status_code, 502); self.assertNotIn("SEKRET", r.get_data(as_text=True))
            self.assertEqual(self.c.post("/live/telegram-test").status_code, 429)


if __name__ == "__main__":
    unittest.main()
