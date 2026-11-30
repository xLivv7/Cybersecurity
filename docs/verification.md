# Wyniki weryfikacji projektu

## T001 Środowisko i zależności

Data: 2026-10-22  
Wynik: zakończone pomyślnie

### Zakres wykonanych zmian

- `pyproject.toml`: projekt aplikacji bez instalowania go jako pakietu, Python z serii 3.13, Django 5.2 z dodatkiem Argon2, `python-dotenv` i grupa `dev`.
- `.python-version`: Python 3.13.17.
- `uv.lock`: dokładne wersje i hashe dystrybucji zależności.
- `README.md`: odtworzenie środowiska i korzystanie z lokalnego uv na Windows.

`uv` 0.13.5 i zarządzany Python zostały zainstalowane lokalnie w `.tools`, a zależności w `.venv`. Nie zmieniano systemowego PATH ani rejestru. Katalogi narzędzi i cache nie są przeznaczone do wersjonowania.

### Zainstalowane główne narzędzia

| Narzędzie | Wersja |
|---|---|
| Python | 3.13.17 |
| uv | 0.13.5 |
| Django | 5.2.18 |
| argon2-cffi | 25.1.0 |
| python-dotenv | 1.2.4 |
| pytest | 9.1.1 |
| pytest-django | 4.14.0 |
| Ruff | 0.17.1 |

### Przeprowadzone kontrole

| Kontrola | Wynik |
|---|---|
| `uv lock --check --offline` | Plik blokady zgodny z deklaracją zależności |
| `uv pip check` na `.venv` | Wszystkie 17 zainstalowanych pakietów jest zgodnych |
| Uruchomienie Pythona, Django, pytest i Ruff | Polecenia wersji kończą się sukcesem |
| Import metadanych pytest-django i python-dotenv | Pakiety dostępne we właściwych wersjach |
| Hasher Django Argon2 | Utworzenie hasha Argon2id i weryfikacja przykładowego tekstu zakończone sukcesem |
| Drugie środowisko z `uv sync --locked --offline --link-mode copy` | Odtworzone bez sieci z lokalnego cache |
| Porównanie obu środowisk | Wersja Pythona i pełna lista wersji pakietów identyczne |
| Hash pliku `uv.lock` przed i po odtworzeniu | Niezmieniony |
| `git check-ignore --no-index` | 17 przykładowych lokalnych ścieżek ignorowanych; 7 ścieżek projektu dopuszczonych do wersjonowania |

Reguły ignorowania sprawdzono przy użyciu tymczasowego repozytorium technicznego, bez inicjalizacji repozytorium Git w katalogu głównym projektu. Próby objęły m.in. `.venv`, `.tools`, cache, `.env`, `.env.local`, SQLite i pliki dzienników, wyniki testów oraz plik klucza. Potwierdzono, że `pyproject.toml`, `.python-version`, `uv.lock`, `.gitignore`, `.env.example`, README i dokument zadań nie są wykluczone.

Drugie środowisko i tymczasowe repozytorium weryfikacyjne usunięto po kontroli. Oryginalne `.venv` pozostało gotowe do dalszej pracy. Odtworzenie offline dotyczy pobranych pakietów i platformy Windows; pierwszy start na innym komputerze lub platformie wymaga dostępu do źródeł zależności.

Na etapie T001 nie uruchamiano testów zachowania aplikacji ani migracji. Sprawdzenie hashera dotyczyło dostępności biblioteki; docelowa konfiguracja bezpieczeństwa Django pozostawała częścią kolejnych prac. W chwili zakończenia T001 zadania T002–T035 były jeszcze nieukończone.

## T002 Szkielet Django i konfiguracja środowisk

Data: 2026-10-25

Wynik: zakończone pomyślnie

### Zakres wykonanych zmian

- Dodano `manage.py`, projekt `config` i moduły `accounts`, `security` oraz `documents` z własnymi konfiguracjami aplikacji i punktami rozszerzania adresów.
- Rozdzielono ustawienia wspólne, lokalne, testowe i produkcyjne.
- Włączono standardowe middleware Django, w tym CSRF i obsługę sesji przechowywanych w bazie.
- SQLite używa `IMMEDIATE` w krótkich transakcjach, bez `ATOMIC_REQUESTS`. Zapis czasu jest świadomy stref i używa UTC, a prezentacja `Europe/Warsaw`.
- Konfiguracja testowa nie ładuje `.env`, generuje własny sekret i używa bazy w pamięci. Hasher pozostaje rzeczywistym Argon2id.
- Konfiguracja produkcyjna nie ładuje `.env`, wymaga silnego sekretu i listy hostów bez `*`, wyłącza debugowanie oraz włącza przekierowanie HTTPS i bezpieczne ciasteczka. Polityka HSTS obejmuje na razie jedną domenę przez godzinę, bez preload; konfiguracja rzeczywistego serwera i proxy należy do przyszłego wdrożenia.
- Dodano `.env.example` bez sekretu oraz lokalny, ignorowany `.env` z losowym kluczem. Wartość klucza nie została wypisana ani umieszczona w dokumentacji.
- Dodano szablon bazowy, stronę startową i podstawowy arkusz CSS z obsługą małego ekranu, fokusu i przejścia do treści.
- README opisuje uruchomienie, konfiguracje i weryfikację. Lokalna instalacja narzędzi w `.tools` jest wyraźnie oznaczona jako opcjonalna.

### Przeprowadzone kontrole

| Kontrola | Wynik |
|---|---|
| `python manage.py check` | Brak problemów w konfiguracji lokalnej |
| `python manage.py check --settings=config.settings.test` | Brak problemów w konfiguracji testowej |
| `python manage.py check --settings=config.settings.production` z tymczasowymi zmiennymi środowiskowymi | Brak problemów; rzeczywisty lokalny sekret nie był używany |
| `pytest tests/test_settings.py --basetemp=.tools/t002-pytest -q` | 17 testów zakończonych sukcesem |
| `ruff check --isolated --select E4,E7,E9,F,I manage.py config apps tests` | Brak błędów |
| `ruff format --isolated --check manage.py config apps tests` | Wszystkie 22 pliki Pythona poprawnie sformatowane |
| Strona główna przez klienta Django | HTTP 200, język polski, odwołanie do istniejącego CSS, zero zapytań do bazy |
| Adres `/admin/` | HTTP 404; brak wbudowanego panelu Django Admin |
| Sesje i middleware | Skonfigurowany bazodanowy silnik sesji i aktywne middleware CSRF |
| SQLite w konfiguracji testowej | Rzeczywista transakcja rozpoczyna się przez `BEGIN IMMEDIATE` w bazie w pamięci |
| WSGI i ASGI | Oba punkty wejścia uruchamiają się z jawnie wybranymi ustawieniami testowymi |
| Brak lub nieprawidłowy sekret oraz brak hostów lub wildcard w produkcji | Start konfiguracji jest odrzucany, bez wypisywania wartości sekretu |
| Brak dostępu konfiguracji testowej i produkcyjnej do `.env` | Testy przechodzą także z funkcją ładowania `.env` zastąpioną funkcją zgłaszającą błąd |
| `.env` i `.env.example` w Git | Sekret ignorowany; plik przykładowy dopuszczony do wersjonowania |
| Lokalna baza `db.sqlite3` | Nie istnieje po kontrolach; nie uruchamiano migracji |

Testy konfiguracji działają w osobnych procesach, z jawnym kodowaniem UTF-8, również przy polskich znakach w ścieżce projektu. Kontrole Ruff używają `--isolated`, aby nie zależały od ustawień narzędzia spoza repozytorium. Wspólna konfiguracja narzędzi i CI powstanie w T004.

W ramach T002 nie implementowano własnego modelu użytkownika ani działania kont i sesji w bazie. Nie wykonano `migrate` ani `makemigrations`; pierwsze migracje przewidziano po ustawieniu `AUTH_USER_MODEL` w T003. W trakcie realizacji T002 nie wykonywano publicznego wdrożenia, commita ani pushowania zmian.

## T003 Własny użytkownik i pierwsza migracja

Data: 2026-10-25

Wynik: zakończone pomyślnie

Przed rozpoczęciem T003 zapisano ukończone T002 w commicie `cf010e6` (`feat: add Django skeleton and environment settings (T002)`). Lokalne ustawienia `.vscode` pozostawiono poza tym commitem.

### Zakres wykonanych zmian

- Dodano model `accounts.User` oparty na `AbstractUser` oraz ustawiono `AUTH_USER_MODEL = "accounts.User"`.
- Każdy użytkownik ma jedną z pięciu ról. Domyślną rolą jest Czytelnik, trybem poświadczeń `TEMPORARY`, a początkową wersją sesji `1`.
- Dodano datę logicznego usunięcia, datę ostatniej zmiany hasła i stany poświadczeń `INITIAL`, `TEMPORARY`, `PERMANENT`.
- Login jest obcinany wyłącznie z otaczających spacji. Unikalny klucz `login_key` jest wyliczany przez `casefold()`. Nie opieramy unikalności znaków spoza ASCII na funkcji SQLite `LOWER`. Hasła nie przechodzą normalizacji loginu.
- `ADMIN` jest kanonicznym zapisem zarezerwowanego loginu i jedynym kontem dopuszczającym rolę Administrator. Model i ograniczenia bazy odrzucają jego blokadę, degradację i logiczne usunięcie.
- Model oraz queryset chronią przed zmianą loginu i usunięciem `ADMIN`, również przy aktualizacji lub usuwaniu zbiorczym. Manager bazowy korzysta z tych samych zabezpieczeń. Operacje wymagające ochrony nie są wykonywane surowym SQL.
- Flagi `is_staff` i `is_superuser` są zabronione dla kont projektu, także ograniczeniem bazy. Manager odrzuca synchroniczne i asynchroniczne tworzenie superużytkownika Django.
- Utworzono jedną początkową migrację `accounts.0001_initial`. Wersjonowany jest schemat, bez lokalnej bazy i danych kont.

### Przeprowadzone kontrole

| Kontrola | Wynik |
|---|---|
| Pełny pytest z `--ds=config.settings.test` | 53 testy zakończone sukcesem: 36 przypadków modelu i 17 przypadków konfiguracji |
| Unikalność loginów | Odrzucone odpowiedniki różniące się wielkością liter, w tym `Straße`/`STRASSE` i `ŻANETA`/`żaneta` |
| Hasła a normalizacja loginu | Otaczające spacje w haśle są zachowane; zapis i weryfikacja działają przez Argon2id |
| Zmiana loginu | Odrzucona przez zapis modelu, odtworzoną instancję z istniejącym PK, queryset i aktualizację zbiorczą |
| Ochrona administratora | Odmowa rozdzielenia loginu i roli, blokady, degradacji, logicznego usunięcia i nadania uprawnień frameworka |
| Usunięcie administratora | Odmowa przez instancję, queryset, manager bazowy i usuwanie mieszanej listy kont |
| Ograniczenia bazy | Bezpośrednie aktualizacje ORM naruszające rolę, stan, aktywność, wersję sesji lub flagi uprzywilejowania odrzucane przez bazę |
| Logicznie usunięty użytkownik | Login pozostaje zarezerwowany; nie można pozostawić usuniętego konta aktywnym |
| `ruff check --isolated --select E4,E7,E9,F,I` | Brak błędów |
| `ruff format --isolated --check` | Wszystkie 26 plików Pythona poprawnie sformatowane |
| `manage.py makemigrations --check --dry-run --noinput` | Brak brakujących zmian migracji |
| `manage.py check` | Brak problemów |
| `manage.py migrate --noinput` na pustej lokalnej bazie | Migracje Django i `accounts.0001_initial` zastosowane poprawnie |
| `manage.py showmigrations accounts` | `0001_initial` oznaczona jako zastosowana |
| Kontrola schematu i danych lokalnych | Tabela `accounts_user` istnieje, `auth_user` nie istnieje, liczba kont wynosi 0 |

Testy modelu stosują migracje w izolowanej bazie w pamięci. Pełny zestaw uruchomiono poza ograniczeniami środowiska wykonawczego, ponieważ test wywołania asynchronicznego zatrzymywał się w ograniczonym środowisku Windows. Nie zmieniano konfiguracji bezpieczeństwa systemu ani nie korzystano z usług zewnętrznych.

Lokalny plik SQLite był przed zastosowaniem migracji pusty. Nie usuwano ani nie nadpisywano istniejących danych użytkowników. Inicjalizacja konta `ADMIN` i danych demonstracyjnych pozostaje zadaniem T017 oraz T029; T003 przygotowuje ich model i ograniczenia. Nie wykonywano pushowania ani publicznego wdrożenia.

## T004 Podstawa testów i automatycznych kontroli

Data: 2026-10-25

Wynik: zakończone pomyślnie lokalnie; workflow gotowy do pierwszego wykonania na GitHubie

### Zakres wykonanych zmian

