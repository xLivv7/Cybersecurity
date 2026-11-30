# Przeglądanie i eksport dziennika

Po zalogowaniu jako ADMIN z pełną sesją wybierz **Dziennik** w nawigacji albo na pulpicie. Bezpośredni adres to `/management/audit/`. Inne role i ograniczone konteksty zmiany hasła nie mają dostępu do listy ani eksportu.

## Filtry i strony

Wykonawca oznacza osobę wykonującą operację, a konto docelowe — konto, którego dotyczyła. Filtry są niezależne. Wybór użytkownika obejmuje również historyczne tożsamości po usunięciu konta. Pozostałe filtry to typ, wynik i zakres dni UTC. Obie wskazane daty kalendarzowe są włączone; wewnętrzna górna granica to północ kolejnego dnia, wyłączona z wyników.

Lista ma 50 wpisów na stronę, od najnowszych, z ID rozstrzygającym jednakowy czas. Kolejne strony zachowują wybrany zakres do określonego ID: nowe zdarzenia nie przesuwają wyników. Ten zakres jest podpisany, związany z filtrami, administratorem i wersją konta oraz ważny godzinę. Zmiana hasła lub wygaśnięcie zakresu wymaga ponownego otwarcia listy. Nie zastępuje on uwierzytelnienia; uprawnienia są sprawdzane przy każdym żądaniu i ponownie w transakcji odczytu.

**Zastosuj filtry** otwiera nowy zakres z aktualnymi danymi. **Wczytaj najnowsze i wyczyść filtry** wraca do całego dziennika. Przy błędnych filtrach, powtórzonym parametrze lub nieprawidłowej stronie pojawia się walidacja, bez surowego błędu SQL.

Odczyt dopisuje jeden `journal_viewed` po wybraniu snapshotu. Własny wpis nie jest częścią właśnie otwartych wyników; będzie widoczny po otwarciu nowego zakresu, jeśli pasuje do filtrów. Przechodzenie między stronami nie wykonuje wewnętrznej pętli logowania.

## Plik CSV

**Eksportuj wyniki do CSV** pobiera wszystkie wpisy bieżącego zakresu i filtrów, również spoza widocznej strony. Eksport jest POST z CSRF. Limit to **10 000 wpisów**; większy wynik jest odrzucany z prośbą o zawężenie filtrów, bez cichego obcięcia. Bez ważnego zakresu, dostępu lub poprawnego zapisu audytu plik nie jest wydawany.

Format: UTF-8 z BOM, separator `;`, każda komórka cytowana cudzysłowami, cudzysłów w danych podwojony, zakończenie wiersza CRLF. Czas ma ISO 8601, mikrosekundy i końcowe `Z` oznaczające UTC. W razie ręcznego importu wybierz UTF-8 i separator średnik.

Kolumny, w stałej kolejności:

1. ID.
2. Czas UTC.
3. Akcja — kod katalogu.
4. Opis — tekst z katalogu akcji i powodów.
5. Wynik — `success` albo `failure`.
6. Powód — kod katalogu.
7. Typ wykonawcy — `user`, `anonymous` albo `system`.
8. ID wykonawcy.
9. Wykonawca — minimalny snapshot loginu.
10. ID konta docelowego.
11. Konto docelowe — minimalny snapshot loginu.
12. IP.
13. Status IP.
14. Kontekst — pełny albo INITIAL/RESET/EXPIRED.
15. Klucz korelacji — HMAC, bez nieznanej nazwy i bez sekretu hasła.
16. Metadane — wyłącznie dozwolony schemat, jako JSON w pojedynczej komórce.

Wartości wyglądające jak formuły, także po białych znakach, znakach kontrolnych, cudzysłowach lub normalizacji pełnej szerokości, mają jawny prefiks **`Tekst: `**. Przykład: `=1+1` jest eksportowane jako `Tekst: =1+1`. Znaki sterujące i separatory linii wewnątrz wartości są zamieniane na spacje. To format prezentacji eksportu; dziennik w bazie zachowuje pierwotną treść. Niepoprawne metadane są zastępowane stałą informacją, bez ujawniania ich zawartości.

`journal_exported` powstaje przed wydaniem pliku i poza jego snapshotem. Oznacza przygotowanie do pobrania, nie potwierdzenie zapisania pliku na komputerze. Zawiera granicę ID, liczbę i dozwolone filtry, bez podpisanego tokenu czy CSRF. Odpowiedź jest prywatna/no-store. Serwer nie utrzymuje stałej kopii CSV. Pobrany plik zawiera informacje audytowe i należy przechowywać go w prywatnej lokalizacji, poza repozytorium.

Źródła i testy: [katalog zdarzeń](events.md), [zadania](../../specs/003-security-monitoring/tasks.md), [zapis weryfikacji](../verification.md).

## Odnośniki alertów i ID wpisu (E18)

Filtr „ID wpisu” jest opcjonalną dodatnią liczbą. Link ze źródła lub komunikatu alertu otwiera pojedynczy wpis; eksport CSV zachowuje ten sam filtr. Po zmianie kontraktu zakresy mają wersję v2, więc zakres wybrany przed aktualizacją należy odświeżyć przez „Wczytaj najnowsze”. Nie zmienia to zapisanej historii ani plików sum.
