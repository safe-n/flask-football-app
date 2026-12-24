## 0.11.0 - nowy wygląd „Jupitery” (tylko prezentacja, bez zmian w modelu, kursach i zapisie danych)
- Wygląd przeniesiony z `safe-n/football-saas` (tam 0.12.0). Bez kont i logowania; 1/X/2 na kafelkach liczone jak dotąd (miks model+rynek).
- Liga wybierana okrągłymi flagami u góry (z liczbą meczów albo LIVE) zamiast listy; ligi z meczami są pierwsze.
- Mecze: „Wszystkie ligi” (`/?league=ALL`) - ligi jedna pod drugą, każda pod zwijanym paskiem; prognozy dociągają się liga po lidze (`/?league=E0&part=1`).
  Doszły zakładki dni, tarcze drużyn (skrót nazwy na barwach klubu, nie herby) i pasek szans 1/X/2.
- Telefon: menu na dole (Mecze, Podpowiedzi, Zestawienie, Moje typy, Więcej), wiersze tabel jako karty; komputer: menu po lewej.
- Zawsze ciemne kolory (wydruk jasny). Zaznaczony typ: brzoskwiniowy kafelek z ✓; żółta ramka = odwrócony Over.
- LIVE i Dziennik LIVE w tych samych kolorach; działanie, dźwięk i zapis kursów bez zmian. Tenis zachowuje swój wygląd.
- CSS i JS w `static/` (adres z numerem wersji), czcionka Figtree (OFL) lokalnie.
- Poprawka: Podpowiedzi pokazywały „nan” zamiast „–”, gdy brakowało kursu.
- Poprawka: pusty Dziennik LIVE dawał błąd 500 przy pandas 2 (Python 3.10; testy na `master` były przez to czerwone od 0.10.19).
- Testy: `tests/test_v110_ui.py`, `tests/pagejs.py` (skrypty czytane z `static/`).

## 0.10.20 - LIVE sprawdzony na relacjach 8 tys. meczów
- Minuty goli z własnych danych zamiast z literatury (`params/live_ht.json`: `udzial_goli_5min`); stara krzywa zaniżała szansę po 25. minucie o 2-3 pp.
- Wykres naporu: relacje nazywają drużyny inaczej niż tabela wyników i ok. 17% zdarzeń przepadało (`live.sides`, teraz 0,1%).
- Napór (strzały, rożne, ostatnie 5/10 min) NIE poprawia prognozy gola do przerwy - zostaje informacją.
- Badanie: gałąź `badanie-live` (skrypt, zadanie Actions, dane); `master` go nie używa.

## 0.10.19 - LIVE: dziennik sygnałów i Telegram
- Strażnik w tle (tylko Render; `LIVE_WATCH=1` wymusza) co 45 s: pierwszy moment, gdy przy 0:0 uczciwy kurs dochodzi do progu
  (`LIVE_PMIN` 0.78, `LIVE_KURS` 1.60), zapisuje w `live_signals` i wysyła na Telegram (`TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID`).
- `/live/dziennik`: trafność vs model z zakresem przypadku, wynik przy stawce 1 dla wpisanych kursów, próbna wiadomość.
- Trwałość: `ledger/live_signals.csv` na gałęzi danych; bez wczytania historii strażnik nie startuje (restart nie dubluje sygnałów).
- `fbpred/signals.py`, testy `tests/test_v119.py`.

## 0.10.18 - LIVE: wykres naporu
- Przy trwającym meczu wykres minuta po minucie (gospodarze w górę, goście w dół) z golami, kartkami i rożnymi. Źródło: relacja tekstowa ESPN
  (`live.momentum`, `/api/live/napor`, pobranie co 60 s, tylko mecze z dzisiejszego feedu). Informacja - nie zmienia szansy.