- Dodano konfigurację pytest w `pyproject.toml`: katalog `tests`, wzorzec plików, ścisłą kontrolę ustawień i markerów, ścieżkę importów oraz domyślną konfigurację Django `config.settings.test`. Opcja `--ds` w `addopts` ma pierwszeństwo przed odziedziczoną zmienną środowiskową wskazującą inne środowisko.
- Dodano konfigurację Ruff dla Pythona 3.13: reguły błędów składni, niezdefiniowanych lub nieużywanych nazw, importów i nieużywanych wyłączeń `noqa`, formatowanie oraz wykluczenia lokalnych narzędzi i cache.
- `.gitattributes` ustala LF dla plików źródłowych i konfiguracji, aby formatowanie nie zależało od domyślnego `core.autocrlf` na Windows. Normalizacja istniejącej migracji nie zmienia jej operacji ani schematu bazy.
- `tests/conftest.py` zawiera `user_factory`, `admin_factory`, `admin` oraz `clock`. Konta są tworzone przez właściwy manager w izolowanej bazie; fabryki nie nadają domyślnie używalnego hasła ani uprawnień frameworka.
- Kontrolowany zegar zastępuje `django.utils.timezone.now()` na czas jednego testu. Fabryki pobierają z niego czas utworzenia konta. Istniejący test logicznego usunięcia przesuwa czas o dobę bez oczekiwania i sprawdza zapisane daty oraz dalszą rezerwację loginu.
- Workflow `.github/workflows/ci.yml` obejmuje push, pull request i ręczne wywołanie. Macierz obejmuje `ubuntu-latest` i `windows-latest`, a każde zadanie ma limit 10 minut.
- Workflow korzysta z Python 3.13.17 według `.python-version`, uv 0.13.5 i `uv.lock`. Akcje checkout oraz setup-uv są przypięte do konkretnych SHA, uprawnienia ograniczono do odczytu repozytorium, a checkout nie utrwala poświadczeń.
- Lokalne polecenia w README odpowiadają kontrolom workflow. Działanie aplikacji i zależności nie zostały zmienione.

### Przeprowadzone kontrole

| Kontrola | Wynik |
|---|---|
| `uv sync --locked --dev` z dodatkowym lokalnym `--offline` | Zależności zgodne z istniejącym plikiem blokady; 17 zainstalowanych pakietów |
| `uv run --locked ruff check .` | Brak błędów z konfiguracją projektu |
| `uv run --locked ruff format --check .` | Formatowanie zgodne z konfiguracją projektu |
| `uv run --locked python manage.py check --settings=config.settings.test` | Brak problemów |
| `uv run --locked python manage.py makemigrations --check --dry-run --noinput --settings=config.settings.test` | Brak brakujących migracji |
| `uv run --locked pytest` bez ręcznego wskazania ustawień | Wszystkie 53 testy zakończone sukcesem |
| Kolekcja testów przy `DJANGO_SETTINGS_MODULE=config.settings.production` w procesie | Wybrana konfiguracja testowa; zebrano 53 testy bez wymagania produkcyjnego sekretu |
| SHA-256 lokalnego `db.sqlite3` przed i po kontrolach | Niezmieniony |
| Walidacja workflow przez actionlint 1.7.12 | Brak błędów składni, wyrażeń i konfiguracji workflow |

Actionlint pobrano z oficjalnego wydania do ignorowanego katalogu `.tools`, a przed uruchomieniem sprawdzono SHA-256 archiwum względem opublikowanego pliku sum kontrolnych. Nie dodano go do zależności aplikacji.

Pełne kontrole lokalne wykonano na Windows, poza ograniczeniami środowiska wykonawczego wymaganymi przez test asynchroniczny. Środowisko Linux i integracja z runnerami GitHub Actions nie były uruchamiane z tego komputera. Nie wykonywano commita ani pushu w ramach T004; zdalny wynik będzie można potwierdzić dopiero po wysłaniu workflow. Lokalnych ustawień `.vscode` nie zmieniano.

## T005 Ustawienia bezpieczeństwa i stałe polityki

Data: 2026-10-26

Wynik: zakończone pomyślnie

### Zakres wykonanych zmian

- Dodano `apps.security.models.SecuritySettings`: stały klucz `1`, `levenshtein_enabled=True`, `password_max_age_days=0`, `idle_timeout_minutes=15` i `updated_at`. Walidacja działa przed zapisem, a częściowy zapis przez `update_fields` obejmuje datę modyfikacji.
- Ograniczenie bazy dopuszcza tylko identyfikator `1`; razem z unikalnością klucza głównego pozwala przechowywać najwyżej jeden rekord. Migracja danych tworzy wymagany rekord początkowy.
- Pola `PolicyIntegerField` odrzucają wartości ułamkowe przed konwersją Django, także przy zwykłych aktualizacjach querysetu. Walidatory określają nieujemną liczbę dni i dodatnią liczbę minut. Ograniczenia bazy chronią zakres oraz całkowitość także przy zapisie wyrażeń omijających konwersję pola.
- `apps.security.constants` definiuje minimalną długość `14`, odległość `4`, historię `5`, długość hasła tymczasowego `16` i czas ważności `timedelta(hours=4)`. Istniejąca konfiguracja walidatora długości Django używa teraz wspólnej stałej, bez zmiany zachowania.
- `get_security_settings()` pobiera rekord z bazy przy każdym wywołaniu; nie używa cache ani zastępczych wartości ukrywających brak migracji danych.
- Dodano migrację schematu `security.0001_initial` i odwracalną migrację danych `security.0002_initial_settings`, używającą modelu historycznego i aliasu połączenia migracji.
- README opisuje model, odczyt i stałe; lista zadań oznacza T005 jako ukończone. Zakres zachowania nie wymagał zmiany specyfikacji ani planu.

### Przeprowadzone kontrole

| Kontrola | Wynik |
|---|---|
| Testy `tests/security/test_security_settings.py` | 30 przypadków zakończonych sukcesem |
| Pełny `python -m pytest -q` | 83 testy zakończone sukcesem |
| `ruff check .` | Brak błędów |
| `ruff format --check .` | Wszystkie 40 plików Pythona poprawnie sformatowane |
| `manage.py check --settings=config.settings.test` | Brak problemów |
| `manage.py makemigrations --check --dry-run --noinput --settings=config.settings.test` | Brak brakujących migracji |
| Migracje w izolowanej bazie testowej oraz ponowne utworzenie schematu modułu przez `MigrationExecutor` | Jeden rekord z wymaganymi wartościami początkowymi |
| Próby błędnych zakresów, ułamków, pustych i niepoprawnych danych | Odrzucone bez zmiany zapisanych ustawień |
| Próba dodatkowego rekordu oraz aktualizacje omijające walidację modelu | Odrzucone przez ograniczenia bazy lub konwersję pola |
| Odczyt po zmianie wszystkich trzech ustawień | Jedno nowe zapytanie zwraca aktualne wartości; data modyfikacji zgodna z kontrolowanym zegarem |
| `manage.py migrate --noinput` na istniejącej lokalnej bazie | Obie nowe migracje zastosowane poprawnie |
| Odczyt lokalnego rekordu po migracji | Liczba rekordów `1`, klucz `1`, reguła `True`, ważność `0`, bezczynność `15` |

Polecenia wykonywano narzędziami z istniejącego `.venv`. Pierwsza próba pełnego zestawu w sandboxie zatrzymała się w istniejącym teście asynchronicznego managera kont przy tworzeniu lokalnego `socketpair` na Windows, tak jak podczas E1. Zatrzymano tę próbę i uruchomiono pełny zestaw poza sandboxem; wszystkie 83 testy przeszły. Testy używały izolowanej bazy, a lokalną bazę zmieniło wyłącznie jawne zastosowanie migracji i dodanie ustawień początkowych.

Nie implementowano formularzy ustawień, middleware, historii haseł ani serwisów zmiany i resetu haseł; pozostają w kolejnych zadaniach. Nie wykonywano commita, pushu ani publicznego wdrożenia. Nie zmieniano lokalnych ustawień `.vscode`.

## T006 Historia i poświadczenia tymczasowe

Data: 2026-10-26

Wynik: zakończone pomyślnie

Przed rozpoczęciem T006 zapisano ukończone T005 w commicie `2a0c6b8` (`feat: add security settings and policy constants (T005)`). Katalog `.vscode` pozostał poza commitem.

### Zakres wykonanych zmian

- Dodano `PasswordHistory`: relacja do użytkownika, `password_hash` i `replaced_at`. Kolejność to czas zastąpienia malejąco, a przy równych czasach klucz główny malejąco.
- Dodano `TemporaryCredential`: relacja do użytkownika, osobny `password_hash`, `issued_at`, `expires_at`, opcjonalne `consumed_at` i `revoked_at` oraz `credential_version`. Hash ostatniego hasła stałego pozostaje w `User.password`; poświadczenia tymczasowe nie zajmują miejsc w historii.
- `PasswordHashField` i jego walidator przyjmują kodowanie Argon2id z niepustą solą i hashem. Nie haszują automatycznie wejścia i nie umieszczają jego wartości w komunikacie błędu. Zwykłe zapisy przez model, `bulk_create` i `QuerySet.update` odrzucają jawne hasła. Dowolne wyrażenia SQL nie stanowią publicznego interfejsu zapisu sekretów.
- Klucze obce używają `PROTECT`: logiczne usunięcie konta zachowuje dane, a fizyczne usunięcie konta posiadającego historię lub poświadczenia jest odrzucane.
- Ograniczenia modelu i bazy wymagają dodatniej wersji, unikalnej pary użytkownik–wersja, wygaśnięcia po wydaniu, zużycia od momentu wydania do chwili przed wygaśnięciem oraz unieważnienia nie wcześniej niż wydanie. Zużyte poświadczenie może być później unieważnione.
- Domyślne czasy wywołują bieżący `timezone.now()` przez funkcję pośrednią, dzięki czemu wspólna fixture zegara kontroluje je w testach.
- Dodano migrację `security.0003_passwordhistory_temporarycredential`, z zależnością od modelu użytkownika. Zaktualizowano README i listę zadań. Zachowanie mieści się w specyfikacji i planie.

### Przeprowadzone kontrole

| Kontrola | Wynik |
|---|---|
| `python -m pytest tests/security/test_credentials.py -q` po poprawkach | 25 nowych przypadków zakończonych sukcesem w zestawie modułu |
| `python -m pytest tests/security -q` | 55 testów zakończonych sukcesem |
| Pełny `python -m pytest -q` poza sandboxem Windows | 108 testów zakończonych sukcesem |
| `ruff check .` | Brak błędów |
| `ruff format --check .` | Wszystkie 43 pliki Pythona poprawnie sformatowane |
| `manage.py check --settings=config.settings.test` | Brak problemów |
| `manage.py makemigrations --check --dry-run --noinput --settings=config.settings.test` | Brak brakujących migracji |
| Migracje na pustej bazie testowej i ponowne utworzenie schematu `security` przez `MigrationExecutor` | Obie tabele istnieją i pozostają puste, ustawienia początkowe są zachowane |
| Prawdziwe hashowanie Argon2id | Dwa hashe tego samego hasła różnią się dzięki soli; oba poprawnie weryfikują hasło |
| Zapisy jawnych haseł, pustych wartości, znacznika hasła nieużywalnego i uszkodzonego kodowania | Odrzucone; zwykłe aktualizacje i zapisy zbiorcze również sprawdzone |
| Niespójne terminy, wersja `0` i powtórzenie wersji dla konta | Odrzucone przez walidację oraz bazę przy pominięciu walidacji modelu |
| Trzy kolejne generacje poświadczeń tymczasowych | Bieżący hash stały oraz identyfikator, hash i czas wpisu historii nie zmieniają się |
| Logiczne i fizyczne usunięcie konta | Logiczne zachowuje dane obu modeli; fizyczne jest chronione |
| `manage.py migrate --noinput` | Nowa migracja zastosowana poprawnie w lokalnej bazie |

Test kolejnych generacji zapisuje stany modeli bezpośrednio, aby sprawdzić ich niezależność; nie zastępuje przyszłych testów serwisu resetu. Limit pięciu poprzednich haseł, generowanie czterogodzinnego poświadczenia, porównanie wersji z kontem i atomowe zużycie pozostają w T009–T011. Kontrole używały rzeczywistego Argon2id i izolowanych baz testowych; pełny zestaw uruchomiono poza sandboxem z uwagi na znane ograniczenie testu asynchronicznego Windows z E1.

Zmiany T006 pozostawiono do przeglądu bez osobnego commita. Nie wykonywano pushu ani publicznego wdrożenia i nie zmieniano `.vscode`.

## T007 Walidacja haseł i konfiguracja Argon2id

Data: 2026-10-26. Wynik: zakończone pomyślnie.

Dodano `validate_permanent_password`: bez zapisu i normalizacji sprawdza stary sekret, potwierdzenie, walidatory Django (14 znaków i lista popularnych haseł), hash bieżącego hasła stałego i pięć najnowszych wpisów historii. Parametr `source_hash` pozwala w kolejnych serwisach sprawdzać hasło tymczasowe, zachowując kontrolę historii haseł stałych. Błędy mają pola i kody, bez wartości sekretów. Istniejąca konfiguracja Django używa rzeczywistego Argon2id.

Dodano 8 przypadków testowych: granica 13/14, potwierdzenie i stary sekret, popularne hasło, brak wymagań klas znaków, historia pięciu haseł (z pominięciem szóstego), historia po przełączeniu w tryb tymczasowy, spacje/Unicode i brak skutków ubocznych. Pełny pytest: **116 testów przeszło**. Ruff, formatowanie, kontrola Django i brakujących migracji przeszły. Pełne testy uruchomiono poza sandboxem Windows ze względu na istniejący test asynchroniczny. Nowych migracji brak.

## T008 Reguła odległości Levenshteina

Data: 2026-10-26. Wynik: zakończone pomyślnie.

Dodano czystą funkcję `levenshtein_distance` o jednostkowych kosztach operacji i pamięci proporcjonalnej do krótszego tekstu. Nie normalizuje Unicode, spacji ani wielkości liter. Wspólny walidator pobiera aktualne ustawienia (lub używa jawnego obrazu polityki przekazanego przez przyszły serwis), sprawdzając próg 4 tylko przy włączonej regule. Porównuje teksty sekretów, bez porównywania tekstu z hashem.

