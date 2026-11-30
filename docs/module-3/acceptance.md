# Odbiór modułu 3 — wariant 7

Stan 2026-11-30: T072–T073 wykonane, E14–E19 i podstawowy moduł 3 odebrane.
Lokalne kontrole oraz GitHub Actions Windows/Linux: PASS. Kryteria M3-AC-01–14: PASS.
Zakres podstawowy to M3-AC-01–14. Opcjonalne E20/M3-AC-15 pominięto decyzją użytkowniczki z 2026-11-30; nie stanowi zaległego zadania.

## Powtarzalna demonstracja

W katalogu projektu, po instalacji zależności:

```powershell
.venv\Scripts\python.exe scripts/demonstrate_audit.py
```

Linux: `.venv/bin/python scripts/demonstrate_audit.py`. Narzędzie zawsze tworzy
nowy `.runtime/module3-demo-<losowy>/` i wypisuje jego ścieżkę. Nie czyta `.env`,
nie przyjmuje ścieżki istniejącej bazy ani konfiguracji produkcyjnej. Nie dotyka
kont, polityki, bazy ani sum lokalnej aplikacji. Katalog laboratorium musi być
prywatny; na Windows ogranicz jego ACL do swojego konta/operatora. Na POSIX
narzędzie tworzy katalog z trybem 0700 i prywatne pliki konfiguracyjne 0600.

Przebieg tworzy pustą bazę przez bieżące migracje i jawnie inicjalizuje sumy.
57 jawnie syntetycznych znaczników zapewnia dwa dni UTC i ponad 50 wpisów;
nie są dowodem wykonania komendy odzyskania administratora. Następnie rzeczywiste
formularze Django, z egzekwowanym CSRF, wykonują pięć błędnych logowań i trzy
nieudane zmiany hasła. Nie dochodzi do zmiany hasła. Zastąpiony jest wyłącznie
transport dostawcy CAPTCHA: unikalne odpowiedzi laboratoryjne przechodzą przez
zwykły adapter i walidację aplikacji. To nie jest ponowny odbiór usługi Turnstile.
Nie są wysyłane żadne sygnały Canarytokens.

Narzędzie sprawdza filtrowanie po akcji/wyniku/celu, eksport trzech wpisów przez
POST/CSRF i zdrowy wynik pełnej weryfikacji. Następnie robi cztery spójne kopie
SQLite przez API backup, z odrębnymi kopiami katalogu sum i klucza. Wyłącznie
w nowych kopiach lokalny operator tymczasowo zdejmuje odpowiedni trigger SQL,
zmienia/usuwa dane i odtwarza tę samą definicję ochrony. Nie istnieje endpoint
edycji ani usunięcia dziennika. Powstają przypadki:

| Kopia | Kontrolowana ingerencja | Pierwszy i drugi wynik HTTP |
|---|---|---|
| healthy | Bez ingerencji | nienaruszony |
| changed | Zmiana etykiety jednego archiwalnego wpisu | tampered / tampered |
| deleted | Usunięcie jednego archiwalnego wpisu | tampered / tampered |
| day_deleted | Usunięcie wszystkich wpisów archiwalnego dnia UTC | tampered / tampered |
| missing_file | Usunięcie pliku sumy archiwalnego dnia | unconfirmed / tampered |

W przypadku brakującego pliku pierwszy stan oznacza brak punktu odniesienia;
drugi uwzględnia już własny, nieopieczętowany wpis diagnostyczny. Żaden nie jest
zielony. W każdej uszkodzonej kopii zaufane pliki pozostają bajtowo niezmienione,
zwykłe dopisanie jest odrzucone, a lista dziennika odpowiada ogólnym HTTP 503.
Kontrola obejmuje całą historię, także poza filtrem.

Prywatne artefakty w nowym katalogu: `results.json`, `filtered.csv`, pięć baz
i katalogów sum oraz pliki uwierzytelnienia demonstracji. Nie publikuj katalogu,
`.session.json`, `.django-secret`, `.recovery-key` ani plików `connection-*.json`.
Sesja QA ma 60 minut bezczynności wyłącznie w laboratorium; polityka aplikacji
pozostaje bez zmian. Aby powtórzyć demonstrację z nowymi sesjami, wykonaj komendę
ponownie, zamiast naprawiać starą uszkodzoną kopię.

## Odbiór w przeglądarce

Podstaw otrzymaną ścieżkę nowego katalogu, np.:

```powershell
.venv\Scripts\python.exe scripts/demonstrate_audit.py --serve .runtime/module3-demo-PRZYKLAD --case healthy --port 8030
```

Otwórz lokalnie `url` z pliku `connection-healthy.json` w tym katalogu. To
jednorazowy adres ustanawiający sesję syntetycznego ADMIN; nie umieszczaj go
w dowodach ani wiadomościach. Serwer nasłuchuje wyłącznie na `127.0.0.1`.
W „Alertach” widać reguły 5/300 i 3/600. W „Dzienniku” wybierz „Zmiana hasła”,
„Błąd” i konto docelowe `qa-pracownik`, zastosuj filtr i pobierz CSV. Następnie
sprawdź integralność; sprawdzana jest całość, a nie trzy wyniki listy.

