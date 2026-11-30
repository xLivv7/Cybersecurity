# Detekcja i alerty — wariant 7

## Reguła logowania T069

Pięć wyników login/failure/invalid_credentials tej samej tożsamości w oknie (t − 300 s, t] uruchamia alert. Tożsamość jest istniejącym HMAC znormalizowanego loginu, także dla nieznanych kont. Nie zapisuje się dowolnej podanej nazwy. Próby odrzucone przez CAPTCHA, honeypot, blokadę albo infrastrukturę nie są błędnymi poświadczeniami. Limit alertu jest stały, niezależny od konfigurowanego limitu blokady.

DetectionState ma trwałą unikalną parę reguła/tożsamość, stan serii i ostatni przetworzony identyfikator. Zdarzenia liczy niezmienna historia, nie licznik blokady. Sukces logowania nie usuwa poprzednich błędów. Przed nowym kwalifikującym zdarzeniem reguła ponownie uzbraja się, jeśli liczba wcześniejszych wyników w jego oknie spadła poniżej progu. Ponowne przetworzenie tego samego lub wcześniejszego ID nie tworzy alertu. Reguła alertu nie konsumuje własnego wpisu.

Źródło, nowy systemowy AuditEvent alert, trwałe SecurityAlert i stan deduplikacji mają wspólną transakcję. Recorder jest miejscem integracji; sama migracja ani techniczny import historycznych modeli nie wyzwala alarmów. Blokada pliku przed BEGIN IMMEDIATE z E17 serializuje również procesy. Checkpoint powstaje po całej transakcji i obejmuje zarówno źródło, jak i alert oraz ewentualną blokadę konta/IP. Awaria alertu wycofuje źródło i zmianę domenową przed commit; awaria publikacji po commit pozostawia uwierzytelniony pending zgodnie z E17.

SecurityAlert ma niezmienne relacje do źródła i audytowanego komunikatu, liczbę, okno oraz pierwszy/ostatni czas UTC. ORM i triggery SQLite zabraniają edycji, kasowania i podmiany istniejącego ID. Komenda check_audit oraz zapis sprawdzają komplet sześciu triggerów audytu i alertów. DetectionState jest stanem operacyjnym, bez automatycznej retencji. Purge modułu 2 nie obejmuje nowych modeli.

Testy T069: 25 PASS, obejmują 4/5/6, dokładne 300 sekund, przyszłe daty i północ UTC, odrębne konta, HMAC, sukces w oknie, restart, idempotencję, rollback i zgodność checkpointu, SQL/ORM oraz dwa procesy. Rzeczywiste POST logowania sprawdzono przy limitach blokady 2/5/8. Kod password_failures jest podłączony przez T070; interfejs jest gotowy w T071. Nie wysyłamy poczty ani alertów Canarytokens.


## Reguła zmian hasła T070

Trzy kwalifikujące wyniki password_change/failure tego samego ID użytkownika w oknie (t − 600 s, t] dają jeden alert. full, INITIAL, RESET i EXPIRED mają wspólny licznik. Niezmienny login oraz wersja sesji nie zastępują stabilnego ID osoby. Zmiana hasła albo wydanie poświadczenia nie usuwa wcześniejszych wyników z okna.

Dozwolone powody to form_invalid, old_secret_invalid, policy_rejected, captcha_invalid i validation_rejected, wyłącznie przy znanym użytkowniku działającym na własnym koncie i jednym z czterech kontekstów. captcha_unavailable, conflict, GET, odrzucony CSRF i brak kontekstu nie kwalifikują się. Odrzucenie tokenu zapisuje również osobne captcha_rejected, ale reguła konsumuje tylko jeden password_change. Algorytm rearm, deduplikacja, transakcja i checkpoint są wspólne z regułą logowania; alert nie może uruchomić kolejnego alertu.

21 testów T070 PASS; ze wcześniejszym audytem haseł 63 PASS. Rzeczywiste formularze obejmują wszystkie konteksty i przejścia INITIAL → full → RESET → EXPIRED jednego konta, z udanymi zmianami po drodze. Granice 2/3/4 i 600 s, odrębne osoby, błędy infrastruktury, brak sekretów, rollback i dwa procesy mają osobne kontrole. Nie dodano migracji ani nowej konfiguracji progu.


## Komunikaty ADMIN T071

Po ponownym uruchomieniu serwera i zalogowaniu pełnej sesji ADMIN pulpit pokazuje trzy najnowsze alerty. Nawigacja „Alerty” oraz „Otwórz wszystkie alerty” prowadzą do /management/audit/alerts/. Lista ma 20 pozycji na stronę i podpisany zakres. „Wczytaj najnowsze alerty” wybiera nowy zakres; przechodzenie między stronami zachowuje dotychczasowy. Komunikaty są trwałą historią wykrytych serii, a nie listą potwierdzonych/rozwiązanych incydentów. Nie ma automatycznego kasowania ani uznawania ich za rozwiązane po odczycie.

Każdy komunikat ma regułę, ostatni czas UTC, liczbę i okno prób, zakres UTC, IP oraz konto. Nieznane konto pokazuje jedynie skrót bezpiecznego identyfikatora, bez podanej nazwy. Linki „Zdarzenie źródłowe” i „Wpis alertu” ustawiają nowy filtr ID wpisu w dzienniku. Lista i CSV zwracają wtedy dokładnie ten rekord. HTML podlega escapingowi, metadane nadal mają allowlistę i ochronę eksportu z E16.

Dostęp wymaga pełnej aktualnej sesji ADMIN także przez bezpośredni URL. Odczyt listy lub podglądu na pulpicie zapisuje journal_viewed po wybraniu zakresu. Nie uruchamia kolejnych alarmów. Nie dodano pollingu, żądań w tle ani skryptu odnawiającego sesję. Dotychczasowy /session/status/ pozostaje pasywny i nie odczytuje listy alertów. Błąd integralności blokuje listę, ale na pulpicie pozostawia przycisk kontroli sum. Niepoprawne powiązania alertu z niezmiennym audytem dają ogólną niedostępność zamiast mylącego komunikatu.

Nowe instalacje przechodzą standardowe migrate i jednorazowy init integralności według setup.md. Istniejąca instalacja E17 wymaga tylko migrate i check_audit po spójnej kopii bazy/katalogu. Nie inicjalizuj istniejących sum ponownie. Progi detekcji są stałe, nie wymagają nowych kluczy ani zmiennych .env. Kanał to panel ADMIN, bez poczty, webhooka lub wyzwalania Canarytokens. Stare zakresy listy po aktualizacji należy odświeżyć.

20 testów T071 PASS: role/konteksty, dokładne linki i CSV, prywatność/escaping, paginacja ze świeżym alertem, błędny zakres, brak aktywności sesji przy odpytywaniu statusu, restart połączenia, ochrona nieprawidłowych relacji i zachowanie modeli/sum przy retencji. Pełna regresja: 832 Python i 8 JavaScript PASS. Rzeczywista przeglądarka na osobnej syntetycznej bazie pokazała oba komunikaty po pięciu nieudanych logowaniach i trzech nieudanych zmianach hasła przez istniejące formularze. [Protokół](ui-acceptance.md) opisuje kontrolowany transport CAPTCHA i granice tego odbioru.
