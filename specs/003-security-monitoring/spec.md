# Specyfikacja monitorowania zdarzeń bezpieczeństwa

Status: E14–E19 ukończone; T056–T073 i M3-AC-01–14 odebrane; E20 pominięte decyzją użytkowniczki
Wersja: 0.1
Data: 2026-11-30
Wariant indywidualny: **7**
Podstawa: [źródło i decyzje](source.md). Realizacja: [plan](plan.md), [zadania](tasks.md).

## 1. Cel i granice

Moduł 3 rozszerza ukończone moduły 1–2 o obowiązkowy dziennik audytu, przeglądanie i eksport, kontrolę integralności oraz dwie reguły wykrywania incydentów. Zachowuje dotychczasowe role, reguły haseł, sesji, CAPTCHA, blokad i Canarytokens. Kolejne etapy to E14–E19; opcjonalny webhook jest osobnym E20.

Wariant 7 wymaga tabeli w bazie, dziennych sum SHA-256 w osobnych plikach i komunikatów w panelu ADMIN. Nie wymaga poczty ani nowej roli Audytor. Zapis zdarzeń nie otrzyma przełącznika wyłączenia w panelu, konfiguracji ani żądaniu HTTP.

## 2. Dziennik

**M3-LOG-01 — struktura.** Każdy `AuditEvent` zawiera niezmienny identyfikator, czas świadomy strefy zapisany w UTC, aktora lub jawne oznaczenie anonimowego/systemowego wykonawcy, identyfikator celu operacji, kanoniczny adres IP albo jawny brak dla komendy lokalnej, typ akcji, bezpieczny opis i wynik `success`/`failure`. Rozróżnia aktora od użytkownika, którego dotyczy operacja. Korelacja nieznanego loginu wykorzystuje obecny HMAC, bez zapisywania dowolnej podanej nazwy. Dane aktora/celu pozostają czytelne po logicznym usunięciu konta.

**M3-LOG-02 — zdarzenia uwierzytelniania.** Rejestrować udane i nieudane logowania, uzyskanie ograniczonego kontekstu INITIAL/RESET/EXPIRED, świadome wylogowanie, zakończenie sesji przez bezczynność lub unieważnienie, czasowe blokady konta/IP i próby podczas blokady, odmowy CAPTCHA/honeypotu oraz użycie loginu-pułapki. Nie nazywać odrzucenia CAPTCHA błędnym hasłem. Powtarzany polling po zakończeniu sesji nie tworzy kolejnych kopii tego samego zakończenia.

**M3-LOG-03 — zmiany i administracja.** Rejestrować skuteczne i nieudane zmiany hasła w czterech kontekstach, reset/wydanie poświadczenia bez jego wartości, tworzenie, edycję, blokowanie, odblokowanie i logiczne usuwanie kont, zmianę roli oraz ustawień bezpieczeństwa. Opis zmiany ustawień obejmuje tylko jawnie dozwolone nazwy i niesekretne wartości przed/po. Odrzucone nadanie niedozwolonej roli pozostawia ślad bez zmiany istniejącej zasady pojedynczego ADMIN. Komendy `init_admin`, `recover_admin`, `register_canary` również pozostawiają ślad jako operacje lokalnego operatora.

**M3-LOG-04 — odmowy i operacje na dzienniku.** Rejestrować odmowy uprawnień w panelu, dokumentach i dzienniku, także istniejące odpowiedzi 404 ukrywające istnienie zasobu. Nie zmieniać zewnętrznej odpowiedzi na bardziej szczegółową. Rejestrować odczyt przeglądarki, eksport, weryfikację integralności i ich wynik. Jeden akt użytkownika daje jeden wpis danej akcji; zdarzenia pochodne, np. blokada lub alert, są odrębne i powiązane.

**M3-LOG-05 — minimalizacja i wejście.** Nigdy nie zapisywać haseł, ich hashy, treści pól formularzy, cookies, identyfikatorów sesji, tokenów CSRF/CAPTCHA/Canarytokens, kluczy ani pełnych odpowiedzi dostawców. Opisy pochodzą z katalogu kodów; dozwolone metadane mają limity długości i typów. Usuwać/bezpiecznie kodować CR, LF, znaki sterujące; HTML zawsze podlega escapingowi. IP pochodzi wyłącznie z kanonizacji `REMOTE_ADDR`, bez zaufania do `X-Forwarded-For`; niepoprawny adres daje brak i kod przyczyny, bez przechowania surowego wejścia. Brak IP nie omija obecnej blokady fail-closed limitu IP.

## 3. Ochrona i trwałość