Zatrzymaj serwer Ctrl+C. Uruchom tę samą komendę z `--case changed`, `deleted`
lub `day_deleted` i otwórz nowy adres z właściwego pliku `connection-CASE.json`.
Na pulpicie wybierz kontrolę integralności, następnie ponów ją. Czerwony wynik
pozostaje, mimo dopisania nowego wyniku kontroli. `missing_file` daje kolejną
niepotwierdzoną/uszkodzoną kopię zgodnie z tabelą. Serwer nie umożliwia wykonania
ingerencji; jest ona zakończona przed jego uruchomieniem.

Dowody bieżącego odbioru:

- [Wyniki wszystkich kopii](evidence/e19-demonstration.json), tylko syntetyczne ID,
  progi, statusy i digest CSV; bez kluczy/cookies/odpowiedzi dostawcy.
- [Oba komunikaty ADMIN](evidence/e19-alerts.jpg).
- [Filtr i trzy wpisy](evidence/e19-filtered.jpg), ID 67, 68, 69.
- [Rzeczywiście pobrany CSV](evidence/e19-csv.json): te same trzy ID i identyczne
  bajty jak eksport HTTP; nie dodajemy surowego eksportu do repozytorium.
- [Zdrowy dziennik](evidence/e19-intact.jpg), pełny snapshot do ID 78.
- [Zmiana i ponowna kontrola](evidence/e19-changed.jpg),
  [usunięcie wpisu](evidence/e19-deleted.jpg),
  [usunięcie całego dnia](evidence/e19-day-deleted.jpg): dzień 2026-11-28.

## Macierz kryteriów

Wskazane zestawy zostały ponownie wykonane w pełnej regresji bieżącego kodu
na Windows i Linux oraz w GitHub Actions. M3-AC-01–14 mają PASS; wyniki
obu rzeczywistych jobów i liczniki z logów zapisano poniżej.

| Kryterium | Dowód zachowania | Stan końcowy |
|---|---|---|
| M3-AC-01 | `tests/audit/test_models.py`: pusta instalacja i migracja zachowująca konta, politykę, incydenty, kolejkę, pułapki i dokumenty; jawny journal_started | PASS |
| M3-AC-02 | `events.md`; test_authentication, test_passwords, test_administration, test_access | PASS |
| M3-AC-03 | test_recorder, test_journal_regression, test_export: allowlista, sekrety, CR/LF, HTML i CSV | PASS |
| M3-AC-04 | test_configuration, test_models, test_recorder, test_alert_views: SQL/ORM, retencja i brak wyłączenia | PASS |
| M3-AC-05 | test_recorder i integracje: rollback, awaria audytu i bezwarunkowe odebranie sesji | PASS |
| M3-AC-06 | test_journal, test_journal_regression; odbiór E16 i bieżący filtr E19 | PASS |
| M3-AC-07 | test_export: snapshot, granica 10 000/10 001, CSRF/rola; pobrany CSV E19 | PASS |
| M3-AC-08 | test_integrity_format: literalne wektory, wszystkie pola i UTC; test_verification i kopie E19 | PASS |
| M3-AC-09 | test_checkpoints, test_verification: awarie/pending/replay; kopie E19 i zachowane sumy | PASS |
| M3-AC-10 | test_journal, test_export, test_verification; kolejne wyniki E19 nie ukrywają błędu | PASS |
| M3-AC-11 | test_login_detection: 4/5/6, otwarta granica 300 s, różne progi blokady, normalizacja, sukces i rearm | PASS |
| M3-AC-12 | test_password_detection: 2/3/4, otwarta granica 600 s, cztery konteksty i odrębne osoby | PASS |
| M3-AC-13 | test_login_detection, test_password_detection: dwa procesy; test_alert_views i rzeczywiste alerty E18/E19 | PASS |
| M3-AC-14 | test_demonstrate_audit, dowody E19 i instrukcje; lokalna instalacja/regresja i oba joby GitHub Actions PASS | PASS |
| M3-AC-15 | Opcjonalny uwierzytelniony webhook i rzeczywisty odbiór T074–T075 | Pominięte decyzją użytkowniczki, poza zakresem |

## Utrzymanie i granice ochrony

[Konfiguracja i retencja](setup.md), [kanonizacja, pending/recovery, uprawnienia
i spójne kopie](integrity.md), [detekcja i granice okien](detection.md) oraz
[filtry i bezpieczny CSV](journal.md) są instrukcjami operatora. Kopia obejmuje
bazę, cały katalog sum, inwentarz i prywatny klucz recovery, pod wspólną blokadą
i bez aktywnych zapisów. Nie resetuj sum po rozbieżności; recovery zatwierdza
wyłącznie dokładny, uwierzytelniony pending. Ogranicz oddzielnie dostęp do obu
zasobów i przechowuj kopie poza kontem procesu.

