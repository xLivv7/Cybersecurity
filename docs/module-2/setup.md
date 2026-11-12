# Instalacja i obsługa modułu 2

Instrukcja T052, 2026-11-12. Aplikacja zawiera moduły 1 i 2, w tym dodatkowy limit IP. Testy automatyczne nie wymagają dostawców; normalne formularze logowania i zmiany hasła wymagają rzeczywistej konfiguracji Turnstile.

## 1. Świeża instalacja lokalna

Potrzebne są Git, uv i Python 3.13 (dokładna wersja w `.python-version`). Na Windows użyj PowerShell. Polecenia poniżej wykonuj w katalogu projektu. Jeżeli używasz istniejącej kopii, pomiń clone i nie zastępuj jej `.env`.

```powershell
git clone https://github.com/xLivv7/Cybersecurity.git
Set-Location Cybersecurity
uv sync --locked
uv run --locked python --version
uv run --locked python -m django --version
```

`uv sync --locked` tworzy `.venv` i instaluje również grupę dev według `uv.lock`. Jeśli uv nie jest w PATH, w obecnym środowisku Windows można użyć `& '.tools/uv/bin/uv.exe'` zamiast `uv`; ten katalog nie jest dostarczany z repozytorium. [Dokumentacja uv](https://docs.astral.sh/uv/guides/projects/).

Tylko dla nowej konfiguracji:

```powershell
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
uv run --locked python -c "from django.core.management.utils import get_random_secret_key; print(get_random_secret_key())"
```

## 2. Turnstile przed pierwszym logowaniem

1. Utwórz zarządzany widget w panelu Cloudflare Turnstile, dodaj host używany w przeglądarce, np. `localhost`. Konfigurację wykonuje właściciel konta dostawcy.
2. W `.env` ustaw publiczny `TURNSTILE_SITE_KEY`, serwerowy `TURNSTILE_SECRET_KEY` i `TURNSTILE_ALLOWED_HOSTNAMES=localhost`. Jeśli używasz także `127.0.0.1`, dodaj go do obu list hostów. Lista nie zawiera schematu ani portu.
3. `DJANGO_ALLOWED_HOSTS` również musi obejmować host aplikacji. Serwer i przeglądarka potrzebują połączenia HTTPS z dostawcą. Zrestartuj serwer po zmianie `.env`.

Klucz publiczny trafia do widgetu, sekretny wyłącznie do Siteverify na backendzie. Aplikacja sprawdza sukces, host, akcję, wiek do 300 sekund i jednorazowość tokenu; widget bez walidacji serwera nie autoryzuje operacji. Akcje `login`, `password_change` i `password_required` ustawia kod. [Walidacja serwerowa Turnstile](https://developers.cloudflare.com/turnstile/get-started/server-side-validation/).

Oficjalne klucze testowe służą tylko do testowania integracji, nie do realnego odbioru ani ochrony kont. Produkcja je odrzuca. Pytest i laboratorium bota korzystają z kontrolowanego transportu, bez Internetu i bez obejścia dostępnego przez HTTP. [Szczegóły konfiguracji](turnstile.md).

## 3. Baza, ADMIN i uruchomienie

```powershell
uv run --locked python manage.py migrate
uv run --locked python manage.py check
uv run --locked python manage.py init_admin
uv run --locked python manage.py runserver localhost:8000
```

`init_admin` pyta o hasło początkowe i potwierdzenie w ukrytym wejściu. Hasło ma co najmniej 14 znaków i przechodzi walidację. Nie podawaj hasła jako argumentu polecenia. Konto ma login **ADMIN**; pierwsze logowanie prowadzi do wymaganej zmiany hasła z CAPTCHA. Po zmianie zaloguj się ponownie. Istniejącego ADMIN nie inicjalizuj drugi raz.

Otwórz `http://localhost:8000/`. Migracje wykonuj również po aktualizacji kodu — brak migracji dokumentów skutkuje błędem `no such table: documents_document`. Przed aktualizacją istniejącej bazy wykonaj jej spójną kopię przez SQLite backup lub po zatrzymaniu serwera.

Opcjonalnie na własnej lokalnej instalacji:

```powershell
uv run --locked python manage.py seed_demo
```

Komenda tworzy syntetyczne konta i dokumenty, wypisuje nowe poświadczenia raz w terminalu. Nie zmienia istniejących haseł bez jawnego `--reset-passwords` i nie zmienia ADMIN. Zapisane dane demo pozostają w bazie.

## 4. Polityka i pułapki

ADMIN z pełną sesją otwiera „Ustawienia bezpieczeństwa”. Domyślny próg konta wynosi 5, a blokada 900 sekund. Limit bezczynności sesji to oddzielne ustawienie. Dodatkowy limit IP jest wyłączony, próg wynosi 20. Po włączeniu wiele loginów z jednego `REMOTE_ADDR` współdzieli licznik; sukces go nie zeruje. [Działanie i ryzyko wspólnego IP](ip-limit.md).

Właściciel generuje oddzielny token Web Bug i dokument Word w Canarytokens. Prywatny URL Web Bug wpisuje do `CANARY_HTTP_TOKEN_URL`, a jego dokładny host do `CANARY_ALLOWED_HOSTS`. Word pozostaje poza repozytorium i dokumentami aplikacji. Nie kopiuj istniejących aktywnych tokenów do nowej instalacji demonstracyjnej bez uzgodnienia z odbiorcą.

```powershell
uv run --locked python manage.py register_canary demo-pulapka
uv run --locked python manage.py deliver_canary_signals --status
```

Rejestr pułapki nie jest kontem użytkownika. Użycie loginu przy dowolnym haśle zapisuje incydent i sygnał przed CAPTCHA. Nie daje sesji. Sama komenda `--status` nie wysyła alertu. Dopiero po uzgodnieniu demonstracji z odbiorcą wykonaj:

```powershell
uv run --locked python manage.py deliver_canary_signals --limit 1
```

Komenda nie pracuje automatycznie w tle. Operator uruchamia ją okresowo według potrzeby; maksymalnie 100 wpisów na wykonanie, domyślnie 10, trzy próby na sygnał, ponowienie po minucie. Status sent oznacza HTTP 2xx, nie dowód otrzymania e-maila. Timeout może skutkować powtórnym alertem. Po trzech błędach sprawdź konfigurację i dostawcę, zachowaj incydent do wyjaśnienia. [Demonstracja i dowody obu typów](canarytokens.md).

## 5. Testy i demonstracja bota

```powershell
uv run --locked pytest -q
uv run --locked ruff check .
uv run --locked ruff format --check .
uv run --locked python manage.py makemigrations --check --dry-run --settings=config.settings.test
node --test tests/js/captcha.test.cjs tests/js/login-lock.test.cjs
uv run --locked python scripts/simulate_bot.py --output .tools/bot-results.json
uv run --locked python scripts/simulate_bot.py --ip-protection --output .tools/ip-results.json
```

Node.js 24 jest potrzebny tylko do testów JavaScript. Bot sam tworzy tymczasową bazę i serwer loopback, ma limit 40 żądań, próby 2–10, timeout 3 sekundy i przerwę 0,2–2 sekundy. Nie kieruje żądań do zwykłej instancji użytkownika i nie wysyła alertów. Profil podstawowy: 11 scenariuszy, 13 żądań; profil IP: 16 scenariuszy, 19 żądań. Wyniki z atrapą transportu nie zastępują realnego widgetu. [Raporty](bot-test.md).

## 6. Retencja i awarie

```powershell
uv run --locked python manage.py purge_security_events
uv run --locked python manage.py purge_security_events --execute
uv run --locked python manage.py clearsessions
```

Pierwsze polecenie tylko pokazuje kandydatów. Drugie usuwa zdarzenia starsze niż 7 dni bez sygnału lub z sygnałem sent (wraz z tym sygnałem) oraz wygasłe skróty tokenów CAPTCHA. Pending/error zachowuje do ręcznego wyjaśnienia. Nie usuwa kont, haseł, liczników kont/IP ani sesji. `clearsessions` osobno usuwa wygasłe sesje Django; reguły dostępu aplikacji mogą kończyć dostęp wcześniej niż wygaśnięcie rekordu frameworka.

Liczniki loginów/IP pozostają trwałe. Nie czyść ich rutynowo: usunięcie licznika może obejść blokadę. Świadome wyczyszczenie całej bazy dotyczy wyłącznie odrębnej instalacji testowej, nigdy danych użytkownika.

Przy awarii CAPTCHA lub braku kluczy formularze odmawiają dostępu. Sprawdź hosty, parę kluczy, dostęp HTTPS do dostawcy, zegar serwera i komunikat widgetu; w Windows użyj Ustawienia → Czas i język → Data i godzina → Synchronizuj teraz, jeśli czas jest opóźniony (token z przyszłości jest odrzucany); po naprawie ponów wyzwanie. Nie ma przełącznika pomijającego CAPTCHA. Operator z dostępem do serwera może wykonać `uv run --locked python manage.py recover_admin`: wymaga wpisania ADMIN, unieważnia jego sesje i wydaje jednorazowe hasło na 4 godziny. To hasło nadal wymaga działającej CAPTCHA i zmiany w formularzu. Nie jest obejściem awarii dostawcy. Zwykła czasowa blokada kończy się po 900 sekundach.

## 7. Publiczne środowisko i odtworzenie

`config.settings.local` ładuje prywatny `.env`; `config.settings.production` czyta wyłącznie zmienne procesu, wymaga jawnych hostów i rzeczywistych kluczy oraz HTTPS. Nie wdrażaj serwera `runserver` publicznie. Nie ufaj nagłówkom reverse proxy bez ustalenia topologii; limit IP używa adresu bezpośredniego połączenia.

Dowód odtworzenia T052: [protokół](evidence/e13-setup.json). Próba wykorzystuje osobną kopię źródeł, nową venv i pustą bazę. Nie kopiuje `.env`, lokalnej bazy ani tokenów Word. Inicjalizacja ADMIN jest sprawdzona z syntetycznym hasłem w pamięci; realna weryfikacja Turnstile i zmiany haseł w przeglądarce należą do T053.
