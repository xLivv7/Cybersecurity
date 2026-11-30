# Zadania modułu monitorowania zdarzeń bezpieczeństwa

Status: E14–E19 ukończone, 18/18 podstawowych wykonanych; 2 opcjonalne pominięte
Wersja: 0.19
Data: 2026-11-30
Wariant indywidualny: **7**
Podstawa: [specyfikacja 0.1](spec.md), [plan 0.1](plan.md), [źródło i decyzje](source.md).

Numeracja jest kontynuowana po E13/T055. Pole wyboru oznacza implementację i weryfikację. Po wykonaniu zadania zapisujemy dowód w `docs/verification.md` i osobny logiczny commit, a następnie przechodzimy do kolejnego. Niezaznaczone zadania pozostają planem, chyba że wyraźnie oznaczono je jako pominięte decyzją użytkowniczki. T074–T075 nie należą do dalszego zakresu i nie są zadaniami wykonanymi.

## E14 Fundament i ochrona dziennika

### T056 Model dziennika i migracje

- [x] Utworzyć tabelę audytu zgodną z wariantem 7.

**Zakres:** dodać aplikację `apps/audit`, `AuditEvent`, katalog akcji/wyników, pola aktora i celu, UTC, IP, kod opisu i bezpieczną korelację. Zaplanować indeksy dla filtrów i okien detekcji; nie zapisywać haseł ani dowolnych payloadów. Zachować `SecurityEvent`/`CanarySignal` jako dane modułu 2. Jawnie określić początek nowej historii, bez uzupełniania nieznanych dawnych IP/aktorów.

**Zależności:** ukończone moduły 1–2.
**Wymagania:** M3-LOG-01, M3-LOG-05, M3-PROT-04; M3-AC-01.
**Gotowe, gdy:** migracje przechodzą na pustej i istniejącej syntetycznej bazie, zachowują konta/politykę/kolejkę, a walidacja i indeksy są sprawdzone. Inne role i reguły ADMIN nie zmieniają się.

**Wykonano 2026-11-30:** `apps/audit`, katalog i `AuditEvent`, migracje 0001–0002 z jawnym wpisem rozpoczęcia historii. 20 testów modelu/migracji PASS, Django check i zgodność migracji PASS. Dawne incydenty, konta, ustawienia, pułapki, kolejka i dokumenty zachowane w testach aktualizacji. Integracje przepływów pozostają zakresem E15.

### T057 Wspólny bezpieczny zapis zdarzeń

- [x] Wprowadzić obowiązkowy serwis dopisywania i ochronę wpisów przed zmianą.

**Zakres:** `recorder.py`, jawny kontekst aktora/celu/IP, allowlista metadanych, kody opisów, ograniczenia długości i znaków sterujących. Ochrona modelu, QuerySet i SQLite przed edycją/usuwaniem/kaskadami; brak przełącznika wyłączenia. Wspólna transakcja sukcesu i wpisu, odrębny zapis oczekiwanego błędu po rollback, kontrolowana awaria audytu. Przygotować integrację checkpointów z E17, bez deklarowania integralności przed jego ukończeniem.

**Zależności:** T056.
**Wymagania:** M3-LOG-01, M3-LOG-05, M3-PROT-01–02; M3-AC-03–05.
**Gotowe, gdy:** testy obejmują rollback, niedostępny zapis, CR/LF/HTML, brak sekretów oraz zakaz `.save()` nad istniejącym wpisem, aktualizacji masowej, usunięcia i kaskady. Nie ma cichego sukcesu operacji chronionej po błędzie audytu.

**Wykonano 2026-11-30:** recorder z jawnym kontekstem, schematy dozwolonych metadanych, atomowa operacja z zapisem sukcesu/błędu, ochrona modelu/QuerySet i trzy triggery SQLite, również przeciw `INSERT OR REPLACE`. 62 testy audytu PASS; pełna regresja 499 Python i 8 JavaScript PASS. Szczegóły w `docs/verification.md`. Zabezpieczenia nie są jeszcze podłączone do przepływów aplikacji — to E15; sumy dzienne pozostają E17.

### T058 Zgodność retencji i konfiguracja lokalna

- [x] Oddzielić trwały audyt od czyszczonych danych pomocniczych.

**Zakres:** sprawdzić i dostosować `purge_security_events`, konfigurację startu, `.env.example`, ignorowanie lokalnych danych oraz miejsce przechowywania przyszłych sum. Audyt nie jest objęty retencją 7 dni. Instrukcja wyjaśnia początek historii i wzrost danych; nie dodawać funkcji usuwania dziennika.

