"""LIVE: gol do przerwy (over 0.5 w 1. połowie) - mecze trwające przy 0:0 i uczciwy kurs w danej minucie (0.10.16).

Wynik i minuta: ESPN (darmowy, nieoficjalny feed bez klucza, opóźnienie ok. 1-2 min). Kursów na żywo nie ma w żadnym
darmowym źródle, dlatego strona podaje kurs UCZCIWY (1/szansa), a kurs bukmachera wpisuje użytkownik.

Szansa: przed meczem z modelu 1. połowy + kursu O2.5 (params/live_ht.json, sprawdzone w backteście); w trakcie, przy 0:0
po t minutach: 1 - exp(-L * (1 - F(t))), L = -ln(1 - p), F(t) = jaka część goli 1. połowy pada do minuty t.
Samo czekanie nie daje przewagi: kurs rośnie, bo szansa maleje. Przewaga jest tylko wtedy, gdy kurs > uczciwy.
"""
from __future__ import annotations

import difflib
import json
import math
import re
import threading
import time
import unicodedata
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from functools import lru_cache
from pathlib import Path

import requests

from . import names

FILE = Path(__file__).resolve().parent.parent / "params" / "live_ht.json"
URL = "https://site.api.espn.com/apis/site/v2/sports/soccer/{slug}/scoreboard"
SLUGS = {"E0": "eng.1", "E1": "eng.2", "D1": "ger.1", "D2": "ger.2", "SP1": "esp.1", "SP2": "esp.2", "I1": "ita.1", "I2": "ita.2",
         "F1": "fra.1", "F2": "fra.2", "N1": "ned.1", "B1": "bel.1", "P1": "por.1", "T1": "tur.1", "G1": "gre.1", "SC0": "sco.1",
         "CL": "uefa.champions"}
HALF = 49.0                 # 45 min + typowy doliczony czas (średnio 3,5 min)
MAX_MIN = 48.0              # w doliczonym czasie nie wiemy, ile zostało - liczymy jak ok. 1 min do końca
FRESH, IDLE, STALE = 40, 300, 180   # s: odświeżanie przy grze / gdy nic nie trwa / po tylu s błędów stare dane znikają
ALIAS = {"FC Cologne": "FC Koln", "Internazionale": "Inter", "Fortuna Sittard": "For Sittard", "Sporting CP": "Sp Lisbon"}   # ESPN -> baza
STATS = {"totalShots": "strzały", "shotsOnTarget": "celne", "wonCorners": "rożne"}


@lru_cache(maxsize=1)
def params() -> dict:
    return json.loads(FILE.read_text(encoding="utf-8"))


