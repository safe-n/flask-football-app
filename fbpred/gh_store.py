"""Trwały dziennik prognoz bez GitHub Actions: plik CSV w osobnej gałęzi repo, zapisywany przez GitHub REST API.

Po co: SQLite na darmowym Renderze znika przy każdym restarcie/uśpieniu. Aplikacja po zapisaniu prognoz wysyła `predictions.csv`
do gałęzi `ledger-data` (commit tylko gdy treść faktycznie się zmieniła), a przy starcie wczytuje go z powrotem.
Gałąź jest osobna, więc commity NIE wywołują przebudowy serwisu. Token: wyłącznie ze zmiennej środowiskowej.
"""
from __future__ import annotations

import base64
import io
import tempfile
from pathlib import Path

import pandas as pd
import requests

from . import bets as bets_mod, config, ledger

API = "https://api.github.com"


class GhStoreError(RuntimeError):
    pass


def enabled() -> bool:
    return bool(config.GITHUB_TOKEN and config.GITHUB_REPO)


def _call(method: str, path: str, **kw):
    headers = {"Authorization": f"Bearer {config.GITHUB_TOKEN}", "Accept": "application/vnd.github+json",
               "X-GitHub-Api-Version": "2022-11-28", "User-Agent": "fbpred"}
    r = requests.request(method, API + path, headers=headers, timeout=30, **kw)
    if r.status_code in (401, 403):
        raise GhStoreError(f"GitHub odrzucił token ({r.status_code}) - sprawdź, czy ma uprawnienie 'Contents: Read and write' "
                           f"do repo {config.GITHUB_REPO} i czy nie wygasł")
    return r


def pull(path: str | None = None, branch: str | None = None) -> tuple[str | None, str | None]:
    """(treść pliku, sha) albo (None, None), gdy pliku lub gałęzi jeszcze nie ma."""
    path, branch = path or config.LEDGER_REMOTE_PATH, branch or config.LEDGER_BRANCH
    r = _call("GET", f"/repos/{config.GITHUB_REPO}/contents/{path}", params={"ref": branch})
    if r.status_code == 404:
        return None, None
    if r.status_code != 200:
        raise GhStoreError(f"odczyt z GitHuba nie powiódł się (HTTP {r.status_code})")
    data = r.json()
    if data.get("encoding") != "base64" or data.get("content") is None:
        raise GhStoreError("GitHub nie zwrócił treści pliku (zbyt duży?)")
    return base64.b64decode(data["content"]).decode("utf-8"), data["sha"]


def _ensure_branch(branch: str) -> None:
    if _call("GET", f"/repos/{config.GITHUB_REPO}/git/ref/heads/{branch}").status_code == 200:
        return
    repo = _call("GET", f"/repos/{config.GITHUB_REPO}")
    if repo.status_code != 200:
        raise GhStoreError(f"nie znaleziono repo {config.GITHUB_REPO} (HTTP {repo.status_code})")
    default = repo.json()["default_branch"]
    ref = _call("GET", f"/repos/{config.GITHUB_REPO}/git/ref/heads/{default}")
    if ref.status_code != 200:
        raise GhStoreError(f"nie znaleziono gałęzi {default} (HTTP {ref.status_code})")
    made = _call("POST", f"/repos/{config.GITHUB_REPO}/git/refs",
                 json={"ref": f"refs/heads/{branch}", "sha": ref.json()["object"]["sha"]})
    if made.status_code not in (200, 201, 422):  # 422 = ktoś właśnie utworzył
        raise GhStoreError(f"nie udało się utworzyć gałęzi {branch} (HTTP {made.status_code})")


def push(text: str, path: str | None = None, branch: str | None = None, message: str = "ledger: aktualizacja") -> None:
    path, branch = path or config.LEDGER_REMOTE_PATH, branch or config.LEDGER_BRANCH
    _ensure_branch(branch)
    _, sha = pull(path, branch)
    body = {"message": message, "content": base64.b64encode(text.encode("utf-8")).decode(), "branch": branch}
    if sha:
        body["sha"] = sha
    r = _call("PUT", f"/repos/{config.GITHUB_REPO}/contents/{path}", json=body)
    if r.status_code not in (200, 201):
        raise GhStoreError(f"zapis do GitHuba nie powiódł się (HTTP {r.status_code})")


def _canonical(text: str | None) -> str:
    """CSV bez kolumny logged_at - sam znacznik czasu nie jest powodem do nowego commita."""
    if not text:
        return ""
    return pd.read_csv(io.StringIO(text)).drop(columns=["logged_at"], errors="ignore").to_csv(index=False)


