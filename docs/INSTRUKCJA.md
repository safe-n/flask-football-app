# Instrukcja użytkownika – football-predictor

Aplikacja: `https://flask-football-app.onrender.com` (Render) lub kopia lokalna `http://localhost:5000` / przez Tailscale z telefonu.
Menu (telefon: pasek na dole, rzadsze zakładki pod „Więcej”; komputer: po lewej): **Mecze · Mecz · Podpowiedzi · Zestawienie · Remisy · Statystyki · Tabela · Siła · Ostatnie · Dziennik · Moje zakłady · Moje typy · Dane · 🎾 Tenis**.
Wybór ligi – okrągłe flagi u góry (z liczbą meczów albo LIVE), przesuwane w bok na telefonie. „Wszystkie ligi” na stronie Mecze pokazuje ligi jedna pod drugą, pod paskami, które można zwinąć. Po uśpieniu serwera (Render Free) pierwsze wejście trwa ok. minuty („Ładowanie danych").

## 1. Mecze (strona główna)

Dla każdego nadchodzącego meczu – karta z:
- **Godziną i statusem:** „pt 06.11 20:45", plakietka „za 45 min" / „▶ rozpoczęty" / „zakończony?"; mecze pogrupowane po dniach.
- **Paskiem 1X2** (brzoskwiniowy – gospodarz, szary – remis, niebieski – gość) i **kafelkami**: O2.5, BTTS, remis HT, remis 2H, „HT lub 2H",
  „HT lub FT", remis FT, żółte (O3.5 i średnia), rożne (O9.5 i średnia).
- Każdy kafelek pokazuje **wartość modelu**, pod nią **średnią ligi** i różnicę w nawiasie, np. `liga 49% (+3)`.
  **Kolor tekstu:** zielony = powyżej średniej ligi, czerwony = poniżej; **ramka** = wyraźne odchylenie (próg domyślnie 8 pp, zmienisz `?hl=…`).
- **H2H:** do 5 ostatnich spotkań (najnowsze z lewej, wynik z perspektywy gospodarza, tooltip z prawdziwym meczem) + bilans „xW yR zP".
  **Forma:** kółka W/R/P gospodarza (ogółem i u siebie) oraz gościa (ogółem i na wyjeździe).
- **⚑ H2H:** ostrzeżenie, gdy faworyt (≥45%) wygrał ≤20% z ≥3 ostatnich spotkań z tym rywalem. To sygnał do oceny, nie przewaga – model się nie zmienia.
- **Przyciski „+ typ (kurs, przewaga)"** dodają typ do Zestawienia (ponowne kliknięcie odznacza).

Liczby w kafelkach to **prognozy modelu**, nie pewniaki. Przewaga > 15% nad kursem to zwykle błąd modelu, nie okazja.

## 2. Podpowiedzi

Automatyczne wybieranie typów z całej listy meczów:
- wybierasz rynek(ki), przedział prawdopodobieństwa, liczbę dni; pola „Ile wyników" i „Typów z meczu" puste = auto;
- przy wielu rynkach naraz pojawiają się **wszystkie sensowne mecze** (sortowanie „po meczu");
- „Typów w auto-kuponie" = ile typów z różnych meczów ma mieć kupon; wynik zawiera „Najsłabszy typ na kuponie";
- każdy typ można dodać do Zestawienia (i odznaczyć).

## 3. Zestawienie (kupon)

- Twoje typy z kursami, które wpisujesz ręcznie; **AKO liczy się na żywo**: liczba typów, szansa wszystkich wg modelu (iloczyn), uczciwy kurs, kurs AKO, wartość oczekiwana (EV), stawka → wygrana.
  Typy z tego samego meczu nie są niezależne – wtedy szansy łącznej nie liczymy.
- **📄 Eksport PDF** (link na górze) – typy z kursami, godzinami i podsumowaniem AKO.
- **Zapisz w dzienniku zakładów** – zapisuje zakład (pojedynczy lub AKO) w „Moich zakładach".
- Opcjonalnie **analiza AI** (wymaga klucza i kodu dostępu; płatna za użycie, z dziennym limitem).
- Koszyk pamięta przeglądarka (`localStorage`) – na telefonie i komputerze osobno.

## 4. Ostatnie (retrospektywa)

Pokazuje, jak model poradziłby sobie z meczami z ostatnich 7/14/30 dni, **ucząc się tylko na meczach sprzed każdej kolejki**.
To podgląd, nie dziennik na żywo. Elementy: pierścień trafności 1X2, pasek formy modelu (✓/✗), **wykres trafności rynków**
(słupek = jak często zaszło, biała kreska = model, kropka = średnia ligi), tabela mecz po meczu w polach **zielonych (zaszło ✓) i czerwonych (nie ✗)**
z paskiem proporcji tak/nie nad kolumnami. **📄 PDF (wszystkie ligi)** – jeden plik ze wszystkimi ligami.
Przy 20 meczach różnice 5–10 pp to szum – patrz okno 30 dni.

## 5. Dziennik

Jedyny test „na żywo": prognozy zapisane przed meczem i rozliczone po wyniku (log-loss modelu vs średnia ligi vs rynek, Brier, kalibracja,
symulacja typów z przewagą ≥ 3%). **📄 PDF dziennika (wszystkie ligi)**. Zapis trwały wymaga `GITHUB_TOKEN` i `GITHUB_REPO` na Renderze.

## 6. Moje zakłady

Notatnik własnych zakładów: pojedyncze i AKO, kurs, stawka, szansa wg modelu. **Rozliczają się same** po wynikach (obsługuje 1X2, podwójną szansę,
gole, BTTS, remisy w połowach, kartki, rożne; AKO przegrywa od razu, gdy jeden typ nie wejdzie). Ręcznie: Wygrany / Przegrany / Zwrot / W grze / Usuń.
Statystyki: zysk, ROI, trafność, średni kurs, wykres skumulowanego zysku oraz **„Czy model miał rację?"** (średnia szansa wg modelu vs faktyczna trafność, zysk
oczekiwany vs rzeczywisty, kurs „na zero"). Przy kilkudziesięciu zakładach to głównie szum – sensowny obraz po kilkuset.

## 6a. Moje typy (od 0.10.0)

Dziennik **trafności bez stawek** (pieniądze prowadzisz w „Moich zakładach”).
1. **Mecze:** kliknij kafelek z procentem (1/X/2, O2.5, BTTS, remisy, Żółte O3.5, Rożne O9.5) - robi się brzoskwiniowy i dostaje ✓. Drugie kliknięcie usuwa typ.
2. **Moje typy → Szkic kuponu:** typy kliknięte od ostatniego zatwierdzenia, przy każdym szansa modelu, odniesienie (rynek dla 1X2, średnia ligi dla reszty) i pole kursu (opcjonalne).
   Pod spodem szansa wszystkich typów naraz i kurs AKO, gdy każdy typ ma kurs. Dwa typy z jednego meczu nie są niezależne - wtedy szansy łącznej nie liczymy.
3. **✅ Zatwierdź kupon** zamyka szkic **na stałe** (nie usuniesz typu; kurs uzupełnisz do rozliczenia meczu); kolejne kliknięcia tworzą nowy szkic.
4. Po meczu typy rozliczają się same: **zielony ✓ = wszedł, czerwony ✗ = nie wszedł**. Remisy w połowach, kartki i rożne czekają, aż źródło poda te dane
   (w Lidze Europy ich nie ma - popraw ręcznie pod „⋯”). Mecz odwołany: „⋯” → zwrot.
5. **Zestawienie:** trafione vs oczekiwane (średnia z klikniętych procentów), osobno wg rodzaju typu (faworyt / underdog / remis / over / BTTS / połowy / kartki / rożne)
   i wg przedziału szansy; zysk przy stawce 1 j. tylko dla typów z kursem; Brier; pasek ✓/✗. **🖨 Drukuj / PDF** - wydruk z przeglądarki.
Do ok. 100 typów różnice ±10 pp to zwykle przypadek. Typy z PC i z Rendera są osobne (jak zakłady).
**Kursy w zatwierdzonym kuponie (od 0.10.5):** „✏️ Uzupełnij kursy” pod kuponem - wpisz kursy od bukmachera i „💾 Zapisz kursy”.
Działa do rozliczenia typu; potem kurs jest zablokowany.
**Kupon z Zestawienia (od 0.10.7):** w Zestawieniu „📝 Zapisz jako kupon w Moich typach” - od razu zatwierdzony kupon z kursami z Zestawienia.
**LIVE (od 0.10.16; od 0.10.17 jedna lista mocnych meczów ze wszystkich lig):** „🔴 LIVE” w menu - mecze przy 0:0 w 1. połowie i uczciwy kurs na over 0.5 do przerwy w tej minucie. Ustaw próg szansy
i kurs, na który czekasz, włącz dźwięk i zostaw stronę otwartą. Graj tylko, gdy bukmacher daje co najmniej „graj od”.
**Dziennik LIVE i Telegram (od 0.10.19):** `/live/dziennik` - każdy sygnał z wynikiem do przerwy; wpisuj kurs, który był u bukmachera.
Telegram: w Render → Environment ustaw `TELEGRAM_BOT_TOKEN` i `TELEGRAM_CHAT_ID`, potem „Wyślij próbną wiadomość”.
**Siła rynków w lidze (od 0.10.15):** na stronie Mecze ⭐ przy kafelku = rynek, na którym w tej lidze pewne typy (≥ 65%) wchodziły
najczęściej (≥ 70%); ▽ = słaby rynek (≤ 62%). Tabelka „⭐ Rynki w tej lidze” u góry strony. To trafność, nie zysk.
**Doradca kuponu (od 0.10.14):** „🧭 Doradca kuponu” pod szkicem i kuponem w grze - ile typów średnio wejdzie, jak rzadko wchodzi całość,
które typy najbardziej ją obniżają, podział na mniejsze kupony i Twoja skuteczność w danym rodzaju typów.
**Wydruk kuponu (od 0.10.4):** „🖨 Drukuj” przy szkicu lub przy kuponie otwiera kartkę z typami i procentami; w telefonie wybierz
„Zapisz jako PDF”, by mieć plik.
**Pomarańczowa ramka (od 0.10.3)** = odwrócony Over: gdy O2.5, Żółte O3.5 lub Rożne O9.5 wypada wyraźnie poniżej średniej ligi (czerwona ramka)
i poniżej 50%, kafelek pokazuje Under (np. Żółte U3.5 71% zamiast O3.5 29%), a kliknięcie zapisuje Under.

## 7. Pozostałe zakładki

- **Mecz** – szczegóły jednego meczu (rynki, dokładne wyniki, sędzia, ew. kontuzje).
- **Remisy** – ranking meczów pod rynki remisowe (HT, 2H, HT lub FT…).
- **Statystyki / Siła / Tabela** – sędziowie i drużyny (kartki, rożne), siła drużyn, symulacja tabeli (Monte Carlo).
- **Dane** – diagnostyka: źródła, liczba meczów, integralność bazy, trwałość dziennika, wynik ostatniego odświeżania.
- **🎾 Tenis** – link do aplikacji tenisowej (`/tennis/`).

## 8. Typowy dzień pracy

1. Otwórz **Mecze** – przejrzyj kafelki/H2H, odfiltruj mecze godne uwagi (zielone ramki, ⚑).
2. **Podpowiedzi** → dodaj kilka typów do **Zestawienia**, wpisz kursy bukmachera; sprawdź AKO, EV i najsłabszy typ.
3. Jeśli stawiasz – **Zapisz w dzienniku zakładów**.
4. Po meczach: **Moje zakłady** rozliczają się same; zerknij na **Ostatnie** i **Dziennik** (kalibracja, rynek vs model).
5. Raz w tygodniu: PDF dziennika/ostatnich do archiwum.

## 9. Jak czytać wyniki (uczciwie)

- Kursy zamknięcia to bardzo dobry predyktor – model ≈ rynek to normalne. Pytanie nr 1: *czy jestem skalibrowany?*, dopiero potem *czy zarabiam?*.
- Małe próby (20–50 meczów/zakładów) nie dowodzą niczego. Decyzje o „przewadze" dopiero przy setkach rozliczeń.
- Rynki remisów w połowach, kartek i rożnych nie mają historycznych kursów – oceniasz je względem średniej ligi i własnej skuteczności.
- H2H i forma to pomoc wzrokowa; `python -m fbpred h2h-test` pokazuje, czy H2H wnosi coś ponad kursy.
