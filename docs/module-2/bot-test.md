# Wyniki demonstracji bota E11

Przebieg rozpoczęto 2026-11-12T15:32:10.125388+01:00. Wszystkie 11 scenariuszy zakończyły się wynikiem PASS. Wykonano 13 żądań do tymczasowej instancji aplikacji na 127.0.0.1.

## Odtworzenie

Uruchom z katalogu projektu w środowisku zależności z uv.lock.

```powershell
uv run --locked python scripts/simulate_bot.py --output .tools/e11-bot-results.json
```

Skrypt uruchamia własny serwer na losowym porcie i własną bazę SQLite w katalogu tymczasowym. Konfiguracja config.settings.test jest ładowana w osobnym procesie. Syntetyczny użytkownik i login-pułapka należą do tego laboratorium. Klient wykonuje prawdziwe żądania HTTP z cookies i CSRF.

Transport Siteverify jest kontrolowaną atrapą. Kod adaptera sprawdza host, akcję, czas i atomowy rejestr zużycia tokenu. Zegar jest kontrolowany i przesuwany o 900 sekund dla granicy blokady. Kolejka konta-pułapki pozostaje lokalnym dowodem zdarzenia tego przebiegu.

Domyślny próg scenariusza wynosi 2 błędy przy parametrze --attempts 3. Obsługiwany zakres to 2–10 prób, przerwa 0,2–2 sekund, maksymalnie 40 żądań i timeout 3 sekund. Proxy otoczenia są wyłączone dla klienta loopback. Przekierowanie po poprawnym logowaniu zostaje zatrzymane i odnotowane jako HTTP 302.

[Surowy wynik JSON tego przebiegu](evidence/e11-bot-results.json) zawiera etykiety odpowiedzi, zdarzenia, liczniki i wynik każdego scenariusza.

## Macierz wyników

| Scenariusz | Oczekiwana warstwa | Wykryta warstwa | HTTP | Odpowiedź | Nowe zdarzenia | Licznik błędów | Wynik |
|---|---|---|---|---|---|---|---|
| Brak CSRF | csrf | csrf | 403 | odmowa CSRF | brak | 0 | PASS |
| Wypełniony honeypot | honeypot | honeypot | 200 | odmowa logowania | honeypot | 0 | PASS |
| Brak tokenu CAPTCHA | captcha_rejected | captcha_rejected | 200 | odmowa CAPTCHA | captcha_rejected | 0 | PASS |
| Błędny token CAPTCHA | captcha_rejected | captcha_rejected | 200 | odmowa CAPTCHA | captcha_rejected | 0 | PASS |
| Pierwsze użycie tokenu i błędne hasło | credential_failure | credential_failure | 200 | odmowa logowania | credential_failure | 1 | PASS |
| Ponowne użycie tokenu | captcha_rejected | captcha_rejected | 200 | odmowa CAPTCHA | captcha_rejected | 1 | PASS |
| Pierwsze błędne hasło w serii limitu | credential_failure | credential_failure | 200 | odmowa logowania | credential_failure | 1 | PASS |
| Osiągnięcie progu błędów | account_locked | account_locked | 200 | odmowa logowania | credential_failure, account_locked | 2 | PASS |
| Poprawne hasło podczas blokady | active_lock | active_lock | 200 | odmowa logowania | brak | 2 | PASS |
| Poprawne hasło dokładnie po 900 sekundach | authenticated | authenticated | 302 | przekierowanie po poprawnym logowaniu | brak | 0 | PASS |
| Konto-pułapka z wypełnionym honeypotem | canary_used | canary_used | 200 | odmowa logowania | canary_used | 0 | PASS |

## Interpretacja przebiegu

CSRF, honeypot i odmowy CAPTCHA kończą próbę przed naliczeniem błędnego hasła. W teście replay pierwsza zaakceptowana CAPTCHA dopuszcza sprawdzenie hasła i podnosi licznik do 1. Druga próba z tym samym tokenem daje zdarzenie captcha_rejected i zachowuje licznik 1.

Przed oddzielnym testem limitu stan licznika jest resetowany w bazie laboratorium. Dwa świeże tokeny dopuszczają dwa sprawdzenia błędnego hasła. Drugi błąd ustawia blokadę. Poprawne hasło podczas niej jest odrzucane, a termin blokady pozostaje taki sam. Po przesunięciu zegara dokładnie o 900 sekund poprawne logowanie zwraca 302 i zeruje licznik.

Konto-pułapka daje canary_used oraz jeden oczekujący sygnał, mimo wypełnionego honeypotu i braku tokenu CAPTCHA. Zdarzenia zarejestrowano przez aplikację obsługującą żądania HTTP.

## Odbiór rzeczywistych usług

| Integracja | Stan | Dowód |
|---|---|---|
| Transport CAPTCHA w tym przebiegu | Kontrolowana atrapa, test reguł serwera | [Wynik JSON](evidence/e11-bot-results.json) |
| Oficjalne klucze testowe Turnstile | Nieużywane w tym przebiegu | Profil opisany w metadanych JSON |
| Widget Turnstile z rzeczywistymi kluczami | Oczekuje na T053 | [Instrukcja konfiguracji](turnstile.md) |
| Alert HTTP konta-pułapki | Odbiór potwierdzony w E10 | [Web bug, 15:12 CET](evidence/e10-http-alert.png) |
| Alert dokumentu Word | Odbiór potwierdzony w E10 | [MS Word, 15:18 CET](evidence/e10-word-alert.png) |

Dowody alertów pochodzą z autoryzowanej demonstracji E10 z 2026-11-12. Bieżący przebieg bota używa osobnej kolejki laboratoryjnej. Datę i opis poprzednich zdarzeń zawiera [protokół E10](evidence/README.md).

## Rozszerzenie E12

Profil `--ip-protection` dodaje pięć scenariuszy wspólnego limitu IP. Wynik z 2026-11-12 to 16 scenariuszy PASS i 19 żądań HTTP. Odrębny [raport E12](ip-limit.md) opisuje progi, reset danych laboratorium, zachowanie po poprawnym logowaniu i granicę blokady. [Dowód JSON](evidence/e12-ip-bot-results.json). Powyższe wyniki E11 zachowują swój historyczny profil.