**M3-PROT-01 — dopisywanie.** Aplikacja udostępnia wyłącznie dopisywanie zdarzeń. Brak edycji/usuwania przez widoki, formularze, panel, serwisy i komendy. Warstwa modelu/QuerySet oraz zabezpieczenia bazy obejmują aktualizacje masowe, kasowanie i kaskady. Bezpośrednia ingerencja właściciela pliku SQLite jest scenariuszem weryfikacji, a nie funkcją aplikacji.

**M3-PROT-02 — transakcje.** Udana zmiana konta, hasła, ustawień lub ustanowienie kontekstu logowania oraz jej zdarzenie muszą zostać zatwierdzone razem. Rollback nie pozostawia fałszywego sukcesu. Oczekiwany błąd walidacji zapisuje własny wpis po wycofaniu nieudanej operacji. Awaria zapisu audytu nie może zostać zamieniona w cichy sukces operacji chronionej; odpowiedź jest ogólna, a diagnostyka bez sekretów. Wylogowanie i wygaśnięcie nadal bezwarunkowo odbierają dostęp, nawet gdy audyt jest niedostępny.

**M3-PROT-03 — retencja.** `purge_security_events` zachowuje dotychczasowy zakres danych pomocniczych i wygasłych odcisków CAPTCHA. Nie usuwa `AuditEvent`, alertów ani plików integralności. Moduł 3 nie wprowadza automatycznego ani ręcznego czyszczenia dziennika przez aplikację; wzrost danych i ograniczenia uprawnień są opisane operatorowi.

**M3-PROT-04 — start i utrzymanie.** Migracje zachowują dane modułów 1–2. Nowy dziennik ma jawny moment rozpoczęcia; stare zdarzenia bez aktora/IP nie stają się pozornie pełnymi wpisami. Runtime i pliki sum są lokalne, ignorowane przez Git, poza katalogiem statycznym i treściami dostępnymi przez HTTP. Nie można wystartować w trybie, który świadomie pomija obowiązkowy dziennik.

Konfiguracja E14: lokalny domyślny katalog to `.runtime/audit-integrity`, produkcja wymaga jawnego bezwzględnego `AUDIT_INTEGRITY_DIR`. W projekcie dozwolone jest tylko `.runtime/`, zawsze poza static/media. Nie ma obsługi `AUDIT_ENABLED`. Kontrola `check_audit` po migracji oraz recorder przy zapisie weryfikują ochronę SQL; nie zastępują przyszłej kontroli SHA-256 z E17. Start i migracja nowej bazy nie wymagają już istniejącej tabeli audytu.

## 4. Przeglądanie i eksport

**M3-VIEW-01 — uprawnienia.** Wyłącznie aktywny ADMIN z aktualną pełną sesją przegląda dziennik, eksportuje, weryfikuje i widzi alerty. Pozostałe role oraz konteksty ograniczone nie mają dostępu także po bezpośrednim wywołaniu URL. Brak nowej roli Audytor, ponieważ nie występuje w module 1.

**M3-VIEW-02 — filtry.** Lista ma paginację, stabilne sortowanie czas/ID i filtry po aktorze lub celu, zakresie dat UTC, typie akcji i wyniku. Interfejs rozróżnia aktora i cel. Daty graniczne są jednoznaczne: początek włącznie, koniec wyłącznie; zakres dat kalendarzowych obejmuje pełne wskazane dni UTC. Błędne filtry dają walidację bez surowych wyjątków SQL.

**M3-VIEW-03 — eksport.** Eksport CSV obejmuje ten sam filtr i jawny snapshot do określonego ID, z czasami UTC i dokumentowanymi kolumnami. Maksymalnie 10 000 wpisów; większy wynik wymaga zawężenia filtrów i nie jest po cichu obcinany. Chronić przed formułami arkuszy, wstrzyknięciem CR/LF i niepoprawnym quotingiem; plik nie zawiera sekretów. Eksport wymaga POST z CSRF; audyt powstaje przed udostępnieniem danych, poza snapshotem eksportu.

**M3-VIEW-04 — odczyt własnych zdarzeń.** Odczyt listy rejestruje jeden wpis po wybraniu snapshotu; ten wpis będzie widoczny dopiero w następnym odczycie. Odświeżanie/paginacja nie uruchamia pętli logowania. Zwykłe odpytywanie wskaźnika alertów jest pasywne względem sesji i nie tworzy wpisu przy każdym odpytywaniu.

## 5. Integralność wariantu 7

