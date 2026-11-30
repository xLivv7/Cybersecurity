# Detekcja i alerty — wariant 7

## Reguła logowania T069

Pięć wyników login/failure/invalid_credentials tej samej tożsamości w oknie (t − 300 s, t] uruchamia alert. Tożsamość jest istniejącym HMAC znormalizowanego loginu, także dla nieznanych kont. Nie zapisuje się dowolnej podanej nazwy. Próby odrzucone przez CAPTCHA, honeypot, blokadę albo infrastrukturę nie są błędnymi poświadczeniami. Limit alertu jest stały, niezależny od konfigurowanego limitu blokady.

DetectionState ma trwałą unikalną parę reguła/tożsamość, stan serii i ostatni przetworzony identyfikator. Zdarzenia liczy niezmienna historia, nie licznik blokady. Sukces logowania nie usuwa poprzednich błędów. Przed nowym kwalifikującym zdarzeniem reguła ponownie uzbraja się, jeśli liczba wcześniejszych wyników w jego oknie spadła poniżej progu. Ponowne przetworzenie tego samego lub wcześniejszego ID nie tworzy alertu. Reguła alertu nie konsumuje własnego wpisu.

Źródło, nowy systemowy AuditEvent alert, trwałe SecurityAlert i stan deduplikacji mają wspólną transakcję. Recorder jest miejscem integracji; sama migracja ani techniczny import historycznych modeli nie wyzwala alarmów. Blokada pliku przed BEGIN IMMEDIATE z E17 serializuje również procesy. Checkpoint powstaje po całej transakcji i obejmuje zarówno źródło, jak i alert oraz ewentualną blokadę konta/IP. Awaria alertu wycofuje źródło i zmianę domenową przed commit; awaria publikacji po commit pozostawia uwierzytelniony pending zgodnie z E17.

SecurityAlert ma niezmienne relacje do źródła i audytowanego komunikatu, liczbę, okno oraz pierwszy/ostatni czas UTC. ORM i triggery SQLite zabraniają edycji, kasowania i podmiany istniejącego ID. Komenda check_audit oraz zapis sprawdzają komplet sześciu triggerów audytu i alertów. DetectionState jest stanem operacyjnym, bez automatycznej retencji. Purge modułu 2 nie obejmuje nowych modeli.

Testy T069: 25 PASS, obejmują 4/5/6, dokładne 300 sekund, przyszłe daty i północ UTC, odrębne konta, HMAC, sukces w oknie, restart, idempotencję, rollback i zgodność checkpointu, SQL/ORM oraz dwa procesy. Rzeczywiste POST logowania sprawdzono przy limitach blokady 2/5/8. Kod password_failures jest podłączony przez T070; interfejs należy do T071. Nie wysyłamy poczty ani alertów Canarytokens.


## Reguła zmian hasła T070

Trzy kwalifikujące wyniki password_change/failure tego samego ID użytkownika w oknie (t − 600 s, t] dają jeden alert. full, INITIAL, RESET i EXPIRED mają wspólny licznik. Niezmienny login oraz wersja sesji nie zastępują stabilnego ID osoby. Zmiana hasła albo wydanie poświadczenia nie usuwa wcześniejszych wyników z okna.

Dozwolone powody to form_invalid, old_secret_invalid, policy_rejected, captcha_invalid i validation_rejected, wyłącznie przy znanym użytkowniku działającym na własnym koncie i jednym z czterech kontekstów. captcha_unavailable, conflict, GET, odrzucony CSRF i brak kontekstu nie kwalifikują się. Odrzucenie tokenu zapisuje również osobne captcha_rejected, ale reguła konsumuje tylko jeden password_change. Algorytm rearm, deduplikacja, transakcja i checkpoint są wspólne z regułą logowania; alert nie może uruchomić kolejnego alertu.

21 testów T070 PASS; ze wcześniejszym audytem haseł 63 PASS. Rzeczywiste formularze obejmują wszystkie konteksty i przejścia INITIAL → full → RESET → EXPIRED jednego konta, z udanymi zmianami po drodze. Granice 2/3/4 i 600 s, odrębne osoby, błędy infrastruktury, brak sekretów, rollback i dwa procesy mają osobne kontrole. Nie dodano migracji ani nowej konfiguracji progu.
