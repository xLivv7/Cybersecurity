# Plan techniczny monitorowania zdarzeń bezpieczeństwa

Status: E14–E19 ukończone; T056–T073 i M3-AC-01–14 odebrane; E20 opcjonalne
Wersja: 0.1
Data: 2026-11-30
Wariant: 7
Podstawa: [specyfikacja 0.1](spec.md), [decyzje](source.md), [zadania](tasks.md).

## 1. Punkt wyjścia

Moduły 1–2 są odebrane lokalnie; ostatni zapisany wynik to 437 testów Python i 8 JavaScript. Nie traktujemy tego jako wyniku nowych prac. Obecny `SecurityEvent` zawiera kategorię, HMAC tożsamości i czas; nie spełnia pełnego kontraktu modułu 3. Jest powiązany z `CanarySignal` i podlega retencji 7 dni.

Dodajemy osobny dziennik w `apps/audit/`. Pozostawiamy moduł 2 i jego dane pomocnicze, a wspólne punkty zapisu podłączamy do nowego serwisu. Unikamy dwóch niezależnych miejsc rozstrzygających tę samą próbę. Nie odtwarzamy nieznanych danych historycznych i nie zmieniamy listy ról ani ograniczenia pojedynczego ADMIN.

Niezrealizowane elementy opisane poniżej pozostają planem. Nie tworzymy pustych atrap kodu, migracji i dowodów przed potrzebującym ich zadaniem. Stan wykonania wyznacza lista zadań i zapisane wyniki kontroli.

## 2. Odpowiedzialności

| Obszar | Docelowe miejsce | Odpowiedzialność |
|---|---|---|
| Dane audytu | `apps/audit/models.py`, migracje | `AuditEvent`, indeksy, stan detekcji i alerty, ochrona zmian |
| Zapis | `apps/audit/recorder.py` | Katalog zdarzeń, dozwolone metadane, kontekst aktora/IP, atomowość |
| Źródła zdarzeń | istniejące serwisy/widoki kont, haseł, ustawień, sesji i dokumentów | Jedna decyzja biznesowa i jeden wynik, bez kopiowania sekretów |
| Lista i filtry | `apps/audit/selectors.py`, `forms.py`, `views.py`, `urls.py` | Dostęp ADMIN, snapshot, zakresy UTC, paginacja |
| Eksport | `apps/audit/export.py` | CSV, limit, ochrona formuł, wspólne filtry |
| Integralność | `apps/audit/integrity.py`, komendy operatora | Kanonizacja, pliki dnia, inwentarz, blokada między procesami, recovery |
| Detekcja | `apps/audit/detection.py` | Dwa okna czasowe, deduplikacja i transakcyjne alerty |
| Interfejs | `templates/audit/`, istniejący pulpit i nawigacja | Dziennik, wynik kontroli, komunikaty ADMIN |
| Kontrole | `tests/audit/`, rozszerzenia istniejących testów | Macierz zdarzeń, uprawnienia, granice, współbieżność, awarie |
| Procedury | `docs/module-3/`, `docs/verification.md` | Instalacja, przechowywanie sum, demonstracja i dowody odbioru |

Nowe zależności tylko z uzasadnieniem. Biblioteka do blokady plików musi działać na Windows i Linux; jeśli potrzebna, otrzyma przypiętą wersję w `uv.lock` i test dwóch procesów. Nie zastępować blokady między procesami samym `threading.Lock`.

## 3. Model danych i migracje

`AuditEvent` ma monotoniczne ID, `occurred_at`, kod akcji, wynik, kod powodu, aktora i cel, ich minimalne etykiety/snapshoty, niejawny klucz korelacji konta oraz kanoniczne IP. Etykiety nie kopiują imienia, nazwiska ani e-maila bez potrzeby. Użytkownik znany jest wskazywany stabilnym ID; nieznany login reprezentuje wyłącznie HMAC. Komenda operatora ma aktora systemowego i IP null. Kontekst sesji jest etykietą `full`/INITIAL/RESET/EXPIRED, nigdy kluczem cookie.