SHA-256 wykrywa zmianę względem chronionego punktu odniesienia; nie udowadnia
autentyczności wobec właściciela kontrolującego jednocześnie bazę, sumy i klucz.
Nie jest to zewnętrzny podpis ani magazyn WORM. Dziennik nie jest czyszczony
przez retencję modułu 2. Kontrole pełnej historii i aktualizacja checkpointów
mają koszt rosnący z historią, a zapisy SQLite są serializowane. Monitoruj
rozmiar, czas operacji i wolne miejsce; obecne rozwiązanie służy lokalnemu
projektowi edukacyjnemu, bez obietnicy skalowania do dużego ruchu.

## Końcowa regresja lokalna T073

Kod wykonawczy i testy pochodzą z commita `b6a669323ffda7cc996387103d2ae00204389b4c`.
Późniejsze zmiany T073 dotyczą wyłącznie technicznej dokumentacji i wyników.
[Zestawienie maszynowe](evidence/e19-regression.json) podaje wersje, digest
uv.lock, liczniki oraz hashe prywatnych plików JUnit; nie publikujemy samych
baz, plików sesji ani surowych logów testowych.

| Kontrola | Windows 11 | Linux / Debian bookworm, Docker Desktop WSL2 |
|---|---|---|
| Python 3.13.17, uv 0.13.5, zależności uv.lock | PASS | PASS, świeże środowisko |
| pytest 9.1.1 | 838 PASS, 325,48 s | 838 PASS, 343,80 s |
| Błędy / pominięcia | 0 / 0 | 0 / 0 |
| JavaScript / Node 24 | 8 PASS, 24.11.0 | 8 PASS (4 + 4), 24.22.3 |
| Ruff 0.17.1 i format 199 plików | PASS | PASS |
| Django 5.2.18 check | PASS | PASS |
| makemigrations --check --dry-run --noinput | Brak zmian | Brak zmian |
| GitHub Actions | PASS, 838 Python + 8 JS | PASS, 838 Python + 8 JS |

Zakres odpowiada poleceniom z `.github/workflows/ci.yml`. Linux otrzymał tylko
archiwum śledzonych plików powyższego commita, bez .env, istniejącej .venv,
lokalnych baz i niezatwierdzonych zmian. Windows używał bieżącego kodu,
a `uv sync --locked --dev` potwierdził środowisko. Na Linux oba zestawy JS
zweryfikowano osobnymi wywołaniami `node --test`, po cztery testy.

Nowa instalacja jest sprawdzona przez `test_fresh_database_can_migrate_with_system_checks_enabled`
i pełną demonstrację CLI. `test_audit_migrations_preserve_previous_modules`
ma osobne przypadki pustej i istniejącej syntetycznej bazy; porównuje konta,
politykę, incydenty, kolejkę Canarytokens, tożsamość pułapki i dokumenty przed/po.
`test_retention_leaves_alerts_state_history_and_digests` oraz wcześniejsze
przypadki retencji potwierdzają zachowanie historii i sum. Testy checkpointów
obejmują rollback, nagłe zakończenie procesu, publikację i odtworzenie;
detektory sprawdzają dwóch piszących procesów, granice 300/600 s, rearm,
sukces i północ UTC. Pełny przebieg obejmuje również wcześniejsze hasła,
sesje, uprawnienia, CAPTCHA i adapter Canarytokens, bez wysyłania alertów
zewnętrznych. Rzeczywisty odbiór dostawców pozostaje dowodem z modułu 2,
a opcjonalny webhook modułu 3 nie jest wdrożony.

## Odbiór GitHub Actions — zamknięcie T073

[Przebieg 46488394554](https://github.com/xLivv7/Cybersecurity/actions/runs/46488394554),
gałąź `e19-acceptance`, SHA `b6a669323ffda7cc996387103d2ae00204389b4c`:

| Job | Wynik z logu | Wynik całego joba |
|---|---|---|
| [Ubuntu](https://github.com/xLivv7/Cybersecurity/actions/runs/46488394554/job/142094022688) | 838 Python PASS w 154,72 s, 8 JavaScript PASS | success |
| [Windows](https://github.com/xLivv7/Cybersecurity/actions/runs/46488394554/job/142094023171) | 838 Python PASS w 327,71 s, 8 JavaScript PASS | success |

Oba joby przeszły również instalację uv.lock, Ruff, formatowanie, Django check
oraz zgodność migracji. [Dowód maszynowy](evidence/e19-ci.json) obejmuje ID/URL,
SHA, wyniki poszczególnych kontroli i digest logów; surowe logi pozostają poza Git.
Kod aplikacji, testy, zależności i workflow nie zmieniły się po tym przebiegu;
commit T073 zapisuje wyłącznie dowody i aktualizację dokumentacji. T073, E19
oraz M3-AC-01–14 są zamknięte. Opcjonalne E20/T074–T075 i M3-AC-15 pominięto decyzją użytkowniczki; nie zostały wykonane i nie są planem dalszych prac.