**M3-INT-01 — dane objęte sumą.** Dla każdego dnia UTC obliczać SHA-256 wszystkich niezmiennych pól wszystkich wpisów z tego dnia, z jednoznaczną serializacją wersjonowaną, uporządkowaną rosnącym ID. Kodowanie UTF-8, reprezentacja czasu, wartości null i granice rekordów są określone w kontrakcie i testowane. Suma obejmuje również alerty i operacje na dzienniku, nie pola robocze kolejki modułu 2.

**M3-INT-02 — osobne pliki.** Zaufany plik dnia zawiera datę, wersję formatu, liczbę wpisów, ostatnie ID i SHA-256. Osobny inwentarz pozwala wykryć brak całego dnia, nawet gdy w bazie nie pozostał żaden jego wpis. Pliki powstają atomowo po zatwierdzeniu dopisania; zapisy równoległe są serializowane również między procesami. Bieżący dzień ma aktualny checkpoint; zamknięte dni nie są ponownie pieczętowane wskutek zwykłego odczytu lub późniejszej ingerencji.

**M3-INT-03 — wykrywanie.** Administrator uruchamia POST z CSRF sprawdzający cały dziennik i inwentarz, a nie tylko widoczną stronę listy. Wyniki: „dziennik nienaruszony”, „wykryto ingerencję” z dniem lub „nie można potwierdzić integralności” przy braku punktu odniesienia/awarii/niezakończonym zapisie. Brakujące, uszkodzone lub niespójne sumy nie dają zielonego wyniku. Wariant nie musi wskazywać konkretnego zmienionego wpisu.

**M3-INT-04 — brak automatycznego ukrywania ingerencji.** Przed zaakceptowaniem nowego checkpointu sprawdzić dotychczasowy chroniony prefiks. Zmiana, usunięcie i dopisanie starego wpisu lub usunięcie całego dnia nie mogą zostać ukryte przez nowy legalny wpis. Weryfikacja i start aplikacji nie odbudowują brakującej bazy zaufania. Po wykryciu rozbieżności zachować stare pliki, oznaczyć stan i odrzucać zwykłe operacje chronione; dopuszczony zapis systemowego wyniku weryfikacji nie aktualizuje naruszonej sumy ani nie kasuje rozbieżności.

**M3-INT-05 — granica baza–plik.** Transakcja SQLite i zapis pliku nie są wspólną transakcją. Trwały stan oczekującego checkpointu oraz procedura odtworzenia rozróżniają awarię po commit od ingerencji. Dopóki nie zakończono kontrolowanego odtworzenia, wynik nie jest „nienaruszony”. Odtworzenie porównuje dane z oczekiwanym checkpointem przygotowanym przy dopisaniu; nie zatwierdza dowolnej zastanej zawartości. Operacje weryfikacji są rejestrowane po sprawdzeniu ustalonego snapshotu i podają jego granicę.

**M3-INT-06 — demonstracja i ograniczenia.** Na osobnej syntetycznej bazie pokazać poprawny stan, zmianę treści wpisu, usunięcie wpisu, usunięcie całego dnia i brak/uszkodzenie sumy. Nie ingerować w dane użytkowniczki. Opisać możliwość obejścia przez osobę z prawem do bazy i plików jednocześnie oraz potrzebę ochrony/kopii obu zasobów.

## 6. Detekcja i panel alertów

**M3-DET-01 — logowania.** Co najmniej 5 zdarzeń błędnych poświadczeń na jedno znormalizowane konto w ciągu 300 sekund generuje alert. Korzystać z tożsamości HMAC również dla nieistniejących kont. Odmowy przed weryfikacją hasła są odrębne i nie nabijają tej reguły. Reguła działa niezależnie od ustawianego progu blokady konta; przy domyślnym progu 5 alert i blokada mogą powstać na tej samej próbie.

**M3-DET-02 — zmiany hasła.** Co najmniej 3 nieudane zmiany hasła tego samego użytkownika w ciągu 600 sekund generują alert; obejmują cztery konteksty określone w M3-LOG-03 i powody z decyzji 5 w źródle. Nie sumować różnych użytkowników i nie zapisywać podanych haseł ani wartości tokenów.

**M3-DET-03 — powtarzanie i współbieżność.** Powstaje jeden alert na przekroczenie progu danej reguły i tożsamości. Kolejne błędy podczas tej samej serii nie tworzą lawiny alertów. Ponowne uzbrojenie następuje, gdy przy ocenie nowego zdarzenia liczba wcześniejszych błędów w jego oknie spadła poniżej progu; nowe osiągnięcie progu może utworzyć kolejny alert. Stan jest trwały, wspólny dla procesów, a równoległe zdarzenia nie gubią alertu ani nie tworzą duplikatu.

