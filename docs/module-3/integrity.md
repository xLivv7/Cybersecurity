# Integralność dziennika — wariant 7

## Format T066

Wersja 1 obejmuje wszystkie 15 niezmiennych pól modelu, w tym ID i metadane. occurred_at ma UTC, sześć cyfr mikrosekund i końcowe Z. Null pozostaje JSON null, Unicode jest UTF-8 bez normalizacji treści. Klucze JSON są sortowane, bez zbędnych odstępów i bez NaN/Infinity. Opis prezentacyjny jest wyliczany z kodów.

Każdy rekord poprzedza 8-bajtowa długość jego UTF-8 w porządku big endian. Strumień dnia zaczyna ASCII AUDIT-DAY-V1, bajt zero, data YYYY-MM-DD, bajt zero, a dalej rekordy rosnąco po ID. Dzień ustala occurred_at w UTC, niezależnie od strefy interfejsu i kolejności czasów wpisów.

Plik YYYY-MM-DD.sha256.json zawiera version, day, count, last_id i sha256 (małe znaki hex). Inwentarz ma version, snapshot_id, count oraz mapę days z dokładnymi checkpointami wszystkich znanych dni. JSON plików używa tej samej kanonizacji i końcowego LF. Nazwa pliku powstaje wyłącznie z poprawnej daty ISO.

Brak plików nie przyjmuje aktualnej bazy jako zaufanej. Publikacja, jawna inicjalizacja i recovery należą do T067, panel do T068. Same obliczenia nie tworzą plików ani nie zmieniają bazy. Testy utrwalają literalny wektor bajtów/digest, wszystkie pola, Unicode/null, kolejność metadanych, północ UTC i wiele dni.

## Trwały zapis T067

Obowiązkowy backend apps.audit.db rozszerza SQLite Django. Każda zewnętrzna transakcja uzyskuje blokadę pliku przed BEGIN IMMEDIATE, a zwalnia ją po rollback albo commit i publikacji. Zagnieżdżone savepointy nie biorą drugiej blokady. Blokada działa między procesami przez msvcrt na Windows i flock na POSIX, bez nowej zależności. Chroniony prefiks jest ponownie sprawdzany przed nowym checkpointem. Wspólna granica obejmuje wszystkie wpisy transakcji, także przyszłe alerty.

AuditCheckpoint przechowuje ostatni potwierdzony manifest i pending. Przed commit przygotowany jest dokładny manifest nowych danych i pending w tej samej transakcji. Po commit pliki dni są publikowane przez fsync i atomowe replace, inwentarz jako ostatni, następnie jedna instrukcja SQL potwierdza manifest i usuwa pending. Na POSIX fsync obejmuje również katalog; Windows dziedziczy prywatne ACL katalogu operatora. Nie ma wspólnej transakcji dysku i SQLite: błąd po commit oznacza niepotwierdzony stan i ogólny błąd operacji, choć zmiana domenowa mogła już zostać zatwierdzona. Nie ponawiaj jej w ciemno.

### Pierwsze uruchomienie i aktualizacja

Zatrzymaj procesy aplikacji, zachowaj spójną kopię SQLite przez backup API i katalogu sum, następnie:

```powershell
.venv\Scripts\python.exe manage.py migrate
.venv\Scripts\python.exe manage.py check_audit
.venv\Scripts\python.exe manage.py init_audit_integrity --trust-current-history
```

Ostatnie polecenie wykonaj tylko raz, po kontroli pochodzenia istniejącej historii. Pieczętuje zastany stan i nie dowodzi, że dawniej nie zmieniono danych. Brak punktu odniesienia blokuje nowe wpisy; migrate sam go nie inicjalizuje. Istniejący rekord stanu, inwentarz lub pliki dni wykluczają ponowną inicjalizację. Nie usuwaj ich w celu obejścia odmowy. Po inicjalizacji można uruchomić serwer i zwykłe komendy kont.

### Odtworzenie po awarii

Zatrzymaj zwykłe operacje, zachowaj kopię bazy i całego katalogu, a następnie uruchom:

```powershell
.venv\Scripts\python.exe manage.py recover_audit_integrity
```

Recovery wymaga trwałego pending. Porównuje całą aktualną bazę z dokładnie oczekiwanym manifestem i stary chroniony prefiks z potwierdzonym manifestem. Publikuje wyłącznie ten snapshot; każda różnica odmawia bez zmiany plików. Brak pending nie uprawnia do odbudowy brakujących sum. W takiej sytuacji przywróć znaną spójną kopię i ustal przyczynę, nie twórz nowej bazy zaufania.

Pliki, SQLite i blokada muszą leżeć na lokalnym systemie plików z działającymi blokadami i atomowym replace. Nie uruchamiaj wielu kopii tej samej bazy z różnymi katalogami sum ani wielu baz z jednym katalogiem. Kopię bazy wraz z plikami wykonuj przy zatrzymanych procesach; sam backup bazy nie obejmuje drugiego zasobu. Na Windows nadaj dostęp do katalogu wyłącznie operatorowi i kontu procesu, na POSIX katalog 0700 i pliki 0600. Nie udostępniaj go przez HTTP ani synchronizację publiczną.