**Zależności:** T056–T057.
**Wymagania:** M3-PROT-03–04; M3-AC-01, M3-AC-04.
**Gotowe, gdy:** podgląd i `--execute` retencji nie zmieniają żadnego wpisu audytu, zachowują pending/error Canarytokens i dotychczasowe reguły CAPTCHA. Start z wadliwą konfiguracją nie pomija audytu. Lokalne dane są wykluczone z Git.

**Wykonano 2026-11-30:** retencja zachowuje 30-dniowy audyt i pliki sum, pending/error oraz dotychczasowe zasady CAPTCHA. Konfiguracja obowiązkowa, lokalny katalog `.runtime`, jawny prywatny katalog produkcyjny, odrzucenie publicznych/wersjonowanych ścieżek i wyłączania audytu. `check_audit` oraz kontrola przy zapisie wykrywają brak/podmianę triggerów. Instrukcja: `docs/module-3/setup.md`. Pełna regresja **528 Python i 8 JavaScript PASS**, Ruff/format/Django/migracje PASS. Migracje 0001–0003 zastosowano lokalnie po spójnym backupie SQLite; wszystkie dane 19 wcześniejszych tabel zachowane.

**Zakończenie E14:** T056–T058 wykonane i zweryfikowane, każde z osobnym commitem. Dziennik ma fundament, ochronę i konfigurację; rejestrowanie działań aplikacji rozpoczyna E15 od **T059**. Brak jeszcze przeglądarki, dziennych SHA-256 i reguł detekcji — należą do E16–E18.

## E15 Rejestrowanie wszystkich wymaganych zdarzeń

### T059 Audyt logowania i cyklu sesji

- [x] Podłączyć logowanie, bramki, blokady i zakończenia sesji do dziennika.

**Zakres:** udane/błędne logowanie, ograniczone konteksty, blokada konta/IP i próby podczas blokady, CAPTCHA/honeypot, pułapka Canarytokens, wylogowanie i zakończenie dostępu przez bezczynność/unieważnienie. Aktora ustalić przed usunięciem sesji. Zachować kolejność bramek i atomowość poświadczeń/utworzenia kontekstu. Przy rotacji nie tworzyć fikcyjnego świadomego wylogowania.

**Zależności:** T057–T058.
**Wymagania:** M3-LOG-02, M3-LOG-05, M3-PROT-02; M3-AC-02–05.
**Gotowe, gdy:** testy pełnego/ograniczonego kontekstu, nieznanego loginu, wszystkich bramek i wygaśnięcia potwierdzają właściwe kategorie, aktora/IP oraz brak duplikatów przy pollingu. Istniejąca sesja nie przeżywa błędu zapisu jej zakończenia.

**Wykonano 2026-11-30:** audyt logowania i bramek, atomowe blokady i utworzenie pełnej/ograniczonej sesji, transakcyjny incydent pułapki, wylogowanie, bezczynność i unieważnienie. Techniczna rotacja nie udaje świadomego wylogowania; zakończenie dostępu ma pierwszeństwo przed zapisem audytu. 22 nowe testy HTTP PASS oraz celowana regresja logowania/sesji/IP/pułapek PASS. Szczegóły w `docs/verification.md`.

### T060 Audyt zmian hasła i poświadczeń

- [x] Zapisywać sukces i jeden wynik błędu każdej próby zmiany hasła.

**Zakres:** standardowa zmiana oraz INITIAL/RESET/EXPIRED, błędy pól/polityki/starego hasła/CAPTCHA, reset i wydawanie poświadczeń. Jeden kwalifikujący POST daje najwyżej jeden wynik zmiany. GET, brak kontekstu, CSRF i awaria bazy/dostawcy są rozróżnione zgodnie ze źródłem; błąd dostawcy nie jest kwalifikującym błędem użytkownika. Nie zapisywać wartości ani hashy haseł, tokenów i treści komunikatów zawierających dane formularza.

**Zależności:** T059.
**Wymagania:** M3-LOG-03, M3-LOG-05, M3-PROT-02; M3-AC-02–05, przygotowanie M3-AC-12.
**Gotowe, gdy:** macierz czterech kontekstów potwierdza poprawny wynik, korelację użytkownika i niezmienione poświadczenia po odmowie. Odrzucona CAPTCHA i niedostępność dostawcy mają rozróżnialne bezpieczne kody bez sekretów. Test sprawdza brak podwójnego naliczenia błędu.