13 nowych testów obejmuje puste ciągi, trzy operacje edycyjne, Unicode i reprezentacje złożone, wielkość liter, spacje, granicę 3/4 oraz wyłączenie i ponowne włączenie reguły. Przy wyłączonej regule nadal odrzucane są hasła krótkie, popularne, bieżące, niezgodne potwierdzenie i zły stary sekret. Testy T007 nadal potwierdzają kontrolę historii. Pełny pytest: **129 testów przeszło**. Ruff, formatowanie, Django i kontrola migracji przeszły; brak nowych migracji. Pełne testy wykonano poza sandboxem Windows.

## T009 Generowanie i resetowanie hasła tymczasowego

Data: 2026-10-26. Wynik: zakończone pomyślnie.

`issue_temporary_credential(user_id)` używa `secrets.choice` z alfabetem ASCII liter i cyfr. Hash Argon2id powstaje poza transakcją. Krótka transakcja unieważnia wcześniejsze poświadczenia, przełącza konto w `TEMPORARY`, zwiększa `session_version` i zapisuje nowe poświadczenie ważne cztery godziny. Nie zmienia `User.password` ani historii. Wynik zawiera identyfikatory, wersję, termin i jednorazowy sekret; sekret jest wyłączony z repr, a funkcja oznacza wrażliwe zmienne dla raportowania błędów.

Pomocnicze kontrole czytają bieżący stan z bazy. Hasło stałe jest odrzucane w trybie tymczasowym; kontrola poświadczenia tymczasowego sprawdza wersję, aktywność konta, tryb, zużycie, unieważnienie i granicę czasu. To odczyt wstępny; atomowe zużycie i kontekst ograniczonego dostępu powstaną w T011/E3. Integracja WWW i jednokrotna prezentacja administratorowi pozostają w E4.

5 nowych testów sprawdza format, losowość kolejnych wydań, rzeczywisty hash, brak sekretu w repr/logach, kolejne resety i zachowanie historii, odrzucenie poprzednich poświadczeń, dokładny termin wygaśnięcia, rollback przy błędzie zapisu oraz odrzucenie zużytych poświadczeń, konta zablokowanego i niezgodnej wersji. Pełny pytest: **134 testy przeszły**. Ruff, formatowanie, Django i kontrola migracji przeszły. Brak nowych migracji; pełne testy poza sandboxem Windows.

## T010 Transakcyjna zmiana hasła

Data: 2026-10-26. Wynik: zakończone pomyślnie.

`change_password` obsługuje konteksty `VOLUNTARY`, `INITIAL`, `EXPIRED` i `RESET`. Wymaga aktualnej wersji konta z zaufanego kontekstu wywołującego. Reset wymaga identyfikatora zużytego, aktualnego poświadczenia z przyszłej ograniczonej sesji. Stary sekret jest ponownie weryfikowany; reguła odległości przy resecie odnosi się do hasła tymczasowego, a kontrola historii nadal do haseł stałych. Kontekst wygasłego hasła wymaga rzeczywistego wygaśnięcia według ustawień.

Walidacja i Argon2id odbywają się przed transakcją. W transakcji ponownie sprawdzany jest stan konta i poświadczenia, aktualizowane są hash, data, tryb i wersja sesji, archiwizowane poprzednie hasło stałe i usuwane wpisy poza pięcioma najnowszymi, a poświadczenia tymczasowe są unieważniane. Pierwsze hasło operatora ADMIN i hasła tymczasowe nie zajmują miejsc historii. Wynik zawiera tylko identyfikator i nową wersję; operacje na sesjach HTTP pozostają w E3.

12 nowych przypadków obejmuje sukces dobrowolny, odrzucenia walidacji bez zapisu, rollback wymuszonego błędu historii, pierwszą zmianę ADMIN, wygaśnięcie, reset z ponownym podaniem sekretu i zakazem powrotu do hasła stałego, pierwszą zmianę konta z hasłem nieużywalnym, siedem kolejnych zmian z zachowaniem pięciu wpisów oraz nieaktualny/zablokowany kontekst. Pełny pytest: **146 testów przeszło**. Ruff, formatowanie, Django i kontrola migracji przeszły; nowych migracji brak. Pełne testy poza sandboxem Windows. Testy kolizji na osobnych połączeniach i obsługa blokady bazy są zakresem T011.

## T011 Jednorazowe zużycie i kontrola współbieżności

Data: 2026-10-26. Wynik: zakończone pomyślnie.

`consume_temporary_credential` weryfikuje hash poza transakcją, następnie ponownie odczytuje konto i poświadczenie. W krótkiej transakcji wykonuje warunkowy zapis, sprawdzając wersję, tryb i aktywność konta, hash, zużycie, unieważnienie i czas `issued_at <= teraz < expires_at`. Tylko dokładnie jeden zmieniony rekord daje wynik `ConsumedCredential` dla przyszłego ograniczonego kontekstu. Nie tworzy jeszcze sesji HTTP.

Zmiana hasła porównuje dane źródłowe sprzed walidacji z aktualnym stanem konta, poświadczenia, pięciu najnowszych wpisów historii i polityki. Ponownie sprawdza terminy; kosztowne hashowanie pozostaje poza transakcją. Zapis wersji konta jest warunkowy i sprawdza liczbę rekordów. Reset również sprawdza liczbę zmienionych kont. Błędy operacyjne bazy, w tym blokada SQLite, są tłumaczone na `SecurityConflict` dopiero po wyjściu z transakcji, bez częściowego zapisu i przyznania dostępu. Nie korzystamy z `select_for_update()`.

Weryfikacja hasła stałego ponownie potwierdza stan po kosztownym porównaniu, aby odrzucić reset wykonany w trakcie. Jest nadal kontrolą odczytową; tworzenie i sprawdzanie sesji z wersją konta pozostaje w E3. Oznaczono również zmienne walidatora i osłony operacji bazodanowych jako wrażliwe w raportach błędów.

Przegląd końcowy wykrył przypadek resetu ADMIN przed pierwszą zmianą hasła operatora. Archiwizujemy tylko hash hasła mającego datę ustawienia hasła stałego; hasło początkowe nie trafia do historii również po odzyskaniu konta.

14 nowych przypadków testowych obejmuje:

- Dwie jednoczesne próby zużycia na niezależnych połączeniach do tej samej tymczasowej plikowej bazy: dokładnie jeden sukces.
- Reset pomiędzy kosztowną walidacją a zapisem starej operacji: starsze zużycie oraz starsza zmiana hasła przegrywają, a nowe poświadczenie i wersja pozostają aktualne.
- Rzeczywistą blokadę zapisu SQLite na osobnym połączeniu przy wydaniu, zużyciu i zmianie hasła: konflikt bez częściowych zmian.
- Błędny sekret, ponowne zużycie, granice czasu przed terminem i dokładnie w terminie oraz wygaśnięcie podczas weryfikacji hasha.
- Zmiany polityki, historii lub poświadczenia podczas obliczania nowego hasha: odrzucenie zapisu.
- Zerową liczbę zmienionych rekordów, reset podczas weryfikacji hasła stałego i odzyskanie początkowego ADMIN bez archiwizacji hasła operatora.

Testy używają barier i zdarzeń z limitami oczekiwania, osobnych połączeń i plików `tmp_path`; nie używają lokalnej bazy ani oczekiwania na upływ godzin. Końcowy pełny zestaw po poprawce ADMIN: **160 testów przeszło w 64,80 s**. Dodatkowo 34 testy serwisów zmiany, walidatorów i współbieżności przeszły w osobnej kontroli po poprawce. Ruff, formatowanie (50 plików Pythona), kontrola Django, brakujących migracji i `git diff --check` przeszły. Brak nowych migracji T007–T011. Pełny zestaw i testy współbieżności uruchomiono na Windows poza sandboxem; wynik zdalnego CI i platformy Linux pozostaje do sprawdzenia po publikacji.

E2 zamyka implementację reguł i serwisów. Formularze, pełne i ograniczone sesje oraz backend logowania są zakresem E3. README i lista zadań opisują aktualny stan. Nie wykonywano pushu ani publicznego wdrożenia; `.vscode` pozostało poza zmianami.

## T012 Logowanie i rozpoznanie trybu poświadczeń

Data: 2026-10-28. Wynik: zakończone pomyślnie.

Dodano `/login/`, polski formularz z maskowaniem i bez normalizacji hasła, `authenticate_login` zwracający wyłącznie identyfikatory, wersję i powód ograniczenia oraz `CredentialBackend`. Jest jedynym backendem w konfiguracji i nie nadaje logowania Django poświadczeniom początkowym, tymczasowym lub wygasłym. Wyszukiwanie używa `strip().casefold()`, nieistniejący login powoduje zastępcze hashowanie Argon2id, a zmiana stanu w trakcie weryfikacji jest ponownie sprawdzana. Każda odmowa ma komunikat „Login lub hasło niepoprawne”. Konteksty sesji podłączane są w T013.

11 nowych testów obejmuje loginy Unicode i spacje w hasłach, wszystkie tryby poświadczeń, blokadę/usunięcie, błędne dane, wygaśnięcie/zużycie/unieważnienie/reset, zastępczy hash i brak domyślnego backendu. Pełny pytest: **171 testów przeszło**. Ruff, formatowanie (54 pliki), kontrola Django i brakujących migracji przeszły. Pełny zestaw poza sandboxem Windows; nowych migracji brak.

## T013 Pełna i ograniczona sesja

Data: 2026-10-28. Wynik: zakończone pomyślnie.

Dodano sesyjny `security_context` z identyfikatorami, wersją, zakresem, powodem i czasami, bez sekretów. Pełny dostęp korzysta z `auth.login`; ograniczony z anonimowego użytkownika Django, po usunięciu poprzedniej sesji i obrocie klucza. Dla resetu wymagany jest pomyślny wynik atomowego zużycia. Każdy chroniony widok sprawdza aktualność konta i wersji, a ograniczony kontekst resetu również poświadczenie i pierwotny termin. Powstał chroniony pulpit `/` i wejście `/password/required/`; formularz zmiany będzie podłączony w T014.

5 nowych przypadków sprawdza obrót klucza i usunięcie poprzednich danych, sesję pełną, ograniczenia INITIAL/RESET/EXPIRED, anonimowość Django, brak sekretu w sesji, jednorazowość oraz utratę dostępu po resecie. Publiczny test renderowania bez zapytań został przeniesiony z chronionego `/` na `/login/`. Pełny pytest: **176 testów przeszło**; Ruff, formatowanie (57 plików), Django i kontrola migracji przeszły. Nowych migracji brak; pełny zestaw poza sandboxem Windows. Timeout będzie dodany w T015, wylogowanie w T016.

## T014 Formularze zmiany hasła

Data: 2026-10-28. Wynik: zakończone pomyślnie.

Dodano `PasswordChangeForm`, `/password/change/` i funkcjonalny `/password/required/`. Pola nie usuwają spacji i nie pokazują ponownie wpisanych sekretów. Formularze korzystają z jednego serwisu E2, a identyfikatory, wersja i powód pochodzą wyłącznie z kontekstu serwera. Przy resecie stare pole ma etykietę „Hasło tymczasowe”. Strona opisuje długość, historię, listę popularnych haseł i aktywną regułę odległości; błędy serwisu są przypisane do pól. Sukces usuwa sesję i kieruje na logowanie ze stałą informacją o zmianie; wersja konta i mechanizm Django odbierają dostęp pozostałym sesjom.

11 nowych testów HTTP sprawdza kompletne ścieżki VOLUNTARY/INITIAL/RESET/EXPIRED, błędne stare hasło, długość 13, potwierdzenie, odległość 3 i historię bez modyfikacji danych, akceptację odległości 4, wyłączenie reguły oraz drugiego klienta po zmianie. Pełny pytest: **187 testów przeszło**; Ruff, formatowanie (59 plików), Django i kontrola migracji przeszły. Nowych migracji brak; pełny zestaw poza sandboxem Windows.

## T015 Middleware bezpieczeństwa i terminy

Data: 2026-10-28. Wynik: zakończone pomyślnie.

Dodano `SecurityContextMiddleware` po obsłudze sesji i uwierzytelniania. Dla każdego rozpoznanego widoku sprawdza aktualne konto i wersję oraz pobiera bieżące ustawienia. Najpierw weryfikuje bezczynność (granica jest już nieważna), dopiero potem zapisuje aktywność GET/POST. Nieprawidłowy lub przyszły czas kończy sesję. Pełny kontekst z wygasłym hasłem zostaje usunięty i zastąpiony ograniczonym kontekstem EXPIRED z nowym kluczem, bez logowania Django. Ograniczony kontekst dopuszcza jedynie wymuszoną zmianę i wylogowanie. Zasoby statyczne i widoki oznaczone `passive_view` nie przedłużają aktywności; przyszłe automatyczne odpytywanie musi korzystać z tego oznaczenia.

18 nowych testów kontroluje moment przed limitem, na nim i po nim, odnowienie aktywności, skrócenie limitu istniejącej sesji, brak odnowienia przez statyczne zasoby i odpytywanie, wartość 0 ważności hasła, skrócenie ważności i granice 24 godzin, wcześniejszy termin sesji ograniczonej, brak przesuwania oryginalnego terminu tymczasowego oraz brak przywrócenia przez stare ciasteczko. Sprawdzono też blokadę, usunięcie, wersję i błędny czas aktywności.

Pełny pytest: **205 testów przeszło**. Ruff, formatowanie (61 plików), Django i kontrola brakujących migracji przeszły. Nowych migracji brak; pełny zestaw poza sandboxem Windows.

