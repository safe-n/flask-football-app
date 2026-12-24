"""Aplikacja Flask: mecze, podgląd meczu, statystyki sędziów/drużyn, tabela, siła drużyn, dziennik, dane + JSON API."""
from __future__ import annotations

import json
import os
import sqlite3
import threading
import time
from urllib.parse import urlencode

import numpy as np
import pandas as pd
from flask import Flask, abort, jsonify, redirect, render_template, request, url_for

from . import __version__, crest, ai, avail, bets as bets_mod, picks as picks_mod, betmarkets as bm, kickoff as kick_mod, pdfexport, bootstrap, h2h as h2h_mod, config, db, draws, gh_store, history, ledger, leagues as lg_cat, live as live_mod, params as prm, profile as prof, recent as recent_mod, recent_vis, notify, signals as sig, stats, strength as strength_mod, suggest as sg
from .betmarkets import GROUPS as BET_GROUPS, book_odds, catalogue, parse_leg
from .odds import apply_blend, value_picks
from .simulate import simulate_table

TTL = 3600
ALL = "ALL"
BUSY = "Serwer właśnie odświeża dane - typ NIE został zapisany. Spróbuj ponownie za kilkanaście sekund."


def _pct(x: float) -> str:
    return f"{100 * x:.0f}%"


def table_html(df: pd.DataFrame) -> str:
    """Tabela pandas jako HTML; kolumny z tekstem (nazwy, daty) wyrównane do lewej, liczby do prawej."""
    text = {i for i, c in enumerate(df.columns) if not pd.api.types.is_numeric_dtype(df[c])}
    out, i = [], 0
    for line in df.to_html(index=False, border=0, na_rep="–", float_format=lambda x: f"{x:.4g}" if abs(x) < 1e4 else f"{x:.0f}").splitlines():
        tag = line.strip()[:4]
        if tag.startswith("<tr"):
            i = 0
        elif tag in ("<th>", "<td>"):
            if i in text:
                line = line.replace(tag, tag[:3] + ' class="l">', 1)
            i += 1
        out.append(line)
    return "\n".join(out)


def match_sections(p: dict) -> tuple[dict, list[tuple[str, list]], list[str]]:
    """Przygotowuje podgląd meczu (nagłówek + sekcje tabelek) z prognozy - osobno od szablonu, żeby dało się testować."""
    e, g = p["extra"], p["goals"]
    head = {"title": f"{p['home']} – {p['away']}",
            "sub": f"oczekiwane gole {p['xg']['home']}–{p['xg']['away']}" + (f" · sędzia {p['referee']}" if p.get("referee") else "")
                   + (f" · brak historii: {', '.join(p['unknown_teams'])}" if p["unknown_teams"] else ""),
            "x12": [(k, _pct(p["1x2"][k])) for k in "1X2"]}
    S: list[tuple[str, list]] = [
        ("Gole", [("Over 1.5", _pct(g["over_1.5"])), ("Over 2.5", _pct(g["over_2.5"])), ("Over 3.5", _pct(g["over_3.5"])),
                  ("BTTS tak", _pct(g["btts_yes"]))] + [(f"wynik {s}", _pct(q)) for s, q in g["top_scores"][:3]]),
        ("Podwójna szansa / DNB", [(k, _pct(v)) for k, v in e["double_chance"].items()] +
         [("DNB gospodarz", _pct(e["dnb"]["home"])), ("DNB gość", _pct(e["dnb"]["away"]))]),
        ("Czyste konto / do zera", [("Gospodarz czyste konto", _pct(e["clean_sheets"]["home_cs"])),
                                    ("Gość czyste konto", _pct(e["clean_sheets"]["away_cs"])),
                                    ("Gospodarz wygra do zera", _pct(e["clean_sheets"]["home_win_to_nil"])),
                                    ("Gość wygra do zera", _pct(e["clean_sheets"]["away_win_to_nil"]))]),
        ("Handicap gospodarzy (wygrana)", [(k, _pct(e["asian"][k]["win"])) for k in ("-1.5", "-0.5", "0.5", "1.5")]),
    ]
    if "halves" in p:
        h = p["halves"]
        best = sorted(h["htft"].items(), key=lambda kv: -kv[1])[:4]
        S.append(("Połowy", [("Remis do przerwy", _pct(h["draw_ht"])), ("Remis w 2. połowie", _pct(h["draw_2h"])),
                             ("Remis w którejkolwiek", _pct(h["draw_either_half"])), ("Remis w obu", _pct(h["draw_both_halves"])),
                             ("Gol w 1. połowie", _pct(h["over_0.5_ht"]))]))
        S.append(("Remisy: HT / FT", [("Remis do przerwy LUB na koniec", _pct(h["draw_ht_or_ft"])),
                                      ("Remis w 1. LUB 2. połowie", _pct(h["draw_either_half"])),
                                      ("Remis na koniec meczu", _pct(h["draw_ft"])), ("Remis do przerwy i na koniec", _pct(h["htft"]["X/X"]))]))
        S.append(("Połowa/mecz (najczęstsze)", [(k, _pct(v)) for k, v in best]))
    for key, title in (("yellow", "Żółte kartki"), ("corners", "Rzuty rożne")):
        if key in p:
            c = p[key]
            S.append((f"{title} (śr. {c['total_mean']} = {c['home_mean']} + {c['away_mean']})",
                      [(f"Over {k}", _pct(v)) for k, v in c["over"].items()] +
                      [("Gospodarz więcej", _pct(c["more_than_opponent"]["home"])), ("Gość więcej", _pct(c["more_than_opponent"]["away"]))]))
    if "rest" in p or "manual_adj" in p:
        rows = []
        if "rest" in p:
            rs = p["rest"]
            for side, lab in (("home", "Gospodarz"), ("away", "Gość")):
                days = rs[f"{side}_days"]
                tag = " (Liga Mistrzów)" if rs[f"{side}_tag"] == "CL" else ""
                rows.append((f"{lab}: dni od ostatniego meczu", "brak danych" if days is None else f"{days}{tag}" + ("  ⚠" if rs[f"{side}_short"] else "")))
            if rs["factors"] != (1.0, 1.0):
                rows.append(("Korekta zmęczenia xG (test)", f"×{rs['factors'][0]} / ×{rs['factors'][1]}"))
        if "manual_adj" in p:
            rows.append(("Ręczna korekta xG", f"×{p['manual_adj'][0]} / ×{p['manual_adj'][1]}"))
        S.insert(0, ("Odpoczynek i korekty", rows))
    notes = [] if "yellow" in p else ["Brak statystyk kartek/rożnych w danych tej ligi (np. Liga Mistrzów z darmowego źródła ich nie zawiera)."]
    return head, S, notes


