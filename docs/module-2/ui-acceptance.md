# T053 — protokół odbioru interfejsu

Stan 2026-11-12: **częściowo wykonane; oczekuje na rzeczywiste klucze Turnstile**. T053 pozostaje otwarte. Użytkowniczka otrzymała instrukcję wygenerowania kluczy, nie przekazuje klucza sekretnego w rozmowie.

## Wykonane sprawdzenia

Przeglądarka w aplikacji, odrębna instancja `http://localhost:8020/`, nowa baza z odtworzenia T052. Nie kopiowano kont ani konfiguracji użytkowniczki. Testy wykonano bez kluczy Turnstile; to dowód bezpiecznej odmowy i układu, nie integracji z dostawcą.

| Próba | Wynik | Dowód |
|---|---|---|
| Login qa-missing i syntetyczne błędne hasło, brak tokenu | Odmowa CAPTCHA; pole hasła puste po odpowiedzi | [Pulpit](evidence/e13-captcha-unavailable-desktop.png) |
| Klawisz Tab z pola loginu | Fokus na haśle, pole website pominięte i niewidoczne | [Pomiar](evidence/e13-ui-state.json) |
| Login qa-blocked z zasianym stanem pięciu błędów | Odmowa i odliczanie 14:10; brak liczenia kolejnej próby | [Pulpit](evidence/e13-login-lock-desktop.png) |
| Ten sam formularz na telefonie 390 × 844 | Odliczanie maleje do 14:02, hasło puste, szerokość dokumentu 390 px | [Telefon](evidence/e13-login-lock-mobile.png) |
| Stan bazy po próbach | Licznik zasianej blokady nadal 5; zero zdarzeń credential_failure; dwa captcha_rejected | [Pomiar](evidence/e13-ui-state.json) |
| Dwa rzeczywiste alerty | Odbiór potwierdzony w E10, nie ponawiano wyzwolenia | [Dowody](evidence/README.md) |
| Wynik bota | 16 scenariuszy PASS, kontrolowany transport Siteverify | [Raport E12](ip-limit.md) |

Stan blokady ustawiono wyłącznie w bazie QA przed obserwacją. Zrzut nie jest dowodem dojścia do progu przez rzeczywisty widget. Widok telefonu to emulowana szerokość przeglądarki, nie test fizycznego telefonu. Działanie skryptu zegara potwierdzają obserwacje w przeglądarce oraz osiem automatycznych testów JavaScript.

## Pozostały odbiór z rzeczywistym dostawcą

Po zapisaniu kluczy w `.env` należy przenieść wyłącznie konfigurację Turnstile do odrębnej instancji QA i ponownie uruchomić serwer. Canarytokens pozostaje tam nieskonfigurowany, aby nie wysyłać dodatkowych alertów. Konta QA muszą być syntetyczne.

1. Otworzyć logowanie przez `localhost`, potwierdzić widoczny widget, komunikat sukcesu oraz prawidłowe logowanie syntetycznego konta. Zapisać zrzut bez tokenów i haseł. Powtórzyć widok telefonu i klawiaturę.
2. Dla osobnego konta osiągnąć próg błędnych poświadczeń z nowym wyzwaniem przy każdej próbie; potwierdzić odmowę poprawnego hasła i stały termin. Nie wykorzystywać do tego rzeczywistego ADMIN użytkowniczki.
3. Otworzyć zwykłą zmianę hasła, sprawdzić odmowę bez tokenu oraz poprawną zmianę z rzeczywistym wyzwaniem, następnie ponowne logowanie.
4. Analogicznie sprawdzić INITIAL, RESET i EXPIRED, zapisując odrębne dowody widgetu i skutku operacji. Po odmowie hashe i stan poświadczenia pozostają bez zmian; wynik potwierdzić po stronie bazy QA.
5. Sprawdzić ponowienie i wygaśnięcie widgetu, brak sekretów w zrzutach, brak poziomego przewijania i brak honeypotu w kolejności fokusu.