# ------------------------------------------------------------ matematyka
def share(minute: float) -> float:
    """F(t): część goli 1. połowy, która pada do minuty t (co 5 minut, liniowo pomiędzy; reszta w doliczonym czasie)."""
    q = params()["udzial_goli_5min"]
    s, t = sum(q), min(max(float(minute), 0.0), MAX_MIN)
    i = min(int(t // 5), 9)
    return (sum(q[:i]) + q[i] * (t - 5 * i) / (5 if i < 9 else HALF - 45)) / s


def _logit(p: float) -> float:
    p = min(max(float(p), 1e-6), 1 - 1e-6)
    return math.log(p / (1 - p))


def pre_match(p_model: float, over25=None, under25=None) -> float:
    """Szansa na gola w 1. połowie przed meczem; z kursem O/U 2.5 dokładniejsza."""
    try:
        o, u = float(over25), float(under25)
        ok = o > 1 and u > 1
    except (TypeError, ValueError):
        ok = False
    if ok:
        a, b, c = params()["model_rynek"]
        z = a + b * _logit(p_model) + c * _logit((1 / o) / (1 / o + 1 / u))
    else:
        a, b = params()["model"]
        z = a + b * _logit(p_model)
    return 1 / (1 + math.exp(-z))


def remaining(p0: float, minute: float) -> float:
    """Szansa na gola do przerwy, gdy w danej minucie wciąż jest 0:0."""
    return 1 - math.exp(math.log(1 - p0) * (1 - share(minute)))


def curve(p0: float) -> list[float]:
    """Szansa dla minut 0..45 - strona czyta z tego uczciwe kursy bez liczenia modelu w przeglądarce."""
    return [round(remaining(p0, m), 4) for m in range(46)]


# ------------------------------------------------------------ ESPN
def _minute(status: dict) -> float | None:
    m = re.match(r"\s*(\d+)'?(?:\s*\+\s*(\d+))?", str(status.get("displayClock") or ""))
    if m and int(m.group(1)) > 0:
        return float(int(m.group(1)) + int(m.group(2) or 0))
    try:
        return float(status.get("clock")) / 60
    except (TypeError, ValueError):
        return None


def parse(data: dict) -> list[dict]:
    """-> [{home, away (listy nazw), hg, ag, start, phase: pre|1h|ht|2h|post, minute, clock, stats}]; niepełne wpisy pomija."""
    out = []
    for ev in data.get("events") or []:
        comp = (ev.get("competitions") or [{}])[0]
        side = {c.get("homeAway"): c for c in comp.get("competitors") or []}
        if set(side) != {"home", "away"}:
            continue
        st = comp.get("status") or ev.get("status") or {}
        typ = st.get("type") or {}
        name, state = str(typ.get("name") or "").upper(), typ.get("state")
        if state not in ("pre", "in", "post") or re.search(r"POSTPON|CANCEL|ABANDON|SUSPEND|DELAY", name):
            continue
        if state != "in":
            phase = state
        elif "HALFTIME" in name:
            phase = "ht"
        else:
            phase = "1h" if st.get("period") == 1 else "2h"
        row = {"id": str(ev.get("id") or ""), "start": str(ev.get("date") or comp.get("date") or ""), "phase": phase, "clock": str(st.get("displayClock") or ""),
               "minute": _minute(st) if phase == "1h" else None, "stats": []}
        try:
            for k, g in (("home", "hg"), ("away", "ag")):
                t = side[k].get("team") or {}
                row[k] = [str(t[x]) for x in ("displayName", "shortDisplayName", "name", "location") if t.get(x)]
                row[g] = int(side[k].get("score") or 0) if state != "pre" else None
        except (TypeError, ValueError):
            continue
        if not row["home"] or not row["away"] or (phase == "1h" and row["minute"] is None):
            continue
        val = {k: {s.get("name"): s.get("displayValue") for s in side[k].get("statistics") or []} for k in ("home", "away")}
        row["stats"] = [f"{lab} {val['home'][n]}:{val['away'][n]}" for n, lab in STATS.items()
                        if val["home"].get(n) is not None and val["away"].get(n) is not None]
        out.append(row)
    return out


def fetch(league: str, day: str) -> list[dict]:
    r = requests.get(URL.format(slug=SLUGS[league]), params={"dates": day}, timeout=(5, 10),
                     headers={"User-Agent": "Mozilla/5.0 fbpred"})
    r.raise_for_status()
    return parse(r.json())


class Feed:
    """Pamięć podręczna feedu: jedno pobranie naraz, niezależnie od liczby otwartych stron."""

    def __init__(self, getter=None, clock=time.time):
        self.getter, self.clock = getter or (lambda lg, day: fetch(lg, day)), clock
        self.data: dict[str, tuple[float, str, list[dict]]] = {}
        self.tried: dict[str, float] = {}
        self.errors: dict[str, str] = {}
        self.lock = threading.Lock()

    def _ttl(self, league: str) -> float:
        rows, now = self.data[league][2] if league in self.data else [], self.clock()
        for r in rows:
            if r["phase"] in ("1h", "ht", "2h"):
                return FRESH
            if r["phase"] == "pre" and (start_ts(r["start"]) or 1e18) - now < 600:
                return FRESH
        return IDLE if league in self.data else 0

    def get(self, leagues: list[str]) -> dict[str, dict]:
        with self.lock:
            now = self.clock()
            day = datetime.fromtimestamp(now, timezone.utc).strftime("%Y%m%d")

            def due(lg):
                if lg in self.data and self.data[lg][1] != day:
                    return True
                return now - self.tried.get(lg, 0) >= max(self._ttl(lg), FRESH)

            def one(lg):
                self.tried[lg] = now
                try:
                    self.data[lg] = (now, day, self.getter(lg, day))
                    self.errors.pop(lg, None)
                except Exception as e:  # noqa: BLE001 - awaria źródła nie może wywrócić strony
                    self.errors[lg] = type(e).__name__
            todo = [lg for lg in leagues if lg in SLUGS and due(lg)]
            if todo:
                with ThreadPoolExecutor(4) as ex:
                    list(ex.map(one, todo))
            out = {}
            for lg in leagues:
                if lg not in SLUGS:
                    continue
                at, _, rows = self.data.get(lg, (0, "", []))
                bad = lg in self.errors and now - at > STALE
                out[lg] = {"rows": [] if bad else rows, "age": int(now - at) if at else None, "error": self.errors.get(lg)}
            return out


def start_ts(s: str) -> float | None:
    try:
        return datetime.fromisoformat(str(s).replace("Z", "+00:00")).timestamp()
    except ValueError:
        return None


def team(cands: list[str], known: list[str]) -> str | None:
    for c in cands:
        if ALIAS.get(c) in known:
            return ALIAS[c]
    return names.resolve(cands, known)


def build(league: str, rows: list[dict], predictor, upcoming: list[dict]) -> list[dict]:
    """Łączy feed z prognozą. Mecz bez pewnego dopasowania nazw albo bez danych połówek -> p0 = None (bez zgadywania)."""
    out = []
    for r in rows:
        h, a = team(r["home"], predictor.teams), team(r["away"], predictor.teams)
        it = {"league": league, "home": h or r["home"][0], "away": a or r["away"][0], "p0": None, "curve": None, "odds25": False,
              **{k: r[k] for k in ("id", "hg", "ag", "phase", "minute", "clock", "stats")}, "start": start_ts(r["start"])}
        if h and a and h != a:
            half = predictor.predict(h, a).get("halves")
            if half:
                m = next((u for u in upcoming if u["home"] == h and u["away"] == a), {})
                o, u = m.get("o_over25"), m.get("o_under25")
                try:
                    it["odds25"] = float(o) > 1 and float(u) > 1
                except (TypeError, ValueError):
                    pass
                p0 = pre_match(half["over_0.5_ht"], o, u)
                it.update(p0=round(p0, 4), curve=curve(p0))
                if r["phase"] == "1h" and r["hg"] == 0 and r["ag"] == 0:
                    it["p_now"] = round(remaining(p0, r["minute"]), 4)
        out.append(it)
    return out


# ------------------------------------------------------------ napór (0.10.18): wykres z relacji tekstowej minuta po minucie
SUMMARY = "https://site.api.espn.com/apis/site/v2/sports/soccer/{slug}/summary"
# (wzorzec, waga, znacznik) - pierwszy pasujący; to NIE są „groźne ataki” z płatnych źródeł, tylko opisane zdarzenia
EVENTS = [(re.compile(p, re.I), w, m) for p, w, m in (
    (r"^goal!|^own goal", 4.0, "goal"), (r"^attempt saved|hits the (bar|post|left post|right post)|^penalty (saved|missed)", 3.0, None),
    (r"^attempt (missed|blocked)", 2.0, None), (r"^corner,", 1.5, "corner"), (r"second yellow|red card", 0.0, "red"),
    (r"yellow card", 0.0, "yellow"), (r"wins a free kick (in the attacking half|on the (left|right) wing)", 0.7, None))]


# relacja używa innych nazw niż tabela wyników (Bayern Munich / FC Bayern München); te są mylące nawet dla podobieństwa napisów
TALE = {"sporting braga": "braga", "vitoria guimaraes": "vitoria sc", "sporting lisbon": "sporting cp"}


def _squash(s: str) -> str:
    s = unicodedata.normalize("NFKD", str(s)).encode("ascii", "ignore").decode().lower()
    s = " ".join(re.sub(r"[^a-z0-9]+", " ", s).split())
    s = TALE.get(s, s)
    return "".join(t for t in s.split() if t not in ("fc", "sc", "sv", "cd", "cf", "ac", "vfl", "1", "de") and not t.isdigit()) or s.replace(" ", "")


def sides(found: dict[str, int], nm: dict[str, list[str]]) -> dict[str, str]:
    """{nazwa z relacji: home|away}. Mecz ma dwie drużyny, więc dwie najczęstsze nazwy przypisujemy łącznie (lepsza z dwóch par)."""
    out = {x: s for x in found for s in ("home", "away") if x in nm.get(s, [])}
    if set(nm) != {"home", "away"}:
        return out

    def score(x, side):
        a = _squash(x)
        return max((1.0 if a == b else 0.9 if min(len(a), len(b)) > 2 and (a in b or b in a) else difflib.SequenceMatcher(None, a, b).ratio())
                   for b in map(_squash, nm[side]))
    rest = sorted((x for x in found if x not in out), key=lambda x: -found[x])
    top = sorted(found, key=lambda x: -found[x])[:2]
    if len(top) == 2 and any(x in rest for x in top):
        a, b = top
        d = score(a, "home") + score(b, "away") - score(a, "away") - score(b, "home")
        known = out.get(a) or {"home": "away", "away": "home"}.get(out.get(b))
        if known or abs(d) > 0.15:
            ha = known or ("home" if d > 0 else "away")
            out.update({a: ha, b: "away" if ha == "home" else "home"})
    for x in rest:
        if x not in out:
            h, w = score(x, "home"), score(x, "away")
            if max(h, w) >= 0.6 and abs(h - w) > 0.15:
                out[x] = "home" if h > w else "away"
    return out


def _who(text: str) -> list[str]:
    """Nazwy drużyn w opisie: po „Corner,” / „Own Goal by X,” albo w nawiasie przy zawodniku."""
    q = (re.search(r"^corner,\s*(.+?)\.\s+conceded", text, re.I) or re.search(r"^corner,\s*(.+?)\.?\s*$", text, re.I)
         or re.search(r"^own goal by [^,]+,\s*(.+?)\.\s\s*\S.*\d", text, re.I))
    return [q.group(1).strip()] if q else [x.strip() for x in re.findall(r"\(([^()]+)\)", text)]


def momentum(data: dict) -> dict:
    """-> {home: [waga na minutę 0..90], away: [...], znaki: [{m, s, t}], opisy: liczba rozpoznanych zdarzeń}."""
    comp = (((data.get("header") or {}).get("competitions")) or [{}])[0]
    nm = {}
    for c in comp.get("competitors") or []:
        t = c.get("team") or {}
        nm[c.get("homeAway")] = [str(t[x]) for x in ("displayName", "shortDisplayName", "name", "location", "nickname") if t.get(x)]
    out, marks, n = {"home": [0.0] * 91, "away": [0.0] * 91}, [], 0
    rows = sorted(data.get("commentary") or [], key=lambda x: x.get("sequence") or 0)
    found: dict[str, int] = {}
    for c in rows:
        text = str(c.get("text") or "").strip()
        if any(rx.search(text) for rx, _, _ in EVENTS):
            for x in _who(text)[:1]:
                found[x] = found.get(x, 0) + 1
    side_of = sides(found, nm)
    for c in rows:
        text = str(c.get("text") or "").strip()
        m = re.match(r"\s*(\d+)", str((c.get("time") or {}).get("displayValue") or ""))
        if re.search(r"overturned|goal disallowed|no goal", text, re.I):
            last = next((i for i in range(len(marks) - 1, -1, -1) if marks[i]["t"] == "goal"), None)
            if last is not None and m and int(m.group(1)) - marks[last]["m"] <= 6:
                marks.pop(last)
            continue
        hit = next(((w, k) for rx, w, k in EVENTS if rx.search(text)), None)
        if not hit or not m:
            continue
        side = next((side_of[x] for x in _who(text) if x in side_of), None)
        if side is None:
            continue
        if re.match(r"own goal", text, re.I):
            side = "away" if side == "home" else "home"               # samobój liczy się rywalowi
        t = min(int(m.group(1)), 90)
        out[side][t] += hit[0]
        n += 1
        if hit[1]:
            marks.append({"m": t, "s": side, "t": hit[1]})
    return {**out, "znaki": marks, "opisy": n, "relacja": len(rows)}


class Pressure:
    """Relacje meczów: jedno pobranie na mecz co 60 s; tylko mecze obecne w feedzie (adres nie jest otwartym pośrednikiem)."""

    def __init__(self, getter=None, clock=time.time):
        self.getter, self.clock = getter or self._fetch, clock
        self.data: dict[str, tuple[float, dict | None]] = {}
        self.lock = threading.Lock()

    @staticmethod
    def _fetch(league: str, event: str) -> dict:
        r = requests.get(SUMMARY.format(slug=SLUGS[league]), params={"event": event}, timeout=(5, 10),
                         headers={"User-Agent": "Mozilla/5.0 fbpred"})
        r.raise_for_status()
        return momentum(r.json())

    def get(self, league: str, event: str) -> dict | None:
        with self.lock:
            now, old = self.clock(), self.data.get(event)
            if old and now - old[0] < 60:
                return old[1]
            try:
                val = self.getter(league, event)
            except Exception:  # noqa: BLE001 - brak wykresu nie może zepsuć strony
                val = old[1] if old and now - old[0] < STALE else None
            if len(self.data) > 200:
                self.data.clear()
            self.data[event] = (now, val)
            return val
