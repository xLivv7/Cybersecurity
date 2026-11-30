# Detekcja i alerty — wariant 7

## Reguła logowania T069

Pięć wyników login/failure/invalid_credentials tej samej tożsamości w oknie (t − 300 s, t] uruchamia alert. Tożsamość jest istniejącym HMAC znormalizowanego loginu, także dla nieznanych kont. Nie zapisuje się dowolnej podanej nazwy. Próby odrzucone przez CAPTCHA, honeypot, blokadę albo infrastrukturę nie są błędnymi poświadczeniami. Limit alertu jest stały, niezależny od konfigurowanego limitu blokady.

DetectionState ma trwałą unikalną parę reguła/tożsamość, stan serii i ostatni przetworzony identyfikator. Zdarzenia liczy niezmienna historia, nie licznik blokady. Sukces logowania nie usuwa poprzednich błędów. Przed nowym kwalifikującym zdarzeniem reguła ponownie uzbraja się, jeśli liczba wcześniejszych wyników w jego oknie spadła poniżej progu. Ponowne przetworzenie tego samego lub wcześniejszego ID nie tworzy alertu. Reguła alertu nie konsumuje własnego wpisu.

Źródło, nowy systemowy AuditEvent alert, trwałe SecurityAlert i stan deduplikacji mają wspólną transakcję. Recorder jest miejscem integracji; sama migracja ani techniczny import historycznych modeli nie wyzwala alarmów. Blokada pliku przed BEGIN IMMEDIATE z E17 serializuje również procesy. Checkpoint powstaje po całej transakcji i obejmuje zarówno źródło, jak i alert oraz ewentualną blokadę konta/IP. Awaria alertu wycofuje źródło i zmianę domenową przed commit; awaria publikacji po commit pozostawia uwierzytelniony pending zgodnie z E17.

SecurityAlert ma niezmienne relacje do źródła i audytowanego komunikatu, liczbę, okno oraz pierwszy/ostatni czas UTC. ORM i triggery SQLite zabraniają edycji, kasowania i podmiany istniejącego ID. Komenda check_audit oraz zapis sprawdzają komplet sześciu triggerów audytu i alertów. DetectionState jest stanem operacyjnym, bez automatycznej retencji. Purge modułu 2 nie obejmuje nowych modeli.

Testy T069: 25 PASS, obejmują 4/5/6, dokładne 300 sekund, przyszłe daty i północ UTC, odrębne konta, HMAC, sukces w oknie, restart, idempotencję, rollback i zgodność checkpointu, SQL/ORM oraz dwa procesy. Rzeczywiste POST logowania sprawdzono przy limitach blokady 2/5/8. Zarezerwowany kod password_failures będzie podłączony w T070, interfejs w T071. Nie wysyłamy poczty ani alertów Canarytokens.
