"""Zasilanie bazy: historia z CSV (offline) -> uzupełnienie brakujących sezonów -> bieżący sezon i terminarz.

Na Renderze (plan darmowy) SQLite jest tymczasowy, więc przy każdym starcie odtwarzamy ją z `history/` (offline, sekundy),
a sieć służy tylko do uzupełnień. Każdy krok zapisuje diagnostykę w DIAG (widoczną na stronie /data).
"""
from __future__ import annotations

import json
import os
import threading
import zlib
import time
from datetime import date, datetime, timedelta
from pathlib import Path

import pandas as pd

from . import config, csvdata, db, extsource, fdorg, gh_store, history, names
from .leagues import NO_CSV


def _log(msg: str) -> None:
    print(msg, flush=True)   # flush: bez tego logi z wątku mogą nie pojawić się w panelu Rendera


STATUS = {"state": "idle", "message": "Dane nie zostały jeszcze załadowane.", "updated": None}
DIAG: dict[str, dict[str, str]] = {}      # liga -> {krok: wynik}
_started = False
_start_lock = threading.Lock()
_work_lock = threading.Lock()


def season_now() -> int:
    t = date.today()
    return t.year if t.month >= 7 else t.year - 1


def _set(state: str, message: str) -> None:
    STATUS.update(state=state, message=message, updated=datetime.now().isoformat(timespec="seconds"))


def leagues() -> list[str]:
    """Jawna lista z BOOTSTRAP_LEAGUES albo wszystkie ligi z history/ (tryb 'auto')."""
    return list(config.BOOTSTRAP_LEAGUES) or history.discover_leagues(config.HISTORY_DIR) or [config.DEFAULT_LEAGUE]


def describe() -> dict:
    hd = Path(config.HISTORY_DIR)
    return {"AUTO_BOOTSTRAP": config.AUTO_BOOTSTRAP, "RENDER": os.getenv("RENDER", "-"),
            "ligi": ",".join(leagues()), "REFRESH_HOURS": config.REFRESH_HOURS,
            "football-data.org": "token ustawiony" if fdorg.enabled() else "brak tokenu", "pid": os.getpid(),
            "pliki_historii": len(list(hd.glob("*.csv"))) if hd.exists() else 0, "DB_PATH": str(config.DB_PATH)}


def count_finished(conn, league: str) -> int:
    return conn.execute("SELECT COUNT(*) FROM matches WHERE league=? AND hg IS NOT NULL", (league,)).fetchone()[0]


def seasons_in_db(conn, league: str) -> set[int]:
    return {r[0] for r in conn.execute(
        "SELECT DISTINCT season FROM matches WHERE league=? AND hg IS NOT NULL AND season IS NOT NULL", (league,))}


def _known_teams(conn, league: str) -> list[str]:
    rows = conn.execute("SELECT home FROM matches WHERE league=? AND season>=? UNION "
                        "SELECT away FROM matches WHERE league=? AND season>=?",
                        (league, season_now() - 2, league, season_now() - 2)).fetchall()
    return [r[0] for r in rows]


def load_local(leagues_: list[str] | None = None, log=_log) -> int:
    """Wczytuje historię z CSV do SQLite OD RAZU i OFFLINE (bez sieci, bez wątku). Zwraca liczbę meczów w bazie."""
    lgs = leagues_ or leagues()
    conn = db.connect(config.DB_PATH)
    history.load_into_db(conn, config.HISTORY_DIR, lgs)
    from . import ledger
    ledger.import_csv(conn, config.LEDGER_CSV)
    total = sum(count_finished(conn, lg) for lg in lgs)
    if total:
        _set("ready", f"Wczytano {total} meczów z historii (CSV). Odświeżanie z internetu: "
                      f"{'w tle' if config.AUTO_BOOTSTRAP else 'wyłączone (AUTO_BOOTSTRAP)'}.")
    log(f"[bootstrap] start: {describe()} | w bazie: {total} meczów")
    return total