Metadane mają jawny schemat dla danej akcji, np. lista zmienionych niesekretnych ustawień albo kod przyczyny odmowy. Nie przyjmujemy dowolnego słownika `request.POST` ani tekstu wyjątku. Indeksy obejmują czas/ID, akcję, aktora/cel i klucz korelacji potrzebny regułom.

`SecurityAlert` wskazuje regułę i wyzwalający `AuditEvent`; `DetectionState` utrzymuje trwały stan deduplikacji z unikalnością reguła/tożsamość. Zdarzenie alertu jest nowym wpisem audytu, a nie aktualizacją starego wpisu. Stan detektora i oczekującego checkpointu są danymi roboczymi, rozdzielonymi od niezmiennej treści dziennika.

Migracje tworzą schemat na pustej i istniejącej bazie. Ochrona bazy przed UPDATE/DELETE dotyczy tylko nowego dziennika i jego trwałych powiązań, nie `SecurityEvent`. Testy sprawdzają także `.update()`, `.delete()`, `bulk_update()` i kaskady. Nie utrudniać kontrolowanego lifecycle bazy testowej/migracji ani nie wprowadzać przełącznika HTTP do omijania ochrony.

## 4. Wspólny zapis i integracje

Serwis zapisu przyjmuje wyłącznie jawny kontekst i wartości dozwolone dla akcji. Aktor i cel są ustalane przed utratą sesji lub zmianą konta. Źródło czasu jest jedno i kontrolowane w testach, bez przyjmowania daty od klienta. Miejsca odpowiedzialne za sukces używają tej samej transakcji co zmiana domenowa; oczekiwane odmowy zapisują się poza wycofanym savepointem. Obsługa błędów nie może sama wywołać nieskończonej rekurencji audytu.

Macierz integracji powstaje przed zmianą przepływów:

| Źródło | Zdarzenia | Szczególne ryzyko |
|---|---|---|
| `accounts/views.py`, `security/login_limits.py` | wynik logowania, kontekst ograniczony, blokady i bramki | Duplikat między widokiem a usługą; błędne liczenie CAPTCHA jako hasła |
| `security/canaries.py` | użycie pułapki | Zachować transakcyjne utworzenie sygnału i brak sesji |
| `security/views.py`, `forms.py`, `services.py` | wynik zmiany hasła i resetu | Walidacja formularza poprzedza Siteverify; jeden wynik na POST |
| `accounts/services.py`, `admin_views.py` | konta i role | Aktor różny od celu; brak hasła tymczasowego w metadanych |
| `security/settings_views.py` | ustawienia i odrzucenia | Whitelist pól przed/po, bez kluczy dostawców |
| `security/sessions.py`, `middleware.py` | wylogowanie, bezczynność i unieważnienie | Techniczne `auth.logout()` przy rotacji nie jest świadomym wylogowaniem |
| kontrola dostępu i `documents/` | odmowy uprawnień | Zachować odpowiedzi 403/404 i nie zapisywać treści dokumentów |
| komendy operatora | inicjalizacja, odzyskanie ADMIN, rejestracja pułapki | Jawny aktor systemowy i brak IP |

Wykrywanie wygaśnięcia jest jednokrotne przy obsłudze żądania; nie deklarujemy serwerowego wpisu dokładnie w chwili bezczynności, gdy nie ma żądań. Utrata dostępu ma pierwszeństwo nad powodzeniem zapisu wylogowania. Każda nowa awaria audytu prowadzi do kontrolowanej odpowiedzi i diagnostyki bez surowego payloadu.

## 5. Przeglądarka i eksport

Wspólny selektor waliduje filtry i zwraca snapshot z górną granicą ID. Lista pokazuje 50 wpisów na stronę. Daty formularza są jawnie UTC; data końcowa kalendarzowa jest tłumaczona na północ następnego dnia. Odrębne pola filtrowania aktora i celu rozwiązują przypadek „ADMIN zmienił rolę pracownika”.

