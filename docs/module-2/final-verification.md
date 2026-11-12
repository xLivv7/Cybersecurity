# E13 — końcowy odbiór modułu 2

Stan 2026-11-12: **PASS, T052–T055 i E13 ukończone lokalnie**. Moduł 2 ma 18/18 zadań obowiązkowych i 2/2 dodatkowe. Kryteria M2-AC-01–12 oraz dodatkowe M2-AC-13 mają dowody w [macierzy odbioru](acceptance.md).

| Kontrola | Wynik |
|---|---|
| Pełny pytest | 437 PASS w 76,31 s |
| JavaScript obu rzeczywistych skryptów | 8 PASS |
| Ruff i formatowanie | PASS |
| Django check, lokalna konfiguracja | PASS |
| Zgodność modeli i migracji | PASS, brak nowych migracji |
| Workflow Windows/Linux, actionlint 1.7.12 | PASS lokalnie; zdalnego CI nie uruchamiano |
| Nowa venv z uv.lock offline i pusta baza | PASS, [dowód](evidence/e13-setup.json) |
| Retencja | PASS: podgląd/usuwanie, granica i zachowanie niedostarczonych incydentów |
| Rzeczywisty Turnstile i cztery zmiany haseł | PASS, użytkowniczka wykonała zmiany i ponowne logowania; [wynik bazy](evidence/e13-password-results.json) |
| Pulpit, telefon, klawiatura, odliczanie i odmowa bez CAPTCHA | PASS w opisanym zakresie, [protokół](ui-acceptance.md) |
| Dwa alerty Canarytokens | Rzeczywisty odbiór potwierdzony w E10, [dowody](evidence/README.md) |
| Bot | 11 scenariuszy podstawowych; 16 po rozszerzeniu IP, wszystkie PASS w kontrolowanym profilu |
| Spójność SDD i lokalnych odsyłaczy | PASS, wszystkie T036–T055 zaznaczone po weryfikacji |

## Uzgodniony zakres i granice wyniku

Testy automatyczne i bot używają kontrolowanego transportu CAPTCHA; rzeczywisty dostawca został odebrany odrębnie przez przeglądarkę i cztery operacje użytkowniczki. Odliczanie interfejsu obserwowano na zasianym stanie QA, a osiągnięcie progu sprawdzają HTTP bota i regresja. Widok telefonu oznacza szerokość przeglądarki, nie fizyczny telefon. Zakres kontroli opisano w protokole.

W QA ustawiono 60 minut bezczynności na czas ręcznych operacji. Właściwa baza aplikacji, jej domyślne 15 minut, konta i hasła użytkowniczki nie zostały zmienione. Dodatkowy limit IP pozostaje domyślnie wyłączony. Nie uruchamiano ponownie alertów Canarytokens. Nowych haseł QA użytkowniczki nie odczytywano.

Każde zadanie E13 ma logiczny lokalny commit. Nie wykonywano push ani wdrożenia. Skonfigurowany link do repozytorium wymaga osobnego wysłania lokalnych commitów, aby udostępnić aktualny stan. Zachowano wcześniejsze zmiany README i .vscode; do commitów dołączono tylko własne nowe informacje w README.

Dokumentacja techniczna obejmuje konfigurację, obsługę awarii, retencję i odtwarzalne testy. Wszystkie lokalne odsyłacze zweryfikowano; kod aplikacji i jego testy zachowały poprzedni stan.
