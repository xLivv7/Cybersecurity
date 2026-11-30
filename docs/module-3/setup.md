# Konfiguracja dziennika bezpieczeństwa

Stan: E14–E19 ukończone, moduł 3, wariant 7. Tabela, wspólny recorder i ochrona przed zmianą są gotowe; logowanie, sesje, hasła, administracja i odmowy dostępu zapisują zdarzenia. [Katalog zdarzeń](events.md) wskazuje źródła i testy. Pełna sesja ADMIN udostępnia „Dziennik” pod `/management/audit/`: listę, filtry i eksport CSV. [Instrukcja przeglądania i eksportu](journal.md), [odbiór interfejsu](ui-acceptance.md). Dzienne sumy SHA-256, pending/recovery i pełna kontrola są gotowe. [Instrukcja integralności](integrity.md) opisuje pierwszą inicjalizację, kopie i odtwarzanie. Detekcja 5/300 i 3/600 oraz trwałe komunikaty ADMIN są gotowe. [Instrukcja detekcji i alertów](detection.md). [Demonstracja i macierz odbioru](acceptance.md) są dostępne. Lokalna regresja i oba joby GitHub Actions Windows/Linux mają PASS; T073/E19 i podstawowy moduł 3 są odebrane. Opcjonalny webhook pominięto decyzją użytkowniczki z 2026-11-30; przyjęty zakres nie ma zaległych zadań.

## Aktualizacja lokalnej instalacji

Uruchom polecenia w katalogu projektu z istniejącym `.env` i środowiskiem `.venv`. Nie zastępuj `.env` plikiem przykładowym. Przed zmianą schematu zachowaj spójną kopię SQLite, najlepiej przez API backup SQLite; samo kopiowanie aktywnej bazy bez uwzględnienia WAL może nie dać spójnej kopii.

PowerShell:

```powershell
.venv\Scripts\python.exe manage.py migrate
.venv\Scripts\python.exe manage.py check_audit
# Tylko przy pierwszym przejściu na E17, po kopii i kontroli historii:
.venv\Scripts\python.exe manage.py init_audit_integrity --trust-current-history
.venv\Scripts\python.exe manage.py runserver
```

Linux:

```bash
.venv/bin/python manage.py migrate
.venv/bin/python manage.py check_audit
# Jednorazowa inicjalizacja po kopii i kontroli historii:
.venv/bin/python manage.py init_audit_integrity --trust-current-history
.venv/bin/python manage.py runserver
```

Migracje audytu tworzą nową tabelę i jeden systemowy wpis `journal_started`. Jego czas UTC oznacza początek nowej historii; nie jest datą początku całego projektu. Dawne incydenty modułu 2 pozostają w `security_securityevent`, bez dopisywania nieznanych aktorów i adresów IP. Migracje nie zmieniają kont, haseł, dokumentów ani polityki logowania.

`check_audit` sprawdza obecność i definicje sześciu triggerów SQLite (trzy dziennika i trzy trwałych alertów). Wynik `audit.E001` oznacza brak kompletnej ochrony; sprawdź zastosowane migracje. Nie usuwaj istniejącej historii ani nie odtwarzaj sum z dowolnej zastanej zawartości. To odrębna kontrola wykonywana po migracji; nie blokuje pierwszego `migrate` na pustej bazie i nie potwierdza dziennych SHA-256. Przed każdym zapisem przez recorder ochrona SQL jest ponownie sprawdzana w transakcji; brak ochrony powoduje odmowę zapisu i chronionej operacji.

## Prywatne przechowywanie danych

Lokalnie puste lub nieustawione `AUDIT_INTEGRITY_DIR` oznacza bezwzględną ścieżkę do `.runtime/audit-integrity` w projekcie. `.runtime/` jest ignorowany przez Git. Nie trzeba dopisywać tej zmiennej do istniejącego `.env`, aby ukończyć E14.

Można wskazać własny bezwzględny katalog, np. w PowerShell przez otoczenie procesu:

```powershell
$env:AUDIT_INTEGRITY_DIR = 'C:\CybersecurityLocal\audit-integrity'
```

W produkcji `AUDIT_INTEGRITY_DIR` musi być ustawione jawnie w otoczeniu procesu. Produkcja nie wczytuje `.env`. Katalog powinien być prywatny, dostępny tylko dla konta procesu i uprawnionego operatora. Wewnątrz projektu dozwolone jest wyłącznie `.runtime/`; poza projektem można użyć odrębnej lokalizacji. Katalog nie może być katalogiem publicznym static/media, jego podkatalogiem ani nadrzędnym katalogiem obejmującym publiczne dane. Walidacja uwzględnia ścieżki rozwiązane po dowiązaniach.