T063 używa podpisanego zakresu ważnego godzinę, związanego z filtrem, identyfikatorem i wersją konta ADMIN. Linki paginacji zachowują ten zakres; „Wczytaj najnowsze” lub ponowne zastosowanie filtrów otwiera nowy. Wykonawca jest ponownie sprawdzany w transakcji wyboru danych. Listy użytkowników obejmują bieżące konta i historyczne snapshoty, także po technicznym usunięciu konta.

Eksport POST z CSRF wykorzystuje ten sam selektor i limit 10 000. Zbyt szeroki zakres daje błąd formularza. CSV powstaje przez standardowy writer, z bezpieczną obsługą komórek zaczynających się po białych znakach od `=`, `+`, `-`, `@`, tabulatora lub CR. Exportowane etykiety są oczyszczone wcześniej; format, UTF-8 i kolumny są opisane. Nie kopiować plików eksportu na serwer na stałe. Odpowiedzi mają prywatne/no-store cache headers.

T064 wymaga podpisanego zakresu wybranego na liście. CSV ma UTF-8/BOM, separator średnik i cytowanie wszystkich komórek. Niebezpieczne początki, również po normalizacji pełnej szerokości i usunięciu maskujących znaków, otrzymują widoczny prefiks `Tekst: `. CR/LF i inne znaki sterujące w wartościach stają się spacjami. Metadane przechodzą allowlistę również przy odczycie. Całość jest przygotowywana w pamięci i audytowana przed wydaniem, bez kopii dyskowej. To decyzje formatu projektu; nie zmieniają danych bazowych.

Wpis operacji na dzienniku zawiera zakres snapshotu, bez surowych parametrów URL. Lista rejestruje odczyt po wybraniu snapshotu, a eksport przed wydaniem pliku. Pobranie pliku nie obejmuje własnego wpisu eksportu. Weryfikacja POST sprawdza stan sprzed własnego wpisu wyniku. Mechanizmy nie logują ponownie każdego wewnętrznego zapytania SQL.

## 6. Dzienne sumy i granica baza–plik

Kanonizacja wykorzystuje wersjonowany zestaw wszystkich pól `AuditEvent`: stabilne nazwy/kolejność, czas UTC o stałej precyzji, jawne null i UTF-8. Rekordy są rozdzielane w sposób jednoznaczny, np. prefiksem długości kanonicznego JSON. Sumujemy rosnące ID w półotwartym zakresie dnia UTC. Testy wzorcowe utrwalają dokładny strumień bajtów, nie tylko wynik wywołania funkcji implementacji.

Operator konfiguruje bezwzględny `AUDIT_INTEGRITY_DIR`, poza katalogiem udostępnianym HTTP i wersjonowaniem. Plik `YYYY-MM-DD.sha256.json` zawiera checkpoint dnia; inwentarz katalogu zawiera również zamknięte dni, aby zniknięcie wszystkich ich wpisów nie zniknęło z listy kontroli. Zapis pliku tymczasowego, flush i atomowe zastąpienie uwzględniają możliwości platformy. Uprawnienia ograniczamy do konta procesu/operatora.

Protokół zapisu ma następujące stany:

1. Blokada między procesami w stałej kolejności poprzedza zewnętrzną transakcję zapisu audytu. Integracja z obecnymi dekoratorami/transakcjami musi zapobiec blokadzie wzajemnej; nie wolno czekać na plik, trzymając przeciwną blokadę SQLite.
2. Sprawdzamy wcześniej chroniony prefiks względem zaufanych plików, zanim przyjmiemy kolejne wpisy. Nowy dzień nie legalizuje ingerencji w stary dzień.
3. Transakcja zapisuje zmianę domenową, zdarzenia, alerty i oczekiwany checkpoint w trwałym stanie pending. Suma jest liczona dla jednoznacznego snapshotu; rollback nie zmienia plików.
4. Po commit, nadal w sekcji serializacji, publikujemy plik dnia i inwentarz. Dopiero zgodny checkpoint przechodzi do stanu potwierdzonego. Kolejne dopisanie nie wyprzedza nierozstrzygniętego pending.
5. Awaria między bazą a plikiem pozostawia stan wymagający odtworzenia. Komenda operatora porównuje dokładny oczekiwany digest/liczbę/ID; nie tworzy nowej sumy z dowolnego stanu. Brak potwierdzenia nie daje PASS.

