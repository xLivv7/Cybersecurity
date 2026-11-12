# Demonstracja Canarytokens w E10

T043 i T044 sprawdzono automatycznie. T045 ukończono 2026-11-12 po otrzymaniu lokalnego pliku Word wygenerowanego przez dostawcę. T046 ukończono 2026-11-12 po potwierdzeniu dwóch powiadomień i dołączeniu [dowodów odbioru](evidence/README.md).

## Konto-pułapka i token HTTP

1. Utwórz token typu **Web Bug**. Podaj skrzynkę testową, do której masz dostęp, i opis `E10 — konto-pułapka`. [Instrukcja tokenu HTTP](https://docs.canarytokens.org/guide/http-token)
2. W prywatnym `.env` wpisz adres HTTPS tokenu w `CANARY_HTTP_TOKEN_URL` i dokładną nazwę jego hosta w `CANARY_ALLOWED_HOSTS`. Użyj nazwy bez schematu, ścieżki ani portu. Aplikacja pobiera adres wyłącznie z konfiguracji serwera.
3. Zastosuj migracje, zarejestruj syntetyczny login i sprawdź kolejkę.

   ```powershell
   uv run --locked python manage.py migrate
   uv run --locked python manage.py register_canary e10-proba
   uv run --locked python manage.py deliver_canary_signals --status
   ```

4. Podczas uzgodnionej demonstracji otwórz formularz logowania w oknie bez aktywnej sesji. Użyj loginu `e10-proba` i dowolnego hasła testowego. Zanotuj czas odmowy i sprawdź wzrost liczby wpisów `pending`.
5. Po potwierdzeniu zgody odbiorcy uruchom dostarczenie jednego sygnału. Komenda pobiera najstarszy gotowy wpis. Do demonstracji użyj kolejki z jedną kontrolowaną próbą.

   ```powershell
   Get-Date -Format o
   uv run --locked python manage.py deliver_canary_signals --limit 1
   ```

6. Na skrzynce odbiorcy odszukaj alert z opisem konta-pułapki. Status `sent` potwierdza odpowiedź HTTP 2xx. Dowodem odbioru jest wiadomość. Adres IP w alercie HTTP może należeć do serwera dostarczającego sygnał.

Po błędzie sieci sygnał pozostaje w kolejce jako `error`. Kolejna ręczna próba jest dostępna po minucie. Limit wynosi trzy próby na wpis. Przy niejednoznacznym timeout powtórzenie może spowodować drugi alert o tym samym zdarzeniu.

## Dokument Word bez makr

1. Wybierz **MS Word Document** w generatorze dostawcy. Użyj opisu `E10 — dokument Word` oraz autoryzowanej skrzynki testowej. Jeżeli dodajesz własną treść, użyj wyłącznie danych syntetycznych, np. listy przykładowych nazw pomieszczeń. [Instrukcja Thinkst](https://help.canary.tools/hc/en-gb/articles/360021114538-How-do-I-create-Microsoft-Word-Excel-and-Macro-enabled-Canarytokens)
3. Po uzgodnieniu demonstracji otwórz plik w desktopowym Microsoft Word z dostępem do sieci. Sposób działania zależy od aplikacji i dostępności DNS lub HTTP. Zanotuj czas otwarcia i odszukaj wiadomość z opisem dokumentu. [Warunki działania tokenów dokumentowych](https://help.canary.tools/hc/en-gb/articles/10905485310109-Canarytoken-Overview-and-Use-Cases)

## Dowody odbioru

Zapisz po jednym zanonimizowanym zrzucie każdego otrzymanego alertu. Zachowaj typ tokenu, opis, czas próby lub otwarcia, czas powiadomienia i strefę czasową. Zasłoń adres odbiorcy, adresy IP, aktywne URL-e, identyfikatory tokenów i linki administracyjne. W repozytorium umieść jedynie zanonimizowane dowody i opis wyniku.
