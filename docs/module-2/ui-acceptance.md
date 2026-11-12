# T053 — odbiór interfejsu

Stan 2026-11-12: **PASS, zadanie ukończone**. Rzeczywiste klucze Turnstile zapisała użytkowniczka w prywatnym .env. Weryfikacja korzystała z rzeczywistego Siteverify, bez atrapy i bez furtki HTTP. Nowe hasła wpisywała użytkowniczka; nie przekazywała ich w rozmowie.

## Środowisko i dowody

Oddzielna baza QA z odtworzenia T052, syntetyczne konta, brak konfiguracji Canarytokens. Właściwy ADMIN i baza użytkowniczki pozostały nietknięte. Serwery na portach 8021–8023 otrzymały odrębne nazwy cookies sesji i CSRF, aby karty nie nadpisywały kontekstów. Na czas ręcznego odbioru bezczynność **tylko w QA** wydłużono do 60 minut; domyślna polityka aplikacji nadal wynosi 15 minut.

| Sprawdzenie | Wynik i dowód |
|---|---|
| Widget z rzeczywistymi kluczami | Zielony komunikat; Siteverify potwierdziło success, hostname localhost i action login. [Bezpieczny wynik](evidence/e13-real-turnstile.json) |
| Logowanie qa-e13 | Pełna sesja i pulpit. [Zrzut](evidence/e13-real-login-success.png) |
| Zwykła zmiana hasła, port 8020 | Realny widget, zapis przez użytkowniczkę i ponowne logowanie qa-e13. [Formularz](evidence/e13-real-password-standard.png) |
| INITIAL, port 8021 | Syntetyczny ADMIN przeszedł wymagany formularz i ponowne logowanie. [Formularz](evidence/e13-real-password-initial.png) |
| RESET, port 8022 | qa-e13-reset: ograniczony kontekst, zużycie jednorazowego hasła, zmiana i pełne ponowne logowanie. [Formularz](evidence/e13-real-password-reset.png) |
| EXPIRED, port 8023 | qa-e13-expired: ograniczony kontekst po upływie ważności, zmiana i pełne ponowne logowanie. [Formularz](evidence/e13-real-password-expired.png), [pulpitowy widok formularza](evidence/e13-real-password-expired-desktop.png) |
| Skutki czterech zmian | Hash inny niż przed próbą, wersja sesji zwiększona, tryb PERMANENT i pełna sesja aktualnej wersji dla każdego konta. [Wynik bazy](evidence/e13-password-results.json), [ponowne logowanie](evidence/e13-password-relogin-success.png) |
| Odmowa bez CAPTCHA | Brak tokenu odrzuca żądanie; hasło puste po odpowiedzi, zero błędów poświadczeń. [Zrzut](evidence/e13-captcha-unavailable-desktop.png), [pomiar](evidence/e13-ui-state.json) |
| Klawiatura i honeypot | Tab z loginu przenosi fokus na hasło; website niewidoczne i pominięte. [Pomiar](evidence/e13-ui-state.json) |
| Odliczanie blokady | Zasiany stan QA; czas maleje z 14:10 do 14:02 bez nowego błędu i przedłużenia. [Pulpit](evidence/e13-login-lock-desktop.png), [telefon](evidence/e13-login-lock-mobile.png) |
| Telefon i pulpit | Pomiar 390×844: dokument 390 px, bez przewijania poziomego; realny widget widoczny również w wąskich formularzach i widoku pulpitu. [Widget](evidence/e13-real-turnstile-login-mobile.png) |
| Dwa alerty i bot | Rzeczywisty odbiór obu alertów w E10; bota uruchomiono w kontrolowanym profilu. [Alerty](evidence/README.md), [bot](bot-test.md), [IP](ip-limit.md) |

## Ograniczenia pomiaru

Zrzuty formularzy przedstawiają prawdziwy widget i puste pola nowych haseł przed zapisem. Dowodem skutku jest osobne porównanie bazy i ponowna pełna sesja, a nie sam zielony widget. Zrzut odliczania używał zasianej blokady: nie przedstawiamy go jako dojścia do progu przez rzeczywistą CAPTCHA. Próg i granice potwierdzają testy HTTP bota i automatyczna regresja. Odmowę bez konfiguracji pokazano w przeglądarce; odmowę bez/błędnego tokenu w skonfigurowanych formularzach potwierdzają testy adaptera i wszystkich kontekstów.

Widok telefonu jest pomiarem szerokości przeglądarki, nie fizycznego urządzenia. Obsługę ponowienia, wygaśnięcia i powrotu do karty sprawdzają również testy rzeczywistego skryptu JavaScript. Nie wykonywano ponownie alertów Canarytokens.

## Rozwiązane problemy podczas odbioru

Początkowo Siteverify zwracało poprawny token, ale zegar Windows był opóźniony o około 187 sekund. Token wyglądał na pochodzący z przyszłości i był prawidłowo odrzucany. Użytkowniczka zsynchronizowała system; po uzyskaniu nowego tokenu logowanie przeszło. Nie osłabiono kontroli czasu.

Po wygaśnięciu pierwszych sesji QA ponownie przygotowano syntetyczne poświadczenia. RESET otrzymał nową generację, ponieważ poprzednia została zużyta przy logowaniu. Prywatny stan porównawczy odświeżono przed ponowionymi próbami. Wynik e13-password-results.json dotyczy właśnie tego końcowego przebiegu. Użytkowniczka potwierdziła trzy wymagane zmiany i zwykłą zmianę oraz ponowne logowania.

## Odtworzenie odbioru

Konfigurację i polecenia opisuje [instrukcja instalacji](setup.md). Macierz wymagań i komplet wyników są w [odbiorze modułu](acceptance.md) i [końcowej weryfikacji](final-verification.md).