Pierwsza inicjalizacja pustego dziennika jest jawna i nie służy do resetowania zaufania istniejącego dziennika. Weryfikacja jest odczytem snapshotu plus audyt wyniku, bez przycisku „napraw sumy”. Przy ingerencji stare pliki są zachowane, zwykłe operacje chronione wstrzymane, a specjalny systemowy wpis wyniku nie aktualizuje naruszonego checkpointu. Kolejne kontrole nadal pokazują rozbieżność. Ta ścieżka jest odrębna od recovery po potwierdzonej awarii zapisu i nie może zatwierdzać naruszonych danych.

T066 ustala format, T067 protokół zapisu/recovery, T068 interfejs i kontrolę całości. Wzrost kosztu weryfikacji prefiksu oraz zapisów plikowych jest akceptowany w projekcie lokalnym; nie przedstawiamy tego jako architektury dla dużego SIEM.

## 7. Reguły detekcji

Ocena reguły jest częścią dopisania kwalifikującego się zdarzenia. Zapytania korzystają z jego czasu, stabilnej tożsamości i otwartego dolnego końca okna. Dla bieżącego zdarzenia liczymy wcześniejsze kwalifikujące zdarzenia w `(t − W, t]`, a następnie uwzględniamy bieżące. Identyfikator reguły i klucz tożsamości mają trwały unikalny stan blokowany w transakcji.

Pierwszy próg tworzy `SecurityAlert` i `AuditEvent` typu alert; stan tłumi duplikaty, dopóki wcześniejszy licznik nie spadnie poniżej progu. Sukces nie resetuje okna. Restart procesu nie resetuje deduplikacji. Współbieżność na SQLite sprawdzamy na pliku, przez oddzielne połączenia/procesy, nie wyłącznie na pamięciowej bazie.

Pierwsza reguła bierze wyłącznie wynik błędnych poświadczeń, również nieznanego konta. Druga bierze błędy zmiany hasła określone w źródle. Żadna nie konsumuje własnych alertów ani zdarzeń awarii infrastruktury. Panel pokazuje komunikaty i link do powiązanych wpisów; podstawowy kanał nie wykonuje żadnych wysyłek sieciowych.

## 8. Kolejność prac

| Etap | Zadania | Efekt |
|---|---|---|
| E14 — fundament dziennika | T056–T058 | Model, obowiązkowy zapis, ochrona i zgodność retencji |
| E15 — komplet zdarzeń | T059–T062 | Audyt uwierzytelniania, haseł, administracji i odmów |
| E16 — przeglądanie i eksport | T063–T065 | Lista ADMIN, filtry, CSV i kontrola dostępu |
| E17 — integralność wariantu 7 | T066–T068 | Dzienne sumy, odporny zapis, weryfikacja i recovery |
| E18 — reguły i komunikaty | T069–T071 | Detekcja 5/300 s i 3/600 s, alerty w panelu |
| E19 — demonstracja i odbiór | T072–T073 | Izolowane dowody, instrukcje, regresja i macierz podstawy |
| E20 — webhook Canarytokens | T074–T075 | Opcjonalne uwierzytelnione przyjmowanie rzeczywistych alertów |

Podstawa to **18 zadań T056–T073**. E20 to **2 zadania dodatkowe**, wymagające osobnej konfiguracji i odbioru. Ukończenie podstawy nie oznacza ukończenia E20. W czasie realizacji po każdym zadaniu wykonujemy odpowiednie kontrole, zapisujemy dowód i osobny logiczny commit; samo planowanie nie uruchamia implementacji ani commitowania.

