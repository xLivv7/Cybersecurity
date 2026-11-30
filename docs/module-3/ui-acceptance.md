# Odbiór przeglądarki i eksportu — E16

2026-11-30, T063–T065, wariant 7. Wynik lokalny: PASS dla listy, filtrów i eksportu. Dzienne sumy oraz reguły detekcji pozostają w E17–E18.

## Warunki kontroli

Uruchomiono odrębny lokalny proces Django/WSGI, osobną syntetyczną bazę SQLite i osobne nazwy cookies QA. Istniejąca baza oraz konta użytkowniczki pozostały bez zmian. Sesja ADMIN została utworzona przez normalny przepływ logowania Django z kontrolowanym transportem Siteverify; jednorazowy adres loopback przeniósł tę sesję do przeglądarki. Nie dodano takiego endpointu do aplikacji. To kontrola interfejsu audytu, nie nowy odbiór rzeczywistego widgetu lub dostawcy CAPTCHA.

Wyłącznie polityka QA miała 60 minut bezczynności. Nie zmieniono domyślnych 15 minut aplikacji. Użyto loginów ADMIN, qa-pracownik i qa-redaktor, zarezerwowanego adresu 192.0.2.10 oraz loopback. Nie wysyłano alertów. Prywatna baza, konfiguracja, podpisane zakresy, sesje i pobrany plik nie są wersjonowane.

## Wyniki rzeczywistych interakcji

| Kontrola | Wynik |
|---|---|
| Paginacja | Snapshot #67: 50 wpisów na pierwszej i 17 na drugiej stronie; przejście zachowuje zakres |
| Wszystkie filtry razem | Wykonawca ADMIN/1, cel qa-pracownik/2, 2026-11-30 do 2026-11-30 UTC, zmiana roli, sukces: dokładnie ID 56, 59, 62, 65 |
| Pobranie CSV przyciskiem | Przeglądarka pobrała audit-69.csv; UTF-8/BOM, 16 kolumn, 4 rekordy i te same cztery ID |
| Audyt pobrania | Wpis #71 ma snapshot_id 69, count 4 i wszystkie sześć znormalizowanych filtrów; sam pozostaje poza CSV |
| Pusty wynik | Typ „Alert bezpieczeństwa” z pozostałymi filtrami pokazuje 0 i jasny komunikat o braku wpisów |
| Wadliwa data | Koniec 2026-11-29 przy początku 2026-11-30: komunikat pola, aria-invalid i brak przycisku eksportu |
| Klawiatura | Tab: wykonawca → cel → data początkowa; Enter stosuje filtry; Enter rozwija szczegóły wpisu |
| Szczegóły | Dla #56 widoczne tylko dozwolone previous_role/new_role |
| Desktop | Widok 1280×900 sprawdzony wizualnie, komplet filtrów i cztery rekordy |
| Telefon | Widok 390×844 sprawdzony wizualnie; dokument szerokości 375 px, tabela 980 px we własnym regionie 341 px; strzałka w prawo przewija tabelę, bez przewijania całej strony |

[Wynik pomiarów i SHA-256 pobranego pliku](evidence/e16-browser-checks.json). Skrót identyfikuje wyłącznie syntetyczny plik testowy; nie jest implementacją dziennych sum audytu.

![Dziennik z połączonymi filtrami na komputerze](evidence/e16-browser-desktop.jpg)

![Dziennik na telefonie](evidence/e16-browser-mobile.jpg)

## Regresja i powtórzenie kontroli

`tests/audit/test_journal.py`, `test_export.py` i `test_journal_regression.py`: 64 PASS. Testy pokrywają inne role, wszystkie ograniczone konteksty ADMIN, bezpośrednie URL, odrzucony CSRF, nieaktualną wersję konta, wygasły/podmieniony zakres, połączone filtry i północ UTC, puste wyniki, stabilną paginację, 10 000/10 001 rekordów, awarię zapisu/odczytu, escaping HTML, formuły ASCII/Unicode, CR/LF i odrzucenie metadanych spoza schematu. Sprawdzają treść odpowiedzi, brak wydania pliku i skutki w dzienniku.

Pełny pytest: 701 PASS w 117,74 s; JavaScript: 8 PASS. Ruff, formatowanie 172 plików, Django check i makemigrations --check --dry-run PASS. Brak nowych migracji i zależności. Zdalnego CI ani push nie uruchamiano.

Do ponowienia automatycznej kontroli użyj środowiska testowego i poleceń:

```powershell
.venv\Scripts\python.exe -m pytest tests/audit/test_journal.py tests/audit/test_export.py tests/audit/test_journal_regression.py -q
.venv\Scripts\python.exe -m pytest -q
```