## 0.10.17 - LIVE: jedna lista, tylko mocne mecze
- Bez wyboru ligi: wspólna lista ze wszystkich lig (najpierw „kurs dojrzał”, potem trwające, potem przed startem). Domyślny próg 78%.
- Słabsze mecze, mecze po golu i po 40. minucie nie są pokazywane (tylko liczba pominiętych); ustawienia zwinięte.

## 0.10.16 - LIVE: gol do przerwy
- Strona `/live` (+ `/api/live`): mecze przy 0:0 w 1. połowie, szansa na gola do przerwy w danej minucie, uczciwy kurs, „graj od” (+5%),
  pole na kurs bukmachera, sygnał dźwiękowy, gdy uczciwy kurs dojdzie do ustawionego; dla meczów przed startem kursy w minutach 0-30.
- `fbpred/live.py`: wynik i minuta z ESPN (bez klucza, pamięć podręczna 40 s przy grze / 5 min poza), `params/live_ht.json`:
  szansa przed meczem z modelu 1. połowy i kursu O2.5 (walk-forward 12 723 mecze). Przebieg w czasie: rozkład goli z literatury,
  niesprawdzony na własnych danych (brak minut goli w bazie). Kursów na żywo brak w darmowych źródłach.
- Tylko odczyt: żadnych zapisów w bazie ani nowych POST. Testy: `tests/test_v116.py`.

## 0.10.15 - siła rynków w ligach
- `fbpred/strength.py` + `params/market_strength.json`: z backtestu walk-forward (12 724 mecze, 7 lig, 2021-2026) trafność typów,
  którym model dawał >= 65%, per liga i rynek. ⭐ = rynek mocny (>= 100 typów i >= 70% trafień), ▽ = słaby (>= 40 typów i <= 62%).
- Mecze: ⭐/▽ na kafelkach i przy 1X2 (⭐ tylko dla typu >= 65%), rozwijana tabelka „⭐ Rynki w tej lidze” (mała próba wyszarzona).
- Moje typy: znaczek przy typie; doradca kuponu wymienia typy ze słabych rynków i liczy typy z mocnych.
- Trafność, nie zysk (bez kursów). Odświeżenie: `strength.build(wyniki_backtestu)` -> zapis do JSON.
- Testy: `tests/test_v115.py`.

## 0.10.14 - doradca kuponu
- „🧭 Doradca kuponu” przy szkicu (rozwinięty) i przy każdym kuponie w grze: ile typów średnio wejdzie, szansa całości
  („średnio raz na N kuponów”, ostrzeżenie przy > 6 typach lub < 5%), 3 typy, które najbardziej obniżają szansę (i szansa bez nich),
  podział na mniejsze kupony po maks. 4 typy (najmocniejsze razem, każdy mecz w jednej grupie) z szansą każdego i szansą,
  że wejdzie przynajmniej jeden, oraz Twoja skuteczność w rodzajach typów z kuponu (z rozliczonych typów, „mała próba” poniżej 30).
- Testy: `tests/test_v114.py`.

## 0.10.13 - kalibracja rynków (procenty bliżej prawdy na skrajach)
- Backtest walk-forward 7 lig 2021-2026 (~12,7 tys. meczów, prognozy wyłącznie z przeszłości): średnio model był dobrze skalibrowany,
  ale na skrajach zbyt pewny siebie - wysokie procenty za wysokie, niskie za niskie. Przykłady (sezony od 07.2024):
  Żółte O3.5 > 80%: model 83%, naprawdę 73%; Rożne O9.5 70-80%: model 73%, naprawdę 59%; Żółte O3.5 < 30%: model 27%, naprawdę 36%.
- Korekta p' = sigmoid(a + b·logit(p)) (`params/market_calib.json`) dla Over/Under 2.5, BTTS, remisu w 2. połowie, Żółtych 3.5 i Rożnych 9.5.
  Sprawdzona „poza ligą” (dopasowanie na 6 ligach, test na 7.): poprawa w 6 z 7 lig; Serie A pominięta (tam szkodziła).
  Inne linie (np. Żółte 4.5, Over 1.5) bez zmian - brak dowodu. 1X2 bez zmian (aplikacja pokazuje rynek).
