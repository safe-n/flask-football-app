"""0.10.16 - LIVE: gol do przerwy (ESPN, uczciwy kurs w minucie, /live, /api/live)."""
import unittest
from unittest import mock

from fbpred import live
from tests.test_v100 import TestPicksWeb


def ev(home, away, hs="0", as_="0", state="in", name="STATUS_FIRST_HALF", period=1, clock="17'", secs=1020.0):
    t = lambda n: {"displayName": n, "shortDisplayName": n}
    return {"date": "2026-12-21T20:00Z", "competitions": [{
        "status": {"clock": secs, "displayClock": clock, "period": period, "type": {"name": name, "state": state}},
        "competitors": [{"homeAway": "away", "team": t(away), "score": as_, "statistics": [{"name": "totalShots", "displayValue": "3"}]},
                        {"homeAway": "home", "team": t(home), "score": hs, "statistics": [{"name": "totalShots", "displayValue": "7"}]}]}]}


class TestMath(unittest.TestCase):
    def test_share_and_remaining(self):
        self.assertEqual(live.share(0), 0)
        q = live.params()["udzial_goli_5min"]
        self.assertEqual(len(q), 10)
        self.assertAlmostEqual(live.share(15), sum(q[:3]) / sum(q), 6)
        self.assertAlmostEqual(live.share(45), sum(q[:9]) / sum(q), 6)
        self.assertAlmostEqual(live.share(17.5), (live.share(15) + live.share(20)) / 2, 6)
        self.assertLess(live.share(60), 1)
        c = live.curve(0.8)
        self.assertAlmostEqual(c[0], 0.8)
        self.assertEqual(len(c), 46)
        self.assertTrue(all(a > b for a, b in zip(c, c[1:])))
        self.assertGreater(c[45], 0)

    def test_waiting_is_neutral_at_fair_odds(self):
        """Szansa z góry = P(gol przed t) + P(0:0 w t) * szansa w t; czekanie nie tworzy wartości."""
        p = 0.8
        for t in (10, 25, 40):
            before = 1 - (1 - p) / (1 - live.remaining(p, t))
            self.assertAlmostEqual(before + (1 - before) * live.remaining(p, t), p, 9)

    def test_pre_match(self):
        self.assertAlmostEqual(live.pre_match(0.72), 0.727, 2)
        self.assertGreater(live.pre_match(0.72, 1.4, 3.0), live.pre_match(0.72, 2.2, 1.7))
        for bad in ((None, None), (float("nan"), 2.0), ("", ""), (0, 0)):
            self.assertAlmostEqual(live.pre_match(0.72, *bad), live.pre_match(0.72))


class TestParse(unittest.TestCase):
    def test_phases(self):
        r = live.parse({"events": [
            ev("A", "B"), ev("C", "D", "1", "2", clock="45'+2'"), ev("E", "F", name="STATUS_HALFTIME", clock="HT"),
            ev("G", "H", period=2, name="STATUS_SECOND_HALF", clock="60'"), ev("I", "J", state="pre", name="STATUS_SCHEDULED", clock="0'"),
            ev("K", "L", state="post", name="STATUS_POSTPONED"), ev("M", "N", clock="", secs=None), {"competitions": []}]})
        self.assertEqual([x["phase"] for x in r], ["1h", "1h", "ht", "2h", "pre"])
        self.assertEqual((r[0]["home"][0], r[0]["away"][0], r[0]["minute"], r[0]["stats"]), ("A", "B", 17.0, ["strzały 7:3"]))
        self.assertEqual((r[1]["hg"], r[1]["ag"], r[1]["minute"]), (1, 2, 47.0))
        self.assertIsNone(r[4]["hg"])


class TestNames(unittest.TestCase):
    def test_espn_aliases(self):
        for espn, ours in (("FC Cologne", "FC Koln"), ("Internazionale", "Inter"), ("Sporting CP", "Sp Lisbon"),
                           ("Fortuna Sittard", "For Sittard"), ("Paris Saint-Germain", "Paris SG")):
            self.assertEqual(live.team([espn], [ours, "Paris FC", "Milan"]), ours)
        self.assertIsNone(live.team(["Real Madrid"], ["Milan"]))


class TestFeed(unittest.TestCase):
    def test_cache_and_failure(self):
        t, calls, fail = [1e9], [], [False]

        def get(lg, day):
            calls.append(lg)
            if fail[0]:
                raise OSError("x")
            return live.parse({"events": [ev("A", "B")]})
        f = live.Feed(get, lambda: t[0])
        f.get(["E0", "EL"]); f.get(["E0"])
        self.assertEqual(calls, ["E0"])                               # EL poza feedem, drugi raz z pamięci
        t[0] += live.FRESH; fail[0] = True
        d = f.get(["E0"])["E0"]
        self.assertTrue(d["error"] and d["rows"])                     # krótka awaria: stare dane z oznaczeniem
        t[0] += live.STALE
        self.assertEqual(f.get(["E0"])["E0"]["rows"], [])             # dłuższa: nie udajemy, że to „na żywo”

    def test_idle_leagues_polled_rarely(self):
        t, calls = [1e9], []
        f = live.Feed(lambda lg, day: calls.append(lg) or [], lambda: t[0])
        f.get(["E0"]); t[0] += 60; f.get(["E0"])
        self.assertEqual(len(calls), 1)
        t[0] += live.IDLE; f.get(["E0"])
        self.assertEqual(len(calls), 2)


