"""Dziennik sygnałów LIVE i powiadomienia Telegram (0.10.19).

Strażnik w tle (tylko Render albo LIVE_WATCH=1) co 45 s sprawdza feed. Sygnał = pierwsza chwila, gdy przy 0:0 w 1. połowie
uczciwy kurs na gola do przerwy dochodzi do progu; jeden na mecz, zapisany raz i bez późniejszych poprawek szansy.
Rozliczenie: wynik w przerwie z feedu, awaryjnie relacja meczu, a na końcu wynik do przerwy z bazy.
"""
from __future__ import annotations

import io
import math
import time
from datetime import datetime, timezone

import pandas as pd

from . import config, leagues as lg_cat, live

COLS = ["id", "league", "home", "away", "start", "at", "p0", "minute", "p_now", "kurs", "goals_ht", "result", "sent"]
PATH = "ledger/live_signals.csv"
SCHEMA = """CREATE TABLE IF NOT EXISTS live_signals (id TEXT PRIMARY KEY, league TEXT, home TEXT, away TEXT, start REAL, at TEXT,
 p0 REAL, minute REAL, p_now REAL, kurs REAL, goals_ht INTEGER, result TEXT DEFAULT 'open', sent INTEGER DEFAULT 0)"""
MARGIN = 1.05               # „graj od” = uczciwy kurs + 5%
LAST_MIN = 40


def ensure(conn) -> None:
    conn.execute(SCHEMA)


def play_from(p: float) -> float:
    return round(MARGIN / p, 2)


def is_signal(it: dict, pmin: float | None = None, kurs: float | None = None) -> bool:
    pmin, kurs = pmin or config.LIVE_PMIN, kurs or config.LIVE_KURS
    return bool(it.get("p_now") and it["p0"] >= pmin and it["minute"] <= LAST_MIN and 1 / it["p_now"] >= kurs)


def message(it: dict) -> str:
    url = f"\n{config.PUBLIC_URL}/live" if config.PUBLIC_URL else ""
    return (f"🔥 Gol do przerwy: {it['home']} – {it['away']}\n{lg_cat.name(it['league'])} · {it['clock'] or round(it['minute'])} · 0:0\n"
            f"Szansa {100 * it['p_now']:.0f}% · uczciwy kurs {1 / it['p_now']:.2f}\nGraj od {play_from(it['p_now']):.2f}. "
            f"Sprawdź najpierw wynik u bukmachera.{url}")


def record(conn, it: dict) -> bool:
    ensure(conn)
    cur = conn.execute("INSERT OR IGNORE INTO live_signals (id,league,home,away,start,at,p0,minute,p_now) VALUES (?,?,?,?,?,?,?,?,?)",
                       (it["id"], it["league"], it["home"], it["away"], it["start"],
                        datetime.now(timezone.utc).isoformat(timespec="seconds"), it["p0"], it["minute"], it["p_now"]))
    conn.commit()
    return cur.rowcount == 1


def set_kurs(conn, sid: str, kurs) -> bool:
    ensure(conn)
    k = float(str(kurs).replace(",", "."))
    if not (math.isfinite(k) and 1.01 <= k <= 50):
        raise ValueError("Kurs musi być między 1.01 a 50.")
    n = conn.execute("UPDATE live_signals SET kurs=? WHERE id=?", (k, sid)).rowcount
    conn.commit()
    return n == 1


def _goals_db(conn, r) -> int | None:
    day = datetime.fromtimestamp(r["start"], timezone.utc).strftime("%Y-%m-%d")
    q = conn.execute("SELECT hg_ht, ag_ht FROM matches WHERE league=? AND home=? AND away=? AND ABS(julianday(date)-julianday(?))<=1 "
                     "AND hg_ht IS NOT NULL AND ag_ht IS NOT NULL", (r["league"], r["home"], r["away"], day)).fetchone()
    return None if q is None else int(q[0]) + int(q[1])