Testy używają wyłącznie izolowanych katalogów i jawnego bootstrapu danych syntetycznych. Zwykłe TestCase kończą rollback, a osobny zestaw sprawdza rzeczywiste commit, trzy momenty nagłego os._exit, dwa procesy i odmowę recovery po ingerencji. Kontrola sum ma koszt liniowy względem historii, odpowiedni dla tej lokalnej aplikacji. Osoba z prawem do modyfikacji jednocześnie bazy i całego katalogu może podmienić punkt odniesienia; SHA-256 nie jest zewnętrznym podpisem ani magazynem WORM.


## Kontrola T068

W pełnej sesji ADMIN użyj „Sprawdź integralność dziennika” na pulpicie albo w dzienniku. POST z CSRF sprawdza całą historię i inwentarz, niezależnie od filtrów. Wyniki: „Dziennik nienaruszony”, „Wykryto ingerencję” z dniem UTC lub „Nie można potwierdzić integralności”. Brak/uszkodzenie plików, pending i nieczytelne dane nigdy nie dają wyniku nienaruszonego. Nie ma przycisku resetu ani automatycznej naprawy sum.

Operator może wykonać tę samą pełną kontrolę:

```powershell
.venv\Scripts\python.exe manage.py verify_audit_integrity
```

Komenda zwraca JSON ze statusem, snapshot_id, count, dniem i potwierdzeniem zapisu audytu. Przy braku potwierdzonej integralności kończy się kodem niezerowym. Nie pokazuje rekordów, sekretów ani ścieżek lokalnych.

Kontrola sprawdza zakres przed dopisaniem własnego wyniku. Zdrowy wynik i jego nowe sumy są zatwierdzane tak jak inne wpisy. Przy problemie dopisuje się wyłącznie systemowy wynik bez zmiany zaufanych plików; następna kontrola nadal nie daje zielonego wyniku. Gdy trwały pending dokładnie odpowiada bazie i staremu chronionemu prefiksowi, można rozszerzyć go wyłącznie o właśnie utworzony systemowy wynik. Publikacja nadal wymaga jawnego recovery; dopisanie wyniku nie uniemożliwia odtworzenia prawidłowego pending. Przy rozbieżności danych taka aktualizacja pending jest zabroniona.

Zwykłe chronione widoki i zmiany dokumentów są blokowane przy niepotwierdzonym stanie. Pozostają dostępne pulpit z przyciskiem kontroli, sama kontrola, pasywny status sesji i wylogowanie. Nowe logowanie i inne operacje zapisujące audyt odmawiają do czasu wyjaśnienia problemu. Awaria po commit może oznaczać już zatwierdzony wynik operacji; zachowaj pending i sprawdź stan przed ponowieniem. Nie potwierdzamy sukcesu kontroli, jeśli publikacja jej własnego wpisu nie została zakończona.

Publikacja ponawia krótko wyłącznie przejściowy konflikt udostępniania pliku Windows (5/32/33), do sześciu prób. Trwały błąd nadal pozostawia pending i odmawia sukcesu. Uszkodzony czas wpisu daje kontrolowany stan niepotwierdzony; nie jest zastępowany poprawną datą w celu uzyskania zgodnej sumy.

[Odbiór w przeglądarce](ui-acceptance.md) i testy obejmują kontrolowane zmiany/usunięcia wyłącznie na syntetycznych bazach. Dla rzeczywistej bazy nie udostępniamy narzędzia ingerencji. [Powtarzalna demonstracja E19](acceptance.md) obejmuje detekcję, CSV i jednorazowe kopie z ingerencją; nie przyjmuje rzeczywistej bazy.


## Uwierzytelnienie recovery

Pierwsza jawna inicjalizacja tworzy prywatny 32-bajtowy plik `.recovery-key`, w tym samym chronionym katalogu co sumy. Klucz nie trafia do SQLite, .env, eksportu, odpowiedzi HTTP ani Git. Należy objąć go spójną kopią całego katalogu; utrata klucza nie uprawnia do wygenerowania zamiennika i zaakceptowania starego pending.

Pending zawiera manifest, powiązanie z poprzednim potwierdzonym manifestem, znane etapy publikacji i HMAC-SHA-256. Zmiana samej bazy nie pozwala podrobić oczekiwanego stanu recovery. Odtwarzanie sprawdza MAC stałoczasowo, chroniony prefiks oraz zgodność zastanych plików z uwierzytelnioną wcześniejszą/oczekiwaną publikacją. Prawdziwy stary pending nie może cofnąć nowszego inwentarza i sum. Częściowa publikacja oraz kolejne znane systemowe wyniki kontroli pozostają rozpoznawalne; nie akceptujemy dowolnych zastanych plików.

To uwierzytelnienie procedury awaryjnej nie zmienia wymaganego formatu dziennych SHA-256. Nadal obowiązuje ograniczenie: właściciel mający prawo zmiany jednocześnie bazy i całego katalogu, w tym klucza, może podmienić punkt odniesienia. Klucz i prywatny katalog nie są zastępstwem dla zewnętrznego zaufanego magazynu.