Przed T015 zastany wskaźnik `.git/refs/heads/main` zawierał znaki zerowe. Potwierdzono zgodność indeksu i plików z istniejącym commitem T014 `de0d7f1` oraz wpisem refloga. Zachowano kopię uszkodzonego wskaźnika w ignorowanym `.tools/git-recovery` i przywrócono go do pełnego identyfikatora T014. Kontrola Git nie wykazała uszkodzonych obiektów ani brakujących commitów; plików aplikacji i indeksu nie zmieniano przy naprawie.

## T016 Wylogowanie i zabezpieczenia sesji

Data: 2026-10-28. Wynik: zakończone pomyślnie.

Dodano `/logout/` wyłącznie przez POST, z aktywną ochroną CSRF dla obu kontekstów. Sesja jest usuwana z bazy i przeglądarka wraca na logowanie. Pulpit i oba formularze zmiany mają przycisk wylogowania. GET zwraca 405, a żądanie bez CSRF 403, bez zakończenia aktywnej sesji.

Chronione odpowiedzi, przekierowania oraz widoki logowania, zmiany i wylogowania (również błędy CSRF) dostają nagłówki `no-store` i `private`. Istniejące `HttpOnly` i `SameSite=Lax` są utrzymane; w HTTPS działa `Secure`. Token CSRF jest obracany również w ograniczonym logowaniu, przełączeniu sesji do EXPIRED i wylogowaniu. Dodano filtr raportowania aktywny także przy lokalnym DEBUG, który wykorzystuje oznaczenia wrażliwych zmiennych i usuwa sekrety POST oraz ciasteczka z raportów błędów.

Sprawdzono również zmianę polityki po utworzeniu kontekstu EXPIRED: wyłączenie okresowego wygasania nie przyznaje automatycznie pełnego dostępu, ale pozwala dokończyć poprawną zmianę hasła wspólnym serwisem jako dobrowolną zmianę. Nadal wymagany jest stary sekret i wszystkie aktywne walidacje.

9 nowych przypadków obejmuje POST/CSRF/GET dla obu kontekstów, obrót tokenów CSRF, brak przywrócenia przez stary klucz, odrzucenie zmiany hasła bez CSRF, nagłówki, ciasteczka HTTPS, redakcję prawdziwego tekstowego raportu błędu w DEBUG, brak sekretów i klucza sesji w logach/sesjach/przekierowaniach oraz zmianę polityki ograniczonego kontekstu. README i lista zadań opisują aktualny E3 i wskazują T017 jako następny krok.

Końcowy pełny pytest E3: **214 testów przeszło w 218,90 s**. Ruff, formatowanie (63 pliki Pythona), kontrola Django, brakujących migracji i `git diff --check` przeszły. Testy używały izolowanych baz i rzeczywistego Argon2id; pełny zestaw uruchomiono na Windows poza sandboxem. W E3 nie powstały nowe migracje i nie tworzono kont w lokalnej bazie. Wynik Linux i zdalnego CI pozostaje do potwierdzenia po publikacji. Nie wykonywano pushu, publicznego wdrożenia ani zmian `.vscode`.

## Aktualizacja istniejącej lokalnej bazy po odbiorze

Data: 2026-10-28. Użytkowniczka uruchomiła istniejącą lokalną bazę na porcie 8000, w której nie była jeszcze zastosowana `documents.0001_initial`. Pulpit zgłaszał `no such table: documents_document`. Wcześniejszy odbiór dotyczył bazy QA i czystej kopii, więc nie aktualizował tej bazy.

Potwierdzono jedną brakującą migrację tworzącą tabelę dokumentów. Przed zastosowaniem wykonano spójną kopię SQLite przez API backup do ignorowanego `.tools/backups`. `migrate --noinput` zakończyło się poprawnie; porównano identyfikatory kont, loginy, hashe haseł, role, aktywność, tryby poświadczeń, daty zmiany haseł i wersje sesji przed/po — bez zmian. `showmigrations documents` wskazuje `[X] 0001_initial`, kontrola Django przechodzi, a rzeczywisty widok pulpitu ADMIN renderuje HTTP 200 z lokalnej bazy przez RequestFactory, bez tworzenia sesji i zmiany hasła. README uzupełniono o aktualizowanie istniejącej bazy po zmianie źródeł. Nie wykonywano commita.

## Odbiór T017–T035 i zamknięcie E1–E7

Data: 2026-10-28. Wynik: zakończone pomyślnie, bez commitowania.

Wykonano panel kont i bezpieczeństwa, dokumenty i macierz ról, interfejs responsywny, dane demo oraz odbiór czystej kopii. Pełny zestaw w źródłach: **256 testów przeszło**; w osobnej czystej kopii z nowym środowiskiem i bazą: **256 testów przeszło**. Ruff, Django, migracje, actionlint i kontrola diff przeszły. Użytkowniczka potwierdziła zmianę hasła i ponowne logowanie pracownik1 w QA. Brak nowych commitów, pushu i publicznego wdrożenia.

Szczegółowe dowody, zakres przeglądu, czysta kopia i ograniczenia: [pełny odbiór](final-verification.md). Decyzje: [bezpieczeństwo](decisions/security.md).

Wynik PASS oznacza potwierdzenie zachowania testem automatycznym; uwagi o ręcznym odbiorze nie są ukryte przez tę tabelę.

| Kryterium | Wynik | Dowód |
|---|---|---|
| AC-01 | PASS | `tests/accounts/test_login.py::test_refusals_share_one_message` |
| AC-02 | PASS | `tests/accounts/test_sessions.py::test_full_login_rotates_key_and_protects_dashboard`, macierz dokumentów |
| AC-03 | PASS | `test_restricted_context_has_no_full_access`, ograniczony formularz w przeglądarce |
| AC-04 | PASS | `test_minimum_length_boundary`, `test_rejection_shows_errors_and_preserves_account` |
| AC-05 | PASS | `test_minimum_length_boundary` (14 znaków) |
| AC-06 | PASS | `test_confirmation_and_old_secret_must_match_exactly`, testy formularzy |
| AC-07 | PASS | ten sam test oraz HTTP z błędnym starym hasłem |
| AC-08 | PASS | `tests/security/test_levenshtein.py::test_threshold` (3) |
| AC-09 | PASS | `test_threshold` (4), `test_four_edits_pass_and_other_sessions_lose_access` |
| AC-10 | PASS | `test_disabling_rule_only_disables_distance_check`, panel ustawień |
| AC-11 | PASS | `test_five_newest_history_entries_are_checked`, `test_admin_reset_preserves_history_and_revokes_real_sessions` |
| AC-12 | PASS | `test_issue_format_hash_deadline_and_no_logged_secret`, panel kont i demo |
| AC-13 | PASS | `test_expiration_exact_boundary`, `test_consumption_boundary_and_repeat` |
| AC-14 | PASS | `test_two_connections_can_consume_only_once`, dwa klienty przy logowaniu |
| AC-15 | PASS | `test_complete_change_flow`, bootstrap czystej kopii i osobista zmiana hasła oraz ponowne logowanie potwierdzone przez użytkowniczkę |
| AC-16 | PASS | `test_admin_reset_preserves_history_and_revokes_real_sessions`, wyścigi resetu |
| AC-17 | PASS | `tests/documents/test_access.py::test_matrix_through_http` (Czytelnik) |
| AC-18 | PASS | macierz własności Pracownika, 403 potwierdzone również w przeglądarce |
| AC-19 | PASS | macierz Redaktor/Kierownik; publikacja i wycofanie w przeglądarce |
| AC-20 | PASS | macierz Administratora dla szkiców |
| AC-21 | PASS | testy limitów/stanu konta, edycja roli w panelu, `test_unblock_never_restores_invalidated_session` |
| AC-22 | PASS | `tests/accounts/test_models.py`, `test_create_edit_block_delete_and_reset_services` |
| AC-23 | PASS | `test_logout_requires_post_and_csrf_and_invalidates_server_session` |
| AC-24 | PASS | `test_full_idle_boundary`, brak odnowienia na granicy |
| AC-25 | PASS | `test_activity_renews_but_policy_shortening_applies_immediately` |
| AC-26 | PASS | test skrócenia bezczynności i `test_expiry_policy_downgrades_existing_full_context` |
| AC-27 | PASS | `test_password_expiry_boundary_in_existing_session`, ścieżka EXPIRED przez HTTP |
| AC-28 | PASS | modele hashy, `test_credentials_do_not_appear_in_sessions_logs_or_redirects`, raport błędu DEBUG |
| AC-29 | PASS | `test_document_csrf_author_and_state_are_protected`, CSRF panelu i zmiany hasła |
| AC-30 | PASS | `test_text_is_escaped_and_authentication_cannot_be_bypassed`, znacznik skryptu w przeglądarce |
| AC-31 | PASS automatyczny | czysta kopia, nowe środowisko, migracje, ADMIN, demo i 256 testów |

## Korekta SESS-07 — automatyczne opuszczenie wygasłej strony

Data: 2026-10-29. Bez commita.

Zgłoszenie: otwarty pulpit ADMIN pozostawał widoczny po 15 minutach. Dotychczas middleware sprawdzał limit dopiero przy następnym żądaniu. Dodano licznik i bierny GET `/session/status/`, który nie odnawia aktywności. Middleware dopuszcza tę kontrolę również w ograniczonym kontekście, a dla wygasłej sesji zwraca JSON zamiast przekierowania HTML. Odpowiedź ma `no-store` i zawiera wyłącznie stan, zakres i pozostałe sekundy.

Skrypt sprawdza serwer co 30 sekund, przy terminie wygaśnięcia i po powrocie do karty. Przed przekierowaniem uwzględnia aktywność innej karty. Przy utracie połączenia po upływie znanego terminu ukrywa treść do ponownego potwierdzenia stanu. Serwer nadal egzekwuje limit bez JavaScript. Zaktualizowano specyfikację SESS-07, plan, T015 i README.

Weryfikacja:

- Pełny pytest: **265 passed in 47.53s**. Dziewięć nowych przypadków w `tests/security/test_session_status.py`: sesja ADMIN i dokładna granica 15 minut mimo wielokrotnego odpytywania, aktywność drugiej karty, skrócenie polityki, wygaśnięcie hasła, ograniczone konteksty INITIAL/RESET i ich terminy, anonimowy dostęp bez tworzenia sesji, brak cache, metoda GET, włączenie skryptu i nieprawidłowy czas aktywności.
- Skrypt `static/js/session.js` wykonany w Node z symulowanym DOM/zegarem/fetch: przekierowanie po wygaśnięciu, brak żądań przy samym odliczaniu, odnowienie w innej karcie, ukrycie treści offline i przywrócenie po weryfikacji, przejście do wymaganej zmiany hasła oraz odrzucenie wadliwej odpowiedzi. Lokalny harness: `.tools/check-session-script.cjs` (ignorowany). Nie wykonywano dodatkowej ręcznej próby przeglądarkowej.
- Ruff, formatowanie 86 plików, `node --check static/js/session.js`, `manage.py check` i `git diff --check`: PASS.

## T036 Modele i ustawienia ochrony logowania

Data: 2026-10-29. Dodano `login_failure_limit=5`, `LOGIN_LOCK_SECONDS=900`, `LoginAttemptState` (unikalny HMAC loginu po strip/casefold, licznik, termin, wersja) i minimalny `SecurityEvent` (zamknięte kategorie, korelacja HMAC, czas). Model i baza wymuszają poprawne zakresy; brak pól na hasła, tokeny lub surowe loginy. Migracja `0004_login_protection` jest addytywna i nie wprowadza jeszcze limitu IP. Zmiana klucza Django zmienia korelację HMAC, co wymaga traktowania rotacji jako resetu tych liczników.

Weryfikacja: 45 testów modeli logowania i ustawień PASS; w tym unikalność znormalizowanej tożsamości, błędne progi, ograniczenia bazy, dozwolone kategorie oraz migracje pustego schematu i istniejących danych. Test porównuje wszystkie pola użytkownika, historii, poświadczenia tymczasowego, dokumentu i dotychczasowej polityki przed i po migracji. Ruff, formatowanie, kontrola Django i zgodności migracji: PASS. Lokalnej bazy użytkowniczki nie migrowano; zostanie przygotowana po zakończeniu E8.

## T037 Atomowy limit prób dla konta

Data: 2026-10-29. `attempt_login()` obsługuje błędy dla istniejących i nieistniejących loginów, wspólną normalizację, próg z aktualnej polityki, blokadę na 900 sekund, brak jej odnawiania i zerowanie po sukcesie lub końcu. Nie zmienia administracyjnego stanu konta ani wcześniej otwartych sesji. Logowanie używa atomowej finalizacji licznika, ponownej kontroli snapshotu konta/poświadczenia i zapisu pełnego albo ograniczonego kontekstu. Weryfikacja Argon2 odbywa się poza blokadą zapisu, także przy haśle tymczasowym. Dotychczasowa samodzielna usługa konsumpcji nadal zachowuje pełną weryfikację sekretu.

Przeniesiono planowane w T040 rozdzielenie walidacji pól od uwierzytelnienia do T037, aby bramka blokady poprzedzała sprawdzenie hasła. T040 doda honeypot i CAPTCHA. Wspólny fixture plikowej bazy przeniesiono do `tests/conftest.py`; stary test migracji dostał jawne przygotowanie historycznej polityki, aby nie zależał od kolejności testów transakcyjnych.