def ensure_data(leagues_: list[str] | None = None, years: int = 4, min_matches: int = 200, log=_log) -> dict[str, int]:
    """Historia z CSV, a potem dociągnięcie BRAKUJĄCYCH sezonów z ostatnich `years` (np. luka 2025 w E0)."""
    conn = db.connect(config.DB_PATH)
    out: dict[str, int] = {}
    for lg in leagues_ or leagues():
        d = DIAG.setdefault(lg, {})
        n_hist = history.load_into_db(conn, config.HISTORY_DIR, [lg])
        if n_hist:
            log(f"[bootstrap] {lg}: wczytano {n_hist} meczów z historii (CSV)")
        have = seasons_in_db(conn, lg)
        missing = [y for y in range(season_now() - years + 1, season_now() + 1) if y not in have]
        n = 0
        for y in missing:
            try:
                if lg in NO_CSV:
                    if not extsource.enabled(lg):
                        d["sezony"] = "brak tokenu football-data.org - nie uzupełniam"
                        break
                    rows = extsource.fetch_season(lg, y)
                else:
                    rows = history.apply_aliases(csvdata.parse_csv(csvdata.download(lg, y), lg, y))
                db.upsert_matches(conn, rows)
                n += len(rows)
            except Exception as e:  # noqa: BLE001 - jeden brakujący sezon nie może zatrzymać reszty
                log(f"[bootstrap] {lg} {y}: {e}")
        d.setdefault("sezony", f"w bazie {sorted(seasons_in_db(conn, lg))}; dociągnięto {n} meczów ({len(missing)} sezonów brakowało)")
        out[lg] = n_hist + n
        if n:
            log(f"[bootstrap] {lg}: dociągnięto brakujące sezony {missing}: {n} meczów")
    return out


def _fdorg_rows(conn, lg: str, fetch) -> list[dict]:
    known = _known_teams(conn, lg)
    resolver = (lambda c: names.resolve(c, known)) if known and lg not in NO_CSV else None
    return fetch(resolver)


def settle_pending(conn, lg: str, season_rows, log=_log, days: int = 10) -> tuple[int, str]:
    """Wyniki ostatnich dni z football-data.org, zanim pojawią się w CSV (opóźnienie źródła).

    Dla każdego niedawno zakończonego meczu: jeśli w bazie jest wiersz bez wyniku - uzupełnia go; jeśli wiersza nie ma w ogóle
    (typowo po restarcie serwisu: terminarz zawiera już tylko przyszłe mecze) - WSTAWIA go z tym samym identyfikatorem, jaki
    ma późniejszy CSV, więc kartki/rożne dojdą do tego samego rekordu bez duplikatów. Zapisujemy tylko wynik i wynik do przerwy."""
    if not (fdorg.enabled() and fdorg.supports(lg)):
        n = conn.execute("SELECT COUNT(*) FROM matches WHERE league=? AND hg IS NULL AND date < ?", (lg, db.today())).fetchone()[0]
        return 0, ("szybkie wyniki wyłączone: brak tokenu FOOTBALL_DATA_ORG_TOKEN" + (f" ({n} meczów czeka na wynik)" if n else ""))
    start = (pd.Timestamp(db.today()) - pd.Timedelta(days=days)).strftime("%Y-%m-%d")
    known = set(_known_teams(conn, lg))
    updated = inserted = skipped = 0
    for r in [x for x in season_rows() if x["status"] == "FT" and x["date"] >= start]:
        if r["home"] not in known or r["away"] not in known:
            skipped += 1                       # nierozpoznana nazwa drużyny - nie tworzymy "nowych drużyn" w bazie
            continue
        d = pd.Timestamp(r["date"])
        found = conn.execute("SELECT fixture_id, hg FROM matches WHERE league=? AND home=? AND away=? AND date BETWEEN ? AND ?",
                             (lg, r["home"], r["away"], (d - pd.Timedelta(days=1)).strftime("%Y-%m-%d"),
                              (d + pd.Timedelta(days=1)).strftime("%Y-%m-%d"))).fetchall()
        if found:
            if found[0][1] is None:
                db.update_fields(conn, found[0][0], {"hg": r["hg"], "ag": r["ag"], "hg_ht": r["hg_ht"], "ag_ht": r["ag_ht"],
                                                    "status": "FT"})
                updated += 1
            continue
        fid = zlib.crc32(f"{lg}|{r['date']}|{r['home']}|{r['away']}".encode()) & 0x7FFFFFFF   # jak w csvdata.parse_csv
        db.upsert_matches(conn, [dict(fixture_id=fid, league=lg, season=r["season"], date=r["date"], home=r["home"],
                                      away=r["away"], referee=r.get("referee"), status="FT", hg=r["hg"], ag=r["ag"],
                                      hg_ht=r["hg_ht"], ag_ht=r["ag_ht"])])
        inserted += 1
    msg = f"dopisano {inserted} nowych i uzupełniono {updated} wyników (football-data.org)"
    return inserted + updated, msg + (f"; pominięto {skipped} (nierozpoznane nazwy)" if skipped else "")