- Strona Dane: „kalibracja_rynkow: tak/nie”. Testy: `tests/test_v113.py`.

## 0.10.12 - informacja o seriach H2H
- Na kartach meczów: „ℹ H2H: obie strzeliły 5/5 (model 48%) · Over 2.5 1/5 (model 43%) · remis 4/5 (model 28%)”, gdy w co najmniej
  4 ostatnich spotkaniach jest wyraźna seria (BTTS/Over ≥ 80% lub ≤ 20%, remisy ≥ 60%). Tylko informacja - procenty bez zmian.
- Dlaczego bez zmiany procentów: test na ~12 700 meczach (7 lig, 2021-2026, prognozy wyłącznie z przeszłości, waga H2H dobrana
  na sezonach do 06.2024, sprawdzona na późniejszych) - dołożenie H2H nie poprawiło żadnego rynku (1X2, Over 2.5, BTTS, remisy
  w połowach, kartki, rożne); poprawy w granicach przypadku. Przy serii BTTS 5/5 model daje śr. 58%, naprawdę 56%.
- Testy: `tests/test_v112.py`.

## 0.10.11 - usuwanie pozycji z kuponu
- Przy każdym typie „w grze” (w szkicu i w zatwierdzonym kuponie) widoczny przycisk „🗑 usuń” z potwierdzeniem.
  Z zatwierdzonego kuponu można usunąć typ do chwili rozliczenia; rozliczone zostają. Kliknięcie kafelka w Meczach
  nadal nie usuwa typu z zatwierdzonego kuponu (żeby nie skasować go przypadkiem).
- Testy: `tests/test_v111.py` (+ dostosowany `test_v100.py`).

## 0.10.10 - rożne i kartki codziennie
- Zadanie GitHub „weekly-history” (wyniki z football-data.co.uk z rożnymi, kartkami i wynikami do przerwy) działa codziennie o 04:40 UTC
  zamiast w poniedziałki - typy na rożne i kartki rozliczają się 1-2 dni po meczu, a nie dopiero po weekendzie. Odpala się przed „daily” (06:17 UTC).

## 0.10.9 - poprawka: „· nan” w nagłówku kuponu
- Kupony bez notatki po wczytaniu z GitHuba pokazywały „· nan” - teraz pusta notatka nic nie wyświetla.

## 0.10.8 - BTTS osobno w Podpowiedziach
- BTTS (tak/nie) to teraz osobna grupa rynków: w Podpowiedziach własne pole „BTTS” obok „Gole” (Over/Under) i szybki link „BTTS”.
- Testy: `tests/test_v108.py`.

## 0.10.7 - kupon z Zestawienia do Moich typów
- Zestawienie: przycisk „📝 Zapisz jako kupon w Moich typach” - typy z Zestawienia trafiają od razu jako zatwierdzony kupon
  (notatka „z Zestawienia”), z szansą modelu policzoną na serwerze i kursami wpisanymi w Zestawieniu (albo z bazy).
- Typy wiszące w szkicu Moich typów zostają w szkicu (chyba że są też w Zestawieniu - wtedy przechodzą na ten kupon);
  typy już zatwierdzone na innym kuponie są pomijane z informacją.
- Testy: `tests/test_v107.py`.

## 0.10.6 - ochrona „Moich typów” po restarcie Rendera
- Po wdrożeniu baza na Renderze jest pusta, a typy wracały z GitHuba dopiero po pobraniu danych lig (~5 min). Klik kafelka w tym czasie
  wysłałby na GitHuba listę z 1 typem i nadpisał całą historię. Teraz typy wczytują się na samym początku (kilka sekund), a do tego
  czasu zapisy typów są zablokowane z komunikatem „Wczytuję Twoje typy z GitHuba…”.