Weryfikacja: pełny zestaw 297 testów PASS. Nowe testy obejmują ADMIN/INITIAL, stałe i tymczasowe hasła, nieistniejący login, dokładne granice czasu, zmianę progu podczas weryfikacji, reset poświadczenia po sprawdzeniu hasła, brak inkrementacji dla błędów pól/CSRF oraz zachowanie istniejącej sesji. Rzeczywiste oddzielne połączenia SQLite potwierdzają brak utraty inkrementacji, pierwszeństwo blokady wobec równoległego poprawnego hasła oraz jednorazową konsumpcję przy dwóch równoległych logowaniach. Testy sprawdzają brak Argon2 wewnątrz transakcji zapisu. Ruff, formatowanie 97 plików, kontrola Django, zgodności migracji i diff: PASS.

## T038 Panel progu i komunikat czasu blokady — zakończenie E8

Data: 2026-10-29. Panel ustawień ma pole `login_failure_limit` z objaśnieniem odrębności od bezczynności sesji. Tylko pełna sesja ADMIN może odczytać lub zapisać ustawienia. Formularz logowania pokazuje pozostałe sekundy zaokrąglone w górę i M:SS; serwer egzekwuje termin bez JavaScript. `static/js/login-lock.js` odlicza lokalnie, uwzględnia powrót do karty, zatrzymuje licznik po końcu i nie wykonuje żadnych żądań, zapisu poświadczeń ani automatycznego wysłania formularza.

Weryfikacja: **311 testów pytest PASS w 146,02 s**, w tym 14 nowych przypadków HTTP T038. Osobno **4 testy JavaScript PASS** (`node --test tests/js/login-lock.test.cjs`) wykonują rzeczywisty skrypt z symulowanym DOM/zegarem: dokładna granica, powrót do karty, zachowanie pozostałego czasu i nieprawidłowe dane. Testowe środowisko nie udostępnia fetch, storage ani wysyłania formularza. Testy HTTP potwierdzają uprawnienia wszystkich ról, CSRF, odrzucenie niepoprawnych progów bez zmiany ustawień, komunikat dla znanych i nieznanych loginów, brak hasła w HTML, brak cache i brak zmiany licznika/terminu podczas blokady. Ruff, formatowanie, kontrola Django, zgodności migracji, składni JS i diff: PASS. Odbioru przeglądarkowego/zrzutów T053 jeszcze nie wykonywano.

Zastosowano migrację `security.0004_login_protection` do lokalnej bazy, po kopii SQLite w ignorowanym `.tools/backups/before-e8-*.sqlite3`. Porównano dotychczasowe kolumny i wiersze wszystkich istniejących tabel z kopią. Konta (w tym hashe), dokumenty, poświadczenia, ustawienia i sesje pozostały niezmienione; dopuszczono dodane automatycznie wpisy `django_content_type` i `auth_permission` nowych modeli. Próg lokalny wynosi 5. Nie wykonywano prób logowania do rzeczywistych kont użytkowniczki.

M2-AC-01–04 mają wynik PASS automatyczny w `docs/module-2/acceptance.md`. T036–T038 zamykają E8; kolejne jest T039 w E9. Nie dodawano jeszcze CAPTCHA, honeypotu, pułapek Canarytokens ani limitu IP.

## T039 Adapter Turnstile i konfiguracja środowisk

Data: 2026-10-29. Dodano adapter Siteverify z HTTPS, timeoutem 5 sekund, zakazem przekierowań i limitem odpowiedzi 16 KiB. Serwer wymaga ścisłego sukcesu, hosta, akcji i świadomego strefy czasu challenge_ts: 0 <= wiek < 300 sekund. Brak/błąd konfiguracji, fałszywy/wygasły/zużyty token lub awaria oznaczają odmowę. Migracja 0005 dodaje CaptchaRedemption: unikalny SHA-256 zaakceptowanego tokenu i termin; atomowy zapis daje dodatkową ochronę przed replay i czyści wygasłe wpisy. Surowy token nie jest zapisywany. Zmiana modelu została najpierw opisana w specyfikacji 0.2 i planie 0.2.

Konfiguracje local/production odczytują TURNSTILE_SITE_KEY, TURNSTILE_SECRET_KEY i TURNSTILE_ALLOWED_HOSTNAMES, test pozostaje izolowany. Produkcja odrzuca brak konfiguracji, wildcardy i oficjalne klucze testowe; nie ma przełącznika omijającego walidację. Filtr raportowania ukrywa token z POST, sekret dostawcy i przyszły URL Canarytokens. `.env.example` zawiera wyłącznie puste klucze.

Weryfikacja: 49 testów adaptera i ustawień PASS. Obejmują granicę 300 sekund, niewłaściwy host/akcję, replay, brak tokenu, powtórzone pola, błędy sieci/JSON/statusu, zbyt dużą odpowiedź, konfigurację produkcji i redakcję sekretów. Ruff, formatowanie, kontrola Django i zgodności migracji: PASS. Nie wykonywano połączeń do Cloudflare i nie zmieniano prywatnego .env. Integrację formularzy dodadzą T040–T041; rzeczywista konfiguracja i odbiór przeglądarkowy pozostają w T053.

## T040 CAPTCHA i honeypot logowania

Data: 2026-10-29. Formularz ma opcjonalny HiddenInput website z wyłączonym autocomplete, poza nawigacją klawiaturą. Wypełniona pułapka odrzuca próbę przed dostawcą i hasłem. Następne bramki to aktualna blokada, CAPTCHA i atomowe logowanie T037. Odmowa CAPTCHA/honeypotu zapisuje tylko kategorię i HMAC, bez zwiększenia licznika haseł. Wspólny widget ma polskie komunikaty, przycisk ponowienia, obsługę wygaśnięcia/błędu i BFCache; nowy HTML po błędzie otrzymuje nowe wyzwanie bez zwracania haseł/tokenów. Brak konfiguracji jest widoczny i nie omija ochrony.

Weryfikacja: 40 testów logowania, CAPTCHA, sesji i limitów PASS, w tym rzeczywiste wyścigi SQLite. Nowe testy bez auto-tokenów sprawdzają brak/niepoprawny token, honeypot przed dostawcą/hasłem, blokadę przed dostawcą, replay, CSRF i brak konfiguracji. Ruff, formatowanie, kontrola Django/migracji i składni JS: PASS. Dostosowanie istniejących testów wykonano już w T040 (część planu T042), ponieważ od tej chwili wymagają tokenów: jawna fixture captcha_success w wybranych modułach nadaje unikalny token do POST, podmienia wyłącznie transport i nadal wykonuje prawdziwe kontrole adaptera oraz rejestr zużycia. Nie ma autouse, obejścia HTTP ani zmiany kodu produkcji na potrzeby testów.

Instrukcja konfiguracji i pierwszego logowania ADMIN: `docs/module-2/turnstile.md`. Nie dodawano kluczy do prywatnego .env i nie wykonywano realnych wyzwań Cloudflare. T041 ochroni formularze zmiany hasła; T042 uzupełni testy jednorazowości i skryptu.

## T041 CAPTCHA w każdej ścieżce zmiany hasła

Data: 2026-10-29. Formularze password/change i password/required korzystają ze wspólnego widgetu, odpowiednio akcji password_change i password_required. Wymagana zmiana obejmuje INITIAL, RESET oraz EXPIRED. Walidacja CAPTCHA następuje przed usługą zmiany hasła; odmowa zapisuje jedynie kategorię zdarzenia i korelację HMAC. Poprawna zmiana nadal unieważnia sesje i wymaga ponownego logowania. Token jest objęty maskowaniem parametrów debugowania.

Weryfikacja: 36 testów CAPTCHA hasła, istniejących formularzy i ochrony sesji PASS. Nowych 16 przypadków obejmuje cztery konteksty: brak, błąd i ponowne użycie tokenu logowania nie wywołują usługi, nie zmieniają żadnego pola użytkownika, historii lub poświadczenia tymczasowego; poprawny token zmienia hasło i kończy sesję. HTML nie zwraca żadnego wpisanego hasła. Ruff, formatowanie i kontrole Django/migracji: PASS.

Instrukcja `docs/module-2/turnstile.md` obejmuje konfigurację przed pierwszą zmianą ADMIN, awarię dostawcy oraz lokalne komendy operatora, które pozostają bez widgetu. Nie zmieniano ich działania ani prywatnego .env. Rzeczywiste klucze i odbiór przeglądarkowy pozostają osobnym T053.

## T042 Jednorazowość tokenów i regresja formularzy — zakończenie E9

Data: 2026-10-29. Uzupełniono HTTP testy granicy 300 sekund, powtórzonych pól, timeoutu dostawcy, cross-form replay i świeżego tokenu o niewłaściwej akcji. Błąd reguł hasła zużywa zweryfikowany token, a kolejne wysłanie wymaga nowego wyzwania. Równoległe żądania na osobnych połączeniach SQLite, z dwoma jednoczesnymi odpowiedziami sukcesu dostawcy, dopuszczają dokładnie jedną sesję i jeden wynik licznika. Adapter ponownie sprawdza czas wewnątrz transakcji oraz odrzuca wadliwy Unicode i nadmiernie zagnieżdżony JSON.

Weryfikacja: **374 testy pytest PASS w 91,20 s** oraz **8 testów JavaScript PASS** (cztery istniejące odliczania i cztery widgetu). Testy skryptu wykonują rzeczywisty plik captcha.js z kontrolowanym DOM: pojedyncze renderowanie, ponowienie, wygaśnięcie, timeout, BFCache, błąd skryptu/dostawcy i komunikaty bez tokenów. Brak dostępu do storage i automatycznego wysłania formularza w środowisku testowym. Pełna regresja zachowuje role, hasła, ograniczone konteksty, limit prób i bezczynność. Ruff, formatowanie, kontrola Django, zgodności migracji, składni JS i diff: PASS.

Zastosowano lokalnie migrację 0005 po kopii SQLite `.tools/backups/before-e9-*.sqlite3`; wszystkie dotychczasowe dane zachowano, dodano wyłącznie tabelę rejestru zużycia oraz wpisy typów/uprawnień Django. Prywatny .env pozostaje niezmieniony, klucze nie są skonfigurowane. Nie wykonywano połączeń Siteverify ani rzeczywistych wyzwań. M2-AC-05–07 mają wynik automatyczny, a realny odbiór i zrzuty pozostają w T053; instrukcja dla operatora to `docs/module-2/turnstile.md`.

T039–T042 zamykają E9. Następne jest T043 w E10; nie rozpoczynano go w ramach tego polecenia.

## T043 Rejestr pułapek i dostarczanie sygnałów

2026-11-10. Migracja 0006 dodaje rejestr tożsamości oraz sygnał powiązany unikalnie z incydentem. Komenda register_canary rezerwuje znormalizowany login, a ścieżki zapisu kont sprawdzają kolizje w transakcji. Operator podaje endpoint HTTPS i dokładny dozwolony host w konfiguracji. Komenda dostarczania atomowo przejmuje wpis, wykonuje żądanie poza transakcją i podejmuje do trzech prób w odstępach co najmniej minuty. Po niejednoznacznym timeout może wystąpić powtórne powiadomienie.

54 testy PASS (rejestr, kolejka, modele i zarządzanie kontami). Transport dostawcy zastąpiono atrapą.

## T044 Wykrywanie użycia konta-pułapki

2026-11-10. Po CSRF i walidacji loginu próba użycia zarezerwowanej tożsamości atomowo zapisuje incydent i kolejkuje sygnał. Odpowiedź odmawia dostępu przed CAPTCHA, honeypotem i blokadą. Zdarzenie zawiera kategorię, czas i skrót korelacyjny loginu.

386 testów pytest oraz 8 testów JavaScript PASS. Migracja 0006 zastosowana lokalnie po wykonaniu kopii SQLite. T046 wymaga potwierdzenia dwóch rzeczywistych powiadomień.

## T045 Dokument Word Canarytokens

2026-11-12. Użytkowniczka podała lokalny plik w Downloads poza repozytorium. Odczyt ZIP/XML potwierdził dokument Word, zewnętrzną relację obrazu do domeny Canarytokens oraz brak projektu VBA. SHA-256 pliku wynosi `05a707494a17cbfed3b9735a418e599891bbe3cd1301c657c8c3edbb8ed6c849`. Kontrola struktury odbyła się lokalnie. Odbiór powiadomienia z otwarcia w Wordzie pozostaje zadaniem T046.

Kontrola ustawień pokazała brak obu kluczy CANARY_HTTP_TOKEN_URL i CANARY_ALLOWED_HOSTS w zapisanym .env oraz brak zarejestrowanej pułapki i sygnałów. Dokończenie demonstracji wymaga zapisu konfiguracji przez użytkowniczkę i autoryzacji wyzwolenia alertów. Aktywny token, URL i dokument pozostają poza wersjonowaną dokumentacją.

## T046 Demonstracja w toku — 2026-11-12

Użytkowniczka autoryzowała wyzwolenie obu alertów. Adres HTTP tokenu w prywatnym .env skorygowano z http na https dla tego samego skonfigurowanego hosta. Zarejestrowano syntetyczny login e10-proba i wykonano POST przez klienta HTTP Django z rzeczywistą kontrolą CSRF. Logowanie odrzucono, incydent i sygnał zapisano. Jedno żądanie do rzeczywistego endpointu zakończyło się statusem sent po pierwszej próbie o 2026-11-12T15:09:41+01:00. Oczekuje potwierdzenie odbioru wiadomości i zanonimizowany dowód.

Dokument wywołano przez Eksplorator. Word udostępnił okno pliku z tytułem wskazującym widok chroniony. Próby sterowania oknem przekraczały limit czasu, a podgląd nie potwierdził wyświetlenia zawartości. Potwierdzenie wyzwolenia i odbioru alertu dokumentowego wymaga udziału użytkowniczki. T046 pozostaje otwarte.