def com(*rows):
    team = lambda n: {"displayName": n}
    return {"header": {"competitions": [{"competitors": [{"homeAway": "home", "team": team("Arsenal")}, {"homeAway": "away", "team": team("Brighton & Hove Albion")}]}]},
            "commentary": [{"sequence": i, "time": {"displayValue": m}, "text": t} for i, (m, t) in enumerate(rows)][::-1]}


class TestMomentum(unittest.TestCase):
    def test_commentary_uses_other_names(self):
        """0.10.20: relacja nazywa drużyny inaczej niż tabela wyników - wcześniej wykres gubił ich zdarzenia."""
        for h, a, x, y in ((["Werder Bremen", "Bremen"], ["Bayern Munich", "Bayern"], "SV Werder Bremen", "FC Bayern München"),
                           (["Sporting CP", "Sporting"], ["Braga"], "Sporting Lisbon", "Sporting Braga"),
                           (["Mainz"], ["FC Cologne", "Cologne"], "1. FSV Mainz 05", "1. FC Köln"),
                           (["NEC Nijmegen", "NEC"], ["AZ Alkmaar", "AZ"], "N.E.C.", "AZ"),
                           (["Vitória de Guimarães", "Vitória SC"], ["FC Famalicao"], "Vitoria Guimaraes", "Famalicão")):
            self.assertEqual(live.sides({x: 9, y: 7}, {"home": h, "away": a}), {x: "home", y: "away"}, (x, y))
            self.assertEqual(live.sides({y: 9, x: 7}, {"home": a, "away": h}), {x: "away", y: "home"}, (x, y))
        self.assertEqual(live.sides({"Zupełnie Inna": 1}, {"home": ["Arsenal"], "away": ["Chelsea"]}), {})
        self.assertEqual(live._who("Corner,  1. FC Köln. Conceded by X."), ["1. FC Köln"])
        self.assertEqual(live._who("Corner, FC St. Pauli Hamburg. Conceded by X."), ["FC St. Pauli Hamburg"])

    def test_events(self):
        j = live.momentum(com(
            ("", "Lineups are announced."), ("3'", "Attempt saved. B Saka (Arsenal) left footed shot."), ("5'", "Corner, Brighton & Hove Albion. Conceded by X."),
            ("9'", "Foul by X (Arsenal)."), ("9'", "Y (Brighton & Hove Albion) wins a free kick in the attacking half."),
            ("12'", "X (Arsenal) is shown the yellow card for a bad foul."), ("20'", "Goal! Arsenal 1, Brighton & Hove Albion 0. X (Arsenal) header."),
            ("22'", "GOAL OVERTURNED BY VAR: X (Arsenal) scores but the goal is ruled out."),
            ("45'+2'", "Own Goal by Z, Arsenal. Arsenal 0, Brighton & Hove Albion 1.")))
        self.assertEqual((j["home"][3], j["away"][5], j["away"][9], j["home"][12]), (3.0, 1.5, 0.7, 0.0))
        self.assertEqual([(z["m"], z["s"], z["t"]) for z in j["znaki"]], [(5, "away", "corner"), (12, "home", "yellow"), (45, "away", "goal")])
        self.assertEqual(live.momentum({})["opisy"], 0)

    def test_cache_and_failure(self):
        t, n = [1e9], []

        def get(lg, i):
            n.append(i)
            if len(n) > 1:
                raise OSError
            return {"opisy": 1}
        p = live.Pressure(get, lambda: t[0])
        p.get("E0", "1"); p.get("E0", "1")
        self.assertEqual(len(n), 1)
        t[0] += 61
        self.assertEqual(p.get("E0", "1"), {"opisy": 1})
        t[0] += 61; p.get("E0", "2")
        self.assertIsNone(p.get("E0", "2"))


class TestLiveWeb(TestPicksWeb):
    def test_live(self):
        m = self.up[0]
        rows = live.parse({"events": [ev(m["home"], m["away"]), ev("Nieznany X", "Nieznany Y")]})
        self.c.get("/?league=E0")                                     # model w pamięci podręcznej
        with mock.patch.object(live, "fetch", lambda lg, day: rows if lg == "E0" else []):
            j = self.c.get("/api/live").get_json()
        a, b = j["mecze"]
        self.assertEqual((j["zrodlo"]["E0"]["mecze"], j["zrodlo"]["E0"]["nierozpoznane"]), (2, ["Nieznany X", "Nieznany Y"]))
        self.assertEqual((a["home"], a["away"]), (m["home"], m["away"]))
        self.assertTrue(0 < a["p_now"] < a["p0"] < 1)
        self.assertIsNone(b["p0"])                                    # nieznane drużyny: brak prognozy zamiast zgadywania
        self.assertEqual(self.c.get("/api/live/napor?league=E0&id=999").status_code, 404)   # tylko mecze z feedu
        self.assertEqual(self.c.get("/api/live/napor?league=XX&id=1").status_code, 404)
        html = self.c.get("/live").get_data(as_text=True)
        self.assertIn("gol do przerwy", html)
        self.assertNotIn('<select name="league"', html)               # LIVE nie dzieli na ligi (0.10.17)
        self.assertIn('<select name="league"', self.c.get("/?league=E0").get_data(as_text=True))


if __name__ == "__main__":
    unittest.main()