def settle(conn, rows: dict[str, dict], report, now: float) -> int:
    """rows: {id: wiersz feedu}; report(league, id) -> live.momentum() lub None."""
    ensure(conn)
    n = 0
    op = pd.read_sql_query("SELECT * FROM live_signals WHERE result='open'", conn).to_dict("records")
    for r in op:
        f, goals = rows.get(r["id"]), None
        if f and f["phase"] == "ht":
            goals = f["hg"] + f["ag"]
        elif f and f["phase"] in ("2h", "post"):
            if f["hg"] + f["ag"] == 0:
                goals = 0
            else:
                j = report(r["league"], r["id"])
                if j and j.get("opisy") and sum(z["t"] == "goal" for z in j["znaki"]) == f["hg"] + f["ag"]:   # relacja zgodna z wynikiem
                    goals = sum(z["t"] == "goal" and z["m"] <= 45 for z in j["znaki"])
        if goals is None and now - r["start"] > 3 * 3600:
            goals = _goals_db(conn, r)
        res = None if goals is None else ("hit" if goals else "miss")
        if res is None and now - r["start"] > 14 * 86400:
            res = "void"                                          # przerwany albo brak danych - nie wchodzi do statystyk
        if res:
            conn.execute("UPDATE live_signals SET result=?, goals_ht=? WHERE id=?", (res, goals, r["id"]))
            n += 1
    conn.commit()
    return n


def tick(conn, feed: dict[str, dict], predictor, upcoming, report, send=None, now: float | None = None) -> dict:
    """Jeden obrót strażnika. -> {nowe, rozliczone, bledy}. send(tekst) rzuca wyjątek, gdy się nie uda."""
    now = now or time.time()
    new, err, by_id = 0, [], {}
    ensure(conn)
    have = {r[0] for r in conn.execute("SELECT id FROM live_signals")}
    for lg, d in feed.items():
        by_id.update({r["id"]: r for r in d["rows"] if r["id"]})
        if d["error"]:
            continue                                              # stare dane: nie wysyłamy sygnału na nieaktualnym wyniku
        cand = [r for r in d["rows"] if r["id"] and r["id"] not in have and r["phase"] == "1h" and r["hg"] == r["ag"] == 0
                and r["minute"] <= LAST_MIN]
        P = predictor(lg) if cand else None
        if P is None:
            continue
        for it in live.build(lg, cand, P, upcoming(lg)):
            if is_signal(it) and record(conn, it):
                new += 1
                if send:
                    try:
                        send(message(it))
                        conn.execute("UPDATE live_signals SET sent=1 WHERE id=?", (it["id"],))
                        conn.commit()
                    except Exception as e:  # noqa: BLE001 - sam typ błędu: treść wyjątku requests zawiera token bota
                        err.append(f"Telegram: {type(e).__name__}")
    return {"nowe": new, "rozliczone": settle(conn, by_id, report, now), "bledy": err}


# ------------------------------------------------------------ podsumowanie i trwałość
def summary(conn) -> dict:
    ensure(conn)
    d = pd.read_sql_query("SELECT * FROM live_signals ORDER BY start DESC, at DESC", conn)
    s = d[d.result.isin(["hit", "miss"])]
    win = s.result == "hit"

    def roi(m):
        k, w = s.kurs[m], win[m]
        return {"n": int(m.sum()), "zysk": float((k * w - 1).sum()), "roi": float((k * w - 1).mean())} if m.any() else {"n": 0}
    has = s.kurs.notna()
    out = {"n": len(s), "open": int((d.result == "open").sum()), "rows": d.to_dict("records"),
           "z_kursem": roi(has), "wg_zasady": roi(has & (s.kurs >= (MARGIN / s.p_now.astype(float)).round(2)))}
    if len(s):
        exp = float(s.p_now.mean())
        out.update(hit=float(win.mean()), exp=exp, band=1.96 * math.sqrt(float((s.p_now * (1 - s.p_now)).sum())) / len(s))
    return out


def export_text(conn) -> tuple[str, int]:
    ensure(conn)
    d = pd.read_sql_query(f"SELECT {','.join(COLS)} FROM live_signals ORDER BY at, id", conn)
    d["goals_ht"] = d["goals_ht"].astype("Int64")
    return d.to_csv(index=False), len(d)


def import_text(conn, text: str | None) -> int:
    ensure(conn)
    if not (text or "").strip():
        return 0
    d = pd.read_csv(io.StringIO(text), dtype={"id": str})
    rows = [tuple(None if pd.isna(r.get(c)) else (r[c].item() if hasattr(r[c], "item") else r[c]) for c in COLS) for r in d.to_dict("records")]
    conn.executemany(f"INSERT OR IGNORE INTO live_signals ({','.join(COLS)}) VALUES ({','.join('?' * len(COLS))})", rows)
    conn.commit()
    return len(rows)
