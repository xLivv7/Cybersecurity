# Źródło wymagań i decyzje modułu 3

Data: 2026-11-30. Status: wymagania rozpisane, E14–E17 ukończone; dalsza implementacja od E18.

Podstawa: załącznik „Moduł 3 – Monitorowanie i rejestrowanie zdarzeń bezpieczeństwa”, rozdziały 2–3, oraz wskazany przez użytkowniczkę numer indywidualny **7**. SHA-256 załącznika: `75ffb08d41618a6b37eb2173a4fef10bcbfc865c55ab29d83440ce2fb3300a72`.

## Wariant 7

| Element | Wymaganie |
|---|---|
| Format dziennika | Tabela w bazie danych |
| Integralność | Dzienny SHA-256 wszystkich wpisów z danego dnia, zapisany w osobnym pliku |
| Reguła wspólna | Co najmniej 5 nieudanych logowań na jedno konto w ciągu 5 minut |
| Reguła indywidualna | Co najmniej 3 nieudane zmiany hasła w ciągu 10 minut |
| Kanał alertu | Komunikat w panelu administratora |

## Powiązanie z wymaganiami

| Miejsce w załączniku | Zachowanie | Wymagania | Zadania |
|---|---|---|---|
| Rozdz. 2, rejestrowanie zdarzeń | Tożsamość, UTC, IP, akcja, opis, wynik | M3-LOG-01–05 | T056–T062 |
| Rozdz. 2, przeglądarka | Dostęp, filtry, eksport | M3-VIEW-01–04 | T063–T065 |
| Rozdz. 2 i wariant 7, integralność | Dzienne sumy, weryfikacja i demonstracja ingerencji | M3-INT-01–06 | T066–T068, T072 |
| Rozdz. 2, ochrona dziennika | Zapis obowiązkowy, brak edycji/usuwania, audyt operacji | M3-PROT-01–04 | T057–T058, T063–T068 |
| Rozdz. 2 i wariant 7, alerty | Dwie reguły i komunikaty ADMIN | M3-DET-01–05 | T069–T071 |
| Rozdz. 2, zakres dodatkowy | Odbiór Canarytokens przez webhook | M3-EXT-01–03 | T074–T075, opcjonalne |

## Decyzje uzupełniające nieprecyzyjne miejsca

1. **Bez nowej roli Audytor.** Moduł 1 ma role ADMIN, MANAGER, EDITOR, EMPLOYEE i READER. Załącznik wymaga Audytora tylko wtedy, gdy występuje on w wariancie modułu 1. Dziennik, eksport, weryfikacja i alerty będą dostępne wyłącznie ADMIN z pełną sesją.
2. **Oddzielny dziennik audytu.** Istniejący `SecurityEvent` obsługuje incydenty modułu 2, HMAC loginów i kolejkę `CanarySignal`. Zachowujemy go jako dane pomocnicze. Nowy `AuditEvent` będzie kompletnym, nieusuwalnym przez aplikację dziennikiem. Komenda `purge_security_events` nie może dotknąć `AuditEvent`, alertów ani plików sum. Nie dopisujemy wymyślonych użytkowników lub IP do historycznych incydentów.
3. **Reguła zmian hasła per użytkownik.** Załącznik podaje próg i czas, bez zakresu korelacji. Przyjmujemy trzy nieudane próby tego samego użytkownika, łącznie ze ścieżkami INITIAL, RESET i EXPIRED. Nie sumujemy przypadkowych błędów różnych osób w jeden incydent.
4. **Dokładne okna czasowe.** Zdarzenie w chwili `t` uwzględnia poprzednie zdarzenia z `(t − okno, t]`. Sukces nie kasuje historii okna. Próby zablokowane przed sprawdzeniem poświadczeń oraz odmowy CAPTCHA/honeypotu nie są błędami hasła przy logowaniu.
5. **Nieudana zmiana hasła obejmuje formularz i bramki.** Jeden POST z prawidłowym CSRF i rozpoznanym kontekstem zmiany hasła daje najwyżej jeden wynik: sukces albo błąd. Do błędów należą walidacja pól/polityki, błędne stare hasło oraz odrzucona CAPTCHA. GET, brak sesji, CSRF 403 i awaria infrastruktury nie zwiększają tej reguły.
6. **Sumy również dla bieżącego dnia.** Zamknięte dni pozostają zapieczętowane; po nowych wpisach aktualizujemy sumę dnia UTC. Nie wolno przeliczyć sumy zmienionych starych danych i uznać jej za nową poprawną bazę. Brak pliku, niezakończony zapis lub błąd I/O nie oznacza wyniku „nienaruszony”.
7. **Ograniczenie mechanizmu wariantu.** SHA-256 w osobnym pliku wykrywa zmianę względem zaufanej sumy. Osoba mogąca zmienić jednocześnie bazę i sumy może obejść kontrolę. Nie deklarujemy podpisu cyfrowego ani ochrony przed administratorem systemu operacyjnego.
8. **Rozszerzenie osobno.** Opcjonalnie wybieramy webhook Canarytokens, zgodnie z integracją z modułu 2. Wysyłka do SIEM nie jest drugim równoległym obowiązkiem. Publiczny adres HTTPS i wiarygodne uwierzytelnienie dostawcy są warunkami rzeczywistego odbioru; nie blokują ukończenia podstawy.

## Sprawdzona dokumentacja techniczna

Sprawdzono 2026-11-30: [OWASP Logging Cheat Sheet](https://cheatsheetseries.owasp.org/cheatsheets/Logging_Cheat_Sheet.html). Stosujemy wskazówki dotyczące doboru pól, wykluczania sekretów, oczyszczania niezaufanych danych i ochrony dostępu. Źródłem zakresu ćwiczeń pozostaje załącznik i wariant 7.

Sprawdzono 2026-11-30: [OWASP CSV Injection](https://community.owasp.org/attacks/CSV_Injection). Uwzględniono inicjatory formuł, warianty pełnej szerokości, separatory i ograniczenia polegania na apostrofach przy ponownym zapisie arkusza. Projekt stosuje jawny prefiks `Tekst: ` dla ryzykownych komórek oraz standardowe cytowanie CSV; dokładny format opisuje [instrukcja dziennika](../../docs/module-3/journal.md).

Repozytorium zawiera specyfikację, kod, instrukcje operatora oraz zanonimizowane dowody kontroli. Rzeczywiste logi, pliki dziennych sum, konfiguracja lokalna i dane użytkowników pozostają poza wersjonowaniem.

Decyzja E17: zewnętrzna granica transakcji jest koordynowana przez obowiązkowy backend SQLite, aby objąć również wywołujące serwisy i przyszłe alerty. Sam callback on_commit nie przygotowuje trwałego pending przed commit. Kontrakt zagnieżdżonych atomic i callbacków: [dokumentacja Django 5.2](https://docs.djangoproject.com/en/5.2/topics/db/transactions/). Szczegóły implementacji i ograniczenia: [instrukcja integralności](../../docs/module-3/integrity.md).
