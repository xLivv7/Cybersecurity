# Macierz automatycznych dowodów w E13

Kontrole wykonano lokalnie na Windows 12 listopada 2026. Pełny pytest zakończył się wynikiem **437 PASS w 76,31 s**. Osiem testów JavaScript, Ruff, formatowanie, kontrola Django, zgodności migracji oraz actionlint 1.7.12 przeszły.

## Pokrycie wymagań

| Obszar | Dowody | Sprawdzane zachowanie |
|---|---|---|
| M2-LOCK-01–06 | [Modele](../../tests/security/test_login_models.py), [limit](../../tests/security/test_login_limits.py), [panel i odliczanie](../../tests/security/test_login_limit_ui.py) | ADMIN, znany i nieznany login, próg i jego zmiana, dokładne granice, poprawne hasło podczas blokady, równoległe próby |
| M2-CAP-01–05 | [Adapter](../../tests/security/test_captcha.py), [logowanie](../../tests/accounts/test_login_captcha.py), [przepływy](../../tests/security/test_captcha_flows.py) | Host, akcja, brak tokenu, duplikaty pól, granica 300 sekund, replay między formularzami, współbieżność i awaria transportu |
| M2-CAP-06 | [Zmiana hasła](../../tests/security/test_password_captcha.py) | Zwykła zmiana oraz INITIAL, RESET i EXPIRED, brak mutacji po odmowie, wymagane ponowne logowanie |
| M2-HONEY-01–02 | [Bramki logowania](../../tests/accounts/test_login_captcha.py), [skrypt widgetu](../../tests/js/captcha.test.cjs) | Ukryte pole, kolejność przed dostawcą i hasłem, komunikaty i ponowienie wyzwania |
| M2-CAN-01–05 | [Rejestr i kolejka](../../tests/security/test_canaries.py), [HTTP pułapki](../../tests/accounts/test_login_canary.py) | Kolizje loginów, CSRF, incydent przed CAPTCHA/blokadą, timeout, ponowienie, wyczerpanie prób i pojedyncze przejęcie sygnału przez dwóch pracowników |
| M2-TEST-01–03 | [Skrypt i CLI](../../tests/test_simulate_bot.py), [przebieg T048](bot-test.md) | Loopback, budżet żądań i tempo, skrajne parametry, osobny proces, kontrolowane HTTP i macierz rzeczywistych wyników |
| M2-IP-01–03 | [Polityka i migracje](../../tests/security/test_ip_policy.py), [integracja i wyścigi](../../tests/security/test_ip_limits.py), [laboratorium HTTP](ip-limit.md) | Niezależność od loginu, próg ADMIN, kanonizacja i spoofing, 900 sekund, brak zerowania po sukcesie, zachowanie sesji, przełączanie opcji i wspólny atomowy licznik |
| Hasła modułu 1 | [Zmiana hasła](../../tests/security/test_change_password.py), [poświadczenia](../../tests/security/test_credentials.py), [wyścigi](../../tests/security/test_concurrency.py) | Historia, reset, wygaśnięcie, konsumpcja jednorazowa, atomowość i blokady bazy |
| Sesje modułu 1 | [Konteksty](../../tests/accounts/test_sessions.py), [limity](../../tests/security/test_session_limits.py), [ochrona](../../tests/security/test_session_protection.py), [bierny status](../../tests/security/test_session_status.py) | Pełny i ograniczony dostęp, limit bezczynności, wygasanie hasła, CSRF, redakcja sekretów i brak odnawiania przez polling |
| Role i dokumenty modułu 1 | [Macierz dostępu](../../tests/documents/test_access.py), [odbiór HTTP](../../tests/test_acceptance.py) | Dostęp zależny od roli i własności, publikacja, odrzucenie nieuprawnionych operacji i eskalacji, tekst HTML |

Nowy test T049 ustawia dwóch pracowników kolejki na tym samym odczytanym stanie sygnału. Weryfikuje jedną próbę dostarczenia, jeden zapis sent i wywołanie transportu poza transakcją. Używa dwóch rzeczywistych połączeń do plikowej SQLite z atrapą połączenia z dostawcą.

## Kontrole CI

Workflow Windows/Linux uruchamia pełny pytest, więc obejmuje także nowe testy CLI z osobnym procesem i lokalnym serwerem HTTP. Dodano Node.js 24 i wykonanie obu plików testów JavaScript. Akcję setup-node przypięto do identyfikatora 949feb2413d6458794dcd2491c4babbbce0c15c1 odczytanego z oficjalnego tagu v7. Automatyczny cache menedżera pakietów jest wyłączony. [Dokumentacja setup-node](https://github.com/actions/setup-node)

Wyniki tego protokołu pochodzą z lokalnego uruchomienia. Zdalne wykonanie workflow wymaga wysłania zmian do repozytorium.

## Dowody usług zewnętrznych

Automatyczna regresja korzysta z kontrolowanego transportu Siteverify. Odbiór rzeczywistych alertów HTTP i Word ma dowody z E10. Rzeczywisty widget Turnstile, cztery zmiany haseł i ponowne logowania odebrano w T053. [Macierz odbioru modułu](acceptance.md)

## Wynik E12

T050–T051 dodały 36 przypadków do pełnego zestawu. Wszystkie 435 testów pytest i 8 testów JavaScript przeszły. Ruff, formatowanie 93 plików, kontrola Django, zgodność migracji i actionlint przeszły. Lokalną migrację 0007 poprzedzono kopią SQLite; porównanie dotychczasowych kolumn i wierszy potwierdziło zachowanie danych. Polityka pozostała wyłączona z progiem 20.

Rozszerzony skrypt wykonał 16 scenariuszy i 19 żądań, wszystkie PASS, z kontrolowanym transportem Siteverify. [Raport limitu IP](ip-limit.md) i [wynik JSON](evidence/e12-ip-bot-results.json). Wynik historyczny E11 to 399 testów w 404,32 s; bieżący pomiar 107,66 s pochodzi z oddzielnego uruchomienia i nie jest porównaniem wydajności.

## Bieżące kontrole techniczne

Kod aplikacji zachowuje wynik 437 testów Python. Bieżące Ruff, formatowanie 106 plików, Django check, zgodność migracji oraz 8 testów JavaScript PASS. Instrukcje i odsyłacze sprawdzono osobno.