### Potwierdzenie odbioru T046

2026-11-12 użytkowniczka potwierdziła w rozmowie otrzymanie obu alertów. Wymagane do zamknięcia zadania zanonimizowane zrzuty z czasami wiadomości pozostają do dołączenia.

### Zamknięcie T046 i E10

2026-11-12 dołączono oryginalne zrzuty przekazane przez użytkowniczkę. Web bug wskazuje odbiór o 15:12, MS Word o 15:18. Zrzuty pokazują typ tokenu i godzinę wiadomości. Data demonstracji i strefa Europe/Warsaw wynikają z przebiegu testu. Dokładna godzina otwarcia dokumentu pozostaje nieustalona. Zrzuty kończą się przed wartościami adresów IP i nie ujawniają odbiorcy, aktywnych URL-i ani identyfikatorów tokenów. Publiczny adres nadawcy dostawcy pozostaje widoczny. Kopie PNG porównano bajtowo ze źródłami. Dowody znajdują się w `docs/module-2/evidence/`.

T046 ukończono, a kryteria M2-AC-08–09 mają wynik PASS dla rzeczywistego odbioru. E10 zamknięto po czterech zadaniach. Najbliższe zadanie to T047 w E11. Zakres końcowej zmiany obejmuje dokumentację i dowody, kod aplikacji zachowuje wynik ostatniej regresji 386 pytest i 8 JavaScript PASS.

## T047 Ograniczony skrypt symulujący bota

2026-11-12. Dodano scripts/simulate_bot.py. Własna instancja WSGI wiąże losowy port wyłącznie 127.0.0.1 i korzysta z tymczasowej bazy oraz syntetycznych kont. Skrypt wymusza osobny proces przed konfiguracją Django i używa config.settings.test. Scenariusze wykonują prawdziwe GET/POST z cookies i CSRF. Transport Siteverify jest kontrolowaną atrapą w procesie laboratorium, a adapter, rejestr zużycia i usługi aplikacji pozostają rzeczywiste. Tokeny i hasła występują wyłącznie w pamięci testu.

CLI ogranicza próby konta do 2–10, przerwę do 0,2–2 sekund, timeout do 3 sekund, całość do 40 żądań. Proxy otoczenia są wyłączone dla transportu loopback, przekierowania zatrzymane. Przebieg domyślny obejmuje 11 scenariuszy i 13 żądań, w tym replay i dokładną granicę 900 sekund z kontrolowanym zegarem. Raport zawiera rzeczywiste statusy, kategorie zdarzeń i stan licznika.

Weryfikacja T047 obejmuje 12 testów CLI/transportu, granice 2 i 10 prób, błędne parametry, obcy host, budżet żądań i odmowę uruchomienia przy istniejącej konfiguracji Django. Dane laboratorium usuwane są po jego zakończeniu. Powtarzalny przebieg i zestawienie wyników są zakresem T048.

## T049 Pełna regresja — zakończenie E11

2026-11-12. Pełny zestaw **399 pytest PASS w 404,32 s** i **8 JavaScript PASS**. Sprawdzono Ruff, formatowanie, Django w konfiguracji testowej, zgodność migracji i workflow przez actionlint 1.7.12. Nowy test kolejki synchronizuje dwóch pracowników na tym samym odczycie sygnału i potwierdza dokładnie jedną próbę dostarczenia poza transakcją bazy. Kontrola wykorzystuje oddzielne połączenia do plikowej SQLite.

Workflow Windows/Linux obejmuje wszystkie nowe testy CLI i jawny krok Node.js 24 dla testów skryptów. Oficjalny tag setup-node v7 zweryfikowano przez git ls-remote i przypięto identyfikator 949feb2413d6458794dcd2491c4babbbce0c15c1. Macierz wymagań, plików testowych i stanu usług znajduje się w docs/module-2/regression.md. Wyniki są lokalne, wykonania zdalnego CI jeszcze nie uruchamiano.

T047–T049 zamykają E11. E12 obejmuje opcjonalne T050–T051. Dalszy podstawowy zakres to E13 od T052.

## T050 Stan i polityka limitu IP

2026-11-12. SecuritySettings otrzymało ip_limit_enabled=False i ip_failure_limit=20 z walidacją w modelu, bazie i panelu. IPAttemptState jest odrębnym licznikiem o kluczu HMAC-SHA256, bez surowych adresów. Funkcja bierze tylko REMOTE_ADDR, normalizuje IPv6 oraz IPv4-mapped IPv6 i odrzuca adresy niepoprawne lub ze strefą. Specyfikacja i plan 0.3 opisują odmowę dla niepoprawnego adresu oraz zachowanie stanu przy przełączaniu opcji. Egzekwowanie HTTP jest zakresem T051.

44 testy polityki, panelu i migracji PASS. Test migracji 0006→0007 porównuje dotychczasowe pola polityki, konta, incydenty, rejestr pułapek i kolejkę. Dostęp panelu sprawdzono dla ADMIN i czterech pozostałych ról oraz z kontrolą CSRF. Odrzucane są błędne progi, a zapis IPv4 i IPv4-mapped IPv6 daje wspólny klucz odrębny od klucza konta.

## T051 Integracja limitu IP — zakończenie E12

2026-11-12. Bramka używa REMOTE_ADDR przed CAPTCHA, a finalizacja ponownie sprawdza aktualną politykę i obie blokady we wspólnej transakcji, w kolejności IP → konto. Sukces zeruje tylko licznik konta. Zmiana loginu lub X-Forwarded-For nie omija limitu. Aktywne blokady nie są przedłużane; formularz pokazuje późniejszy termin, a istniejące sesje działają dalej według modułu 1.

15 testów integracji IP i 13 testów CLI PASS. Obejmują granice ±1 mikrosekunda, wiele loginów, kanonizację, błędny adres, zmiany polityki, zachowanie istniejącej sesji, inkrementacje z dwóch połączeń SQLite i blokadę wobec trwającego poprawnego logowania. Laboratorium --ip-protection wykonało 16 scenariuszy i 19 żądań HTTP, wszystkie PASS. Transport Siteverify jest kontrolowany, a zegar przesuwany jawnie; nie zastępuje to T053. Dowód: docs/module-2/evidence/e12-ip-bot-results.json; raport i ryzyko wspólnego IP: docs/module-2/ip-limit.md.

Pełna regresja **435 pytest PASS w 107,66 s**, **8 JavaScript PASS**. Ruff, formatowanie 93 plików, Django check, makemigrations --check --dry-run i actionlint 1.7.12 PASS. Workflow Windows/Linux obejmuje nowe testy przez pełny pytest; zdalnego CI nie uruchamiano.

Migrację 0007 zastosowano w lokalnej bazie po wykonaniu kopii w ignorowanym .tools/backups/. Porównano wszystkie dotychczasowe kolumny i wiersze poza rejestrem migracji; dopuszczono jedynie nowe typy treści i uprawnienia Django. Konta, hasła, dokumenty, sesje, polityka oraz dane pułapek i kolejki zachowane. Nowe ustawienia pozostają ip_limit_enabled=False oraz ip_failure_limit=20. E12 ukończono; dalsze zadania T052–T055 należą do E13.

## T052 Instalacja i odtworzenie modułu 2

2026-11-12. Nowa instrukcja docs/module-2/setup.md obejmuje konfigurację lokalną i publiczną, ADMIN, Turnstile, pułapki, bot, progi, awarie i retencję. README otrzymało odsyłacz z zachowaniem zastanych notatek. Przykład .env nie zawiera kluczy. Komenda purge_security_events domyślnie tylko wyświetla kandydatów; --execute usuwa stare bezpieczne zdarzenia oraz wygasłe skróty CAPTCHA, zachowuje pending/error i liczniki. Dwa testy podglądu, usuwania i dokładnej granicy 7 dni PASS.

## E13 — postęp T053–T055, odbiór jeszcze otwarty

2026-11-12. Pełny wynik po T052: **437 pytest PASS w 127,21 s** i **8 JavaScript PASS**. Ruff, formatowanie, Django check, makemigrations --check --dry-run i actionlint PASS. W odrębnej instancji QA przeprowadzono rzeczywiste interakcje formularza w przeglądarce: odmowa bez kluczy/tokenu, brak hasła w odpowiedzi, Tab login→hasło, niewidoczny honeypot, zasiana blokada z malejącym odliczaniem, telefon 390×844 bez przewijania poziomego. Licznik blokady pozostał 5, zdarzeń credential_failure nie przybyło. Zrzuty i pomiar zapisano w docs/module-2/evidence/e13-*. Protokół ui-acceptance.md jawnie odróżnia to od odbioru prawdziwego widgetu.

## T053 Rzeczywisty odbiór Turnstile zakończony

2026-11-12. Użytkowniczka zapisała rzeczywiste klucze w .env. Pierwszy token był prawidłowy po stronie dostawcy, ale opóźniony o około 187 sekund zegar Windows powodował odmowę tokenu z przyszłości. Po osobistej synchronizacji i nowym wyzwaniu nastąpiło poprawne logowanie. Nie zmieniano walidacji czasu ani kodu aplikacji. Rzeczywiste Siteverify potwierdziło localhost i właściwą akcję.

Po odświeżeniu wygasłych sesji przygotowano odrębne sesje QA na portach 8020–8023. Dla samej QA ustawiono 60 minut bezczynności; właściwa baza pozostała bez zmian. Użytkowniczka wpisała nowe hasła w VOLUNTARY, INITIAL, RESET i EXPIRED i zalogowała się ponownie. Porównanie prywatnego snapshotu z bazą potwierdza zmianę hasha, wzrost wersji, PERMANENT oraz pełną sesję aktualnej wersji dla czterech kont. Publiczny wynik zawiera tylko wartości logiczne i liczniki historii, bez sekretów. Dowód: docs/module-2/evidence/e13-password-results.json. Zrzuty formularzy z rzeczywistym widgetem i końcowy pulpit sprawdzono wizualnie. Protokół UI jawnie odróżnia realne operacje, zasiany stan blokady i automatyczne testy negatywne. T053 ukończono; przejście do T054.

## Kontrola dokumentacji technicznej

2026-11-12. Zweryfikowano spójność instrukcji, lokalnych odsyłaczy, specyfikacji i macierzy kryteriów. Zachowano 20 zakończonych zadań oraz dowody testów automatycznych i rzeczywistego odbioru. Kod aplikacji i testy pozostają bez zmian.

## T056 Model dziennika audytu

2026-11-30. Dodano `apps/audit` z tabelą `AuditEvent`, zamkniętym katalogiem akcji, wyników i powodów, minimalnymi snapshotami aktora/celu, UTC, IP i HMAC korelacji. Snapshoty nie mają kaskady z kontami. Migracja 0002 zapisuje jawny początek nowej historii; nie kopiuje niepełnych dawnych incydentów. Indeksy wspierają czas/ID, aktora, cel i reguły detekcji. Ochrona przed modyfikacją oraz wspólny recorder należą do T057, integracje przepływów do E15.

`pytest tests/audit/test_models.py -q`: **20 PASS**. Testy obejmują walidację, ograniczenia bazy, UTC, przetrwanie zmian/usunięcia konta oraz migracje z pustą i istniejącą syntetyczną bazą z porównaniem danych modułów 1–2. Django check i makemigrations --check --dry-run PASS. Lokalna baza użytkowniczki na tym kroku nie była zmieniana.

## T057 Bezpieczny zapis i niezmienność audytu

2026-11-30. `recorder.py` przyjmuje jawny kontekst konta/celu i wyłącznie `REMOTE_ADDR`; nie odczytuje formularzy, cookies, nagłówków proxy ani parametrów URL. Nieznane loginy mają tylko HMAC. Metadane są walidowane przez typowane listy pól, włącznie ze strukturą zmian niesekretnych ustawień. Opisy pochodzą z katalogu, etykiety są oczyszczane ze znaków sterujących, HTML pozostaje zwykłym tekstem przeznaczonym do escaping. Czas pochodzi z serwera.

`audited_operation` zatwierdza zmianę i sukces razem; oczekiwana odmowa wycofuje zmianę i zapisuje jeden bezpieczny błąd. Niedostępny zapis podnosi ogólny `AuditUnavailable`, wycofuje zmianę i zapisuje tylko stały kod diagnostyki bez tekstu wyjątku. Model i QuerySet zabraniają edycji/usuwania; triggery SQLite blokują także surowe UPDATE/DELETE i podmianę `INSERT OR REPLACE`. Snapshoty aktora/celu nie są FK, więc kasowanie kont nie ma kaskady do audytu. Jedynie fixture pytest demontuje i odtwarza triggery podczas technicznego flush całej bazy testowej; w aplikacji nie istnieje takie obejście.

**62 testy audytu PASS; pełny pytest 499 PASS w 121,98 s; 8 JavaScript PASS.** Ruff, format 147 plików, Django check i zgodność migracji PASS. Pierwszy przebieg pełnej regresji zatrzymano z powodu blokowanego przez sandbox lokalnego socketpair asyncio; właściwy wynik pochodzi z ponowienia z dostępem loopback. Nie zmieniano testów aplikacji w celu ominięcia ograniczenia środowiska. Integracje biznesowe pozostają w E15, checkpointy SHA-256 w E17.

## T058 Retencja i konfiguracja — zakończenie E14