## 9. Strategia weryfikacji

Testy granic reguł: 4/5/6 oraz 2/3/4 błędy, 299,999…/300/300,001… i 599,999…/600/600,001… sekund, inny użytkownik, inny kontekst, sukces pomiędzy błędami, restart i równoległe osiągnięcie progu. Dla hasła błędy obejmują formularz, politykę, stare hasło, CAPTCHA i niezmieniony stan po odmowie. Dla logowania odrębnie testować bramki oraz konfigurowalny limit blokady niższy i wyższy od 5.

Kontrola integralności obejmuje wiele dni, granicę północy UTC, równoległe procesy, rollback, awarię przed/po commit i podczas rename, brak uprawnień/brak miejsca, brak katalogu/pliku, zmianę każdego chronionego pola, usunięcie wpisu i całego dnia, nowy wpis po ingerencji oraz wielokrotne sprawdzenie bez zatarcia wyniku. Fałszowanie danych demonstracyjnych odbywa się wyłącznie w jednorazowej kopii; ograniczenia bazy można tam świadomie zdjąć, nigdy przez publiczną funkcję aplikacji.

Przeglądarka/CSV: pełna macierz istniejących ról i kontekstów, POST bez CSRF, injection w etykietach, paginacja/snapshot, limit eksportu i niesekretna zawartość. Macierz zdarzeń sprawdza skutki w bazie oraz liczbę wpisów, nie tylko status HTTP.

Końcowe kontrole: Ruff, format, `manage.py check`, migracje dry-run, pełny pytest, istniejące testy JavaScript, CI Windows/Linux i start na pustej oraz istniejącej syntetycznej bazie. Wyniki wpisujemy dopiero po wykonaniu. `docs/module-3/acceptance.md` powstanie w T072 i zostanie zamknięte w T073. Rzeczywisty webhook ma oddzielny stan oczekujący, jeśli brak usługi lub konfiguracji.

## Realizacja E14

T056–T058 ukończono 2026-11-30. `AuditEvent` jest osobną tabelą bez FK/kaskad z kontami i bez retencji modułu 2. Snapshoty identyfikacji przetrwają logiczne i techniczne usunięcie konta. Recorder ma jawny kontekst, walidację metadanych i bezpieczną diagnostykę. Operacja domenowa oraz wpis sukcesu mają wspólną granicę transakcji; oczekiwana odmowa zapisuje się po rollback. SQL blokuje UPDATE, DELETE i podmianę istniejącego ID przez `INSERT OR REPLACE`.

Walidacja konfiguracji działa przy inicjalizacji Django bez odczytu bazy. `check_audit` jest oddzielną komendą po migracji, aby kontrola schematu nie blokowała pierwszego uruchomienia `migrate`. Recorder sprawdza definicje triggerów przed zapisem. Katalog sum jest na razie zarezerwowany; fizyczny zapis i protokół checkpointów należą do E17.

Pełna regresja po E14: 528 Python i 8 JavaScript PASS. Migracje 0001–0003 zastosowano w lokalnej bazie po kopii SQLite; porównano i zachowano wszystkie dane 19 wcześniejszych tabel. Instrukcja: [konfiguracja modułu 3](../../docs/module-3/setup.md). Integracje zdarzeń aplikacji pozostają zakresem E15.

## Realizacja E15

T059–T062 ukończono 2026-11-30. Logowanie, bramki, blokady, pułapka i cykl sesji zapisują audyt z jawnym kontekstem. Serwisy haseł, poświadczeń, kont i ustawień rejestrują sukces w transakcji, a oczekiwane odmowy po rollback. Kosztowne hashowanie nie zostało objęte zewnętrzną blokadą zapisu. Operator ma ślad init/recover/register bez sekretów. Wylogowanie i unieważnienie zachowują pierwszeństwo odebrania dostępu nawet przy błędzie audytu.