def create_app() -> Flask:
    app = Flask(__name__, template_folder=str(config.ROOT / "templates"), static_folder=str(config.ROOT / "static"), static_url_path="/static")
    app.jinja_env.globals["asset"] = lambda f: url_for("static", filename=f, v=__version__)   # nowa wersja = świeży CSS/JS w przeglądarce
    app.jinja_env.globals["crest"] = crest.svg
    app.jinja_env.filters["dzien"] = kick_mod.day_name
    app.jinja_env.globals["sila"] = strength_mod.for_leg       # ⭐ / ▽ siła rynku w lidze (0.10.15)
    # Pod gunicornem (Render) NIE dotykamy bazy przy wczytaniu aplikacji - robi to proces stron przy pierwszym zapytaniu.
    lazy = bootstrap.under_preloading_server()
    if not lazy:
        bootstrap.ensure_background(config.AUTO_BOOTSTRAP, eager=True)

    @app.before_request
    def _fb_background():
        if lazy:
            bootstrap.ensure_background(config.AUTO_BOOTSTRAP)
        ensure_watch()
    cache: dict[tuple, tuple[float, object]] = {}

    def cached(key: tuple, build):
        hit = cache.get(key)
        if hit and time.time() - hit[0] < TTL:
            return hit[1]
        val = build()
        cache[key] = (time.time(), val)
        return val

    def league_arg() -> str:
        lg = request.args.get("league", config.DEFAULT_LEAGUE)
        return config.DEFAULT_LEAGUE if lg == ALL else lg      # „wszystkie” umieją tylko Mecze i Podpowiedzi

    def model(league: str):
        def build():
            conn = db.connect(config.DB_PATH)
            df = db.load_matches(conn, league)
            if df.empty:
                if config.AUTO_BOOTSTRAP and bootstrap.STATUS["state"] in ("idle", "loading"):
                    abort(503, bootstrap.STATUS["message"])
                abort(404, f"Brak danych dla ligi {league}. Uruchom: python -m fbpred fetch-csv --league {league}")
            P, p = prm.build_predictor(df, league)
            return P, p, df
        return cached(("model", league), build)

    building: set[str] = set()

    def model_nowait(league: str):
        """Model z pamięci podręcznej albo None (wtedy zlecamy budowę w tle) - żeby żądanie nie przekroczyło limitu czasu."""
        hit = cache.get(("model", league))
        if hit and time.time() - hit[0] < TTL:
            return hit[1]
        if league not in building:
            building.add(league)

            def work():
                try:
                    model(league)
                except Exception:  # noqa: BLE001 - brak danych ligi itp.
                    pass
                finally:
                    building.discard(league)
            threading.Thread(target=work, daemon=True).start()
        return None

    def match_row(league: str, home: str, away: str, date: str):
        q = pd.read_sql_query("SELECT * FROM matches WHERE league=? AND home=? AND away=? AND date=?",
                              db.connect(config.DB_PATH), params=[league, home, away, date])
        return q.to_dict("records")[0] if len(q) else None

    def league_options() -> list[tuple[str, str]]:
        conn = db.connect(config.DB_PATH)
        codes: list[str] = []
        for r in conn.execute("SELECT DISTINCT league FROM matches ORDER BY 1"):
            c = r[0].decode() if isinstance(r[0], bytes) else r[0]
            c = str(c).strip() if c is not None else ""
            if c and c not in codes:
                codes.append(c)
        return [(c, lg_cat.label(c)) for c in codes]

    def league_tiles() -> list[dict]:
        """Kafelki lig u góry strony: nazwa, kraj, ile nadchodzących meczów, ile trwa, w które dni."""
        now, up = pd.Timestamp.now(tz="UTC"), {}
        for lg, date, ko in db.connect(config.DB_PATH).execute(
                "SELECT league, date, kickoff FROM matches WHERE hg IS NULL AND date >= ?", (db.today(),)):
            up.setdefault(lg, []).append(kick_mod.when(ko, date, now))
        out = []
        for code, _ in league_options():
            w = up.get(code, [])[:40]
            out.append({"code": code, "name": lg_cat.name(code), "country": lg_cat.country(code), "n": len(w),
                        "live": sum(x["status"] == "live" for x in w), "days": {x["day"] for x in w}})
        return sorted(out, key=lambda t: not t["n"])            # ligi z meczami najpierw, reszta bez zmiany kolejności

    def league_href(code: str) -> str:
        """Ta sama strona dla innej ligi; zostają filtry (rynek, widok, dni), znika wybrany mecz."""
        keep = {k: v for k, v in request.args.items() if k in ("market", "view", "seasons", "days", "hl", "balance")}
        name = "leagues" if request.path == "/suggest" else "league"
        if name == "leagues":
            keep = [(k, v) for k, v in request.args.items(multi=True) if k not in ("leagues", "league")]
            return "/suggest?" + urlencode([(name, code), *keep])
        return request.path + "?" + urlencode({name: code, **keep})

    app.jinja_env.globals.update(league_tiles=league_tiles, league_href=league_href, flag=crest.flag)

    def page(title, league, *blocks, refresh=False):
        return render_template("page.html", title=title, league=league, leagues=league_options(), blocks=blocks,
                               refresh=refresh, tbl=table_html)

    @app.errorhandler(503)
    @app.errorhandler(404)
    def friendly(e):
        return page("Dane niedostępne" if e.code == 404 else "Ładowanie danych", league_arg(),
                    ("p", getattr(e, "description", str(e))), refresh=e.code == 503), e.code

    def match_items(league: str, conn, margin: float):
        """Karty nadchodzących meczów jednej ligi: (items, średnie ligi, ile meczów pominięto)."""
        all_up = db.load_upcoming(conn, league)
        up = db.load_upcoming(conn, league, since=db.today())
        skipped = len(all_up) - len(up)       # rozegrane, ale bez wyniku w źródle danych - nie pokazujemy jako "nadchodzące"
        items, base = [], {}
        if not up.empty:
            P, p, hist_df = model(league)
            base = stats.base_rates(hist_df)
            for r in up.head(40).to_dict("records"):
                pred = apply_blend(P.predict(r["home"], r["away"], r.get("referee"), date=r["date"]), r, p["blend_w"])
                hh = h2h_mod.h2h(hist_df, r["home"], r["away"])
                x = pred.get("1x2_blend") or pred["1x2"]
                items.append({"row": r, "p": pred, "picks": value_picks(pred, r), "hl": stats.highlights(pred, base, margin),
                              "tiles": stats.tiles(pred, base, margin), "h2h": hh,
                              "h2h_flag": h2h_mod.flag(hh, x["1"], x["2"], r["home"], r["away"]),
                              "h2h_trend": h2h_mod.trends(hh, pred["goals"].get("btts_yes"), pred["goals"].get("over_2.5"), x.get("X")),
                              "form_h": {"all": h2h_mod.form(hist_df, r["home"]), "venue": h2h_mod.form(hist_df, r["home"], venue="home")},
                              "form_a": {"all": h2h_mod.form(hist_df, r["away"]), "venue": h2h_mod.form(hist_df, r["away"], venue="away")}})
        now = pd.Timestamp.now(tz="UTC")
        mine = picks_mod.legs(conn) if items else set()
        for it in items:
            it["when"] = kick_mod.when(it["row"].get("kickoff"), it["row"]["date"], now)
            r, specs = it["row"], picks_mod.tile_specs(it["p"], base)
            lid = {k: bm.leg_id(league, r["date"], r["home"], r["away"], k) for k in specs}
            it["x12"] = [{"k": k, "p": specs[k]["p"], "leg": lid[k], "on": lid[k] in mine, "fav": specs[k]["fav"],
                          "st": strength_mod.for_leg(lid[k], bool(specs[k]["fav"]), specs[k]["p"])}
                         for k in picks_mod.X12 if k in specs]
            for k, tname in picks_mod.TILE_OF.items():           # kafelki procentowe dostają identyfikator typu (klik = Moje typy)
                if k in specs and tname in it["tiles"]:
                    it["tiles"][tname].update(leg=lid[k], on=lid[k] in mine, st=strength_mod.for_leg(lid[k], p=specs[k]["p"]))
            for tname, (ok, uk, ulab, _) in picks_mod.FLIP.items():   # mało prawdopodobny Over -> Under (pomarańczowa ramka)
                t = it["tiles"].get(tname)
                if t and ok in specs and uk in specs:
                    f = picks_mod.flip_tile(t, specs[ok]["p"], specs[ok]["ref"])
                    if f:
                        leg = bm.leg_id(league, r["date"], r["home"], r["away"], uk)
                        it["tiles"][tname] = dict(f, label=ulab, leg=leg, on=leg in mine,
                                                  st=strength_mod.for_leg(leg, p=specs[uk]["p"]))
        items.sort(key=lambda it: (it["when"]["day"], it["when"]["sort"]))
        return items, base, skipped

    @app.get("/")
    def index():
        league = league_arg()
        conn = db.connect(config.DB_PATH)
        if request.args.get("league") == ALL:                    # wszystkie ligi jedna pod drugą; mecze dociąga app.js, liga po lidze
            tiles = league_tiles()
            return render_template("index.html", all=True, items=[], league=league, bars=[t for t in tiles if t["n"]],
                                   empty=[t["name"] for t in tiles if not t["n"]],
                                   days=sorted({d for t in tiles for d in t["days"]}), title="Mecze · Wszystkie ligi")
        if config.AUTO_BOOTSTRAP and bootstrap.count_finished(conn, league) == 0:
            st = bootstrap.STATUS["state"]
            if st in ("idle", "loading"):
                return page("Ładowanie danych", league, ("p", bootstrap.STATUS["message"]), refresh=True), 503
            if st == "error":
                return page("Brak danych", league, ("p", bootstrap.STATUS["message"] + " Ponowię próbę za kilka minut.")), 503
        try:
            margin = min(max(float(request.args.get("hl", 8)), 1.0), 30.0) / 100
        except ValueError:
            margin = 0.08
        items, base, skipped = match_items(league, conn, margin)
        if request.args.get("part") == "1":                      # sama lista - dokładana do paska ligi w „Wszystkie ligi”
            return render_template("_mecze.html", items=items, league=league, skipped=skipped)
        return render_template("index.html", items=items, base=base, margin=margin, league=league, skipped=skipped,
                               days=sorted({it["when"]["day"] for it in items}), sila_tab=strength_mod.table(league),
                               title=f"Mecze · {lg_cat.name(league)}")

    @app.get("/match")
    def match():
        league = league_arg()
        P, _, df = model(league)
        teams = [t for t in stats.active_teams(df) if t in P.teams]
        home = request.args.get("home") or (teams[0] if teams else "")
        away = request.args.get("away") or (teams[1] if len(teams) > 1 else "")
        referee = request.args.get("referee") or None
        date = request.args.get("date") or None
        try:
            adj_h, adj_a = float(request.args.get("adj_h", 1.0)), float(request.args.get("adj_a", 1.0))
        except ValueError:
            adj_h = adj_a = 1.0
        recent = stats.season_slice(df, 2)
        refs = sorted(recent["referee"].dropna().unique()) if "referee" in recent else []
        ctx = dict(addable=None, title=f"Podgląd meczu · {lg_cat.name(league)}", league=league, leagues=league_options(), teams=teams,
                   referees=refs, home=home, away=away, referee=referee, head=None, sections=[], notes=[],
                   date=date or "", adj_h=adj_h, adj_a=adj_a, adj_opts=[0.7, 0.8, 0.9, 1.0, 1.1, 1.2])
        if request.args.get("home") and request.args.get("away") and home != away:
            if home not in P.teams or away not in P.teams:
                abort(404, f"Nieznana drużyna: {home if home not in P.teams else away}")
            pred = P.predict(home, away, referee, date=date, adj=(adj_h, adj_a))
            row = match_row(league, home, away, date) if date else None
            if row:
                from .odds import apply_blend as _ab
                pred = _ab(pred, row, prm.load(league).get("blend_w"))
            head, sections, notes = match_sections(pred)
            ctx.update(head=head, sections=sections, notes=notes, addable=None)
            if date and avail.enabled():
                ctx["avail"] = avail.for_match(league, home, away, date, with_lineups=request.args.get("lineups") == "1")
                ctx["avail_link"] = request.full_path.rstrip("?") + ("" if "lineups=1" in request.full_path else "&lineups=1")
            if date:
                ctx["addable"] = [{"group": m["group"], "label": m["label"], "p": 100 * m["p"], "fair": 1 / m["p"],
                                   "odds": book_odds(row or {}, k), "id": sg.leg_id(league, date, home, away, k)}
                                  for k, m in catalogue(pred).items()]
        return render_template("match.html", **ctx)

    @app.get("/draws")
    def draws_page():
        league = league_arg()
        market = request.args.get("market", "ht_or_ft")
        days = max(1, min(int(request.args.get("days", 7)), 30))
        if market not in draws.MARKETS:
            abort(400, f"Nieznany rynek. Dostępne: {', '.join(draws.MARKETS)}")
        P, p, df = model(league)
        up = db.load_upcoming(db.connect(config.DB_PATH), league, since=db.today())
        title = draws.MARKETS[market][0]
        tabs = ("tabs", [(lab.split(" ", 1)[1] if False else lab, f"/draws?league={league}&market={k}&days={days}")
                         for k, (lab, _) in draws.MARKETS.items()])
        base = draws.base_rates(df).get(market)
        note = ("p", f"{title}. Średnia ligi z historii: {100 * base:.1f}%. " if base else f"{title}. ")
        note = ("p", note[1] + "kurs_fair = 1/prawdopodobieństwo (bez marży bukmachera) - stawiaj tylko, gdy kurs u bukmachera jest "
                "wyraźnie wyższy. 'vs_liga_pp' = o ile punktów proc. powyżej średniej ligi.")
        if any((p.get("draw_shift") or {}).values()):
            note = ("p", note[1] + f" Zastosowano kalibrację z tune: {p['draw_shift']}.")
        t = draws.draw_table(P, df, up, market, days)
        if t.empty:
            return page("Remisy", league, tabs, ("p", f"Brak nadchodzących meczów w ciągu {days} dni (zajrzyj na stronę Dane)."))
        return page(f"Remisy · {lg_cat.name(league)}", league, tabs, note, ("t", t))

    @app.get("/stats")
    def stats_page():
        league = league_arg()
        view = request.args.get("view", "referees")
        seasons = max(1, min(int(request.args.get("seasons", 2 if view == "referees" else 1)), 6))
        P, _, df = model(league)
        base = f"/stats?league={league}"
        tabs = ("tabs", [("Sędziowie", f"{base}&view=referees&seasons=2"), ("Drużyny: kartki i rożne", f"{base}&view=teams&seasons=1"),
                         ("(więcej sezonów)", f"{base}&view={view}&seasons=3")])
        if view == "teams":
            t = stats.team_table(df, P, seasons)
            note = ("p", f"Średnie na mecz z ostatnich {seasons} sezonów. kartki_x / rozne_x to mnożniki z modelu (1.0 = średnia ligi, "
                         "skorygowane o rywali; większe = więcej kartek/rożnych).")
        else:
            t = stats.referee_table(df, P, seasons)
            note = ("p", f"Sędziowie z min. 8 meczami w ostatnich {seasons} sezonach. mnoznik_model uwzględnia małą próbę "
                         "(shrinkage), więc jest ostrożniejszy niż surowa średnia.")
        if t.empty:
            return page("Statystyki", league, tabs, ("p", "Brak statystyk kartek/rożnych/sędziów w danych tej ligi."))
        return page(f"Statystyki · {lg_cat.name(league)}", league, tabs, note, ("t", t))

    @app.get("/table")
    def table():
        league = league_arg()
        P, _, df = model(league)
        up = db.load_upcoming(db.connect(config.DB_PATH), league)
        tab, info = cached(("sim", league), lambda: simulate_table(df, P, up, n=4000))
        return page(f"Symulacja tabeli · {lg_cat.name(league)}", league,
                    ("p", f"Sezon {lg_cat.season_label(info['sezon'])}: zostało {info['pozostalo_meczow']} meczów "
                          f"({info['metoda']}), {info['symulacji']} symulacji Monte Carlo."), ("t", tab))

    @app.get("/strengths")
    def strengths():
        league = league_arg()
        P, p, df = model(league)
        s = P.goals.strengths().reset_index().rename(columns={"index": "druzyna"})
        active = set(stats.active_teams(df))
        s = s[s["druzyna"].isin(active)]
        return page(f"Siła drużyn · {lg_cat.name(league)}", league,
                    ("p", f"Tylko drużyny z bieżącego sezonu. Przewaga domowa: {np.exp(P.goals.ha):.2f}x goli. "
                          f"ridge={p['ridge']}, xi={p['xi']}, shot_weight={p.get('shot_weight', 0)}."), ("t", s))

    def recent_res(league: str, days: int) -> pd.DataFrame:
        P, p, df = model(league)

        def build():
            return recent_mod.recent_predictions(df, days, ridge=p["ridge"], xi=p["xi"], shot_weight=p.get("shot_weight", 0.0),
                                                 calib=p.get("draw_shift") or None)
        return cached(("recent", league, days), build)

    @app.get("/recent")
    def recent_page():
        league = league_arg()
        days = max(3, min(int(request.args.get("days", 10)), 30))
        res = recent_res(league, days)
        if res.empty:
            return page("Ostatnie mecze", league, ("p", f"Brak rozegranych meczów z ostatnich {days} dni w bazie."))
        tabs = ("tabs", [(f"{d} dni", f"/recent?league={league}&days={d}") for d in (7, 14, 30)]
                + [("PDF (wszystkie ligi)", f"/export/recent.pdf?days={days}")])
        last = str(pd.to_datetime(res["date"]).max())[:10]
        fast = bootstrap.get_diag().get(league, {}).get("wyniki_szybkie", "brak informacji (odświeżanie jeszcze się nie wykonało)")
        return page(f"Ostatnie mecze · {lg_cat.name(league)}", league, tabs,
                    ("p", "Retrospektywa: model uczony wyłącznie na meczach sprzed danej kolejki (bez zaglądania w przyszłość). "
                          "To nie jest dziennik na żywo, tylko podgląd, jak model poradziłby sobie z ostatnimi meczami."),
                    ("p", recent_mod.summary(res)),
                    ("p", f"Najnowszy wynik w bazie: {last}. Szybkie wyniki: {fast}."),
                    ("html", recent_vis.dashboard(res)),
                    ("h", "Pełna tabela (liczby)"),
                    ("t", recent_mod.show_table(res).iloc[::-1].reset_index(drop=True)))

    @app.get("/track")
    def track():
        league = league_arg()
        conn = db.connect(config.DB_PATH)
        st = ledger.stats(conn, league)
        d = bootstrap.get_diag().get("dziennik", {})
        diag = ("p", f"W bazie: {st['w_bazie']} prognoz (rozliczone {st['rozliczone']}, oczekujące {st['oczekujace']}). "
                     f"Trwałość: {d.get('trwalosc', 'brak informacji (ten proces serwera jeszcze nie odświeżał danych; jeśli to się utrzymuje, serwis ma kilka procesów - ustaw Start Command na gunicorn fbpred.web:app --workers 1 --threads 4 --timeout 120)')}. "
                     f"Ostatni zapis do GitHuba: {d.get('zapis', '-')}.")
        s = ledger.settled(conn, league)
        if s.empty:
            why = ("Dziennik zapisuje prognozę PRZED meczem i rozlicza ją, gdy pojawi się wynik. Mecze, które odbyły się, zanim "
                   "prognozy zaczęły być zapisywane (albo zanim dziennik stał się trwały), nie trafią tu wstecznie - zobacz "
                   "zakładkę Ostatnie mecze, która pokazuje retrospektywę. " +
                   ("" if gh_store.enabled() else "UWAGA: trwałość dziennika jest wyłączona (brak GITHUB_TOKEN/GITHUB_REPO), "
                                                  "więc dziennik znika przy każdym restarcie serwisu."))
            return page("Dziennik prognoz", league, diag, ("p", why),
                        ("tabs", [("Zobacz ostatnie mecze (retrospektywa)", f"/recent?league={league}"),
                                  ("PDF dziennika (wszystkie ligi)", "/export/journal.pdf")]))
        hist = db.load_matches(conn, league)
        hist = hist[~hist["fixture_id"].isin(s["fixture_id"])]
        tab, sim = ledger.track_summary(s, base=ledger.league_base_rates(hist))
        return page("Dziennik prognoz", league, diag,
                    ("p", f"Rozliczone: {len(s)}, oczekujące: {ledger.pending(conn, league)}. Log-loss: mniej = lepiej."),
                    ("t", tab), ("p", f"Symulacja typów: {sim}"))

    @app.get("/data")
    def data_page():
        league = league_arg()
        conn = db.connect(config.DB_PATH)
        q = pd.read_sql_query(
            "SELECT league AS liga, season AS sezon, COUNT(*) AS mecze, SUM(hg IS NOT NULL) AS rozegrane, "
            "SUM(hg IS NULL) AS nadchodzace, MIN(date) AS od, MAX(date) AS do, "
            "ROUND(100.0*SUM(hg_ht IS NOT NULL)/COUNT(*)) AS 'HT_%', ROUND(100.0*SUM(h_yellow IS NOT NULL)/COUNT(*)) AS 'kartki_%', "
            "ROUND(100.0*SUM(h_sot IS NOT NULL)/COUNT(*)) AS 'sot_%', ROUND(100.0*SUM(o_home IS NOT NULL)/COUNT(*)) AS 'kursy_%' "
            "FROM matches GROUP BY league, season ORDER BY league, season", conn)
        diag = pd.DataFrame([{"liga": lg, "krok": k, "wynik": v} for lg, d in bootstrap.get_diag().items() for k, v in d.items()])
        hist = history.status(config.HISTORY_DIR)
        blocks = [("p", f"Stan zasilania: {bootstrap.STATUS['state']} - {bootstrap.STATUS['message']}"),
                  ("p", "Konfiguracja: " + ", ".join(f"{k}={v}" for k, v in bootstrap.describe().items()))]
        blocks.append(("p", f"Kontrola integralności bazy SQLite: {db.integrity(conn)}"))
        if not config.AUTO_BOOTSTRAP:
            blocks.append(("p", "Odświeżanie z internetu jest WYŁĄCZONE. Ustaw AUTO_BOOTSTRAP=1 w Render → Environment "
                                "(render.yaml działa tylko dla usług utworzonych z Blueprintu). Dane z history/ i tak działają."))
        if not diag.empty:
            blocks += [("h", "Diagnostyka ostatniego odświeżenia (skąd bierze się terminarz)"), ("t", diag)]
        par = pd.DataFrame([prm.describe(c) for c, _ in league_options() if c != "DEMO"])
        blocks += [("h", "Parametry modelu używane przez ten serwis"), ("t", par), ("h", "Baza w pamięci serwisu (SQLite)"), ("t", q)]
        if not hist.empty:
            blocks += [("h", f"Historia w repo ({config.HISTORY_DIR})"), ("t", hist)]
        return page("Dane", league, *blocks)

    # ------------------------------------------------------------------ zestawienie (kupon)
    def compute_coupon(legs: list[str], odds_in: list[str]):
        """Zwraca (dict, None) albo (None, [ligi, które jeszcze się liczą]). Wszystko liczone po stronie serwera."""
        parsed, leagues_needed = [], set()
        for i, lid in enumerate(legs[:12]):
            try:
                parsed.append((i, lid, parse_leg(lid)))
                leagues_needed.add(parse_leg(lid)[0])
            except ValueError:
                parsed.append((i, lid, None))
        ready = {lg: model_nowait(lg) for lg in leagues_needed}
        if any(v is None for v in ready.values()):
            return None, sorted(lg for lg, v in ready.items() if v is None)
        preds: dict[tuple, tuple] = {}
        out_legs = []
        for i, lid, tup in parsed:
            if tup is None:
                out_legs.append({"id": lid, "blad": "nieprawidłowy identyfikator typu"})
                continue
            league, date, home, away, key = tup
            row = match_row(league, home, away, date)
            base = {"id": lid, "liga": league, "data": date, "mecz": f"{home} – {away}", "key": key,
                    "godz": kick_mod.when(row.get("kickoff") if row else None, date)["time"]}
            if row is None:
                out_legs.append({**base, "blad": "mecz niedostępny (rozegrany lub usunięty z terminarza)"})
                continue
            if row.get("hg") is not None and row["hg"] == row["hg"]:
                out_legs.append({**base, "blad": "mecz już rozegrany"})
                continue
            P, p, df = ready[league]
            mk = (league, date, home, away)
            if mk not in preds:
                from .odds import apply_blend as _ab
                pred = _ab(P.predict(home, away, row.get("referee"), date=date), row, p["blend_w"])
                preds[mk] = (pred, row, sg.team_games(df))
            pred, row, games = preds[mk]
            m = catalogue(pred).get(key)
            if not m:
                out_legs.append({**base, "blad": "ten rynek nie jest dostępny dla tego meczu"})
                continue
            user_odds = None
            try:
                user_odds = float(odds_in[i]) if i < len(odds_in) and odds_in[i] else None
            except ValueError:
                user_odds = None
            used = user_odds if user_odds and user_odds > 1 else book_odds(row, key)
            e = (m["p"] * used - 1) if used else None
            mk1 = pred.get("market_1x2") or {}
            cat = catalogue(pred)
            fav = (m["p"] >= max(cat[k]["p"] for k in ("1", "X", "2") if k in cat)) if key in ("1", "2") else None
            out_legs.append({**base, "rynek": m["label"], "p": m["p"], "kurs_fair": 1 / m["p"], "kurs_uzyty": used,
                             "ref": mk1.get(key) if key in ("1", "X", "2") else None, "fav": fav,
                             "kurs_zrodlo": "Twój" if user_odds and user_odds > 1 else ("z bazy" if used else None),
                             "ostrzezenia": sg.leg_flags(pred, row, games, 12, e)})
        good = [l for l in out_legs if not l.get("blad")]
        warnings, combined = [], None
        matches = [l["mecz"] + l["data"] for l in good]
        if len(set(matches)) < len(matches):
            warnings.append("W zestawieniu są dwa typy z tego samego meczu - nie są niezależne, więc nie liczę łącznej szansy. Zostaw jeden.")
        elif good:
            odds = [l["kurs_uzyty"] for l in good]
            combined = sg.combine([l["p"] for l in good], odds)
            if "kurs_laczny" in combined:
                combined["kurslaczny"] = combined["kurs_laczny"]
        if any(l.get("blad") for l in out_legs):
            warnings.append("Część typów jest niedostępna (mecz rozegrany lub poza terminarzem) - usuń je z zestawienia.")
        return {"legs": out_legs, "laczne": combined, "ostrzezenia": warnings,
                "podsumowanie": sg.coupon_summary(out_legs, combined, warnings)}, None


    def persist_bets():
        """Wysyła zakłady do GitHuba w tle (nie blokuje odpowiedzi); wynik w diagnostyce."""
        if not gh_store.enabled():
            return

        def run():
            try:
                bootstrap.DIAG.setdefault("dziennik", {})["zaklady"] = gh_store.bets_sync_up(db.connect(config.DB_PATH))
            except Exception as e:  # noqa: BLE001
                bootstrap.DIAG.setdefault("dziennik", {})["zaklady"] = f"błąd zapisu zakładów: {e}"
        threading.Thread(target=run, daemon=True).start()

    @app.get("/bets")
    def bets_page():
        conn = db.connect(config.DB_PATH)
        if bets_mod.settle_open(conn, picks_mod.db_lookup(conn)):   # lookup(liga, data, dom, gość) - kolejność jak w id typu
            persist_bets()
        df = bets_mod.load(conn)
        s = bets_mod.summary(df) if len(df) else {}
        rows = []
        for r in df.to_dict("records"):
            rows.append({**r, "legs": json.loads(r["legs"]), "date": str(r["placed_at"])[:10]})
        persisted = gh_store.enabled()
        return render_template("bets.html", title="Moje zakłady", league=league_arg(), leagues=league_options(), bets=rows, s=s,
                               spark=bets_mod.sparkline(bets_mod.cumulative(df)), persisted=persisted)

    @app.post("/api/bets")
    def api_bets_add():
        body = request.get_json(silent=True) or {}
        ids, odds_in = [str(x) for x in body.get("legs", [])], [str(x) for x in body.get("odds", [])]
        if not ids:
            return jsonify({"ok": False, "blad": "brak typów"}), 400
        data, loading = compute_coupon(ids, odds_in)
        if data is None:
            return jsonify({"ok": False, "blad": "model się jeszcze liczy: " + ", ".join(loading)}), 202
        good = [l for l in data["legs"] if not l.get("blad")]
        if len(good) != len(ids) or any(not l.get("kurs_uzyty") for l in good):
            return jsonify({"ok": False, "blad": "każdy typ musi mieć kurs i być jeszcze do rozegrania"}), 400
        total = float(np.prod([l["kurs_uzyty"] for l in good]))
        try:
            stake = float(str(body.get("stake", "")).replace(",", "."))
            bid = bets_mod.add_bet(db.connect(config.DB_PATH),
                                   [{"id": l["id"], "mecz": l["mecz"], "rynek": l["rynek"], "p": l["p"], "kurs": l["kurs_uzyty"]} for l in good],
                                   total, stake)
        except ValueError as e:
            return jsonify({"ok": False, "blad": str(e)}), 400
        persist_bets()
        return jsonify({"ok": True, "id": bid, "kurs": total})

    @app.post("/bets/<int:bet_id>/<action>")
    def bets_action(bet_id, action):
        conn = db.connect(config.DB_PATH)
        if action == "delete":
            bets_mod.delete(conn, bet_id)
        elif action in ("won", "lost", "void", "open"):
            bets_mod.set_status(conn, bet_id, action)
        else:
            abort(404)
        persist_bets()
        return redirect(url_for("bets_page", league=league_arg()))

    # ---- Moje typy: klikalne kafelki -> szkic kuponu -> kupon zatwierdzony na stałe (wzorzec: tnpred, docs/WZORZEC-MOJE-TYPY.md)
    picks_push_lock = threading.Lock()

    PICKS_WAIT = "Wczytuję Twoje typy z GitHuba po restarcie serwera - spróbuj za kilkanaście sekund."

    def picks_ready() -> bool:
        return bootstrap.PICKS_READY.is_set() or not gh_store.enabled()

    def persist_picks():
        """Wysyła typy i kupony do GitHuba w tle, po kolei (dwa szybkie kliknięcia nie mogą się ścigać)."""
        if not gh_store.enabled() or not picks_ready():
            return

        def run():
            with picks_push_lock:
                try:
                    bootstrap.DIAG.setdefault("dziennik", {})["typy_zapis"] = gh_store.picks_sync_up(db.connect(config.DB_PATH))
                except Exception as e:  # noqa: BLE001
                    bootstrap.DIAG.setdefault("dziennik", {})["typy_zapis"] = f"błąd zapisu typów: {e}"
        threading.Thread(target=run, daemon=True).start()

    @app.post("/api/picks")
    def api_picks():
        """Przełącz typ z kafelka: dodaj (szansa modelu i odniesienie z chwili kliknięcia, liczone tutaj) albo usuń."""
        if not picks_ready():
            return jsonify({"ok": False, "blad": PICKS_WAIT}), 503
        d = request.get_json(silent=True) or request.form
        leg = str(d.get("leg") or "")
        try:
            league, date, home, away, key = parse_leg(leg)
        except ValueError as e:
            return jsonify({"ok": False, "blad": str(e)}), 400
        conn = db.connect(config.DB_PATH)
        if leg in picks_mod.legs(conn):
            try:
                picks_mod.retry(lambda: picks_mod.remove(conn, leg=leg))
            except picks_mod.Locked as e:
                return jsonify({"ok": False, "on": True, "blad": str(e)}), 409
            except sqlite3.OperationalError:
                return jsonify({"ok": False, "blad": BUSY}), 503
            persist_picks()
            return jsonify({"ok": True, "on": False})
        row = match_row(league, home, away, date)
        if row is None:
            return jsonify({"ok": False, "blad": "nie znaleziono meczu w terminarzu"}), 400
        if row.get("hg") is not None and row["hg"] == row["hg"]:
            return jsonify({"ok": False, "blad": "mecz już rozegrany - typu nie można dodać po fakcie"}), 400
        m = model_nowait(league)
        if m is None:
            return jsonify({"ok": False, "blad": "model się jeszcze liczy - spróbuj za chwilę"}), 202
        P, p, hist_df = m
        pred = apply_blend(P.predict(home, away, row.get("referee"), date=row["date"]), row, p["blend_w"])
        spec = picks_mod.tile_specs(pred, cached(("base", league), lambda: stats.base_rates(hist_df))).get(key)
        if spec is None:
            return jsonify({"ok": False, "blad": "nieznany typ"}), 400
        try:
            picks_mod.retry(lambda: picks_mod.add(conn, leg, spec["label"], spec["p"], spec["ref"], book_odds(row, key), spec["fav"]))
        except sqlite3.OperationalError:
            return jsonify({"ok": False, "blad": BUSY}), 503
        persist_picks()
        return jsonify({"ok": True, "on": True})

    @app.get("/picks")
    def picks_page():
        conn = db.connect(config.DB_PATH)
        if picks_ready() and picks_mod.settle_open(conn, picks_mod.db_lookup(conn)):
            persist_picks()
        days, only = request.args.get("days") or "all", request.args.get("only") or ""
        df = picks_mod.load(conn)
        in_leagues = sorted(set(df.league)) if len(df) else []
        if len(df) and only:
            df = df[df.league == only]
        since = ""
        if days != "all":
            try:
                since = f"{pd.Timestamp.today() - pd.Timedelta(days=int(days)):%Y-%m-%d}"
            except ValueError:
                days = "all"
            if since and len(df):
                df = df[df.date >= since]
        league = league_arg()

        def q(**k):
            return url_for("picks_page", **{a: v for a, v in {"league": league, "days": days, "only": only, **k}.items() if v})
        filters = {"days": [("Wszystko", q(days="all")), ("30 dni", q(days="30")), ("90 dni", q(days="90"))],
                   "only": [("Wszystkie ligi", q(only=""))] + [(lg_cat.name(c), q(only=c)) for c in in_leagues]}
        dr = picks_mod.draft(conn)
        d_p, d_odds = picks_mod.joint(dr)
        cps = picks_mod.coupons(conn)
        if only:
            cps = [c for c in cps if any(l["league"] == only for l in c["legs"])]
        if since:
            cps = [c for c in cps if str(c["created_at"])[:10] >= since]
        hist_all = picks_mod.load(conn)
        for c in cps:
            c["date"] = pd.Timestamp(c["created_at"]).tz_convert(config.TZ).strftime("%d.%m.%Y %H:%M")
            c["rada"] = picks_mod.advise(pd.DataFrame(c["legs"]), hist_all) if c["status"] == "open" else None
        return render_template("picks.html", title="Moje typy", league=league, leagues=league_options(), s=picks_mod.summary(df),
                               filters=filters, days=days, only=only, draft=picks_mod._records(dr), d_p=d_p, d_odds=d_odds,
                               d_same=len(dr) > 0 and not picks_mod.independent(dr), coupons=cps,
                               d_rada=picks_mod.advise(dr, hist_all) if len(dr) else None,
                               cs=picks_mod.coupon_summary(cps), msg=request.args.get("msg") or (None if picks_ready() else PICKS_WAIT), persisted=gh_store.enabled(),
                               lname=lg_cat.name, now=pd.Timestamp.now(tz=config.TZ).strftime("%Y-%m-%d %H:%M"))

    @app.post("/api/picks/from-coupon")
    def api_picks_from_coupon():
        """Zestawienie -> zatwierdzony kupon w „Moich typach” (szanse modelu liczone tutaj, kursy z Zestawienia lub z bazy)."""
        if not picks_ready():
            return jsonify({"ok": False, "blad": PICKS_WAIT}), 503
        body = request.get_json(silent=True) or {}
        data, loading = compute_coupon([str(x) for x in body.get("legs", [])], [str(x or "") for x in body.get("odds", [])])
        if loading:
            return jsonify({"ok": False, "blad": f"modele lig {', '.join(loading)} jeszcze się liczą - spróbuj za chwilę"}), 202
        good = [l for l in data["legs"] if not l.get("blad")]
        bad = [f"{l.get('mecz', l['id'])}: {l['blad']}" for l in data["legs"] if l.get("blad")]
        if not good:
            return jsonify({"ok": False, "blad": "brak typów do zapisania" + (" - " + "; ".join(bad) if bad else "")}), 400
        legs = [{**l, "kurs": l.get("kurs_uzyty")} for l in good]
        try:
            cid, skipped = picks_mod.add_coupon(db.connect(config.DB_PATH), legs, str(body.get("note") or "z Zestawienia"))
        except ValueError as e:
            return jsonify({"ok": False, "blad": str(e)}), 400
        persist_picks()
        return jsonify({"ok": True, "kupon": cid, "n": len(good) - len(skipped), "pominiete": skipped + bad})

    @app.post("/picks/coupon/<int:coupon_id>/kursy")
    def picks_coupon_odds(coupon_id):
        """Uzupełnienie/poprawa kursów całego kuponu naraz (np. przepisanych z bukmachera)."""
        if not picks_ready():
            return redirect(url_for("picks_page", league=league_arg(), msg=PICKS_WAIT))
        conn = db.connect(config.DB_PATH)
        picks_mod.ensure(conn)
        vals = {int(k[5:]): v for k, v in request.form.items() if k.startswith("kurs_") and k[5:].isdigit()}
        n, bad = picks_mod.set_coupon_odds(conn, coupon_id, vals)
        if n:
            persist_picks()
        msg = f"Kupon nr {coupon_id}: zapisano {n} kurs(ów)" + (" · " + "; ".join(bad) if bad else "")
        return redirect(url_for("picks_page", league=league_arg(), msg=msg) + f"#kupon{coupon_id}")

    @app.get("/picks/print/<which>")
    def picks_print(which):
        """Kartka do druku jednego kuponu (numer albo „szkic”): mecze, typy i szanse wg modelu. Wydruk/PDF z przeglądarki."""
        conn = db.connect(config.DB_PATH)
        if which == "szkic":
            legs = picks_mod._records(picks_mod.draft(conn))
            live = picks_mod.draft(conn)
            p_all, odds = picks_mod.joint(live)
            c = {"title": "Kupon (szkic)", "date": pd.Timestamp.now(tz=config.TZ).strftime("%d.%m.%Y %H:%M"), "legs": legs,
                 "p": p_all, "odds": odds, "note": "", "status": "open", "same": len(live) > 0 and not picks_mod.independent(live)}
        else:
            try:
                c = next(x for x in picks_mod.coupons(conn) if x["id"] == int(which))
            except (ValueError, StopIteration):
                abort(404)
            c = dict(c, title=f"Kupon nr {c['id']}", same=c["p"] is None and c["n"] > 1,
                     date=pd.Timestamp(c["created_at"]).tz_convert(config.TZ).strftime("%d.%m.%Y %H:%M"))
        if not c["legs"]:
            abort(404, "Kupon jest pusty")
        return render_template("picks_print.html", c=c, lname=lg_cat.name, league=league_arg(),
                               now=pd.Timestamp.now(tz=config.TZ).strftime("%d.%m.%Y %H:%M"), auto=request.args.get("auto") == "1")

    @app.post("/picks/confirm")
    def picks_confirm():
        if not picks_ready():
            return redirect(url_for("picks_page", league=league_arg(), msg=PICKS_WAIT))
        try:
            msg = f"Kupon nr {picks_mod.confirm(db.connect(config.DB_PATH), request.form.get('note') or '')} zatwierdzony"
        except ValueError as e:
            msg = str(e)
        persist_picks()
        return redirect(url_for("picks_page", league=league_arg(), msg=msg))

    @app.post("/picks/<int:pick_id>/<action>")
    def picks_action(pick_id, action):
        if not picks_ready():
            return redirect(url_for("picks_page", league=league_arg(), msg=PICKS_WAIT))
        conn, msg = db.connect(config.DB_PATH), None
        picks_mod.ensure(conn)
        try:
            if action == "delete":
                picks_mod.remove(conn, pick_id=pick_id, from_coupon=True)
                msg = "Usunięto typ z kuponu"
            elif action in ("hit", "miss", "void", "open"):
                picks_mod.set_status(conn, pick_id, action)
            elif action == "kurs":
                try:
                    k = float(str(request.form.get("kurs") or "").replace(",", "."))
                except ValueError:
                    k = None
                picks_mod.set_kurs(conn, pick_id, k)
            else:
                abort(404)
        except picks_mod.Locked as e:
            msg = str(e)
        persist_picks()
        return redirect(url_for("picks_page", league=league_arg(), msg=msg))

    def _pdf(data: bytes, name: str):
        from flask import Response
        return Response(data, mimetype="application/pdf", headers={"Content-Disposition": f'inline; filename="{name}"'})

    @app.get("/export/recent.pdf")
    def export_recent():
        days = max(3, min(int(request.args.get("days", 14)), 30))
        budget = float(request.args.get("budget", 85))
        t0, sections, skipped = time.time(), [], []
        for lg, _label in league_options():
            if lg.startswith("DEMO"):
                continue
            if time.time() - t0 > budget:
                skipped.append(lg_cat.name(lg) + " (limit czasu - spróbuj ponownie, modele są już w pamięci)")
                continue
            try:
                res = recent_res(lg, days)
            except Exception:  # noqa: BLE001 - brak danych ligi itp.
                skipped.append(lg_cat.name(lg))
                continue
            if res.empty:
                continue
            sections.append((lg_cat.name(lg), recent_mod.summary(res), res))
        return _pdf(pdfexport.recent_pdf(sections, days, skipped), f"ostatnie-{days}dni.pdf")

    @app.get("/export/journal.pdf")
    def export_journal():
        conn = db.connect(config.DB_PATH)
        sections = []
        for lg, _label in league_options():
            st = ledger.stats(conn, lg)
            if not st["w_bazie"]:
                continue
            s = ledger.settled(conn, lg)
            summ = pd.DataFrame()
            if not s.empty:
                hist = db.load_matches(conn, lg)
                hist = hist[~hist["fixture_id"].isin(s["fixture_id"])]
                summ, _ = ledger.track_summary(s, base=ledger.league_base_rates(hist) if len(hist) else None)
            sections.append((lg_cat.name(lg), st, summ, s))
        return _pdf(pdfexport.journal_pdf(sections), "dziennik.pdf")

    @app.get("/export/coupon.pdf")
    def export_coupon():
        data, loading = compute_coupon(request.args.getlist("leg"), request.args.getlist("odds"))
        if data is None:
            return page("Zestawienie PDF", league_arg(), ("p", "Model tych lig jeszcze się liczy (to kilka sekund do minuty) - "
                                                               "odśwież tę stronę za chwilę."), refresh=True), 202
        try:
            stake = float(request.args.get("stake", "").replace(",", ".")) or None
        except ValueError:
            stake = None
        return _pdf(pdfexport.coupon_pdf(data, stake), "zestawienie.pdf")

    @app.get("/coupon")
    def coupon_page():
        return render_template("coupon.html", title="Zestawienie", league=league_arg(), leagues=league_options(),
                               ai_enabled=ai.enabled(), ai_left=ai.remaining())

    @app.get("/api/coupon")
    def api_coupon():
        data, loading = compute_coupon(request.args.getlist("leg"), request.args.getlist("odds"))
        if data is None:
            return jsonify(komunikat=f"Liczę modele dla: {', '.join(loading)} - to potrwa chwilę, odświeżam automatycznie."), 202
        return jsonify(data)

    @app.post("/api/ai/coupon")
    def api_ai_coupon():
        if not ai.enabled():
            return jsonify(error="Analiza AI jest wyłączona (brak ANTHROPIC_API_KEY lub AI_ACCESS_CODE w Render → Environment)."), 503
        if not ai.check_code(request.headers.get("X-AI-Code", "")):
            return jsonify(error="Nieprawidłowy kod dostępu."), 403
        body = request.get_json(silent=True) or {}
        data, loading = compute_coupon([str(x) for x in body.get("legs", [])], [str(x) for x in body.get("odds", [])])
        if data is None:
            return jsonify(error=f"Modele dla {', '.join(loading)} jeszcze się liczą - spróbuj za chwilę."), 202
        if not [l for l in data["legs"] if not l.get("blad")]:
            return jsonify(error="Brak poprawnych typów do analizy."), 400
        try:
            return jsonify(ai.analyze(data))
        except ai.AiError as e:
            return jsonify(error=str(e)), 502

    @app.get("/suggest")
    def suggest_page():
        a = request.args
        sel = a.get("leagues", request.args.get("league", config.DEFAULT_LEAGUE))
        league_codes = [c for c, _ in league_options() if c != "DEMO"]
        chosen = league_codes if sel == "ALL" else [x for x in sel.split(",") if x in league_codes]

        def num(name, default, scale=1.0, lo=None, hi=None):
            try:
                v = float(a.get(name, default)) * scale
            except ValueError:
                v = float(default) * scale
            return min(max(v, lo), hi) if lo is not None else v
        keys = tuple(a.getlist("key"))
        groups = tuple(a.getlist("group")) or ("Remisy",)
        given = lambda n: a.get(n) not in (None, "")                     # puste pole = tryb automatyczny
        multi = len(groups) > 1 and not keys                              # wiele rynków: pokaż możliwie wszystkie typy
        per_match = int(num("per_match", 1, 1, 1, 12)) if given("per_match") else (12 if multi else 1)
        top = int(num("top", 20, 1, 1, 400)) if given("top") else (300 if multi else 20)
        crit = sg.Criteria(min_p=num("min_p", 60, 0.01, 0.01, 0.99), max_p=num("max_p", 97, 0.01, 0.01, 1.0), groups=groups, keys=keys,
                           days=int(num("days", 3, 1, 0, 14)), min_games=int(num("min_games", 12, 1, 0, 60)),
                           skip_short_rest=a.get("skip_rest") == "1",
                           min_edge=(num("min_edge", 0, 0.01, 0, 1.0) if a.get("min_edge") not in (None, "") else None),
                           profile=a.get("profile", ""), balance=num("balance", 10, 0.01, 0.01, 0.4),
                           max_per_match=per_match, top=top,
                           sort=a.get("sort") if a.get("sort") in ("edge", "match") else "p")
        frames, notes, rej_total = [], [], {}
        for lg in chosen:
            ready = model_nowait(lg)
            if ready is None:
                notes.append(f"Model ligi {lg} jeszcze się liczy - odśwież za chwilę.")
                continue
            P, p, df = ready
            up = db.load_upcoming(db.connect(config.DB_PATH), lg, since=db.today())
            if up.empty:
                continue
            t, rej = sg.suggestions(P, df, up, crit, p["blend_w"], lg)
            if not t.empty:
                t.insert(0, "liga", lg)
                frames.append(t)
            for k, v in rej.items():
                rej_total[k] = rej_total.get(k, 0) + v
        table = pd.concat(frames, ignore_index=True) if frames else pd.DataFrame()
        if not table.empty:
            col = "przewaga_%" if crit.sort == "edge" else "p_%"
            table = table.sort_values(col, ascending=False, na_position="last").head(crit.top).reset_index(drop=True)
            if crit.sort == "match":                                      # grupowanie po meczu: data, mecz, potem szansa malejąco
                table = table.sort_values(["data", "mecz", "p_%"], ascending=[True, True, False]).reset_index(drop=True)
        auto = sg.auto_coupon(table, int(num("legs", 3, 1, 1, 8))) if not table.empty else table
        return render_template("suggest.html", title="Podpowiedzi modelu", league=chosen[0] if chosen else config.DEFAULT_LEAGUE,
                               leagues=league_options(), rows=table.to_dict("records") if not table.empty else [], notes=notes,
                               rej=rej_total, crit=crit, sel=sel, top_given=given("top"), pm_given=given("per_match"), groups_all=BET_GROUPS,
                               auto_ids=list(auto["id"]) if not auto.empty else [], auto=auto.to_dict("records") if not auto.empty else [],
                               auto_comb=sg.combine([x / 100 for x in auto["p_%"]]) if not auto.empty else None,
                               profiles=sg.PROFILES, building=bool(building))

    feed, pressure = live_mod.Feed(), live_mod.Pressure()

    @app.get("/live")
    def live_page():
        return render_template("live.html", title="LIVE: gol do przerwy", league=league_arg(),
                               ligi={c: lg_cat.name(c) for c in live_mod.SLUGS})

    @app.get("/api/live")
    def api_live():
        codes = [c for c, _ in league_options() if c in live_mod.SLUGS]
        items, notes, diag = [], [], {}
        for lg, d in feed.get(codes).items():
            known = {r[0] for r in db.connect(config.DB_PATH).execute("SELECT DISTINCT home FROM matches WHERE league=?", (lg,))} if d["rows"] else set()
            diag[lg] = {"mecze": len(d["rows"]), "wiek_s": d["age"], "fazy": sorted({r["phase"] for r in d["rows"]}), "id": [r["id"] for r in d["rows"]],
                        "nierozpoznane": [r[k][0] for r in d["rows"] for k in ("home", "away") if not live_mod.team(r[k], known)]}
            if d["error"]:
                notes.append(f"{lg}: źródło wyników nie odpowiada" + (f", dane sprzed {d['age']} s" if d["rows"] else ""))
            rows = [r for r in d["rows"] if r["phase"] in ("pre", "1h")]
            if not rows:
                continue
            ready = model_nowait(lg)
            if ready is None:
                notes.append(f"{lg}: model się liczy")
                continue
            up = db.load_upcoming(db.connect(config.DB_PATH), lg, since=db.today())
            items += live_mod.build(lg, rows, ready[0], up.to_dict("records"))
        conn = db.connect(config.DB_PATH)
        sig.ensure(conn)
        have = {r[0] for r in conn.execute("SELECT id FROM live_signals WHERE result='open'")}
        for it in items:
            it["sygnal"] = it["id"] in have
        return jsonify({"mecze": items, "uwagi": notes, "zrodlo": diag})

    # --- strażnik LIVE: dziennik sygnałów + Telegram (0.10.19)
    watch = {"pid": None, "stan": "wyłączony (działa tylko na serwerze Render)", "gotowy": not config.LIVE_WATCH, "brudny": False, "test": 0.0}
    watch_lock, sig_push_lock = threading.Lock(), threading.Lock()

    def telegram_on() -> bool:
        return bool(config.TELEGRAM_BOT_TOKEN and config.TELEGRAM_CHAT_ID)

    def persist_signals() -> None:
        if not gh_store.enabled() or not watch["gotowy"] or not config.LIVE_WATCH:
            return
        with sig_push_lock:
            try:
                gh_store.signals_sync_up(db.connect(config.DB_PATH))
                watch["brudny"] = False
            except Exception as e:  # noqa: BLE001 - ponowi następny obrót
                watch["brudny"] = True
                print(f"[live] zapis sygnałów: {type(e).__name__}", flush=True)

    def watch_once() -> None:
        conn = db.connect(config.DB_PATH)
        try:
            if not watch["gotowy"]:                               # najpierw historia z GitHuba: bez niej restart wysłałby sygnał drugi raz
                if gh_store.enabled():
                    gh_store.signals_sync_down(conn)
                watch["gotowy"] = True
            codes = [c for c, _ in league_options() if c in live_mod.SLUGS]

            def predictor(lg):
                ready = model_nowait(lg)
                return ready[0] if ready else None
            out = sig.tick(conn, feed.get(codes), predictor, lambda lg: db.load_upcoming(conn, lg, since=db.today()).to_dict("records"),
                           pressure.get, notify.send_telegram if telegram_on() else None)
            watch["stan"] = f"działa, ostatnie sprawdzenie {pd.Timestamp.now(tz=config.TZ):%d.%m %H:%M}" + (" · " + ", ".join(out["bledy"]) if out["bledy"] else "")
            if out["nowe"] or out["rozliczone"] or watch["brudny"]:
                persist_signals()
        finally:
            conn.close()

    def ensure_watch() -> None:
        """Raz na proces, dopiero w procesie stron (nie w masterze gunicorna - patrz 0.10.2)."""
        if not config.LIVE_WATCH or watch["pid"] == os.getpid():
            return
        with watch_lock:
            if watch["pid"] == os.getpid():
                return
            watch.update(pid=os.getpid(), stan="startuje")

        def loop():
            while True:
                try:
                    watch_once()
                except Exception as e:  # noqa: BLE001 - strażnik nie może się wyłączyć po pojedynczym błędzie
                    watch["stan"] = f"błąd {type(e).__name__}, ponawiam"
                    print(f"[live] {type(e).__name__}", flush=True)
                time.sleep(45)
        threading.Thread(target=loop, name="fbpred-live", daemon=True).start()

    def same_origin() -> None:
        o = request.headers.get("Origin")
        if o and o.split("://")[-1] != request.host:
            abort(403)

    def log_page(msg: str = "", code: int = 200):
        s = sig.summary(db.connect(config.DB_PATH))
        for r in s["rows"]:
            r.update(liga=lg_cat.name(r["league"]), od=sig.play_from(r["p_now"]),
                     dzien=f"{pd.Timestamp(r['start'], unit='s', tz='UTC').tz_convert(config.TZ):%d.%m %H:%M}")
        return render_template("live_log.html", title="LIVE: dziennik sygnałów", league=league_arg(), s=s, msg=msg, watch=watch["stan"],
                               telegram=telegram_on(), pmin=config.LIVE_PMIN, kmin=config.LIVE_KURS), code

    @app.get("/live/dziennik")
    def live_log():
        return log_page()

    @app.post("/live/kurs")
    def live_odds():
        same_origin()
        if not watch["gotowy"]:
            return log_page("Dziennik jeszcze się wczytuje - spróbuj za chwilę.", 503)
        d = request.get_json(silent=True) or request.form
        try:
            ok = sig.set_kurs(db.connect(config.DB_PATH), str(d.get("id") or ""), d.get("kurs") or "")
        except ValueError:
            return (jsonify({"ok": False}), 400) if request.is_json else log_page("Kurs musi być liczbą między 1.01 a 50.", 400)
        if ok:
            threading.Thread(target=persist_signals, daemon=True).start()
        if request.is_json:
            return jsonify({"ok": ok}), 200 if ok else 404
        return redirect("/live/dziennik") if ok else log_page("Nie ma takiego sygnału.", 404)

    @app.post("/live/telegram-test")
    def live_telegram_test():
        same_origin()
        if not telegram_on():
            return log_page("Telegram nie jest ustawiony.", 400)
        if time.time() - watch["test"] < 60:
            return log_page("Próbna wiadomość poszła przed chwilą - odczekaj minutę.", 429)
        watch["test"] = time.time()
        try:
            notify.send_telegram("✅ LIVE połączony. Tu przyjdą sygnały „gol do przerwy”.")
        except Exception as e:  # noqa: BLE001 - bez treści wyjątku (zawiera token)
            return log_page(f"Telegram odrzucił wiadomość ({type(e).__name__}). Sprawdź token i chat ID oraz czy kliknąłeś Start w swoim bocie.", 502)
        return log_page("Wysłane - sprawdź Telegram.")

    @app.get("/api/live/napor")
    def api_live_pressure():
        lg, ids = request.args.get("league", ""), request.args.get("id", "")
        if lg not in live_mod.SLUGS or not ids.isdigit() or ids not in {r["id"] for r in feed.get([lg]).get(lg, {}).get("rows", [])}:
            abort(404, "Nie ma takiego meczu na dziś.")
        return jsonify(pressure.get(lg, ids) or {})

    @app.get("/profile")
    def profile_page():
        league = league_arg()
        balance = max(0.02, min(float(request.args.get("balance", 10)) / 100, 0.4))
        conn = db.connect(config.DB_PATH)
        df = db.load_matches(conn, None if request.args.get("all") == "1" else league)
        df = df[~df["league"].isin(["DEMO", "CL", "EL"])]
        res = prof.odds_profile(df, balance)
        scope = "wszystkie ligi w bazie" if request.args.get("all") == "1" else lg_cat.name(league)
        if not res["n"]:
            return page("Profil kursów", league, ("p", "Brak meczów z kursami i wynikiem do przerwy w wybranym zakresie."))
        blocks = [("tabs", [("Ta liga", f"/profile?league={league}&balance={int(balance * 100)}"),
                            ("Wszystkie ligi", f"/profile?league={league}&all=1&balance={int(balance * 100)}")]),
                  ("p", f"Zakres: {scope}, {res['n']} meczów z kursami. „Wyrównane” = różnica szans gość vs gospodarz ≤ {int(balance * 100)} pp "
                        "(parametr balance w adresie). Kursy zamknięcia bez marży."),
                  ("p", res["werdykt"]), ("t", res["tabela"])]
        if not res["podzial_goli"].empty:
            blocks += [("h", "Ten sam profil, ale z podziałem na oczekiwaną liczbę goli (rynek O/U 2.5)"), ("t", res["podzial_goli"])]
        return page("Profil kursów a remisy w połowach", league, *blocks)

    @app.get("/api/predict")
    def api_predict():
        league = league_arg()
        home, away = request.args.get("home"), request.args.get("away")
        if not home or not away:
            abort(400, "Podaj ?home=...&away=...")
        P, _, _ = model(league)
        return jsonify(P.predict(home, away, request.args.get("referee")))

    @app.get("/healthz")
    def health():
        return {"ok": True, "dane": bootstrap.STATUS}

    return app


app = create_app()  # dla gunicorn: gunicorn fbpred.web:app