**Wykonano 2026-11-30:** jeden wynik zmiany hasła na POST, cztery konteksty, błędy formularza/polityki/starego hasła, odmowa CAPTCHA i odrębna awaria dostawcy. Sukces w transakcji z hashem/historią/wersją; wydanie poświadczenia również audytowane. Hashowanie nadal przed blokadą zapisu. 38 nowych testów audytu haseł PASS, 68 testów wspólnego zestawu i 90 testów regresji usług/CAPTCHA/współbieżności PASS. Brak nowych migracji.

### T061 Audyt zarządzania kontami i ustawieniami

- [x] Rejestrować operacje ADMIN i lokalnego operatora.

**Zakres:** tworzenie/edycja/blokowanie/odblokowanie/logiczne usuwanie użytkowników, zmiany ról, ustawienia przed/po z allowlisty oraz komendy `init_admin`, `recover_admin`, `register_canary`. Rozróżnić aktora i cel; przechować minimalną identyfikację po usunięciu konta. Odmowy walidacji/uprawnień również mają bezpieczny wynik, bez zmiany zasady jednego ADMIN.

**Zależności:** T059–T060.
**Wymagania:** M3-LOG-01, M3-LOG-03, M3-LOG-05, M3-PROT-02; M3-AC-02–05.
**Gotowe, gdy:** macierz operacji sukces/błąd potwierdza atomowość i tożsamość aktora/celu. Snapshot ustawień nie zawiera konfiguracji sekretnej. Komendy mają aktora operatora i IP null; wygenerowane hasło nie trafia do audytu.

**Wykonano 2026-11-30:** serwisy i formularze kont, ról i ustawień oraz komendy init/recover/register zapisują bezpieczne wyniki. Zmiany nazwisk/imion obejmują tylko nazwy pól; role i ustawienia mają jawnie dozwolone wartości przed/po. 19 nowych testów audytu administracji PASS, zestaw z zarządzaniem i polityką IP 49 PASS; osobna regresja komend/modeli/ustawień/pułapek 85 PASS. Awaria zapisu wycofuje zmianę i nie wydaje nowego sekretu. Integracja pozostałych odmów HTTP jest w T062.

### T062 Audyt odmów dostępu i kontrola kompletności

- [x] Uzupełnić odmowy oraz zamknąć macierz źródeł zdarzeń.

**Zakres:** panel ADMIN, zasoby dokumentów, dekoratory dostępu i ograniczony kontekst. Logować faktyczną odmowę uprawnień także wtedy, gdy odpowiedź zewnętrzna jest 404; nie logować każdego nieistniejącego URL jako incydentu. Sprawdzić, że widok i usługa nie dublują jednej odmowy. Przygotować techniczny katalog akcji/powodów i testy poufności wspólne dla wszystkich źródeł.

**Zależności:** T059–T061.
**Wymagania:** M3-LOG-02–05, M3-PROT-02; M3-AC-02–05.
**Gotowe, gdy:** każdy wymagany rodzaj zdarzenia ma wskazane źródło i test, wszystkie istniejące role zachowują uprawnienia, a próby wstrzyknięcia/sekretów nie przenikają do wpisów. Wynik HTTP nie ujawnia więcej o zasobie niż przed zmianą.

**Wykonano 2026-11-30:** odmowy dekoratorów, ograniczonego kontekstu, panelu i serwisów dokumentów mają jeden wpis z kodem zasobu/operacji. Zachowano 403 i ukryte 404; zwykłe brakujące URL/obiekty nie są incydentami. `docs/module-3/events.md` mapuje 24 aktywne kody na źródła/testy i osobno wskazuje 4 kody przyszłych etapów. 26 nowych testów odmów PASS, wspólny zestaw 76 PASS. Odbiór E15: **637 Python i 8 JavaScript PASS**, Ruff/format/Django/migracje PASS. Nie wysyłano rzeczywistych alertów, nie zmieniano lokalnych kont.

**Zakończenie E15:** T059–T062 ukończono, każde z oddzielnym commitem. Audyt logowania/sesji, haseł, administracji i odmów działa w aplikacji. Następne jest **T063 w E16** — przeglądarka dla ADMIN; eksport, dzienne sumy i detekcja pozostają kolejnymi etapami.

## E16 Przeglądarka dziennika i eksport

### T063 Lista i filtrowanie dla administratora

- [x] Udostępnić ADMIN listę audytu z paginacją i filtrami.

**Zakres:** selektor, formularz filtrów, routing, szablon i nawigacja. Filtry aktor/cel, daty UTC, akcja, wynik; stabilne sortowanie i strony po 50 wpisów. Pełna aktualna sesja ADMIN, bez dodawania Audytora. Odczyt listy zapisuje jeden wpis po wybraniu snapshotu; prywatne cache headers i escaping.