Odmowy HTTP oraz serwisów dokumentów mają ograniczone metadane i oznaczenie zapobiegające powieleniu przez middleware. Nie zmieniono ról, odpowiedzi 403/404 ani zasad dostępu. CAPTCHA zachowuje bool API i odróżnia wewnętrznie błąd tokenu od niedostępności sieci/dostawcy/konfiguracji. [Katalog zdarzeń](../../docs/module-3/events.md) wskazuje 24 aktywne kody i jawnie oddziela cztery przyszłe: odczyt, eksport, weryfikację kryptograficzną i alerty.

Pełna regresja: **637 Python i 8 JavaScript PASS**; Ruff, formatowanie, Django check i zgodność migracji PASS. Nie dodano migracji ani zależności. Zdalnego CI/push nie uruchamiano; testy korzystały z izolowanych baz i kontrolowanego transportu CAPTCHA. Dalsza realizacja zaczyna się od T063, bez deklarowania gotowości przeglądarki, sum SHA-256 lub detekcji.

## Realizacja E16

T063–T065 ukończono 2026-11-30. ADMIN ma listę z filtrami, podpisanym zakresem, paginacją i eksportem CSV do 10 000 rekordów. Obie operacje używają wspólnego selektora i ponownej kontroli wersji konta w transakcji. Odczyt oraz eksport mają własny audyt poza wybranym snapshotem. Niepoprawne metadane nie są ujawniane, HTML podlega escapingowi, CSV neutralizuje formuły, a błędy odczytu i CSRF zachowują prywatne odpowiedzi bez cache.

Pełna regresja: **701 Python i 8 JavaScript PASS**; Ruff, format 172 plików, Django check i zgodność migracji PASS. Rzeczywista przeglądarka na syntetycznej bazie potwierdziła strony 50/17, łączne filtry, zgodność pobranego CSV, klawiaturę, walidację i widok telefonu. [Protokół interfejsu](../../docs/module-3/ui-acceptance.md) rozróżnia tę kontrolę od odbioru dostawcy CAPTCHA. Brak nowych migracji i zależności; nie zmieniano rzeczywistych kont ani nie wysyłano alertów. Następne T066/E17 dotyczy dziennych sum SHA-256, potem E18 detekcji.


## Realizacja E17

T066–T068 ukończono 2026-11-30, po jednym commicie na zadanie. Kanonizacja obejmuje wszystkie 15 pól, UTC/UTF-8 i ramki długości. Obowiązkowy backend apps.audit.db uzyskuje blokadę pliku przed zewnętrzną transakcją SQLite i obejmuje wszystkie jej wpisy jednym checkpointem. AuditCheckpoint/pending powstaje przed commit, pliki dni/inwentarz po nim, potwierdzenie jako ostatnia atomowa instrukcja. Zapis bez nowego wpisu (np. aktywność sesji) nie aktualizuje sum i nie ustanawia zaufania. Migracje nie inicjalizują punktu odniesienia automatycznie; operator ma oddzielne init/recover/verify.

Kontrola ADMIN ma POST/CSRF, pełny snapshot i trzy wyniki. Nie pozwala maskować usunięcia dnia, braku sum, nieczytelnego wpisu ani ingerencji nowym wpisem. Systemowy wynik problemu zachowuje pliki. Dla dokładnego pending można dopisać tylko właśnie utworzony wynik bez publikacji; jawne recovery nadal porównuje całość z oczekiwanym snapshotem i starym prefiksem. Brak resetu przez panel. Pulpit i kontrola pozostają dostępne po zablokowaniu zwykłych chronionych operacji.

19 testów formatu, 17 rzeczywistych transakcji/procesów i 29 kontroli PASS. Pełna regresja: **766 pytest w 182,79 s i 8 JavaScript PASS**. Ruff, format 187 plików, Django check i zgodność migracji PASS. Przeglądarka na syntetycznej bazie pokazała wszystkie trzy stany, brak ukrycia ingerencji po powtórnej kontroli i widok 390 px. [Instrukcja](../../docs/module-3/integrity.md), [protokół](../../docs/module-3/ui-acceptance.md).

