# Katalog zdarzeń i pokrycie audytu

Stan: E18, wariant 7. Wszystkie 28 kodów z pierwszej tabeli jest podłączonych do aplikacji. Dziennik jest osobną tabelą `audit_auditevent`; nie jest czyszczony razem z incydentami modułu 2. Przeglądanie i eksport przez panel ADMIN zapisują również własne wyniki.

## Zdarzenia wdrożone

Ścieżki w tabeli są względne względem głównego katalogu projektu. Testy działają na syntetycznych kontach i bazach, bez wysyłania rzeczywistych alertów i bez odczytu lokalnego `.env`.

| Kod | Miejsce zapisu | Znaczenie wyniku i kontekstu | Dowód |
|---|---|---|---|
| `journal_started` | `apps/audit/migrations/0002_journal_start.py` | Systemowy początek nowej historii, bez odtwarzania dawnych danych | `tests/audit/test_models.py` |
| `login` | `apps/security/sessions.py`, `login_limits.py`, `apps/accounts/views.py` | Sukces pełnej sesji; błędne poświadczenia, formularz lub konflikt mają odrębne powody | `tests/audit/test_authentication.py` |
| `limited_login` | `apps/security/sessions.py`, `middleware.py` | Udane uzyskanie INITIAL/RESET/EXPIRED lub degradacja aktywnej sesji do EXPIRED | `tests/audit/test_authentication.py` |
| `logout` | `apps/security/sessions.py`, endpoint wylogowania | Świadome wylogowanie; techniczna rotacja klucza nie tworzy tego zdarzenia | `tests/audit/test_authentication.py` |
| `session_ended` | `apps/security/sessions.py`, `middleware.py`, `views.py` | Bezczynność lub unieważnienie kontekstu; kolejne odpytywanie po zakończeniu nie powiela wpisu | `tests/audit/test_authentication.py` |
| `account_locked` | `apps/security/login_limits.py` | Ustanowienie czasowej blokady konta, bez przedłużania jej odczytem | `tests/audit/test_authentication.py`, `tests/security/test_login_limits.py` |
| `ip_locked` | `apps/security/login_limits.py` | Ustanowienie opcjonalnej blokady IP, niezależnie od loginu | `tests/audit/test_authentication.py`, `tests/security/test_ip_limits.py` |
| `login_blocked` | `apps/security/login_limits.py`, `apps/accounts/views.py` | Próba odrzucona przez blokadę lub brak poprawnego IP przy włączonym limicie | `tests/audit/test_authentication.py`, `tests/security/test_ip_limits.py` |
| `captcha_rejected` | `apps/accounts/views.py`, `apps/security/views.py` | Odrzucony token albo niedostępność weryfikacji, z odrębnymi kodami | `tests/audit/test_authentication.py`, `tests/audit/test_passwords.py` |
| `honeypot` | `apps/accounts/views.py` | Odmowa przed sprawdzeniem hasła; bez zapisania wartości pułapki | `tests/audit/test_authentication.py` |
| `canary_used` | `apps/security/canaries.py` | Odmowa użycia pułapki; incydent, kolejka i audyt mają wspólną transakcję | `tests/audit/test_authentication.py`, `tests/accounts/test_login_canary.py` |
| `password_change` | `apps/security/views.py`, `services.py` | Jeden wynik na próbę, łącznie z błędami formularza i czterema kontekstami | `tests/audit/test_passwords.py` |
| `credential_issued` | `apps/security/services.py` | Wydanie/reset poświadczenia bez jego wartości i hasha; actor/cel z kontekstu wywołania | `tests/audit/test_passwords.py`, `tests/audit/test_administration.py` |
| `account_created` | `apps/accounts/services.py`, `admin_views.py` | Utworzenie konta albo bezpieczna odmowa; nieznany nowy login tylko jako HMAC | `tests/audit/test_administration.py` |
| `account_edited` | `apps/accounts/services.py`, `admin_views.py` | Edycja konta; metadane zawierają tylko nazwy zmienionych pól | `tests/audit/test_administration.py` |
| `account_blocked` | `apps/accounts/services.py`, `admin_views.py` | Blokada administracyjna, odrębna od czasowego limitu logowania | `tests/audit/test_administration.py` |
| `account_unblocked` | `apps/accounts/services.py`, `admin_views.py` | Odblokowanie konta bez przywracania starych sesji | `tests/audit/test_administration.py` |
| `account_deleted` | `apps/accounts/services.py`, `admin_views.py` | Logiczne usunięcie; snapshot tożsamości w dzienniku pozostaje | `tests/audit/test_administration.py` |
| `role_changed` | `apps/accounts/services.py`, `admin_views.py` | Poprzednia/nowa rola z katalogu albo odmowa zmiany; nigdy surowa niedozwolona wartość | `tests/audit/test_administration.py` |
| `settings_changed` | `apps/security/settings_views.py` | Wyłącznie jawne niesekretne ustawienia przed/po albo kod odmowy | `tests/audit/test_administration.py` |
| `access_denied` | `apps/audit/access.py`, dekoratory, middleware i serwisy | Odmowa HTTP lub bezpośredniego serwisu; bez dublowania między warstwami | `tests/audit/test_access.py`, `tests/audit/test_administration.py` |
| `admin_initialized` | `apps/accounts/management/commands/init_admin.py` | Inicjalizacja lub odmowa; operator systemowy z IP null/local | `tests/audit/test_administration.py`, `tests/accounts/test_management.py` |
| `admin_recovered` | `apps/accounts/management/commands/recover_admin.py` | Odzyskanie ADMIN wraz z transakcyjnym wydaniem poświadczenia albo odmowa | `tests/audit/test_administration.py`, `tests/accounts/test_management.py` |
| `canary_registered` | `apps/security/management/commands/register_canary.py` | Rezerwacja lub odmowa; w audycie wyłącznie HMAC nazwy pułapki | `tests/audit/test_administration.py`, `tests/security/test_canaries.py` |
| `journal_viewed` | `apps/audit/views.py` | Odczyt albo błąd filtrów; sukces po wybraniu snapshotu, bez podpisanego tokenu w metadanych | `tests/audit/test_journal.py`, `tests/audit/test_journal_regression.py` |
| `journal_exported` | `apps/audit/views.py` | Sukces przed wydaniem CSV lub bezpieczna odmowa; własny wpis poza snapshotem | `tests/audit/test_export.py`, `tests/audit/test_journal_regression.py` |
| `integrity_checked` | `apps/audit/verification.py`, panel i komenda operatora | Cała historia przed własnym wpisem; sukces zdrowy lub systemowy wynik problemu bez resetu sum | `tests/audit/test_verification.py`, `tests/audit/test_checkpoints.py` |
| `alert` | `apps/audit/detection.py` wywołany przez recorder | Systemowe wykrycie progu 5/300 lub 3/600, ze źródłem i bez sekretów, w tej samej transakcji | `tests/audit/test_login_detection.py`, `test_password_detection.py`, `test_alert_views.py` |