**Zależności:** T062.
**Wymagania:** M3-VIEW-01–02, M3-VIEW-04, M3-LOG-04; M3-AC-06, M3-AC-10.
**Gotowe, gdy:** filtry i granice dat zwracają oczekiwane zdarzenia, paginacja nie miesza snapshotu, a inne role i konteksty ograniczone nie uzyskują danych przez URL. Odczyt nie tworzy pętli własnych wpisów.

**Wykonano 2026-11-30:** lista `/management/audit/`, nawigacja ADMIN, osobne filtry aktora/celu, dni UTC, akcja/wynik i strony po 50. Podpisany zakres jest związany z filtrem oraz wersją ADMIN; przechodzenie między stronami nie obejmuje nowych zdarzeń. Odczyt wybiera snapshot przed dopisaniem własnego wyniku. 26 nowych testów listy PASS, wspólny zestaw 63 PASS, Django check i zgodność migracji PASS. Odbiór wizualny pozostaje w T065.

### T064 Eksport filtrowanego dziennika

- [x] Dodać bezpieczny eksport CSV zgodny z widocznymi filtrami.

**Zakres:** wspólny selektor, snapshot do ID, format UTC/UTF-8, dokumentowane kolumny, POST z CSRF i limit 10 000. Zbyt duży eksport wymaga zawężenia, bez cichego obcięcia. Neutralizować formuły, CR/LF i poprawnie cytować komórki. Zapisać audyt eksportu przed wydaniem pliku, bez obejmowania go własnym snapshotem.

**Zależności:** T063.
**Wymagania:** M3-VIEW-01–04, M3-LOG-04–05; M3-AC-03, M3-AC-07, M3-AC-10.
**Gotowe, gdy:** zawartość CSV odpowiada filtrowi/snapshotowi, nie zawiera sekretów ani aktywnych formuł, a błędny CSRF/rola/zakres nie wydaje pliku. Nie powstaje stała publiczna kopia eksportu.

**Wykonano 2026-11-30:** POST `/management/audit/export/`, wymagany podpisany zakres i CSRF, wspólny selektor, limit 10 000 bez obcinania. CSV UTF-8/BOM, średnik, cytowanie wszystkich komórek i neutralizacja formuł jawnym prefiksem. Audyt powstaje przed wydaniem i poza plikiem; nie ma serwerowych kopii eksportu. 27 nowych testów eksportu PASS, wspólny zestaw 53 PASS, w tym rzeczywiste 10 000/10 001 rekordów. Instrukcja: `docs/module-3/journal.md`.

### T065 Regresja uprawnień i bezpieczeństwa interfejsu

- [x] Zweryfikować listę i eksport przez rzeczywiste żądania HTTP oraz przeglądarkę.

**Zakres:** role i konteksty, bezpośrednie URL, puste/błędne filtry, actor versus target, północ UTC, paginacja, limit eksportu, injection HTML/CSV/CRLF. Kontrola klawiatury, opisów filtrów, wyników pustych i ukrycia nawigacji dla innych ról. Powiązanie odmów z audytem.

**Zależności:** T063–T064.
**Wymagania:** M3-LOG-04–05, M3-VIEW-01–04; M3-AC-03, M3-AC-06–07, M3-AC-10.
**Gotowe, gdy:** testy sprawdzają treść i skutki w dzienniku, a ręczny odbiór pokazuje poprawny filtr, listę i pobrany plik na danych syntetycznych. Dowody nie zawierają danych użytkowniczki ani sekretów.

**Wykonano 2026-11-30:** 11 dodatkowych testów regresji; wspólny zestaw listy/eksportu 64 PASS. Pełny pytest 701 PASS, JavaScript 8 PASS, Ruff/format, Django check i zgodność migracji PASS. Rzeczywista przeglądarka na odrębnej bazie potwierdziła strony 50/17, wszystkie filtry, pusty wynik, walidację dat, klawiaturę i widoki 1280/390 px. Pobrany CSV zawiera dokładnie cztery oczekiwane ID, a wpis eksportu pozostaje poza snapshotem. Awaria odczytu daje ogólne 503, także odmowa CSRF ma prywatne no-store. Dowody: `docs/module-3/ui-acceptance.md` i `docs/module-3/evidence/e16-*`. T063–T065 zamykają E16; następne T066/E17.

## E17 Dzienne SHA-256 i weryfikacja integralności