Migrację 0004 zastosowano lokalnie po backup SQLite, porównując i zachowując wszystkie 17 dotychczasowych tabel danych (osobno zmiany rejestru migracji/uprawnień). Jawna pierwsza inicjalizacja i komenda verify dały intact; zachowano także spójną kopię bazy wraz z plikami poza Git. Konta, hasła i ustawienia pozostały bez zmian. Nie dodano zależności, nie wysyłano alertów, nie uruchamiano zdalnego CI ani push. Następne E18 obejmuje detekcję 5/300 s, 3/600 s i komunikaty ADMIN.

Pending jest uwierzytelniany HMAC-SHA-256 kluczem z prywatnego pliku poza bazą. Recovery sprawdza stare/oczekiwane etapy publikacji, aby podrobiony stan SQLite i replay wcześniejszego pending nie mogły zastąpić nowszych sum. Brak klucza daje stan niepotwierdzony; kopia obejmuje cały katalog. Format dziennych SHA-256 pozostaje wersją 1.


## Realizacja E18

T069–T071 ukończono 2026-11-30. Recorder w transakcji źródła wywołuje wspólny detektor 5/300 s dla HMAC loginu i 3/600 s dla stabilnego ID użytkownika we wszystkich czterech kontekstach. Liczone są wyłącznie kwalifikujące powody, w oknie z otwartym dolnym i domkniętym górnym końcem. Sukces nie resetuje historii, DetectionState zapewnia trwałe rearm/idempotencję, a blokada E17 serializuje również procesy. Alert, jego AuditEvent i stan zatwierdzają się ze źródłem; checkpoint obejmuje całość.

Migracje 0005–0006 dodają stan i trwałe SecurityAlert z unikalnymi relacjami, PROTECT oraz trzema triggerami zakazującymi zmiany/usuwania/podmiany. check_audit i zapis wymagają sześciu triggerów. Stan operacyjny i alerty pozostają poza purge modułu 2.

ADMIN ma trzy ostatnie komunikaty na pulpicie oraz stronicowaną listę (20) z podpisanym zakresem, UTC, liczbą/oknem i dokładnymi odnośnikami do źródła oraz wpisu alarmu. Odczyt sprawdza powiązania z audytem i pozostawia jeden journal_viewed; brak automatycznego pollingu. Uszkodzone powiązania nie są wyświetlane, a pulpit zachowuje kontrolę integralności przy niedostępnych alertach. Pole event_id listy/CSV wiąże odnośnik z pojedynczym wpisem; zakresy mają nowy salt v2, więc po aktualizacji należy wczytać najnowsze wyniki.

25 testów logowania, 21 detekcji haseł i 20 widoków alertów PASS. Pełna regresja **832 pytest PASS w 202,03 s; 8 JavaScript PASS**. Po korekcie etykiety licznika ponownie 20 testów widoków i odbiór przeglądarki PASS. Ruff/format 196 plików, Django check i migracje dry-run PASS. [Instrukcja detekcji](../../docs/module-3/detection.md), [protokół UI](../../docs/module-3/ui-acceptance.md). Nie dodano zależności ani zewnętrznych wysyłek. Zdalnego CI i push nie uruchamiano.

Lokalna aktualizacja po spójnej kopii bazy i katalogu sum zachowała wszystkie 18 wcześniejszych tabel danych, poza oczekiwanymi dodatkami rejestru migracji/typów/uprawnień. Po migracji kontrola intact, bez tworzenia prawdziwych alertów lub zmiany kont/polityki. Zachowano także kopię gotowej bazy i katalogu z kluczem poza Git. E19 pozostaje osobnym odbiorem całego modułu; opcjonalny webhook E20 nadal niewykonany.