Lokalne `seed_demo` korzysta z tych samych serwisów tworzenia i resetowania kont, więc ich zmiany również przechodzą przez recorder. Samo `check_audit` kontroluje schemat i triggery, nie czyta treści dziennika ani nie potwierdza kryptograficznej integralności.

Wszystkie kody podstawy są podłączone. Odbiór całego modułu 3 pozostaje w E19; opcjonalny webhook E20 nadal nie jest wdrożony.

## Pola, poufność i odmowy

Wpis rozróżnia aktora od celu. Uwierzytelniony aktor ma stabilny identyfikator i minimalną etykietę loginu; nieudana próba logowania ma aktora anonimowego i ewentualnie rozpoznany cel. Nieistniejące nazwy nie trafiają do etykiet. Operator jest systemowy; IP pochodzi wyłącznie z kanonicznego `REMOTE_ADDR`, bez zaufania do proxy. Daty są UTC, a scope opisuje pełny albo ograniczony kontekst, bez klucza sesji.

Opis generuje zamknięty katalog akcji/powodów. Żaden wpis nie pobiera całego formularza, tekstu wyjątku, URL, parametrów query, treści dokumentu, nazwiska, hasła, hasha hasła, cookie ani tokenu dostawcy. Zmiany ról i ustawień przyjmują wartości z jawnej listy; etykiety są oczyszczane ze znaków sterujących. HTML jest escapowany w przeglądarce, a eksport ponownie sprawdza metadane i neutralizuje formuły CSV.

Odmowa dostępu przechowuje wyłącznie kod zasobu, operacji i opcjonalny liczbowy identyfikator. Nieznany tekst operacji jest zastępowany stałym kodem `access`. Odmowa z serwisu oznacza wyjątek jako zarejestrowany, więc middleware nie dopisuje jej ponownie. Odmowa dekoratora lub ograniczonego kontekstu również daje najwyżej jeden wpis danej prośby.

Zachowujemy odpowiedzi 403 i 404. Zwykły nieistniejący URL/obiekt nie staje się incydentem. Jeżeli 404 ukrywa istniejący niedostępny zasób, zapisywana jest odmowa bez zmiany odpowiedzi. Test obejmuje rzeczywistą 404 usuniętego logicznie konta i kontrolowaną 404 niedostępnego dokumentu; nie zmienia kontraktu obecnych widoków dokumentów z 403 na 404. Przy niedostępnym audycie odpowiedź jest ogólna 503/no-store, bez danych błędu.

## Transakcje i klasyfikacja błędów

Sukces hasła, konta, ustawienia, poświadczenia, sesji lub kolejki pułapki zatwierdza się razem z odpowiednim audytem. Oczekiwany błąd zapisuje się po wycofaniu savepointu operacji. Zewnętrzny rollback wycofa także wpis, dlatego wywołujący obsługuje oczekiwaną odmowę poza własną granicą transakcji. Kosztowne sprawdzanie/hashing hasła pozostaje przed blokadą zapisu.

Nie da się zapisać do całkowicie niedostępnej lub zablokowanej bazy. Recorder pozostawia wtedy jedynie stałą diagnostykę bez danych wyjątku, odrzuca sukces i zachowuje właściwy wynik konfliktu. Wylogowanie oraz odebranie dostępu mają pierwszeństwo przed powodzeniem zapisu audytu.

`invalid_credentials` dotyczy sprawdzonych poświadczeń; CAPTCHA, honeypot i próba podczas blokady nie zwiększają takiej kategorii. Dla zmiany hasła kwalifikują się odrzucone pola, polityka, stare hasło i token. `captcha_unavailable` oraz `conflict` oznaczają infrastrukturę/stan, więc przyszła detekcja nie powinna liczyć ich jako błędów użytkownika. Brak konfiguracji CAPTCHA jest niedostępnością również wtedy, gdy formularz nie zawiera tokenu. GET, brak kontekstu i odrzucony CSRF nie tworzą `password_change`.

Wyniki kontroli: [zapis weryfikacji](../verification.md). Dalsza realizacja: [zadania modułu 3](../../specs/003-security-monitoring/tasks.md).