def sync_down(conn) -> int:
    """Wczytuje dziennik z GitHuba do bazy (istniejące wiersze mają pierwszeństwo). Zwraca liczbę wczytanych prognoz."""
    text, _ = pull()
    if not text:
        return 0
    with tempfile.TemporaryDirectory() as tmp:
        f = Path(tmp) / "p.csv"
        f.write_text(text, encoding="utf-8")
        return ledger.import_csv(conn, f)


def sync_up(conn) -> str:
    """Wysyła dziennik do GitHuba tylko, gdy zmieniła się jego treść. Zwraca opis wyniku."""
    with tempfile.TemporaryDirectory() as tmp:
        f = Path(tmp) / "p.csv"
        n = ledger.export_csv(conn, f)
        local = f.read_text(encoding="utf-8")
    if n == 0:
        return "nic do zapisania (dziennik pusty)"
    remote, _ = pull()
    if _canonical(remote) == _canonical(local):
        return f"bez zmian ({n} prognoz)"
    push(local, message=f"ledger: {n} prognoz")
    return f"zapisano {n} prognoz w gałęzi {config.LEDGER_BRANCH}"


BETS_PATH = "ledger/bets.csv"


def bets_sync_down(conn) -> int:
    text, _ = pull(BETS_PATH)
    if not text:
        return 0
    with tempfile.TemporaryDirectory() as tmp:
        f = Path(tmp) / "b.csv"
        f.write_text(text, encoding="utf-8")
        return bets_mod.import_csv(conn, f)


def bets_sync_up(conn) -> str:
    with tempfile.TemporaryDirectory() as tmp:
        f = Path(tmp) / "b.csv"
        n = bets_mod.export_csv(conn, f)
        local = f.read_text(encoding="utf-8")
    remote, _ = pull(BETS_PATH)
    if (remote or "").strip() == local.strip():
        return f"bez zmian ({n} zakładów)"
    push(local, path=BETS_PATH, message=f"bets: {n} zakładów")
    return f"zapisano {n} zakładów"


PICKS_PATH, PICK_COUPONS_PATH = "ledger/picks.csv", "ledger/pick_coupons.csv"   # tenis ma własne pliki w folderze tennis/


def picks_sync_down(conn) -> int:
    """Wczytuje Moje typy i ich kupony z GitHuba (istniejące wiersze mają pierwszeństwo). -> liczba wczytanych typów."""
    from . import picks as picks_mod
    picks_mod.import_coupons(conn, pull(PICK_COUPONS_PATH)[0])
    return picks_mod.import_text(conn, pull(PICKS_PATH)[0])


def _rows(text: str) -> int:
    return max(0, len([l for l in text.splitlines() if l.strip()]) - 1)


def picks_sync_up(conn) -> str:
    from . import picks as picks_mod
    out = []
    for path, export, label in ((PICKS_PATH, picks_mod.export_text, "typów"), (PICK_COUPONS_PATH, picks_mod.export_coupons, "kuponów")):
        local, n = export(conn)
        remote, _ = pull(path)
        if remote is None and n == 0:
            continue                                          # nic nie było i nic nie ma - nie twórz pustego pliku
        if remote and n < _rows(remote) - 5:
            raise RuntimeError(f"odmowa zapisu {path}: lokalnie {n} wierszy, na GitHubie {_rows(remote)} - wygląda na niewczytaną bazę")
        if (remote or "").strip() == local.strip():
            out.append(f"bez zmian ({n} {label})")
        else:
            push(local, path=path, message=f"picks: {n} {label}")
            out.append(f"zapisano {n} {label}")
    return ", ".join(out) or "nic do zapisania"


def signals_sync_down(conn) -> int:
    from . import signals
    return signals.import_text(conn, pull(signals.PATH)[0])


def signals_sync_up(conn) -> str:
    from . import signals
    local, n = signals.export_text(conn)
    remote, _ = pull(signals.PATH)
    if remote and n < _rows(remote):                          # sygnałów nigdy nie usuwamy, więc mniej wierszy = niewczytana baza
        raise RuntimeError(f"odmowa zapisu {signals.PATH}: lokalnie {n} wierszy, na GitHubie {_rows(remote)}")
    if (remote or "").strip() == local.strip() or (remote is None and n == 0):
        return f"bez zmian ({n} sygnałów)"
    push(local, path=signals.PATH, message=f"live: {n} sygnałów")
    return f"zapisano {n} sygnałów"