Kontrolę wizualną powtórz na osobnej bazie po migracjach: przygotuj co najmniej 51 syntetycznych zdarzeń przez recorder, zaloguj pełną sesję ADMIN, otwórz „Dziennik”, przejdź strony, połącz wszystkie filtry i pobierz CSV. Porównaj ID pliku z oczekiwanym zbiorem, sprawdź pusty wynik oraz odwrócone daty, następnie przejdź formularz klawiaturą i obejrzyj widoki 1280 oraz 390 px. [Instrukcja funkcji](journal.md) opisuje zakres i format. Konkretne ID powyżej odnoszą się wyłącznie do wykonanej syntetycznej demonstracji.


## Odbiór E17/T068 — 2026-11-30

Osobny proces QA, syntetyczna SQLite, prywatny katalog sum w runtime, odrębne cookies i kontrolowany transport Siteverify. Wyłącznie QA ma 60 minut bezczynności. Do tej bazy jawnie zainicjalizowano punkt odniesienia; nie dodano endpointu bootstrapu ani ingerencji do projektu.

Dwie kontrole przyciskiem pokazały „Dziennik nienaruszony” dla snapshotów 68 i 69; własny wynik poprzedniej kontroli jest prawidłowo objęty kolejnymi sumami. Po zachowaniu kopii zmieniono przez lokalnego operatora jeden syntetyczny wpis i odtworzono triggery. Kontrole 70 i 71 pokazały „Wykryto ingerencję” z dniem 2026-11-30, także po Enter i na telefonie 390×844. Nie zmieniły zaufanych sum. Następnie odtworzono znaną syntetyczną kopię i usunięto jej inwentarz: interfejs pokazał stan niepotwierdzony i zapis systemowego wyniku. Rzeczywistej bazy nie używano do ingerencji.

Dowody: [pomiary](evidence/e17-browser-checks.json), [stan zdrowy](evidence/e17-intact.jpg), [ingerencja](evidence/e17-tampered.jpg), [brak inwentarza](evidence/e17-unconfirmed.jpg), [telefon](evidence/e17-mobile.jpg). Nie stanowią nowego odbioru dostawcy CAPTCHA ani zamknięcia E19. Warunki i polecenia operatora opisuje [instrukcja integralności](integrity.md).

Po dodaniu uwierzytelnienia recovery wykonano nową izolowaną sesję QA na bieżącym kodzie. Dwie kontrole ponownie dały stan nienaruszony dla snapshotów 68/69; zrzut stanu zdrowego został odświeżony. Prywatny klucz nie jest widoczny w interfejsie ani dowodach.


## Odbiór E18/T071 — 2026-11-30

Uruchomiono odrębną syntetyczną bazę, prywatny katalog sum/klucz i osobne cookies e18_qa. Pięć rzeczywistych POST logowania z nieprawidłowym hasłem konta qa-cel-logowania dało blokadę oraz alert 5/300. Druga osoba, qa-pracownik, zalogowała się prawidłowo, a trzy POST zmiany z błędnym poprzednim hasłem dały alert 3/600. Hasło nie zostało zmienione. Transport Siteverify był kontrolowaną fixture; rzeczywisty adapter, formularze, CSRF, sesje, limity, recorder i checkpointy działały normalnie. Nie deklarujemy nowego odbioru dostawcy CAPTCHA. Rzeczywistej bazy użytkowniczki nie używano do wywoływania alertów.

Przeglądarka pokazała oba komunikaty na pulpicie i liście: źródła #6/#12 oraz wpisy alertów #7/#13. Link źródła #12 otworzył dokładnie jeden password_change/failure/old_secret_invalid, a #13 dokładnie jeden wpis alarmu. Pobrano przyciskiem CSV zawierający tylko ID 12; skrót i wynik porównania są w JSON. Ponowne wejście i Enter na „Wczytaj najnowsze alerty” zachowały liczbę 2. Telefon 390×844 sprawdzono wizualnie oraz pomiarem szerokości. Ostatnia kontrola całej historii obejmującej źródła, alerty, odczyty i eksport pokazała intact dla snapshotu #23, po czym prawidłowo dopisała własny wynik.

Wyłącznie QA ma 60 minut bezczynności; ustawienia aplikacji nie zostały zmienione. Nie wysyłano zewnętrznych alertów ani nie uruchamiano Canarytokens. Prywatne cookies, tokeny, klucz, baza i CSV pozostają poza Git. Dowody: [pomiary i pobranie](evidence/e18-browser-checks.json), [pulpit](evidence/e18-dashboard.jpg), [lista](evidence/e18-alerts-desktop.jpg), [telefon](evidence/e18-alerts-mobile.jpg), [sumy](evidence/e18-integrity.jpg). Testy automatyczne potwierdzają również brak dostępu innych ról i ograniczonych kontekstów, dwa procesy, restart, paginację i zachowanie modeli/sum przy retencji. E19 pozostaje osobnym końcowym odbiorem.