2026-11-30. Retencja modułu 2 nadal używa wyłącznie `SecurityEvent`, `CanarySignal` i wygasłych odcisków CAPTCHA. Test podglądu oraz `--execute` zachowuje 30-dniowy wpis audytu, pełny snapshot tabeli i plik kontrolny katalogu integralności, pending/error oraz liczniki ochrony. Komenda wyjaśnia zakres w pomocy. Nowy audyt i jego przyszłe alerty nie mają automatycznego czyszczenia.

Konfiguracja lokalna domyślnie wskazuje ignorowany `.runtime/audit-integrity`; produkcja wymaga jawnej ścieżki bezwzględnej. Start odrzuca brak aplikacji audytu, `AUDIT_ENABLED`, wyłączenie UTC-aware czasu, routing bazy oraz niedozwolony katalog. Publiczne static/media, wersjonowane ścieżki i plik zamiast katalogu są niedozwolone. Walidacja konfiguracji nie otwiera bazy i nie tworzy jeszcze plików SHA-256. Testy ustawień produkcyjnych nadal nie wczytują `.env`.

`check_audit` kontroluje kompletne definicje trzech triggerów; recorder sprawdza je przy każdym zapisie w transakcji. Brak/podmiana triggera kończy się `audit.E001` w komendzie lub `AuditUnavailable` przy zapisie, bez fałszywego sukcesu. Kontrola schematu jest osobną komendą po migracji, dzięki czemu pierwszy `migrate` na pustej bazie działa z włączonymi standardowymi kontrolami. Nowy test uruchamia cały ten przepływ w osobnym procesie. Nie jest to kontrola kryptograficzna — ta należy do E17.

Końcowy wynik: **528 pytest PASS w 91,66 s; 8 JavaScript PASS**. Ruff, format 155 plików, Django check i makemigrations --check --dry-run PASS. Ignorowanie `.runtime/` i `.env` potwierdzono przez `git check-ignore`. Wynik jest lokalny; zdalnego CI ani push nie wykonywano.

W lokalnej bazie zastosowano audit 0001–0003 po spójnej kopii przez SQLite backup API w ignorowanym `.tools/backups/`. Porównanie wszystkich 19 dotychczasowych tabel potwierdziło zachowanie danych; rejestr migracji, typy treści i uprawnienia dostały wyłącznie nowe pozycje. Nowy dziennik ma jeden systemowy wpis rozpoczęcia historii. `showmigrations audit` oraz `check_audit` PASS. Prywatne skróty porównawcze i kopia pozostają lokalnie, poza Git.

Instrukcja operatora: `docs/module-3/setup.md`. T056–T058 zamykają E14; następne zadanie to T059 w E15. Przeglądarka, dzienne sumy i reguły detekcji nie są częścią wykonanego etapu.

## T059 Audyt uwierzytelniania i sesji

2026-11-30. Zapisano wynik logowania, uzyskanie INITIAL/RESET/EXPIRED, odmowy formularza/CAPTCHA/honeypotu, blokady konta/IP i próby w blokadzie oraz incydent pułapki. HMAC koreluje nieznany login bez jego nazwy; znane konto jest celem nieudanej próby, nie uwierzytelnionym aktorem. Sukces i zapis sesji oraz konsumpcja poświadczenia mają wspólną transakcję z audytem. Incydent Canarytokens i kolejka również wycofują się przy błędzie audytu, bez wysyłania rzeczywistych alertów.

Wylogowanie i unieważnienie najpierw usuwają dostęp. Niepowodzenie audytu nie przywraca sesji. Powtórny polling po zakończeniu nie tworzy kolejnych zakończeń. Rotacja klucza przy logowaniu albo przejściu do wygasłego hasła nie tworzy fikcyjnego wylogowania. Awaria audytu przy degradacji sesji do EXPIRED daje kontrolowane 503 i odbiera dostęp.

`tests/audit/test_authentication.py`: **22 PASS**; celowane testy dawnych przepływów logowania, sesji, CAPTCHA, IP i pułapek PASS. Sprawdzono rollback sesji/zużycia poświadczenia przy awarii, rozdzielenie bramek od błędnych poświadczeń i brak sekretów w wpisach. Ruff, Django check i zgodność migracji PASS. Nie ma nowych migracji. Hasła i inne operacje administracyjne należą do T060–T062.

## T060 Audyt zmian haseł i poświadczeń

2026-11-30. Formularze standardowy/INITIAL/RESET/EXPIRED oraz serwis zmiany zapisują dokładnie jeden `password_change` na kwalifikującą próbę. Błędy pól, starego hasła, potwierdzenia i polityki mają stałe kody; sukces powstaje w transakcji z hashem, historią, wersją i unieważnieniem poświadczeń. Hashowanie pozostaje przed blokadą zapisu SQLite. Odmowa serwisu jest audytowana po rollback. Wydanie/reset poświadczenia tworzy `credential_issued` bez sekretu, a awaria audytu wycofuje nową generację i unieważnienie starej.

Adapter CAPTCHA zachowuje dotychczasowy bool API, ale rozróżnia wewnętrznie accepted/invalid/unavailable. Odrzucony token jest błędem kwalifikującym, awaria sieci/dostawcy/konfiguracji ma kod `captcha_unavailable`. Ani błąd audytu, ani konflikt infrastruktury nie udaje udanej operacji lub zwykłego błędu użytkownika. GET i odrzucony CSRF nie tworzą `password_change`.

**38 nowych testów audytu haseł PASS**; wspólny zestaw z audytem logowania i CAPTCHA: **68 PASS**. Regresja usług haseł, poświadczeń, formularzy, adaptera i współbieżności: **90 PASS**. Testy czterech kontekstów porównują pełny stan konta/historii/poświadczeń po odmowie i awarii oraz sprawdzają brak hashy, haseł i tokenów w audycie. Ruff, Django check i makemigrations --check --dry-run PASS; brak nowych migracji.

## T061 Audyt administracji i operatora

2026-11-30. Konta, role i ustawienia mają transakcyjne wpisy sukcesu oraz bezpieczne wpisy walidacji po rollback. Wykonawca i konto docelowe są oddzielne, także po logicznym usunięciu. Zmiany danych osobowych zapisują jedynie nazwy pól, role — wartości z katalogu, a ustawienia — tylko allowlistę niesekretnych wartości przed/po. Niedozwolone role i wadliwe formularze nie zapisują surowych danych. Odmowy serwisów są oznaczane na wyjątku, aby T062 nie powieliło ich na poziomie HTTP.

Komendy `init_admin`, `recover_admin`, `register_canary` zapisują operatora systemowego z IP null/local. Sukces odzyskania i wydanie poświadczenia są wspólną transakcją; nowy sekret pojawia się na wyjściu dopiero po jej zatwierdzeniu. Rejestr pułapek używa w audycie tylko HMAC. Odmowa/awaria nie pozostawia nowego konta, zmienionej roli, blokady, poświadczenia ani ustawienia.

**19 nowych testów audytu administracji PASS; 49 PASS** we wspólnym zestawie z panelem i polityką IP. Regresja komend/modeli/ustawień/pułapek: **85 PASS**. Sprawdzono aktora/cel, typy diffów, zakaz nadania ADMIN, błąd każdego formularza oraz rollback pięciu klas operacji i trzech komend przy awarii audytu. Ruff, format 159 plików i zgodność migracji PASS. Nie wykonywano komend na rzeczywistych kontach użytkowniczki ani wysyłki alertów.

## T062 Odmowy dostępu i zakończenie E15

2026-11-30. Dodano jeden audyt odmowy w dekoratorach dostępu, ograniczonych kontekstach, panelu i dokumentach, także przy bezpośrednim wywołaniu serwisów. Kody zasobów/operacji i liczbowy ID są dozwolonym schematem; nie zapisujemy URL, query, dokumentu ani treści formularza. Wyjątek już zarejestrowany przez serwis nie jest ponownie rejestrowany przez middleware. Zachowano dotychczasowe 403 i 404, a zwykłe brakujące zasoby/URL nie są incydentami. Ukryte 404 sprawdzono na rzeczywiście usuniętym logicznie koncie i kontrolowanym 404 niedostępnego dokumentu, bez zmiany kontraktu widoków.

`tests/audit/test_access.py`: **26 PASS**. Wspólny zestaw z macierzą dokumentów, administracją i ochroną sesji: **76 PASS**. Uzupełniono cztery przypadki braku konfiguracji CAPTCHA, który także przy pustym tokenie jest niedostępnością infrastruktury, a nie błędem użytkownika. Katalog `docs/module-3/events.md` mapuje 24 wdrożone kody na źródła i testy; cztery przyszłe operacje dziennika/alertu są oznaczone jako niewdrożone.

Końcowa regresja **637 pytest PASS w 114,66 s; 8 JavaScript PASS**. Ruff, formatowanie, Django check i makemigrations --check --dry-run PASS. Zewnętrzny transport CAPTCHA jest kontrolowany w testach, realnych alertów nie wysyłano, lokalnych kont nie zmieniano. Nie ma nowych migracji ani zależności; schemat E14 pozostaje aktualny. Zdalnego CI i push nie uruchamiano.

T059–T062 zamykają E15, każdy z osobnym commitem. Następne zadanie: T063/E16. Przeglądarka, eksport, dzienne sumy i detekcja pozostają dalszym zakresem.

## T063 Przeglądarka dziennika

2026-11-30. `/management/audit/` jest dostępne tylko dla pełnej, aktualnej sesji ADMIN; prowadzi do niego nawigacja i pulpit. Filtry rozróżniają wykonawcę i konto docelowe, obejmują pełne dni UTC, akcję i wynik. Historyczne snapshoty pozostają wybieralne po usunięciu konta. Lista ma strony po 50, stabilne sortowanie czas/ID i podpisany zakres związany z filtrem, administratorem i wersją konta, ważny godzinę. Nowe zdarzenie nie przesuwa stron istniejącego zakresu. Ponowne zastosowanie filtrów/wczytanie najnowszych tworzy nowy zakres.

Wybranie i materializacja strony oraz `journal_viewed` mają wspólną transakcję z powtórną kontrolą aktora. Własny wpis jest poza snapshotem. Wadliwe filtry, duplikaty, strona i zakres dają walidację/400 i jeden bezpieczny wynik błędu; awaria audytu nie wydaje danych. HTML jest escapowany, metadane sprawdzane allowlistą, odpowiedzi prywatne/no-store.

**26 nowych testów listy PASS; wspólny zestaw z logowaniem i odmowami 63 PASS.** Testy potwierdzają granice UTC, actor/target, paginację z nowym wpisem, błędny podpis, zmianę wersji konta, puste wyniki, brak dostępu innych ról i rollback odczytu przy awarii. Ruff, Django check i zgodność migracji PASS. Brak nowych migracji. Eksport należy do T064, ręczna kontrola interfejsu do T065.

## T064 Eksport filtrowanego zakresu

2026-11-30. POST `/management/audit/export/` wymaga pełnej sesji ADMIN, CSRF i podpisanego zakresu z listy. Korzysta z tego samego selektora i ponownej kontroli aktora w transakcji. Eksportuje wszystkie pasujące strony do 10 000 rekordów; większy wynik odrzuca bez pliku i bez obcinania. `journal_exported` jest zatwierdzany przed wydaniem CSV i poza jego snapshotem. Błąd audytu nie zwraca danych. Nie są tworzone pliki serwerowe.

CSV ma UTF-8/BOM, średnik, cytowanie każdej komórki, stałe 16 kolumn i czasy UTC ISO 8601 z mikrosekundami. Wartości ryzykowne dla arkusza dostają widoczny prefiks `Tekst: `, także dla inicjatorów pełnej szerokości i maskujących białych znaków/cudzysłowów. Znaki sterujące w danych są zamieniane na spacje; poprawne separatory/cudzysłowy i polskie znaki zachowują wartość komórki. Niepoprawne metadane nie są ujawniane. Instrukcja i kolumny: `docs/module-3/journal.md`.

**27 nowych testów eksportu PASS; z listą 53 PASS.** Sprawdzono rzeczywistą granicę 10 000/10 001, zgodność ID/snapshotu, eksport wszystkich stron, POST/CSRF, inne role, awarię audytu, formuły ASCII/Unicode i cytowanie. Ruff PASS. Odbiór pobrania w przeglądarce oraz pełna regresja pozostają w T065.

## T065 Odbiór interfejsu i zakończenie E16

2026-11-30. Dodano 11 testów łączących wszystkie filtry i granice UTC z eksportem, wszystkie ograniczone konteksty ADMIN, wygaśnięcie podpisu, zmianę wersji konta po budowie formularza, escaping HTML i niepoprawne metadane. Awaria bazy podczas budowy/odczytu listy lub eksportu daje ogólne 503 bez danych SQL. Odmowa CSRF na chronionym widoku ma również prywatne no-store, nawet gdy wcześniejszy middleware przerwał obsługę.

W rzeczywistej przeglądarce, na osobnej syntetycznej bazie i sesji, sprawdzono paginację 50/17, sześć filtrów razem, puste wyniki, walidację dat, szczegóły wpisu, Tab/Enter oraz własne przewijanie tabeli na 390 px. Pobrany przyciskiem CSV dla snapshotu #69 zawiera cztery oczekiwane ID i 16 kolumn UTF-8/BOM. Wpis eksportu #71 potwierdza count 4 i pozostaje poza tym zakresem. Protokół i zrzuty: `docs/module-3/ui-acceptance.md`, `docs/module-3/evidence/e16-*`. Transport CAPTCHA był kontrolowany, nie deklarujemy nowego odbioru dostawcy.

Zestaw listy/eksportu: **64 PASS**. Pełna regresja: **701 pytest PASS w 117,74 s; 8 JavaScript PASS**. Ruff, format 172 plików, Django check i zgodność migracji PASS. Nie dodano migracji ani zależności; rzeczywistych kont i polityki nie zmieniano, alertów nie wysyłano. Zdalnego CI/push nie uruchamiano. T063–T065 zamykają E16, następne T066/E17.