E17 tworzy dzienne SHA-256 i inwentarz po jawnej inicjalizacji. Obowiązkowy backend `apps.audit.db` koordynuje blokadę pliku przed BEGIN oraz pending/publikację po commit. Brak sum nie inicjalizuje nowej bazy zaufania. Nie ponawiaj inicjalizacji istniejącego dziennika — użyj opisanej procedury recovery wyłącznie dla dokładnego pending.

Audyt jest obowiązkowy. Nie istnieje obsługiwany przełącznik `AUDIT_ENABLED`; jego ustawienie powoduje błąd konfiguracji. Usunięcie `apps.audit` z `INSTALLED_APPS`, wyłączenie `USE_TZ` lub ustawienie routingu do innej bazy jest odrzucane przy inicjalizacji Django. Obecna ochrona SQL jest przeznaczona dla SQLite.

## Dane trwałe a retencja modułu 2

| Dane | Przeznaczenie | Działanie `purge_security_events --execute` |
|---|---|---|
| `audit_auditevent` | Trwały dziennik modułu 3 | Nie dotyka |
| SecurityAlert / DetectionState | Trwałe komunikaty i stan reguł modułu 3 | Nie dotyka |
| Prywatny katalog integralności | Sumy dzienne, inwentarz i prywatny klucz recovery | Nie dotyka |
| `security_securityevent` | Pomocnicze incydenty modułu 2 | Usuwa starsze niż 7 dni, bez sygnału albo z sygnałem sent |
| `security_canarysignal` | Dostarczanie sygnałów pułapki | Zachowuje pending/error; sent może zniknąć ze starym incydentem |
| `security_captcharedemption` | Odciski wykorzystanych tokenów | Usuwa wygasłe |
| Liczniki kont/IP, konta i poświadczenia | Bieżący stan ochrony | Nie dotyka |

Domyślnie `purge_security_events` pokazuje kandydatów bez usuwania. Przełącznik `--execute` nie rozszerza zakresu na audyt ani katalog plików. Modele alertów i stanu detekcji również pozostają poza tą komendą.

Nie ma aplikacyjnej funkcji edycji ani usuwania wpisów audytu. Ochrona działa na poziomie modelu/QuerySet i triggerów bazy, także dla surowych UPDATE/DELETE oraz podmiany przez `INSERT OR REPLACE`. Konto procesu potrzebuje zapisu do SQLite, więc właściciel systemu/pliku bazy nadal może ingerować poza aplikacją; E17 wykrywa taką ingerencję względem chronionych plików. Nie używaj `flush`, cofania schematu ani ręcznych SQL do utrzymania rzeczywistego dziennika. Testowy flush używa wyłącznie fixture pytest w odrębnej bazie.

Dziennik nie ma w tym module automatycznego czyszczenia. Monitoruj rozmiar bazy i wolne miejsce, zachowuj kopie oraz ogranicz dostęp do plików. Kopia musi obejmować spójnie bazę i pliki sum. Rzeczywistych baz, logów, eksportów, kluczy i checkpointów nie dodajemy do Git.

## Kontrakt zapisu dla kolejnych etapów

`apps/audit/recorder.py` buduje kontekst z rozpoznanego konta i kanonicznego `REMOTE_ADDR`. Nie czyta POST, cookies, tokenów ani `X-Forwarded-For`. Dla nieznanego loginu zapisuje wyłącznie HMAC. Zmiany ustawień mogą zawierać tylko wymienione niesekretne pola o jawnych typach. Opisy są generowane z katalogu, bez surowego tekstu wyjątków.

`audited_operation` zatwierdza zmianę domenową i sukces we wspólnej transakcji. Serwisy aplikacji zapisują sukces w swojej krótkiej transakcji, a wspólny `audit_rejections` rejestruje oczekiwaną odmowę po rollback; nie obejmujemy kosztownego hashowania blokadą zapisu. Wywołujący musi obsłużyć taką odmowę poza własnym savepointem; zewnętrzny rollback obejmie również wpis audytu. Niedostępny zapis daje `AuditUnavailable` i stałą diagnostykę `audit_write_failed`/`audit_operation_failed`, bez treści sekretów. Wylogowanie i odebranie dostępu następują nawet przy błędzie zapisu ich audytu. Odmowy HTTP mają bezpieczne kody zasobów/operacji i nie dublują wpisów serwisu.

Szczegóły i dalsze zadania: [specyfikacja](../../specs/003-security-monitoring/spec.md), [plan](../../specs/003-security-monitoring/plan.md), [taski](../../specs/003-security-monitoring/tasks.md).