**M3-DET-04 — trwałe powiązanie.** Alert i jego wpis w dzienniku są zapisywane atomowo ze zdarzeniem przekraczającym próg. Alert wskazuje regułę, tożsamość, zakres UTC, liczbę prób i zdarzenie wyzwalające. Alert nie jest ponownie podawany jako wejście tej samej reguły. Sukces operacji nie kasuje okna historycznego.

**M3-DET-05 — kanał wariantu.** Komunikaty są dostępne wyłącznie w panelu ADMIN, z listą, czasem, opisem reguły i odnośnikiem do filtrowanego dziennika. Nie wymagają SMTP ani powiadomień systemowych. Ewentualny odczyt okresowy nie odnawia bezczynności sesji. Sam JSON/test detektora nie wystarcza do odbioru widocznego komunikatu.

## 7. Rozszerzenie opcjonalne

**Decyzja 2026-11-30:** nie realizujemy webhooka. M3-EXT-01–03 i M3-AC-15 pozostają opisem niewybranego rozszerzenia, poza przyjętym zakresem. T074–T075 są pominięte, nie wykonane.

**M3-EXT-01.** Przyjmować rzeczywiste alerty Canarytokens przez osobny endpoint HTTPS, bez wymogu sesji/CSRF przeglądarki, ale z uwierzytelnieniem właściwym dla dostawcy i konfiguracją po stronie operatora. Przed implementacją potwierdzić dostępne zabezpieczenia i format; nie wymyślać nieobsługiwanego podpisu.

**M3-EXT-02.** Ograniczać rozmiar, czas i typ danych, walidować dozwolone pola, zapewnić deduplikację/replay protection i stały rezultat ponowienia. Brak sekretu lub niepoprawny komunikat daje odmowę bez ujawnienia tokenu. Webhook nie ma prawa zlecać połączeń pod adres z payloadu ani ponownie wyzwalać Canarytokens.

**M3-EXT-03.** Rzeczywisty odbiór to autentyczny alert dostawcy zapisany w dzienniku i pokazany w panelu; test adaptera jest osobnym dowodem. Wymaga konfiguracji HTTPS i jawnej zgody na demonstrację wysyłającą nowy alert. Niewykonanie rozszerzenia nie blokuje podstawy E14–E19.

## 8. Kryteria odbioru

| ID | Kryterium | Główne zadania |
|---|---|---|
| M3-AC-01 | Nowa i istniejąca baza migrują bez utraty danych; historia ma jawny początek | T056, T058 |
| M3-AC-02 | Katalog wymaganych zdarzeń ma aktora/cel, UTC, IP, opis i wynik | T059–T062 |
| M3-AC-03 | Sekrety, CR/LF i HTML nie wyciekają do dziennika/interfejsu | T057, T062, T065 |
| M3-AC-04 | Brak wyłączenia, edycji, usuwania i czyszczenia audytu | T057–T058 |
| M3-AC-05 | Udane operacje i audyt są atomowe; odmowy nie tworzą sukcesów | T057, T059–T062 |
| M3-AC-06 | Tylko pełna sesja ADMIN ma listę, filtry i paginację | T063, T065 |
| M3-AC-07 | Eksport odpowiada filtrom/snapshotowi i jest bezpiecznym CSV | T064–T065 |
| M3-AC-08 | Dzienne SHA-256 obejmują wszystkie pola i wykrywają zmianę/usunięcie | T066–T068 |
| M3-AC-09 | Brak pliku/dnia, późniejszy wpis i awaria zapisu nie ukrywają ingerencji | T067–T068 |
| M3-AC-10 | Operacje na dzienniku pozostawiają audyt bez pętli i utraty błędu integralności | T063–T068 |
| M3-AC-11 | Reguła 5/300 s działa na granicach, niezależnie od blokady | T069 |
| M3-AC-12 | Reguła 3/600 s obejmuje wszystkie konteksty i izoluje użytkowników | T070 |
| M3-AC-13 | Deduplikacja, równoległość i komunikaty panelu są potwierdzone | T069–T071 |
| M3-AC-14 | Izolowana demonstracja, instalacja i regresja modułów 1–3 przechodzą | T072–T073 |
| M3-AC-15 | Opcjonalny webhook ma uwierzytelnienie, deduplikację i rzeczywisty odbiór | T074–T075, pominięte |

Pole wyboru zadania można zaznaczyć dopiero po implementacji i właściwej weryfikacji. Samo sporządzenie dokumentacji nie oznacza spełnienia kryteriów. Dla T072–T073 powstanie `docs/module-3/acceptance.md` z dowodami oraz jawnym stanem opcjonalnego M3-AC-15.