### T066 Kanonizacja i format dziennych sum

- [x] Zdefiniować i zaimplementować SHA-256 wszystkich wpisów dnia UTC.

**Zakres:** wersjonowana, jednoznaczna serializacja wszystkich niezmiennych pól, sortowanie po ID, granice dni i format `YYYY-MM-DD.sha256.json`. Suma, liczba, granica ID i wersja są poza bazą w katalogu operatora; inwentarz pamięta także całe dni. Brak pliku nie inicjalizuje automatycznie nowej bazy zaufania.

**Zależności:** T057–T058, T062.
**Wymagania:** M3-INT-01–02, M3-PROT-04; M3-AC-08–09.
**Gotowe, gdy:** niezależne wektory wzorcowe potwierdzają bajty i digest dla Unicode/null/czasów; zmiana każdego chronionego pola zmienia sumę. Test północy i wielu dni wyklucza pomijanie wpisów i różnice Windows/Linux.

**Wykonano 2026-11-30:** kanoniczny JSON UTF-8 wszystkich 15 pól, ramka długości big endian, UTC z mikrosekundami, dzienny SHA-256 rosnąco po ID i format inwentarza. 19 testów PASS, w tym literalny wektor bajtów/digest i wpływ każdego pola. Kontrakt: `docs/module-3/integrity.md`. Trwały zapis pozostaje w T067.

### T067 Trwałe checkpointy i odtworzenie po awarii

- [x] Połączyć dopisywanie z bezpieczną aktualizacją plików bez ukrywania ingerencji.

**Zakres:** blokada między procesami, stała kolejność blokad, kontrola chronionego prefiksu, atomowa publikacja sum/inwentarza, trwały pending i jawna komenda recovery. Objąć zapisem wszystkie zdarzenia jednej transakcji, także późniejsze alerty. Nie przeliczać zaufanej sumy po rozbieżności; nierozstrzygnięta awaria nie daje PASS. Uzupełnić instrukcję pierwszej inicjalizacji i kopii bazy wraz z sumami.

**Zależności:** T066.
**Wymagania:** M3-INT-02, M3-INT-04–05, M3-PROT-02–04; M3-AC-08–09.
**Gotowe, gdy:** dwa procesy nie gubią checkpointów, rollback nie publikuje sumy, a testy awarii przed/po commit i rename zostawiają rozpoznawalny stan. Recovery zatwierdza wyłącznie dokładnie oczekiwany snapshot; nowy legalny wpis nie maskuje wcześniejszej ingerencji.

**Wykonano 2026-11-30:** AuditCheckpoint/pending, migracja 0004 i obowiązkowy backend SQLite koordynują blokadę plikową przed zewnętrzną transakcją oraz publikację po commit. Komendy jawnej inicjalizacji i dokładnego recovery, bez resetu po rozbieżności. 13 testów commit/rollback, dwóch procesów, nagłych awarii i odmowy maskowania ingerencji PASS. Instrukcja: `docs/module-3/integrity.md`.

### T068 Weryfikacja całego dziennika dla ADMIN

- [x] Dodać pełną kontrolę i jednoznaczny wynik w panelu oraz komendzie operatora.

**Zakres:** POST z CSRF, cały dziennik i inwentarz, trzy stany wyniku, wskazanie dnia rozbieżności. Rejestrować snapshot i wynik weryfikacji. Przy ingerencji zachować zaufane pliki, zablokować zwykłe operacje chronione i umożliwić specjalny systemowy wpis wyniku bez zmiany naruszonego checkpointu. Nie dodawać przycisku automatycznej naprawy/resetu sum.

**Zależności:** T063, T067.
**Wymagania:** M3-LOG-04, M3-VIEW-01, M3-INT-03–06; M3-AC-08–10.
**Gotowe, gdy:** zmiana/usunięcie wpisu, brak całego dnia, brak/uszkodzenie pliku i pending nigdy nie dają „nienaruszony”. Ponowna kontrola po własnym wpisie wyniku zachowuje wykryty problem; zdrowy dziennik po kontroli nadal przechodzi kontrolę. Brak uprawnień nie ujawnia danych.

