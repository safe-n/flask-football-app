"""0.11.0 - nowy wygląd: menu, pliki statyczne, tarcze drużyn, nazwy dni, tabele."""
import re
import unittest

import pandas as pd

from fbpred import config, crest, db
from fbpred.kickoff import day_name
from fbpred.synthetic import generate
from fbpred.web import create_app, table_html
from tests.test_v4 import Env


class TestHelpers(unittest.TestCase):
    def test_day_name(self):
        self.assertEqual(day_name("2026-12-22"), "Wtorek, 22 grudnia")
        self.assertEqual(day_name("2026-12-22", True), "Wt 22.12")

    def test_crest(self):
        self.assertEqual([crest.short(n) for n in ("Arsenal", "Man City", "Man United", "Nott'm Forest", "Łódź", "")],
                         ["ARS", "MCI", "MUN", "NFO", "LOD", "?"])
        self.assertIn(crest.NEUTRAL[0], crest.svg("Nieznany Klub"))
        self.assertNotIn("<script", crest.svg("<script>"))

    def test_table_text_left_numbers_right_and_escaped(self):
        h = table_html(pd.DataFrame({"mecz": ["<b>A</b>"], "p": [0.5], "typ": ["1"]}))
        self.assertIn('<td class="l">&lt;b&gt;A&lt;/b&gt;</td>', h)
        self.assertIn("<td>0.5</td>", h)
        self.assertEqual(h.count('class="l"'), 4)


class TestShell(Env):
    def test_menu_links_static_and_no_inline_handlers(self):
        c = create_app().test_client()
        for url in ("/?league=E0", "/live", "/live/dziennik", "/picks?league=E0", "/coupon?league=E0", "/suggest?league=E0", "/bets?league=E0",
                    "/match?league=E0&home=Arsenal&away=Chelsea"):
            h = c.get(url).get_data(as_text=True)
            for path in ("/", "/live", "/suggest", "/coupon", "/picks", "/match", "/draws", "/stats", "/table", "/strengths", "/recent", "/track",
                         "/bets", "/data"):
                self.assertIn(f'href="{path}?league=', h, (url, path))
            self.assertIn('href="/tennis/"', h, url)
            self.assertNotRegex(h, r"<[^>]+\son\w+=", url)
            for src in re.findall(r'(?:src|href)="(/static/[^"]+)"', h):
                r = c.get(src)
                self.assertEqual(r.status_code, 200, src)
                r.close()


class TestLeagues(Env):
    def setUp(self):
        super().setUp()
        d = generate(n_seasons=3, seed=13, league="E0")
        home, away = sorted(set(d["home"]))[:2]
        d["date"] = d["date"].dt.strftime("%Y-%m-%d")
        cols = [c for c in db.COLUMNS if c in d.columns]
        rows = d[cols].astype(object).where(d[cols].notna(), None).to_dict("records")
        day = (pd.Timestamp.today().normalize() + pd.Timedelta(days=1)).strftime("%Y-%m-%d")
        conn = db.connect(config.DB_PATH)
        db.upsert_matches(conn, rows)
        db.upsert_matches(conn, [{"fixture_id": 987654, "league": "E0", "season": 2026, "date": day, "home": home, "away": away}])

    def test_card_shows_everything_without_clicking(self):
        h = create_app().test_client().get("/?league=E0").get_data(as_text=True)
        card = re.search(r'<article class="card">.*?</article>', h, re.S).group(0)
        self.assertNotIn("<details", card)
        for t in ("O2.5", "BTTS", "Remis HT", "Remis 2H", "HT lub 2H", "HT lub FT", "Remis FT", "Żółte śr.", "Rożne śr.", "H2H", "u siebie:",
                  "na wyjeździe:"):
            self.assertIn(t, card)

    def test_all_leagues_bars_and_part(self):
        c = create_app().test_client()
        h = c.get("/?league=ALL").get_data(as_text=True)
        self.assertRegex(h, r'<details class="lig" open data-league="E0"')
        self.assertRegex(h, r'<a class="lgt every" href="/\?league=ALL" aria-current="true"')
        self.assertIn('href="/table?league=E0"', h)                          # inne strony dostają prawdziwą ligę
        self.assertNotIn('<article class="card">', h)
        part = c.get("/?league=E0&part=1").get_data(as_text=True)
        self.assertTrue(part.count('<article class="card">') == 1 and "<html" not in part)
        self.assertEqual(c.get("/table?league=ALL").status_code, 200)

    def test_league_tile_keeps_filters_but_not_match(self):
        h = create_app().test_client().get("/stats?league=E0&view=teams&home=Arsenal").get_data(as_text=True)
        self.assertRegex(h, r'class="lgt( none)?" href="/stats\?league=E0&amp;view=teams"')
        h = create_app().test_client().get("/suggest?leagues=ALL&group=BTTS&group=Gole").get_data(as_text=True)
        self.assertIn('href="/suggest?leagues=E0&amp;group=BTTS&amp;group=Gole"', h)


if __name__ == "__main__":
    unittest.main()
