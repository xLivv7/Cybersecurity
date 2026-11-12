# Odbiór modułu 2

Stan na 2026-11-12. E8–E13 i wszystkie T036–T055 ukończone lokalnie. PASS automatyczny potwierdza opisane testy, a nie pełny odbiór modułu lub rzeczywistych usług zewnętrznych.

| Kryterium | Stan | Dowody |
|---|---|---|
| M2-AC-01 | PASS automatyczny | `tests/security/test_login_limit_ui.py`: zapis przez ADMIN, odmowa pozostałym rolom i CSRF, niepoprawne wartości bez zmiany polityki |
| M2-AC-02 | PASS automatyczny | `tests/security/test_login_limits.py`: N-ta próba i odmowa także poprawnego stałego, początkowego i tymczasowego hasła; pułap czasowy 900 sekund |
| M2-AC-03 | PASS automatyczny | testy dokładnej granicy, zerowania i braku przedłużania; testy HTTP licznika oraz `tests/js/login-lock.test.cjs` |
| M2-AC-04 | PASS automatyczny | rzeczywiste oddzielne połączenia SQLite: inkrementacje i blokada wobec trwającego logowania; zmiana progu po weryfikacji, takie same reguły dla nieistniejącego loginu |
| M2-AC-05 | PASS automatyczny i rzeczywisty odbiór T053 | `test_captcha.py`, `test_login_captcha.py`, `test_captcha_flows.py`: token, host/akcja, granica czasu, sieć, replay i współbieżność |
| M2-AC-06 | PASS automatyczny i rzeczywisty odbiór T053 | `test_password_captcha.py`: 16 przypadków standardowej zmiany oraz INITIAL/RESET/EXPIRED, brak mutacji przy odmowie |
| M2-AC-07 | PASS automatyczny i odbiór klawiaturą T053 | pole HiddenInput poza nawigacją; kolejność bramek w HTTP; test rzeczywistego skryptu widgetu w symulowanym DOM |
| M2-AC-08 | PASS, rzeczywisty odbiór | Kontrolowana próba e10-proba, dostarczenie sent o 15:09:41 CET, wiadomość Web bug o 15:12. [Dowód](evidence/e10-http-alert.png) |
| M2-AC-09 | PASS, rzeczywisty odbiór | Zweryfikowany dokument bez makr i wiadomość MS Word o 15:18. [Dowód](evidence/e10-word-alert.png) |
| M2-AC-10 | PASS w kontrolowanym profilu | 11 scenariuszy i 13 żądań. [Macierz wyników](bot-test.md) |
| M2-AC-11 | PASS w E13 | 437 pytest i 8 JavaScript PASS. [Macierz automatycznych dowodów](regression.md). T055 potwierdziło wynik końcowego stanu. |
| M2-AC-12 | PASS | Instrukcja instalacji, procedury operatora, odsyłacze i protokoły testów. [Konfiguracja](setup.md), [UI](ui-acceptance.md), [odbiór](final-verification.md) |
| M2-AC-13 | PASS, zakres dodatkowy | Testy polityki, kanonizacji/spoofingu, granic, sesji i współbieżności; 16 scenariuszy i 19 żądań HTTP w kontrolowanym profilu. [Raport E12](ip-limit.md) |

Wyniki E8–E9 i migracji opisano w [dzienniku weryfikacji](../verification.md). Lokalną migrację poprzedzono kopią w ignorowanym `.tools/backups/`; porównano wszystkie dotychczasowe kolumny i wiersze. Dopuszczono dodane przez Django wpisy typów treści i uprawnień nowych modeli. Konta, poświadczenia, dokumenty i istniejące ustawienia pozostały niezmienione.

W autoryzowanej demonstracji 2026-11-12 wyzwolono alert HTTP oraz otwarcie dokumentu. Użytkowniczka potwierdziła otrzymanie obu powiadomień. Dołączone zrzuty zawierają typ tokenu i godziny odebrania obu wiadomości. Testy JavaScript wykonują rzeczywisty plik skryptu w symulowanym DOM/zegarze; odbiór interfejsu w przeglądarce i rzeczywiste cztery zmiany haseł potwierdzono w T053.

Po E9 klucze nie były skonfigurowane; w T053 użytkowniczka zapisała rzeczywiste klucze i odebrano działanie dostawcy. Formularze bez nich odrzucają operacje; instrukcja: [konfiguracja](turnstile.md). Nie uznajemy mocków ani kluczy testowych za dowód działania usługi z rzeczywistą konfiguracją. Lokalna migracja 0005 została zastosowana po kopii zapasowej i porównaniu dotychczasowych danych.