def fill_upcoming(conn, lg: str, season_rows, log=_log) -> tuple[int, str]:
    """Dodaje przyszłe mecze z football-data.org, których nie ma w bazie (fixtures.csv bywa nieaktualny lub niepełny).

    Mecze z fixtures.csv mają kursy i zostają nietknięte: pomijamy każdy mecz, który w bazie jest już (±1 dzień).
    Identyfikator jest taki sam jak w csvdata.parse_csv, więc późniejszy CSV trafi do tego samego rekordu."""
    known = set(_known_teams(conn, lg))
    today = db.today()
    added = existed = skipped = 0
    for r in [x for x in season_rows() if x["status"] == "NS" and x["date"] >= today]:
        if r["home"] not in known or r["away"] not in known:
            skipped += 1
            continue
        d = pd.Timestamp(r["date"])
        found = conn.execute("SELECT 1 FROM matches WHERE league=? AND home=? AND away=? AND date BETWEEN ? AND ?",
                             (lg, r["home"], r["away"], (d - pd.Timedelta(days=1)).strftime("%Y-%m-%d"),
                              (d + pd.Timedelta(days=1)).strftime("%Y-%m-%d"))).fetchone()
        if found:
            existed += 1
            if r.get("kickoff"):      # fixtures.csv bywa bez godzin - uzupełnij z football-data.org
                conn.execute("UPDATE matches SET kickoff=? WHERE league=? AND home=? AND away=? AND date BETWEEN ? AND ? AND kickoff IS NULL",
                             (r["kickoff"], lg, r["home"], r["away"], (d - pd.Timedelta(days=1)).strftime("%Y-%m-%d"),
                              (d + pd.Timedelta(days=1)).strftime("%Y-%m-%d")))
                conn.commit()
            continue
        fid = zlib.crc32(f"{lg}|{r['date']}|{r['home']}|{r['away']}".encode()) & 0x7FFFFFFF
        db.upsert_matches(conn, [dict(fixture_id=fid, league=lg, season=r["season"], date=r["date"], home=r["home"],
                                      away=r["away"], referee=r.get("referee"), status="NS", kickoff=r.get("kickoff"))])
        added += 1
    msg = f"terminarz: dodano {added} nadchodzących (bez kursów), {existed} już było w fixtures.csv"
    return added, msg + (f"; pominięto {skipped} (nierozpoznane nazwy)" if skipped else "")


def _diag_path() -> Path:
    return Path(config.DB_PATH).parent / "diag.json"


def save_diag() -> None:
    """Diagnostyka na dysk: przy kilku procesach (gunicorn) każdy widzi to samo, nie tylko ten, który odświeżał."""
    try:
        p = _diag_path()
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps({"saved": datetime.now().isoformat(timespec="seconds"), "diag": DIAG}, ensure_ascii=False))
    except Exception as e:  # noqa: BLE001
        print(f"[diag] {e}", flush=True)


def get_diag() -> dict[str, dict[str, str]]:
    """Diagnostyka z pliku (świeższa), z uzupełnieniem o pamięć tego procesu."""
    try:
        data = json.loads(_diag_path().read_text()).get("diag", {})
    except Exception:  # noqa: BLE001
        data = {}
    out = {k: dict(v) for k, v in data.items()}
    for k, v in DIAG.items():
        out.setdefault(k, {}).update(v)
    return out


_lock_fh = None