**Wykonano 2026-11-30:** pełna kontrola POST/CSRF w panelu ADMIN i komenda verify_audit_integrity, trzy stany, snapshot przed własnym wynikiem i systemowy zapis problemu bez podmiany sum. Zwykłe operacje chronione odmawiają, pulpit/kontrola/status/wylogowanie pozostają dostępne. Dokładny pending może objąć znany wynik kontroli i nadal wymaga jawnego recovery. HMAC prywatnym kluczem poza bazą i kontrola etapów publikacji blokują podrobienie oraz replay pending. 29 testów kontroli i 17 checkpointów PASS; pełna regresja 766 Python i 8 JavaScript PASS. Przeglądarka potwierdziła wszystkie trzy stany oraz utrzymanie ingerencji po kolejnym wyniku. Instrukcje i dowody: `docs/module-3/integrity.md`, `ui-acceptance.md`, `evidence/e17-*`. Lokalna migracja i inicjalizacja po kopii zachowały 17 dotychczasowych tabel danych; kontrola nienaruszona. T066–T068 zamykają E17, następne T069/E18.

## E18 Dwie reguły detekcji i komunikaty ADMIN

### T069 Pięć błędnych logowań w pięć minut

- [x] Wdrożyć wspólną regułę 5/300 s i trwałą deduplikację alertów.

**Zakres:** modele alertu/stanu, okno `(t − 300 s, t]`, normalizacja/HMAC konta, zapis alertu i zdarzenia w tej samej transakcji. Ponowne uzbrojenie po spadku liczby wcześniejszych prób poniżej progu, bez resetu historii po sukcesie. Nie liczyć bramek CAPTCHA/honeypotu i odmów podczas blokady jako błędnych poświadczeń.

**Zależności:** T059, T067–T068.
**Wymagania:** M3-DET-01, M3-DET-03–04; M3-AC-11, M3-AC-13.
**Gotowe, gdy:** testy 4/5/6 prób, dokładnej granicy 300 s, różnych kont, restartu i równoległości potwierdzają jeden alert na serię. Zmiana progu blokady nie zmienia progu reguły; przy domyślnym limicie piąta próba daje blokadę i alert bez utraty zdarzeń/sumy.

**Wykonano 2026-11-30:** DetectionState, SecurityAlert i migracje 0005–0006, ochrona trwałych powiązań także triggerami SQL. Recorder uruchamia stałą regułę 5/300 w transakcji źródła; alert i checkpoint obejmują wszystkie wpisy. Sukces nie czyści historii, bramki nie liczą się jako błędne hasło. 25 nowych testów PASS (granice, normalizacja, restart, rollback, rzeczywiste logowanie i dwa procesy); 48 testów logowania/listy PASS. Ruff/format, Django check i zgodność migracji PASS. Reguła hasła pozostaje w T070, panel w T071.

### T070 Trzy nieudane zmiany hasła w dziesięć minut

- [x] Wdrożyć indywidualną regułę wariantu 7, 3/600 s per użytkownik.

**Zakres:** wykorzystać wspólny detektor i zdarzenia T060, łącząc standardowy formularz z INITIAL/RESET/EXPIRED dla tej samej tożsamości. Obejmować kwalifikujące błędy walidacji, polityki, starego hasła i CAPTCHA; awarie infrastruktury, CSRF, GET i brak kontekstu pozostają poza licznikiem. Każdy POST liczyć najwyżej raz.

**Zależności:** T060, T069.
**Wymagania:** M3-DET-02–04; M3-AC-12–13.
**Gotowe, gdy:** testy 2/3/4, dokładnej granicy 600 s, czterech kontekstów, różnych użytkowników i równoległości potwierdzają regułę. Sukces po dwóch błędach nie usuwa ich z okna. Alert nie zawiera podanych wartości i nie uruchamia sam siebie.

**Wykonano 2026-11-30:** wspólny detektor ma regułę 3/600 dla stabilnego ID użytkownika, łącząc full/INITIAL/RESET/EXPIRED. Kwalifikują się jawne błędy formularza, starego hasła, polityki i CAPTCHA, bez infrastruktury, braku kontekstu, GET i CSRF. 21 nowych testów PASS, z dotychczasowym audytem haseł 63 PASS: granice, realne formularze i przejścia kontekstów z sukcesem/resetem, brak sekretów, odrębne osoby, rollback oraz dwa procesy. Ruff/format i zgodność migracji PASS; brak nowej migracji. Panel i końcowa regresja pozostają w T071.

### T071 Komunikaty alertów w panelu administratora

- [x] Pokazać trwałe alerty obu reguł w kanale wymaganym przez wariant.

**Zakres:** komunikaty/lista w panelu ADMIN, czas UTC, reguła, liczba/okno, użytkownik lub bezpieczna tożsamość, odnośnik do powiązanego dziennika. Dostęp tylko w pełnej sesji ADMIN. Jeśli potrzebny polling, ma być pasywny i nie odnawiać bezczynności ani nie tworzyć wpisu przy każdym odczycie technicznym.

