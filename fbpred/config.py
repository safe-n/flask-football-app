"""Konfiguracja ze zmiennych środowiskowych (.env). Żadnych kluczy w kodzie."""
from __future__ import annotations

import os
from pathlib import Path

try:
    from dotenv import load_dotenv

    load_dotenv()
except ImportError:  # python-dotenv opcjonalny
    pass

ROOT = Path(__file__).resolve().parent.parent


def _path(name: str, default: str) -> Path:
    p = Path(os.getenv(name, default))
    return p if p.is_absolute() else ROOT / p


API_KEY = os.getenv("API_KEY", "")
API_HOST = os.getenv("API_HOST", "api-football-v1.p.rapidapi.com")
API_PROVIDER = os.getenv("API_PROVIDER", "rapidapi")
ODDS_BOOKMAKER_ID = int(os.getenv("ODDS_BOOKMAKER_ID", "8"))
REQUEST_RESERVE = int(os.getenv("REQUEST_RESERVE", "5"))
AVAIL_ENABLED = os.getenv("AVAIL_ENABLED", "1").strip().lower() not in ("0", "false", "no", "off")
AVAIL_DAILY_CAP = int(os.getenv("AVAIL_DAILY_CAP", "40"))      # ile zapytań dziennie wolno zużyć na kontuzje/składy
DB_PATH = _path("DB_PATH", "data/football.db")
CACHE_DIR = _path("CACHE_DIR", "data/cache")
DEFAULT_LEAGUE = os.getenv("DEFAULT_LEAGUE", "E0")

# --- automatyczne zasilanie bazy przy starcie aplikacji (Render itp.)
def auto_bootstrap_default(env=None) -> bool:
    """AUTO_BOOTSTRAP: akceptuje 1/true/yes/on (i 0/false/no/off). Bez ustawienia: włączone na Render (RENDER=true)."""
    env = os.environ if env is None else env
    v = (env.get("AUTO_BOOTSTRAP") or "").strip().lower()
    if v:
        return v in ("1", "true", "yes", "on", "tak")
    return env.get("RENDER") == "true"


AUTO_BOOTSTRAP = auto_bootstrap_default()
# "auto" (domyślnie) = wszystkie ligi, które mają pliki w history/ (bez DEMO); albo jawna lista "E0,D1,SP1"
BOOTSTRAP_LEAGUES = [x.strip() for x in os.getenv("BOOTSTRAP_LEAGUES", "auto").split(",")
                     if x.strip() and x.strip().lower() != "auto"]
BOOTSTRAP_YEARS = int(os.getenv("BOOTSTRAP_YEARS", "4"))   # ile ostatnich sezonów pobrać
REFRESH_HOURS = float(os.getenv("REFRESH_HOURS", "24"))     # co ile godzin odświeżać (0 = wyłączone)
LEDGER_CSV = _path("LEDGER_CSV", "ledger/predictions.csv")   # dziennik trzymany w repo (trwały, za darmo)

HISTORY_DIR = _path("HISTORY_DIR", "history")                # źródło prawdy: CSV w repo (1 plik = liga+sezon)
ARCHIVE_ODDS = os.getenv("ARCHIVE_ODDS", "0") == "1"          # archiwizuj kursy przedmeczowe (włącza CI)
TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "")
TELEGRAM_CHAT_ID = os.getenv("TELEGRAM_CHAT_ID", "")

# strażnik LIVE (0.10.19): tylko Render - kopia na PC nie może dublować powiadomień i dziennika sygnałów
LIVE_WATCH = os.getenv("LIVE_WATCH", "1" if os.getenv("RENDER") == "true" else "0") == "1"
LIVE_PMIN = float(os.getenv("LIVE_PMIN", "0.78"))             # min. szansa na gola do przerwy przed meczem
LIVE_KURS = float(os.getenv("LIVE_KURS", "1.60"))             # sygnał, gdy uczciwy kurs dojdzie do tej wartości
PUBLIC_URL = os.getenv("RENDER_EXTERNAL_URL", "").rstrip("/")

FDORG_TOKEN = os.getenv("FOOTBALL_DATA_ORG_TOKEN", "")        # darmowy token z football-data.org (Liga Mistrzów + fallback terminarza)
FDORG_PAUSE = float(os.getenv("FDORG_PAUSE", "6.5"))          # plan darmowy: 10 zapytań/min
LOG_HORIZON_DAYS = int(os.getenv("LOG_HORIZON_DAYS", "10"))   # prognozy do dziennika tylko na najbliższe N dni

# --- trwałość dziennika bez GitHub Actions: aplikacja zapisuje CSV w osobnej gałęzi repo przez GitHub REST API
GITHUB_TOKEN = os.getenv("GITHUB_TOKEN", "")                 # token z uprawnieniem Contents: write (tylko dla tego repo!)
GITHUB_REPO = os.getenv("GITHUB_REPO", "")                   # "uzytkownik/nazwa-repo"
LEDGER_BRANCH = os.getenv("LEDGER_BRANCH", "ledger-data")    # osobna gałąź - nie wywołuje redeployu na Renderze
LEDGER_REMOTE_PATH = os.getenv("LEDGER_REMOTE_PATH", "ledger/predictions.csv")

# parametry modelu z `tune` / `fatigue-test --apply`: katalog ŚLEDZONY w gicie (data/ jest ignorowane, więc Render ich nie widział)
PARAMS_DIR = _path("PARAMS_DIR", "params")

# --- opcjonalna analiza AI (Claude API, płatne za użycie). Wyłączona, dopóki nie ustawisz OBU: klucza i kodu dostępu.
ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY", "")
AI_ACCESS_CODE = os.getenv("AI_ACCESS_CODE", "")              # wymagany kod, żeby obcy nie wydali Twojego budżetu
AI_MODEL = os.getenv("AI_MODEL", "claude-haiku-5-5")          # tani model; zmień np. na claude-sonnet-5-5 dla głębszych analiz
AI_WEB_SEARCH = os.getenv("AI_WEB_SEARCH", "1") == "1"        # sprawdzanie wiadomości (składy, kontuzje) przez narzędzie wyszukiwania
AI_DAILY_LIMIT = int(os.getenv("AI_DAILY_LIMIT", "20"))       # maks. liczba analiz na dobę
AI_MAX_TOKENS = int(os.getenv("AI_MAX_TOKENS", "900"))

TZ = os.getenv("FB_TZ", "Europe/Warsaw")                          # strefa do wyświetlania godzin meczów
MATCH_HOURS = float(os.getenv("FB_MATCH_HOURS", "2.5"))             # po tylu godzinach od startu mecz uznajemy za „pewnie zakończony”
SPORTSDB_KEY = os.getenv("SPORTSDB_KEY", "123")                   # TheSportsDB: darmowy klucz publiczny (Liga Europy)
