"""0.10.6 - po restarcie Rendera typy wracają z GitHuba na samym początku, a do tego czasu zapisy typów są zablokowane
(klik kafelka nie może nadpisać kopii na GitHubie prawie pustą listą). Do tego: wyścig migracji kolumny kickoff."""
import sqlite3
import tempfile
import threading
import unittest
from pathlib import Path

from fbpred import bootstrap, config, db, gh_store, picks
from tests.test_v100 import TestPicksWeb, _leg, _mem


class TestGuard(unittest.TestCase):
    def test_sync_up_refuses_to_shrink_remote(self):
        conn = _mem()
        picks.add(conn, _leg("1"), "1", 0.6)
        remote = picks.export_text(conn)[0]
        for i in range(10):
            picks.add(conn, _leg("1", f"H{i}", f"A{i}"), "1", 0.6)
        big = picks.export_text(conn)[0]
        store = {gh_store.PICKS_PATH: big}
        old = gh_store.pull, gh_store.push
        gh_store.pull = lambda path=None, branch=None: (store.get(path), None)
        gh_store.push = lambda text, path=None, branch=None, message="": store.__setitem__(path, text)
        try:
            small = _mem()
            picks.import_text(small, remote)                                       # 1 typ lokalnie, 11 na GitHubie
            with self.assertRaises(RuntimeError):
                gh_store.picks_sync_up(small)
            self.assertEqual(store[gh_store.PICKS_PATH], big)                        # kopia nietknięta
        finally:
            gh_store.pull, gh_store.push = old

    def test_pull_picks_sets_ready(self):
        old = config.GITHUB_TOKEN, config.DB_PATH, gh_store.picks_sync_down
        config.DB_PATH = Path(tempfile.mkdtemp()) / "r.db"
        try:
            bootstrap.PICKS_READY.clear()
            config.GITHUB_TOKEN = ""
            self.assertTrue(bootstrap.pull_picks(log=lambda *_: None))              # bez GitHuba - od razu gotowe
            self.assertTrue(bootstrap.PICKS_READY.is_set())
        finally:
            config.GITHUB_TOKEN, config.DB_PATH, gh_store.picks_sync_down = old
            bootstrap.PICKS_READY.set()

    def test_kickoff_migration_race(self):
        path = Path(tempfile.mkdtemp()) / "k.db"
        c = sqlite3.connect(path)
        c.execute("CREATE TABLE matches (league TEXT, date TEXT, home TEXT, away TEXT)")
        c.commit()
        c.close()
        errs = []

        def go():
            try:
                db.connect(path)
            except Exception as e:  # noqa: BLE001
                errs.append(e)
        ts = [threading.Thread(target=go) for _ in range(6)]
        [t.start() for t in ts]
        [t.join() for t in ts]
        self.assertEqual(errs, [])


class TestWebGate(TestPicksWeb):
    def test_writes_wait_for_github(self):
        m = self.up[0]
        from fbpred import betmarkets as bm
        leg = bm.leg_id("E0", self.tom, m["home"], m["away"], "1")
        old = gh_store.enabled
        gh_store.enabled = lambda: True
        bootstrap.PICKS_READY.clear()
        try:
            r = self.c.post("/api/picks", json={"leg": leg})
            self.assertEqual(r.status_code, 503)
            self.assertIn("Wczytuję Twoje typy", r.get_json()["blad"])
            self.assertIn("Wczytuję Twoje typy", self.c.get("/picks").get_data(as_text=True))
            r = self.c.post("/picks/confirm", data={})
            self.assertIn("Wczyt", r.headers["Location"])
            self.assertEqual(len(picks.legs(self.conn)), 0)
        finally:
            bootstrap.PICKS_READY.set()
            gh_store.enabled = old
        self.assertEqual(self._post(leg).status_code, 200)


if __name__ == "__main__":
    unittest.main()