**Zależności:** T063, T069–T070.
**Wymagania:** M3-VIEW-01, M3-VIEW-04, M3-DET-04–05; M3-AC-13.
**Gotowe, gdy:** kontrolowana sekwencja w aplikacji pokazuje oba komunikaty i poprawne linki, pozostałe role ich nie widzą, a reload/restart zachowuje alert bez duplikatu. Dzienny digest obejmuje zdarzenie źródłowe i alert.

**Wykonano 2026-11-30:** pełna sesja ADMIN widzi trzy ostatnie komunikaty na pulpicie i listę po 20 pod /management/audit/alerts/. Snapshot, UTC, konto/bezpieczna tożsamość, liczba/okno i dokładne linki do źródła/wpisu alertu; nowe pole ID wpisu obejmuje również eksport CSV. Brak automatycznego pollingu, odczyty użytkownika audytowane. 20 testów interfejsu PASS; pełna regresja 832 Python i 8 JavaScript PASS, Ruff/format 196 plików, Django check i zgodność migracji PASS. Przeglądarka potwierdziła oba alerty z rzeczywistych formularzy QA, odświeżenie, klawiaturę, telefon, linki, pobrany CSV i zdrowe sumy. Lokalna migracja 0005–0006 po spójnej kopii zachowała 18 wcześniejszych tabel; kontrola intact. T069–T071 zamykają E18, następne T072/E19. Dowody: `docs/module-3/detection.md`, `ui-acceptance.md`, `evidence/e18-*`.

## E19 Demonstracja i odbiór podstawy

### T072 Izolowana demonstracja i instrukcje operatora

- [x] Zebrać techniczne dowody działania modułu 3 na danych syntetycznych.

**Zakres:** osobna baza i katalog sum, filtr listy, eksport, oba alerty, integralność przed i po zmianie/usunięciu wpisu oraz usunięciu dnia. Ingerencja wyłącznie w jednorazowej kopii przez narzędzie operatora; żadnego endpointu edycji logów. Instrukcja konfiguracji, uprawnień plików, pending/recovery, kopii, ograniczeń SHA-256 i wzrostu danych. Utworzyć `docs/module-3/acceptance.md` oraz zanonimizowane dowody.

**Zależności:** T065, T068, T071.
**Wymagania:** M3-PROT-03–04, M3-INT-06, M3-DET-05; M3-AC-08–14.
**Gotowe, gdy:** scenariusz jest odtwarzalny bez dotykania lokalnych kont użytkowniczki, istnieją dowody rzeczywistego interfejsu i CSV, a kontrola nadal wykrywa ingerencję po kolejnym wpisie. Materiały techniczne nie zawierają aktywnych tokenów, kluczy ani rzeczywistych danych osobowych.

**Wykonano 2026-11-30:** scripts/demonstrate_audit.py tworzy wyłącznie nową bazę i cztery jednorazowe kopie z odrębnymi sumami, bez .env i lokalnych kont. Rzeczywiste formularze Django/CSRF dają oba alerty; eksport ma dokładnie trzy oczekiwane ID. Zmiana/usunięcie wpisu i całego dnia oraz brak pliku nigdy nie dają zielonej kontroli, także po własnym wpisie diagnostycznym. Zaufane pliki pozostają niezmienione, zwykłe dopisanie i lista są blokowane. 6 testów narzędzia PASS; rzeczywista przeglądarka potwierdziła alerty, filtr, pobrany CSV, zdrowe sumy i trzy rodzaje ingerencji. Instrukcje, ograniczenia i dowody: docs/module-3/acceptance.md, evidence/e19-*. Końcowa regresja i macierz Windows/Linux pozostają w T073.

### T073 Regresja i zamknięcie modułu 3

- [x] Potwierdzić komplet podstawy i zgodność modułów 1–3.

**Zakres:** pełny pytest, JavaScript, Ruff/format, Django check, migracje dry-run, CI Windows/Linux, instalacja na pustej i aktualizacja istniejącej syntetycznej bazy. Sprawdzić retencję modułu 2, równoległość, awarie zapisu, granice okien i UTC. Zamknąć M3-AC-01–14 dowodami; zaktualizować indeks SDD i instrukcje. Opcjonalne M3-AC-15 oznaczyć osobno, bez udawania odbioru webhooka.