## T066 Kanonizacja dziennych SHA-256

2026-11-30. Wersja 1 obejmuje wszystkie 15 pól AuditEvent, JSON UTF-8 z sortowaniem kluczy i bez NaN, UTC z mikrosekundami oraz ramkę 8-bajtowej długości. Każdy dzień ma count/last_id/SHA-256, inwentarz zachowuje zbiór dni. Brak automatycznej inicjalizacji plików. **19 testów PASS**, literalny niezależny wektor bajtów/digest, każda kolumna, Unicode/null, kolejność metadanych i granice UTC. Trwała publikacja należy do T067.

## T067 Trwałe checkpointy i recovery

2026-11-30. Dodano operacyjny AuditCheckpoint (migracja 0004), obowiązkowy backend SQLite z blokadą między procesami przed BEGIN, walidację chronionego prefiksu oraz publikację wszystkich zdarzeń zewnętrznej transakcji. Pending powstaje przed commit, pliki i inwentarz po nim, a potwierdzenie jest ostatnią instrukcją. Jawne init/recover nie przyjmują automatycznie dowolnej historii. Szczegóły i ograniczenia: docs/module-3/integrity.md.

**13 testów rzeczywistych transakcji i procesów PASS**: rollback, awaria przed commit, po commit, po podmianie dnia i inwentarza, nagłe zakończenie trzech procesów, równoległy zapis dwóch procesów, brak pliku, ingerencja w chroniony prefiks, odmowa ponownej inicjalizacji i dokładne recovery. Wspólny zestaw audytu, komend i wcześniejszej współbieżności: **307 PASS** przed dodaniem tych 13 testów. Ruff i format PASS. Baza użytkowniczki na tym kroku nie była zmieniana. Panel weryfikacji i pełna regresja pozostają w T068.


## T068 Pełna kontrola integralności — zakończenie E17

2026-11-30. POST/CSRF ADMIN i verify_audit_integrity sprawdzają cały dziennik/inwentarz, następnie zapisują wynik dla jawnego snapshotu. Zdrowy wynik ma aktualny checkpoint, a problem pozostawia zaufane pliki bez zmian i własny wpis systemowy. Kontrola nie naprawia braku sum ani ingerencji. Dokładny pending można rozszerzyć tylko o znany właśnie zapisany wynik kontroli, bez automatycznej publikacji, dzięki czemu jawne recovery nadal działa. Chronione widoki i bezpośrednie zmiany dokumentów odmawiają przy problemie; pulpit, kontrola, status sesji i odebranie dostępu pozostają dostępne. Obsłużono nieczytelny czas, wadliwy stan i przejściowe konflikty replace na Windows, bez fałszywego sukcesu.

**29 testów kontroli i 17 checkpointów PASS**, w tym role, wszystkie ograniczone konteksty, POST/CSRF, zmiana/usunięcie wpisu i całego dnia, brak/uszkodzenie sum, pending, kolejne własne wyniki i awarie. 19 testów kanonizacji PASS. Przeglądarka na osobnej syntetycznej bazie potwierdziła zdrowe kontrole 68/69, utrzymującą się ingerencję 70/71 z dniem UTC, brak inwentarza oraz Enter i telefon 390 px. Protokół i zanonimizowane dowody: docs/module-3/ui-acceptance.md, evidence/e17-*.

Pierwsza pełna regresja wykryła potrzebę jawnej inicjalizacji checkpointów w izolowanym skrypcie bota i konflikt mkdir w teście retencji. Poprawiono te elementy, zachowując wszystkie wcześniejsze scenariusze HTTP i zakres retencji. Ostateczny przebieg bieżącego kodu: **766 pytest PASS w 182,79 s; 8 JavaScript PASS**. Ruff, format 187 plików, Django check i makemigrations --check --dry-run PASS. Brak nowych zależności. Wynik lokalny, bez zdalnego CI/push i bez rzeczywistych alertów.

Lokalnie wykonano spójny backup SQLite, migrację audit.0004 oraz porównanie hashy wszystkich 17 dotychczasowych tabel danych; jedyne inne zmiany instalacyjne dotyczą rejestru migracji, typów i uprawnień nowego modelu. Jawna inicjalizacja dała intact, operatorowa kontrola również intact i dopisała własny wpis. Zachowano dodatkowo spójną kopię bazy i katalogu sum w ignorowanym .tools/backups. Nie zmieniano kont, haseł ani polityki. Materiały rzeczywistej bazy i sum nie są wersjonowane.

T066–T068 zamykają E17. Następne T069/E18; końcowy odbiór modułu pozostaje w E19.

Dodatkowa kontrola recovery w T068: pending ma HMAC prywatnym kluczem poza bazą, powiązanie ze starym manifestem i znanymi publikacjami. Odrzucane są podrobienie w samej SQLite, replay starego prawidłowego pending względem nowszych plików i brak klucza. Testy potwierdzają również recovery pierwszego bootstrapu oraz kontrolę i odtworzenie po częściowej publikacji. Klucz powstał lokalnie po sprawdzeniu bazy i istniejących plików; wykonano ponowną kontrolę intact i spójną prywatną kopię całego katalogu wraz z kluczem.

## T069 Detekcja błędnych logowań

2026-11-30. Migracje 0005–0006 dodają DetectionState/SecurityAlert, unikalność tożsamości i trwałych relacji oraz SQL protection alertów. Stała reguła 5/300 liczy wyłącznie zweryfikowane błędne poświadczenia z historii, normalizuje nieznane konta przez dotychczasowy HMAC i zachowuje okno po sukcesie. Recorder tworzy alert i stan w tej samej transakcji; checkpoint obejmuje zdarzenie źródłowe, alert i blokady. Model operacyjny jest poza retencją modułu 2.

**25 nowych testów PASS**: 4/5/6 prób, otwarta granica 300 sekund, sukces, rearm, oddzielne konta, przyszły czas/północ UTC, restart, dwa procesy, idempotencja, rzeczywiste limity 2/5/8, rollback i ochrona SQL/ORM. Wspólny zestaw istniejącego logowania/listy 48 PASS. Ruff, format 192 plików, Django check i migracje dry-run PASS. Lokalnej bazy jeszcze nie aktualizowano; konfiguracja i nowe modele zostaną zastosowane po odbiorze E18. Instrukcja: docs/module-3/detection.md.

## T070 Detekcja nieudanych zmian hasła

2026-11-30. Wspólny detektor realizuje wariant 7: 3/600 s po stabilnym ID użytkownika, łącząc full/INITIAL/RESET/EXPIRED. Jawna allowlista powodów wyklucza infrastrukturę i konflikt; wymaga znanego aktora działającego na swoim koncie. Nie liczy osobno zdarzenia CAPTCHA dla tego samego POST. Sukces i reset nie czyszczą historii. Nowa reguła nie wymaga migracji ani ustawienia progu w panelu.

**21 nowych testów PASS; wspólny zestaw 63 PASS.** Granice 2/3/4 i 600 s, cztery rzeczywiste formularze, przejścia kontekstów jednego konta z udanymi zmianami/resetem, osobne osoby, wyłączenie GET/CSRF/niedostępności, brak haseł/hashów/tokenów, rollback oraz równoległość dwóch procesów. Ruff, format 194 plików i migracje dry-run PASS. Demonstracja panelu oraz pełna regresja pozostają w T071.


## T071 Komunikaty ADMIN — zakończenie E18

2026-11-30. Pulpit pełnej sesji ADMIN pokazuje trzy najnowsze alerty, a /management/audit/alerts/ listę po 20 ze stabilnym podpisanym zakresem. UTC, liczba/okno, znane konto albo skrót bezpiecznej tożsamości oraz dokładne odnośniki do źródła i wpisu alarmu. Filtr event_id obejmuje listę, podpis i CSV; nowy salt v2 wymaga odświeżenia dawnych zakresów. Odczyty jawne są audytowane; brak automatycznego pollingu i nowych skryptów sesji. Niepoprawne relacje są odrzucane zamiast prezentowane, a pulpit zachowuje kontrolę integralności przy niedostępności alertów.

**20 testów widoków PASS**: rola/kontekst/anonimowy, prywatność/HTML, linki i pobrany logicznie CSV, stabilna paginacja z nowym alertem, błędy zakresu, pasywność session/status, restart połączenia, niepoprawne relacje i retencja. Wspólne istniejące testy listy/eksportu/integralności 82 PASS. Pełny przebieg **832 pytest PASS w 202,03 s; 8 JavaScript PASS**. Po korekcie samej etykiety licznika ponownie 20 testów widoków PASS; w przeglądarce zweryfikowano bieżący szablon. Ruff/format 196 plików, Django check i makemigrations --check --dry-run PASS.

Izolowana przeglądarka potwierdziła oba komunikaty z rzeczywistych formularzy QA, dokładne źródło i alarm, rzeczywiste pobranie CSV z ID 12, odświeżenie Enterem bez duplikatu, układ 390 px i poprawne SHA-256 całego dziennika po operacjach (snapshot 23). Warunki kontrolowanego transportu i dowody: docs/module-3/ui-acceptance.md, evidence/e18-*. Nie wysyłano rzeczywistych alertów zewnętrznych i nie zmieniano haseł w QA.

Lokalnie, po kopii SQLite i katalogu sum z kluczem pod blokadą, zastosowano migracje 0005–0006. Porównanie zachowało wszystkie 18 wcześniejszych tabel danych; rejestr migracji/typów/uprawnień dostał wyłącznie nowe pozycje. Check_audit i verify_audit_integrity PASS/intact. Lokalne konta i polityka zachowane, bez tworzenia realnych alertów. Zachowano spójną kopię po aktualizacji poza Git. Brak nowych zależności; zdalnego CI i push nie uruchamiano.

T069–T071 zamykają E18, każdy z osobnym commitem. Następne T072/E19; moduł 3 jako całość i opcjonalne E20 pozostają otwarte.

## T072 Izolowana demonstracja audytu

2026-11-30. scripts/demonstrate_audit.py tworzy świeżą bazę migracjami, osobny klucz/sumy i cztery spójne kopie SQLite. Bez .env, rzeczywistych kont i wywołań zewnętrznych. Formularze Django z egzekwowanym CSRF tworzą oba alerty; kontrolowany jest tylko transport CAPTCHA. Syntetyczne znaczniki zapewniają archiwalny dzień i paginację. Ingerencja SQL występuje wyłącznie na nowych jednorazowych kopiach; brak endpointu edycji. Dwie kontrole HTTP po zmianie/usunięciu wpisu, usunięciu dnia i braku sumy nigdy nie dają intact; zaufane pliki nie zmieniają bajtów, zwykły zapis i lista są blokowane.

6 testów narzędzia PASS (42,29 s), w tym odmowa dowolnej bazy/hosta, nieprawidłowego katalogu i pełna demonstracja w nowym procesie. Przeglądarka potwierdziła oba alerty, filtrowane ID 67/68/69 i fizycznie pobrany CSV bajtowo identyczny z eksportem HTTP, zdrowy snapshot 78 oraz trzy rodzaje ingerencji z dniem 2026-11-28. Ponowna kontrola zmienionej kopii zachowuje błąd po własnym wpisie. Serwery QA zatrzymano. Dowody i instrukcje operatora: docs/module-3/acceptance.md i evidence/e19-*. Brak nowych zależności/migracji. T073 pozostaje otwarte; pełnego CI nie uznajemy na podstawie konfiguracji.

## T073 Regresja i zamknięcie E19 / podstawy modułu 3

2026-11-30. Kod wykonawczy i testy z b6a669323ffda7cc996387103d2ae00204389b4c: lokalny Windows 11 — 838 pytest PASS w 325,48 s, Linux Debian bookworm / Docker Desktop WSL2 — 838 PASS w 343,80 s; po 8 JavaScript PASS, bez błędów/pominięć. Python 3.13.17, uv 0.13.5, Django 5.2.18, pytest 9.1.1, Ruff 0.17.1 i uv.lock; Node 24.11.0/24.22.3. Ruff/format 199 plików, check, zgodność migracji i przypięte zależności PASS. Linux używał czystego archiwum Git bez konfiguracji/danych użytkowniczki. Pusta i istniejąca syntetyczna instalacja, retencja, awarie, dwa procesy oraz UTC/300/600 s są objęte pełnym zestawem.

GitHub Actions uruchomiono po autoryzowanym push na e19-acceptance. Przebieg https://github.com/xLivv7/Cybersecurity/actions/runs/46488394554, SHA b6a669323ffda7cc996387103d2ae00204389b4c, oba joby success. Odczytane logi potwierdzają Ubuntu: 838 pytest PASS w 154,72 s i 8 JS PASS; Windows: 838 PASS w 327,71 s i 8 JS PASS. Instalacja, Ruff, format, check i migracje również PASS. Dowody bez sekretów, ID/URL oraz hashe prywatnych JUnit/logów: docs/module-3/acceptance.md, evidence/e19-regression.json i e19-ci.json.

M3-AC-01–14 PASS, T073/E19 i cała podstawa T056–T073 odebrane. Kod aplikacji, testy, zależności i workflow po tym przebiegu pozostają identyczne; commit T073 dodaje wyłącznie techniczne dowody i aktualizację SDD/instrukcji. Opcjonalne E20/AC15 pozostają niewykonane i nie blokują podstawy. Lokalnych danych użytkowniczki nie zmieniano; jej odrębne zmiany README/.vscode pozostają poza commitem.
