"""Siła rynków w ligach (0.10.15): jak często wchodziły pewne typy (szansa modelu >= progu) na danym rynku w danej lidze.

Źródło: walk-forward backtest (każdy mecz prognozowany tylko z danych sprzed niego). Wynik trzymamy w
params/market_strength.json; strona pokazuje ⭐ przy rynkach mocnych w lidze i szary znaczek przy słabych.
To trafność, nie zysk - bez kursów nie wiadomo, czy rynek się opłaca.
"""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

import numpy as np
import pandas as pd

from . import betmarkets as bm

FILE = Path(__file__).resolve().parent.parent / "params" / "market_strength.json"
PROG = 0.65                          # od jakiej szansy modelu typ uznajemy za „pewny”
MOCNY = (100, 0.70)                  # min. liczba typów, min. trafność
SLABY = (40, 0.62)                   # min. liczba typów, maks. trafność

# rynek -> (nazwa, kolumna p w backteście, kolumna wyniku, czy obie strony [Over i Under])
MARKETS = {"fav": ("1X2 – faworyt", None, None, False),
           "ou25": ("Over/Under 2.5", "p_over25", "y_over25", True),
           "btts": ("BTTS tak/nie", "p_btts", "y_btts", True),
           "draw_ht": ("Remis do przerwy", "p_draw_ht", "y_draw_ht", True),
           "draw_2h": ("Remis w 2. połowie", "p_draw_2h", "y_draw_2h", True),
           "either": ("Remis w 1. lub 2. połowie", "p_draw_either", "y_draw_either", True),
           "htft": ("Remis do przerwy lub na koniec", "p_draw_htft", "y_draw_htft", True),
           "yel": ("Żółte kartki O/U 3.5", "p_yel", "y_yel", True),
           "cor": ("Rożne O/U 9.5", "p_cor", "y_cor", True)}
# klucz typu -> rynek
KEY_OF = {"o2.5": "ou25", "u2.5": "ou25", "btts": "btts", "nobtts": "btts", "d_ht": "draw_ht", "d_2h": "draw_2h",
          "d_either": "either", "d_htft": "htft", "y3.5": "yel", "yu3.5": "yel", "c9.5": "cor", "cu9.5": "cor"}


def verdict(n: int, hit: float) -> str:
    if n >= MOCNY[0] and hit >= MOCNY[1]:
        return "mocny"
    if n >= SLABY[0] and hit <= SLABY[1]:
        return "slaby"
    return ""


def build(wf: pd.DataFrame, prog: float = PROG) -> dict:
    """Z wyników backtestu (kolumny league, p1/px/p2, y [0/1/2], p_* i y_*) -> słownik do market_strength.json."""
    out: dict[str, dict] = {}
    for lg, g in wf.groupby("league"):
        res = {}
        for m, (_, pc, yc, both) in MARKETS.items():
            if m == "fav":
                if not {"p1", "px", "p2", "y"} <= set(g.columns):
                    continue
                s = g.dropna(subset=["p1", "px", "p2", "y"])
                P = s[["p1", "px", "p2"]].values
                side, hit = P.max(1), (P.argmax(1) == s.y.values).astype(float)
                fav_not_draw = P.argmax(1) != 1
                side, hit = side[fav_not_draw], hit[fav_not_draw]
            else:
                if pc not in g or yc not in g:
                    continue
                s = g.dropna(subset=[pc, yc])
                p, y = s[pc].values.astype(float), s[yc].values.astype(float)
                side = np.maximum(p, 1 - p) if both else p
                hit = np.where(p >= 0.5, y, 1 - y) if both else y
            sel = side >= prog
            n = int(sel.sum())
            if not n:
                continue
            h, mp = float(hit[sel].mean()), float(side[sel].mean())
            res[m] = {"n": n, "trafnosc": round(h, 3), "model": round(mp, 3), "ocena": verdict(n, h)}
        out[str(lg)] = res
    return {"opis": f"Trafność typów z szansą modelu >= {prog:.0%} (walk-forward)", "prog": prog, "ligi": out}


@lru_cache(maxsize=1)
def _data() -> dict:
    try:
        return json.loads(FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def market_of(key: str, fav: bool = False) -> str | None:
    if key in ("1", "2"):
        return "fav" if fav else None
    return KEY_OF.get(key)


def lookup(league: str, key: str, fav: bool = False, p: float | None = None) -> dict | None:
    """-> {ocena: 'mocny'|'slaby', znak, tip} albo None (rynek bez oceny / liga bez danych).
    ⭐ tylko dla typu z szansą >= progu (statystyka dotyczy właśnie takich typów); słaby rynek - zawsze."""
    m = market_of(key, fav)
    j = _data()
    r = ((j.get("ligi") or {}).get(league) or {}).get(m) if m else None
    if not r or not r.get("ocena"):
        return None
    lab = MARKETS[m][0]
    prog = j.get("prog", PROG)
    if r["ocena"] == "mocny" and p is not None and p < prog:
        return None
    tip = (f"{lab} w tej lidze: typy z szansą ≥ {prog:.0%} wchodziły {r['trafnosc']:.0%} "
           f"({r['n']} typów, model średnio {r['model']:.0%}) - " +
           ("jeden z najpewniejszych rynków tej ligi" if r["ocena"] == "mocny" else "słaby rynek w tej lidze, ostrożnie"))
    return {"ocena": r["ocena"], "znak": "⭐" if r["ocena"] == "mocny" else "▽", "tip": tip, "rynek": lab,
            "trafnosc": r["trafnosc"], "n": r["n"]}


def for_leg(leg: str | None, fav: bool = False, p: float | None = None) -> dict | None:
    if not leg:
        return None
    try:
        league, _, _, _, key = bm.parse_leg(leg)
    except ValueError:
        return None
    return lookup(league, key, fav, p)


def table(league: str) -> list[dict]:
    """Wszystkie rynki ligi, od najpewniejszego (do tabelki na stronie)."""
    r = ((_data().get("ligi") or {}).get(league) or {})
    rows = [{"rynek": MARKETS[m][0], **v} for m, v in r.items() if m in MARKETS]
    return sorted(rows, key=lambda x: -x["trafnosc"])