- Dodatkowo `picks_sync_up` odmawia zapisu, gdy lokalnie jest wyraźnie mniej typów niż na GitHubie (bezpiecznik).
- Poprawka: dwa równoczesne zapytania tuż po starcie mogły dać błąd 500 („duplicate column name: kickoff”) przy migracji bazy.
- Testy: `tests/test_v106.py`.

## 0.10.5 - kursy w zatwierdzonym kuponie
- Przy każdym zatwierdzonym kuponie „✏️ Uzupełnij kursy” (lub „Popraw kursy”): jedno pole na typ, jeden przycisk „💾 Zapisz kursy”.
  Przecinek lub kropka; puste pole kasuje kurs. Gdy każdy typ ma kurs, kupon liczy się jako AKO (także na wydruku).
- Kurs można zmieniać do chwili rozliczenia typu; po rozliczeniu zostaje zablokowany, żeby zysk i ROI były uczciwe.
  Usuwanie typów z zatwierdzonego kuponu nadal niemożliwe.
- Testy: `tests/test_v105.py` (+ dostosowane 2 asercje w `test_v100.py`).

## 0.10.4 - wydruk kuponu z Moich typów
- „🖨 Drukuj” przy szkicu i przy każdym zatwierdzonym kuponie: osobna, jasna kartka (`/picks/print/<nr|szkic>`) z meczami, typami
  i szansą wg modelu, kursami (jeśli wpisane), szansą całego kuponu i uczciwym kursem, kursem AKO, a po meczach także wynikiem ✓/✗.
  Okno druku otwiera się samo; w telefonie „Zapisz jako PDF” daje plik do wysłania.
- Testy: `tests/test_v104.py`.

## 0.10.3 - odwrócone kafelki: mało prawdopodobny Over pokazany jako Under (pomarańczowa ramka)
- Mecze: gdy kafelek O2.5, Żółte O3.5 albo Rożne O9.5 ma czerwoną ramkę (wyraźnie poniżej średniej ligi) i szansę poniżej 50%,
  pokazuje Under (U2.5 / Żółte U3.5 / Rożne U9.5) z szansą 1 − Over i średnią ligi dla Under, w pomarańczowej ramce.
  Podpowiedź po przytrzymaniu mówi, z czego odwrócono (np. „Odwrócone z Żółte O3.5 29%”). Kliknięcie zapisuje typ Under.
- Nowe rynki do rozliczania: `yu3.5` (Żółte kartki under), `cu9.5` (Rożne under); `u2.5` bierze kurs bukmachera, gdy jest w bazie.
- Czerwony Over z szansą ≥ 50% zostaje bez zmian (Under byłby słabszym typem).
- Testy: `tests/test_v103.py`.

## 0.10.2 - poprawka: „Serwer właśnie odświeża dane - typ NIE został zapisany” przy każdym kliknięciu na Renderze
- Przyczyna (logi Rendera + odtworzenie): gunicorn na Renderze wczytuje aplikację w procesie głównym (pid w „[bootstrap] start” = pid mastera),
  a strony obsługuje proces potomny po fork(). Piłka przy wczytaniu wczytywała historię do SQLite i startowała wątek odświeżania -
  w procesie głównym. Fork w trakcie zapisu kopiował do procesu stron stan blokad SQLite, którego nikt już nie zwalniał,
  więc KAŻDY zapis z kafelka czekał 30 s i kończył się „database is locked” aż do następnego restartu. Ponawianie z 0.10.1 nie mogło pomóc.
- Teraz pod gunicornem piłka nie dotyka bazy przy wczytaniu; wczytanie historii i wątek odświeżania startują w procesie stron przy pierwszym
  zapytaniu (`bootstrap.ensure_background`, wzorzec z tenisa). Na PC (waitress, jeden proces) i w testach - bez zmian, od razu.
- Testy: `tests/test_v102.py` (proces główny nie otwiera bazy ani nie startuje wątku; proces po fork zapisuje typ).