**Zależności:** T072 oraz wszystkie T056–T071.
**Wymagania:** M3-AC-01–14.
**Gotowe, gdy:** wszystkie kryteria podstawy mają PASS i konkretny dowód, brak regresji dotychczasowych haseł/sesji/uprawnień/CAPTCHA/Canarytokens, a końcowe wyniki pochodzą z bieżącego kodu. Wtedy można zamknąć E14–E19; nie wcześniej.

**Wykonano 2026-11-30:** lokalnie Windows 11 i Linux (Debian bookworm / Docker Desktop WSL2), po 838 pytest i 8 JavaScript PASS, bez błędów/pominięć. Ruff/format 199 plików, check, migracje dry-run i uv.lock PASS. GitHub Actions na e19-acceptance, przebieg 46488394554, SHA b6a669323ffda7cc996387103d2ae00204389b4c: oba joby success; z logów Ubuntu 838 Python / 8 JS (154,72 s), Windows 838 Python / 8 JS (327,71 s), wszystkie pozostałe kontrole PASS. Pełny zestaw obejmuje pustą instalację, migrację zachowującą istniejące syntetyczne dane, retencję, dwa procesy, awarie, granice UTC/300/600 s oraz moduły 1–2. M3-AC-01–14 PASS; T056–T073 i E14–E19 zamknięte. Kod wykonawczy po CI nie zmienił się; T073 zapisuje dokumentację i dowody. Opcjonalne E20/AC15 pozostają poza podstawą. Macierz i URL/ID/hash logów: docs/module-3/acceptance.md, evidence/e19-regression.json i e19-ci.json.

## E20 Opcjonalny webhook Canarytokens

**Status: pominięty decyzją użytkowniczki z 2026-11-30.** T074–T075 nie zostały wykonane i nie są planem dalszych prac. Nie blokują zamkniętego T073 ani modułu 3. Poniższe definicje zachowujemy jako opis niewybranego rozszerzenia; ich ponowne podjęcie wymaga nowej decyzji o zakresie.

### T074 Uwierzytelniony odbiornik webhooka

- [ ] **Pominięte:** przygotować bezpieczny endpoint i konfigurację odbioru alertów dostawcy.

**Zakres:** najpierw sprawdzić aktualną dokumentację Canarytokens i dostępne uwierzytelnienie/payload. Następnie endpoint HTTPS bez sesji użytkownika, walidacja nadawcy, limity rozmiaru, allowlista pól, deduplikacja/replay protection, audyt i komunikat panelu. Sekrety w otoczeniu, bez ich umieszczania w logach/URL dowodów; brak połączeń pod URL z payloadu i brak ponownego wyzwalania tokenu.

**Zależności:** T073, możliwości webhooka potwierdzone u dostawcy.
**Wymagania:** M3-EXT-01–02; M3-AC-15, opcjonalne.
**Gotowe, gdy:** testy obejmują poprawny sygnał, brak/błąd uwierzytelnienia, duplikat, replay, wadliwy JSON i przekroczony rozmiar. Odebrany sygnał nie może sam wysłać nowego alertu. Test adaptera nie zamyka rzeczywistego odbioru T075.

### T075 Rzeczywisty odbiór webhooka

- [ ] **Pominięte:** potwierdzić przepływ Canarytokens → aplikacja → dziennik i panel ADMIN.

**Zakres:** skonfigurowany publiczny HTTPS, właściwy odbiorca i autoryzowana demonstracja. Powiązać prawdziwy alert z wpisem i komunikatem, sprawdzić ponowienie/deduplikację, zanonimizować dowody i uzupełnić M3-AC-15. Poprzednia zgoda na dawne alerty modułu 2 nie zastępuje zgody na nową demonstrację.

**Zależności:** T074, konfiguracja dostawcy/HTTPS i zgoda na wyzwolenie nowego alertu.
**Wymagania:** M3-EXT-01–03; M3-AC-15, opcjonalne.
**Gotowe, gdy:** istnieje potwierdzenie rzeczywistego sygnału dostawcy i jego obsługi w aplikacji, bez ujawnienia sekretów. Przy braku konfiguracji lub autoryzacji pozostawić zadanie oczekujące i nie otwierać ponownie odebranej podstawy.

## Podsumowanie zależności

Kolejność podstawowa: **T056 → T057 → T058 → T059 → T060 → T061 → T062 → T063 → T064 → T065 → T066 → T067 → T068 → T069 → T070 → T071 → T072 → T073**.

Niewybrana kolejność dodatkowa: **T074 → T075** (oba zadania pominięte). Plan uwzględnia techniczne zależności między etapami; nie wymaga od użytkowniczki nowych kluczy dostawców do wykonania E14–E19.