def _acquire_lock() -> bool:
    """Tylko jeden proces naraz odświeża dane (blokada plikowa). Bez fcntl (Windows) - zawsze True."""
    global _lock_fh
    try:
        import fcntl
        p = Path(config.DB_PATH).parent / "refresh.lock"
        p.parent.mkdir(parents=True, exist_ok=True)
        fh = open(p, "w")
        try:
            fcntl.flock(fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            fh.close()
            return False
        _lock_fh = fh
        return True
    except ImportError:
        return True


def _release_lock() -> None:
    global _lock_fh
    if _lock_fh is not None:
        try:
            import fcntl
            fcntl.flock(_lock_fh, fcntl.LOCK_UN)
            _lock_fh.close()
        except Exception:  # noqa: BLE001
            pass
        _lock_fh = None


def refresh(leagues_: list[str] | None = None, log_predictions: bool = True, log=_log) -> None:
    """Bieżący sezon + terminarz (z kursami, jeśli są), sprzątanie, zapis prognoz do dziennika."""
    lgs = leagues_ or leagues()
    conn = db.connect(config.DB_PATH)
    for lg in lgs:
        d = DIAG.setdefault(lg, {})
        y = season_now()
        if lg in NO_CSV:
            src = extsource.source_name(lg)
            if not extsource.enabled(lg):
                d[src] = "brak tokenu FOOTBALL_DATA_ORG_TOKEN - brak odświeżania"
                continue
            try:
                rows = extsource.fetch_season(lg, y)
                db.upsert_matches(conn, rows)
                d[src] = f"ok: {len(rows)} meczów sezonu {y} (wyniki + terminarz)" + (" - CZĘŚCIOWO (limit zapytań API), reszta przy następnym odświeżeniu" if extsource.partial() else "")
            except Exception as e:  # noqa: BLE001
                d[src] = f"błąd: {e}"
                log(f"[refresh] {lg}: {e}")
            continue
        try:                                                                  # wyniki bieżącego sezonu
            rows = history.apply_aliases(csvdata.parse_csv(csvdata.download(lg, y), lg, y))
            db.upsert_matches(conn, rows)
            d["sezon_csv"] = f"ok: {len(rows)} meczów sezonu {y}"
        except Exception as e:  # noqa: BLE001
            d["sezon_csv"] = f"błąd: {e}"
            log(f"[refresh] sezon {lg}: {e}")
        fixtures: list[dict] = []
        fd_cache: dict[str, list] = {}

        def fd_season(lg=lg, y=y, fd_cache=fd_cache):                        # jedno zapytanie na ligę: wyniki + terminarz
            if "rows" not in fd_cache:
                fd_cache["rows"] = _fdorg_rows(conn, lg, lambda res: fdorg.fetch_season(lg, y, res))
            return fd_cache["rows"]
        try:                                                                  # terminarz + kursy (football-data.co.uk)
            fixtures = history.apply_aliases(csvdata.parse_csv(csvdata.download_fixtures(), lg, None, only_div=True))
            db.upsert_matches(conn, fixtures)
            n_up = sum(1 for f in fixtures if str(f.get("date", "")) >= db.today())
            d["fixtures_csv"] = (f"{len(fixtures)} meczów, w tym {n_up} od dziś" + ("" if n_up else " - plik jest nieaktualny")
                                 ) if fixtures else "plik pobrany, ale bez meczów tej ligi"
            if config.ARCHIVE_ODDS and fixtures:
                log(f"[refresh] archiwum kursów {lg}: +{history.archive_odds(fixtures, config.HISTORY_DIR)}")
        except Exception as e:  # noqa: BLE001
            d["fixtures_csv"] = f"błąd: {e}"
            log(f"[refresh] fixtures {lg}: {e}")
        try:                                                                  # wyniki wcześniej niż CSV
            d["wyniki_szybkie"] = settle_pending(conn, lg, fd_season, log)[1]
        except Exception as e:  # noqa: BLE001
            d["wyniki_szybkie"] = f"błąd: {e}"
            log(f"[refresh] wyniki {lg}: {e}")
        if fdorg.enabled() and fdorg.supports(lg):                           # uzupełnienie terminarza - ZAWSZE
            try:
                d["football-data.org"] = fill_upcoming(conn, lg, fd_season)[1]
            except Exception as e:  # noqa: BLE001
                d["football-data.org"] = f"błąd: {e}"
                log(f"[refresh] fdorg {lg}: {e}")
        elif not fdorg.enabled():
            d["football-data.org"] = "terminarz tylko z fixtures.csv: brak tokenu FOOTBALL_DATA_ORG_TOKEN"
        save_diag()
    db.purge_stale_upcoming(conn)
    save_diag()
    if not log_predictions:
        return
    from . import ledger, params as prm
    horizon = pd.Timestamp.today().normalize() + pd.Timedelta(days=config.LOG_HORIZON_DAYS)
    for lg in lgs:
        df, up = db.load_matches(conn, lg), db.load_upcoming(conn, lg, since=db.today())  # nie dla meczów już rozegranych
        up = up[up["date"] <= horizon]
        if len(df) >= 100 and not up.empty:
            try:
                P, p = prm.build_predictor(df, lg)
                ledger.log_predictions(conn, P, up, lg, blend_w=p["blend_w"])
            except Exception as e:  # noqa: BLE001
                log(f"[refresh] dziennik {lg}: {e}")


def _ledger_pull(conn, log) -> None:
    d = DIAG.setdefault("dziennik", {})
    if not gh_store.enabled():
        d["trwalosc"] = ("WYŁĄCZONA - ustaw GITHUB_TOKEN i GITHUB_REPO w Render → Environment; bez tego dziennik znika "
                         "przy każdym restarcie lub uśpieniu serwisu")
        return
    try:
        d["trwalosc"] = f"GitHub, gałąź {config.LEDGER_BRANCH}: wczytano {gh_store.sync_down(conn)} prognoz przy starcie"
        d["zaklady"] = f"wczytano {gh_store.bets_sync_down(conn)} zakładów z GitHuba"
        d["typy"] = f"wczytano {gh_store.picks_sync_down(conn)} typów (Moje typy) z GitHuba"
        PICKS_READY.set()
    except Exception as e:  # noqa: BLE001 - problem z GitHubem nie może zatrzymać aplikacji
        d["trwalosc"] = f"błąd odczytu z GitHuba: {e}"
        log(f"[ledger] {e}")


def settle_picks(conn, log=_log) -> int:
    """Rozlicza otwarte „Moje typy” po wynikach z bazy (wołane po każdym odświeżeniu danych)."""
    from . import picks as picks_mod
    try:
        n = picks_mod.settle_open(conn, picks_mod.db_lookup(conn))
        if n:
            log(f"[picks] rozliczono {n} typów")
        return n
    except Exception as e:  # noqa: BLE001 - rozliczanie typów nie może zatrzymać odświeżania
        log(f"[picks] {e}")
        return 0


def _ledger_push(conn, log) -> None:
    d = DIAG.setdefault("dziennik", {})
    settle_picks(conn, log)
    if not gh_store.enabled():
        return
    try:
        d["zapis"] = gh_store.sync_up(conn)
        d["typy_zapis"] = gh_store.picks_sync_up(conn)
    except Exception as e:  # noqa: BLE001
        d["zapis"] = f"błąd zapisu do GitHuba: {e}"
        log(f"[ledger] {e}")


def run_once(leagues_: list[str] | None = None, years: int | None = None, log=_log, export_ledger: bool = False) -> None:
    lgs = leagues_ or leagues()
    with _work_lock:
        try:
            if STATUS["state"] != "ready":
                _set("loading", f"Pobieram dane ({', '.join(lgs)}) - to potrwa kilka sekund, odśwież stronę.")
            ensure_data(lgs, years or config.BOOTSTRAP_YEARS, log=log)
            from . import ledger
            conn = db.connect(config.DB_PATH)
            n_imp = ledger.import_csv(conn, config.LEDGER_CSV)  # dziennik z repo (jeśli jest)
            if n_imp:
                log(f"[bootstrap] wczytano {n_imp} prognoz z {config.LEDGER_CSV}")
            _ledger_pull(conn, log)
            if _acquire_lock():
                try:
                    refresh(lgs, log=log)
                finally:
                    _release_lock()
            else:
                DIAG.setdefault("dziennik", {})["blokada"] = "odświeżanie wykonuje inny proces serwisu"
            _ledger_push(conn, log)
            if export_ledger:
                log(f"[bootstrap] zapisano {ledger.export_csv(conn, config.LEDGER_CSV)} prognoz do {config.LEDGER_CSV}")
            total = sum(count_finished(conn, lg) for lg in lgs)
            _set("ready" if total else "error", f"Gotowe: {total} meczów w bazie." if total else
                 "Nie udało się pobrać danych (sprawdź logi serwisu).")
        except Exception as e:  # noqa: BLE001
            _set("error", f"Błąd zasilania bazy: {e}")
            log(f"[bootstrap] błąd: {e}")


_bg_pid: int | None = None
_pid_lock = threading.Lock()
PICKS_READY = threading.Event()    # „Moje typy” wczytane z GitHuba w tym procesie - dopiero wtedy wolno je zapisywać (0.10.6)


def pull_picks(log=_log) -> bool:
    """Wczytuje „Moje typy” z GitHuba na samym początku pracy procesu (przed historią lig, kilka sekund).

    Na Renderze baza po wdrożeniu jest pusta; wcześniej typy wracały dopiero po pobraniu danych lig (~5 min), a klik kafelka
    w tym czasie wysłałby do GitHuba listę z 1 typem i nadpisał całą historię. Bez GitHuba (PC) - od razu gotowe."""
    if not gh_store.enabled():
        PICKS_READY.set()
        return True
    for i in range(3):
        try:
            n = gh_store.picks_sync_down(db.connect(config.DB_PATH))
            DIAG.setdefault("dziennik", {})["typy"] = f"wczytano {n} typów (Moje typy) z GitHuba przy starcie"
            log(f"[picks] wczytano {n} typów z GitHuba")
            PICKS_READY.set()
            return True
        except Exception as e:  # noqa: BLE001
            log(f"[picks] odczyt z GitHuba nie powiódł się (próba {i + 1}): {e}")
            time.sleep(5 * (i + 1))
    return False                                    # zapisy typów zostają zablokowane - bezpieczniej niż nadpisać kopię


def under_preloading_server() -> bool:
    """Czy aplikację ładuje gunicorn. Render uruchamia go z wczytaniem aplikacji w procesie głównym (pid w logach
    „[bootstrap] start” = pid mastera), a strony obsługuje proces potomny po fork(). Waitress na PC i testy - jeden proces."""
    import sys
    return "gunicorn" in os.path.basename(sys.argv[0] or "")


def ensure_background(auto: bool, eager: bool = False) -> bool:
    """Start pracy na bazie (wczytanie historii + wątek odświeżania) w procesie, który NAPRAWDĘ obsługuje strony.

    Wcześniej robiło to wczytanie aplikacji, czyli pod gunicornem proces główny. Fork w trakcie zapisu kopiował do
    procesu stron wewnętrzny stan blokad SQLite („ta baza jest zajęta przez połączenie w tym procesie”), którego nikt
    już nie zwalniał - każdy zapis z kafelka czekał 30 s i kończył się „database is locked” aż do restartu (0.10.2).
    eager=True: od razu w tym wątku, przy każdym create_app (PC, testy; wątek odświeżania i tak startuje raz);
    inaczej raz na proces, w tle, przy pierwszym zapytaniu (Render). Wzorzec: tnpred.bootstrap.ensure_background."""
    global _bg_pid, _start_lock, _work_lock, _started
    pid = os.getpid()
    if _bg_pid == pid and not eager:
        return False
    with _pid_lock:
        if _bg_pid == pid and not eager:
            return False
        if _bg_pid is not None:                    # kopia po fork: świeże blokady i flagi (wątki rodzica tu nie istnieją)
            _start_lock, _work_lock, _started = threading.Lock(), threading.Lock(), False
        _bg_pid = pid

    def first():
        pull_picks()
        try:
            load_local()                         # historia z CSV -> SQLite (offline), niezależnie od AUTO_BOOTSTRAP
        except Exception as e:  # noqa: BLE001 - błąd odczytu historii nie może zablokować serwera
            print(f"[bootstrap] load_local nie powiodło się: {e}", flush=True)
        if auto:
            start_background()
        else:
            print("[bootstrap] AUTO_BOOTSTRAP wyłączony - brak odświeżania z internetu (dane z history/ wczytane)", flush=True)
    if eager:
        first()
    else:
        print(f"[bootstrap] proces stron pid {pid}: start pracy na bazie w tle", flush=True)
        threading.Thread(target=first, name="fbpred-start", daemon=True).start()
    return True


def start_background() -> None:
    """Uruchamia (raz na proces) wątek: zasilenie przy starcie, potem odświeżanie co REFRESH_HOURS."""
    global _started
    with _start_lock:
        if _started:
            return
        _started = True

    def loop():
        run_once()
        while True:
            if STATUS["state"] == "error":      # chwilowa awaria (sieć, źródło danych) -> ponów za 5 minut
                time.sleep(300)
                run_once()
                continue
            if config.REFRESH_HOURS <= 0:
                return
            time.sleep(config.REFRESH_HOURS * 3600)
            with _work_lock:
                try:
                    if _acquire_lock():
                        try:
                            refresh()
                        finally:
                            _release_lock()
                    _ledger_push(db.connect(config.DB_PATH), _log)
                    _set("ready", "Odświeżono dane.")
                except Exception as e:  # noqa: BLE001
                    print(f"[refresh] błąd: {e}", flush=True)

    if STATUS["state"] != "ready":
        _set("loading", "Start aplikacji - zasilanie bazy w toku.")
    threading.Thread(target=loop, name="fbpred-bootstrap", daemon=True).start()