## 0.10.1 - poprawka: kliknięcie kafelka „Brak połączenia - typ nie został zapisany”
- Przyczyna (logi Rendera): `database is locked`. Zapis prognoz do dziennika w tle liczył model mecz po meczu w otwartej transakcji, więc blokował bazę dłużej niż 30 s limitu. Teraz najpierw liczy, potem zapisuje jednym krótkim poleceniem.
- Zapis typu ponawia się przy chwilowo zajętej bazie; gdy mimo to się nie uda, serwer odpowiada czytelnym komunikatem (HTTP 503), a przeglądarka pokazuje błąd serwera zamiast mylącego „Brak połączenia”.
- Testy: blokada podczas liczenia dziennika, ponawianie, odpowiedź 503 w JSON.

## 0.10.0 - Moje typy: klikalne kafelki, kupony, zestawienie skuteczności (Rozdział 2)
- Mecze: kafelki z procentami (1/X/2, O2.5, BTTS, remisy HT/2H/„HT lub 2H”/„HT lub FT”/FT, Żółte O3.5, Rożne O9.5) są klikalne. Kliknięcie zapisuje typ (niebieska ramka i ✓), drugie go usuwa; zaznaczenie przetrwa odświeżenie strony. Kafelki „śr.” to średnie, nie typy.
- Nowa zakładka „Moje typy” (`/picks`): szkic kuponu z polem kursu → „Zatwierdź kupon” (na stałe: bez usuwania i zmiany kursów; AKO, gdy każdy typ ma kurs, inaczej „bez kursów”), lista kuponów, zestawienie skuteczności (trafione vs oczekiwane, wg rodzaju typu i przedziału szansy, zysk przy stawce 1 j., Brier, pasek ✓/✗), filtry 30/90 dni i liga, „Drukuj / PDF”.
- Typ zapamiętuje szansę modelu i odniesienie (rynek dla 1X2, średnia ligi dla reszty) z chwili kliknięcia, liczone po stronie serwera tą samą funkcją co Zestawienie. Typu nie da się dodać po meczu.
- Rozliczanie samo po wynikach (przy odświeżeniu danych i przy wejściu w zakładkę); rynki połówkowe/kartki/rożne czekają na dane ze źródła, ręczna poprawka pod „⋯”.
- Dwa typy z jednego meczu nie są niezależne: wtedy szansy łącznej nie liczymy (jak w Zestawieniu).
- Trwałość: `ledger/picks.csv` i `ledger/pick_coupons.csv` w gałęzi dziennika (osobno od tenisa, który pisze do `tennis/`).
- Poprawka: „Moje zakłady” nie rozliczały się same po wejściu w zakładkę (wyszukiwarka meczu dostawała argumenty w złej kolejności) - teraz się rozliczają.
- Nowe: `fbpred/picks.py`, `templates/picks.html`, `tests/test_v100.py` (11 testów).

## Dokumentacja Rozdziału 1 (bez zmian w kodzie, wersja nadal 0.9.5)
- Nowy katalog `docs/`: KONCEPCJA, ARCHITEKTURA, INSTRUKCJA, OPERACJE, ROZDZIAL-1-PODSUMOWANIE oraz indeks `docs/README.md`; link w głównym README.


## 0.9.5 - Liga Europy: odporność na limit zapytań
- Probe potwierdził, że kolejki TheSportsDB dają pełne dane EL (72 mecze z wynikami do 5.11, terminarz do stycznia, 126 meczów z godzinami po filtrach). Publiczny klucz jest jednak współdzielony i bywa limitowany - pobieranie zwraca teraz wynik częściowy zamiast błędu (flaga w Dane / komunikat przy history-init), przerwa między zapytaniami 3 s.

## 0.9.4 - Liga Europy: pobieranie kolejka po kolejce
- Wynik `sportsdb-probe` pokazał, że darmowe API ucina listę sezonu do 15 zdarzeń. Teraz zawsze pobieramy kolejki (r=1..14 + numery pucharowe) z przerwą 2,2 s (limit zapytań), a zdarzenia z innej ligi niż „Europa League” (np. Conference) są odrzucane. Probe pokazuje nazwę ligi i statystyki każdej kolejki.

