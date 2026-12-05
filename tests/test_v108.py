"""0.10.8 - BTTS jako osobna grupa rynków (osobne pole w Podpowiedziach)."""
import unittest

from fbpred import betmarkets as bm
from tests.test_v100 import TestPicksWeb


class TestBttsGroup(unittest.TestCase):
    def test_catalogue(self):
        pred = {"1x2": {"1": .5, "X": .3, "2": .2}, "goals": {"over_2.5": .5, "under_2.5": .5, "btts_yes": .62, "btts_no": .38}}
        c = bm.catalogue(pred)
        self.assertEqual((c["btts"]["group"], c["nobtts"]["group"], c["o2.5"]["group"]), ("BTTS", "BTTS", "Gole"))
        self.assertIn("BTTS", bm.GROUPS)


class TestBttsSuggest(TestPicksWeb):
    def test_suggest_page(self):
        import time
        for _ in range(60):
            h = self.c.get("/suggest?leagues=E0&group=BTTS&min_p=1&max_p=99&days=5&min_games=1").get_data(as_text=True)
            if "jeszcze się liczy" not in h:
                break
            time.sleep(0.5)
        self.assertIn('value="BTTS" checked', h)
        self.assertIn("Obie strzelą", h)
        self.assertNotIn("Over 2.5 goli</", h)                                        # tylko BTTS, bez reszty „Gole”


if __name__ == "__main__":
    unittest.main()