## 0.9.3 - Liga Europy (EL) z TheSportsDB - wersja próbna
- Nowa liga `EL` (Liga Europy): wyniki i terminarz z darmowego API TheSportsDB (`fbpred/sportsdb.py`, router źródeł `fbpred/extsource.py`; Liga Mistrzów nadal z football-data.org). Faza ligowa od września, eliminacje i mecze po dogrywce/karnych pomijane.
- Ograniczenia: brak wyników do przerwy, kartek i rożnych (zakładki pokazują tylko rynki z goli), model uczy się tylko na meczach EL (mała próba na początku sezonu).
- Komenda `python -m fbpred sportsdb-probe` pokazuje, co faktycznie zwraca API. Opcjonalna zmienna `SPORTSDB_KEY` (domyślnie darmowy klucz publiczny).
- EL jest pomijana w testach zbiorczych (profile, fatigue) tak jak LM.

## 0.9.2 - godzina i status meczu, przycisk PDF na górze Zestawienia
- Mecze: godzina startu (czas lokalny, domyślnie Europe/Warsaw - zmienna FB_TZ) i status jak w tenisie: „za 45 min”, „▶ rozpoczęty”, „zakończony?”; mecze pogrupowane po dniach i posortowane wg godziny. Godzina także w Zestawieniu i w PDF.
- Źródła godzin: football-data.org (utcDate) i kolumna Time z fixtures.csv (czas brytyjski -> UTC). Nowa kolumna `kickoff` tylko w bazie SQLite (pliki history/*.csv bez zmian); starsze bazy migrują się same.
- Zestawienie: link „📄 Eksport PDF” na górze strony (jak w tenisie), widoczny gdy w zestawieniu są typy.

## 0.9.1 - eksport do PDF i link do tenisa
- Menu: przycisk „🎾 Tenis” (link do /tennis/).
- PDF (wszystkie ligi w jednym pliku, zielone/czerwone pola jak w aplikacji): `/export/recent.pdf?days=14` (Ostatnie), `/export/journal.pdf` (Dziennik), `/export/coupon.pdf` (Zestawienie z AKO). Przyciski w zakładkach Ostatnie, Dziennik i Zestawienie.
- Nowa zależność: reportlab; czcionki DejaVu w fbpred/fonts (polskie znaki).

## 0.9.0 - dziennik własnych zakładów i test H2H
- Nowa zakładka „Moje zakłady”: zapis zakładu (pojedynczy lub AKO) przyciskiem w Zestawieniu, automatyczne rozliczanie po wynikach meczów (także rynki remisów w połowach, kartki, rożne), ręczne rozliczenie/zwrot/usuwanie, zysk, ROI, trafność, wykres skumulowanego zysku oraz porównanie z tym, co obiecywał model. Zapis trwały w gałęzi ledger-data (ledger/bets.csv), jeśli ustawiono GITHUB_TOKEN/GITHUB_REPO.
- Nowa komenda `python -m fbpred h2h-test`: sprawdza na historii, czy H2H wnosi informację ponad kursy bukmachera (kubełki wg bilansu faworyta w H2H, test nachylenia, ROI faworyta/underdoga).

## 0.8.1 - „Ostatnie” w wersji wizualnej
- Ostatnie: pierścień trafności 1X2, kafelki log-loss, pasek formy modelu (✓/✗), wykres trafności rynków (słupek = ile razy zaszło, kreska = model, kropka = średnia ligi), tabela mecz po meczu w zielono-czerwonych polach z paskiem proporcji TAK/NIE nad kolumnami. Pełna tabela liczb zostaje pod spodem.
- Podpowiedzi: usunięto słowo „noga” (teraz „Typów w auto-kuponie” / „Najsłabszy typ na kuponie”).

## 0.8.0
- Mecze: kafelki z widoczną średnią ligi i różnicą (w nawiasie, pp), kolor tekstu zielony/czerwony wg odchylenia od średniej (próg `?hl=`).
- Mecze: kafelki dla żółtych kartek i rożnych (O3.5 / średnia, O9.5 / średnia).
- Mecze: piktogramy H2H (ostatnie 5 spotkań, wynik z perspektywy gospodarza, bilans), forma ogółem i u siebie/na wyjeździe, flaga ⚑ gdy faworyt rzadko wygrywa z tym rywalem.
- Nowy moduł `fbpred/h2h.py`, testy `tests/test_v80.py`.

## 0.7.4 - „Ostatnie”: kolumny dla remisu w 2. połowie i „HT lub 2H”

- Tabela „Ostatnie” pokazywała tylko „remis HT” i „HT lub FT”, więc mecz z remisem w 2. połowie (np. Genoa–Juventus 2–0,
  do przerwy 2–0) wyglądał na nietrafiony. Dodane kolumny: remis_2H, HT_lub_2H (rynek „remis w dowolnej połowie”) z wynikiem TAK/nie.
  Wyliczenia w kodzie były poprawne (Dziennik też), brakowało ich tylko w widoku. Podsumowanie pokazuje, ile razy zaszedł każdy
  z remisów w połowach i ile średnio przewidywał model.

## 0.7.3 - AKO w Zestawieniu liczy się na żywo

- Zestawienie: panel AKO - kursy, które wpisujesz, mnożą się na bieżąco (także gdy baza nie ma kursów, np. remisy w połowach);
  pokazuje też szansę wszystkich typów wg modelu, uczciwy kurs AKO z prognoz, wartość oczekiwaną oraz wygraną dla stawki
  (stawka zapamiętywana w przeglądarce). Przy typach z tego samego meczu szansa łączna nie jest liczona (brak niezależności).
- Podpowiedzi: „nóg” = jeden typ na kuponie; opis w podpowiedzi pola.

## 0.7.2 - avail-probe nie przerywa się przy błędzie API

- Na stronie Mecz błąd „Free plans do not have access to this season” jest wyjaśniony po polsku (darmowy plan nie obejmuje bieżącego sezonu).
- Każdy krok diagnostyki jest osobno: błąd (np. ograniczenie darmowego planu do części sezonów) jest wypisany w całości
  („BŁĄD w kroku …: …”), a raport idzie dalej. Mecze na najbliższe 7 dni pobierane zakresem dat zamiast parametru `next`.

## 0.7.1 - avail-probe: poprawka błędu i kursy na rynki połówkowe

- `avail-probe` wywracał się na wpisie rynku bez nazwy (`null` z API). Naprawione.
- Probe wypisuje teraz kursy na kluczowe rynki: First Half Winner (id 13, zawiera remis do przerwy), Second Half Winner (id 3),
  HT/FT Double (id 7), Double Chance 1H, BTTS 1H, DNB 1H - żeby sprawdzić, co zwraca konto, zanim zaczniemy zbierać historię kursów.

## 0.7.0 - Kontuzje, zawieszenia i składy (API-Football, opcjonalnie)

- Nowy moduł `fbpred/avail.py` + blok „Dostępność zawodników” na stronie Mecz (gdy podana data i ustawiony `API_KEY`).
  Informacyjnie: NIE zmienia prognozy, wspiera ręczną korektę xG.
- Oszczędność limitu: kontuzje = 1 zapytanie na ligę i dzień (cache 3 h, wspólne dla meczów), dopasowanie meczu = 1 zapytanie
  na ligę i dzień, składy = 1 zapytanie na mecz i tylko na kliknięcie. Dzienny limit własny `AVAIL_DAILY_CAP` (domyślnie 40).
- `python -m fbpred avail-probe --league I1`: sprawdza klucz i wypisuje, jakie rynki kursów (m.in. połówkowe) oraz kontuzje
  zwraca konto - do dalszej rozbudowy (zbieranie kursów na remisy w połowach).
- `ApiClient.cached()`; testy: `tests/test_v66.py` (na podstawionych odpowiedziach - API nie było testowane na żywo).

## 0.6.5 - Wyróżnienia na stronie Mecze

- Zielona ramka także przy BTTS i remisach (HT, 2H, HT lub 2H, HT lub FT, FT), gdy wartość jest co najmniej 8 pp powyżej
  ŚREDNIEJ LIGI (ostatnie 3 sezony) dla danego rynku - próg względem bazy, bo np. „HT lub 2H” zdarza się w ok. 64% meczów.
  Zmiana progu: `?hl=6`. Najechanie na pole pokazuje średnią ligi; pod listą jest legenda.

## 0.6.4 - Zestawienie, odznaczanie typów, pełna lista przy wielu rynkach

- **Zestawienie wisiało na „Ładowanie…”:** funkcje koszyka (`fbLoad`…) były w `base.html` pod treścią strony, więc skrypt Zestawienia
  kończył się błędem `ReferenceError`. Skrypt jest teraz w `<head>`. Test: `tests/test_v64.py`, sprawdzone w przeglądarce (Playwright).
- **Odznaczanie:** przycisk „＋” przełącza się na „✓” i kliknięcie usuwa typ z zestawienia; „Dodaj wszystkie” też działa w obie strony.
  Stan przycisków synchronizuje się po powrocie na stronę.
- **Podpowiedzi przy wielu rynkach** (np. Remisy + Gole + Kartki + Rożne): puste pola „Ile wyników” i „Typów z meczu” = tryb auto
  (wiele rynków: do 300 wyników i do 12 typów z meczu, przy jednym rynku jak dotąd 20 i 1). Nowe sortowanie „po meczu”.

## 0.6.3 - Testy niezależne od historii w repo

- `test_empty_db_then_loaded` padał na GitHubie (`200 != 503`): `create_app()` wczytuje `history/` od razu, a w repo są już prawdziwe
  dane, więc baza nie była pusta. Testy mają teraz własny, pusty katalog historii (`tests/__init__.py`). Zmiana tylko w testach.

## 0.6.2 - Naprawa workflow GitHub Actions (zapis do repo)

- `daily`, `weekly`, `init-history`: krok „Zapisz zmiany w repo” padał z `cannot pull with rebase: You have unstaged changes`
  (np. `ledger/REPORT.md` poza `git add`). Teraz: commit, potem `git pull --rebase --autostash` i `git push` z 3 próbami.
  (Poprawkę znalazł użytkownik: skutek - dziennik zaczął się zapisywać do repo.)

## 0.6.1 - Brak nadchodzących meczów mimo świeżego terminarza

- **Przyczyna:** `fixtures.csv` (football-data.co.uk) bywa nieaktualny - zawierał mecze tylko do 25.10. Zapasowe źródło
  (football-data.org) uruchamiało się wyłącznie przy *pustym* pliku, więc przy pliku „starym, ale niepustym" terminarz się nie uzupełniał.
- **Poprawka:** przy ustawionym `FOOTBALL_DATA_ORG_TOKEN` terminarz jest ZAWSZE uzupełniany o przyszłe mecze, których brakuje w bazie
  (bez duplikatów, mecze z fixtures.csv z kursami zostają nietknięte; nowe są bez kursów). Dane -> strona *Dane*: kroki `fixtures_csv`
  ("N meczów, w tym K od dziś - plik jest nieaktualny") i `football-data.org` ("dodano N nadchodzących...").
- **Ostatnie:** wyniki z CSV pojawiają się z opóźnieniem źródła; szybkie wyniki (`wyniki_szybkie`) działają tylko z tokenem.
- **Wiele procesów:** diagnostyka zapisywana do pliku (`diag.json`), odświeżanie pod blokadą plikową (jeden proces naraz).
- **Lista lig:** deduplikacja i czyszczenie kodów lig; strona *Dane* pokazuje kontrolę integralności bazy.
- Testy: `tests/test_v61.py`.
