# Integralność dziennika — wariant 7

## Format T066

Wersja 1 obejmuje wszystkie 15 niezmiennych pól modelu, w tym ID i metadane. occurred_at ma UTC, sześć cyfr mikrosekund i końcowe Z. Null pozostaje JSON null, Unicode jest UTF-8 bez normalizacji treści. Klucze JSON są sortowane, bez zbędnych odstępów i bez NaN/Infinity. Opis prezentacyjny jest wyliczany z kodów.

Każdy rekord poprzedza 8-bajtowa długość jego UTF-8 w porządku big endian. Strumień dnia zaczyna ASCII AUDIT-DAY-V1, bajt zero, data YYYY-MM-DD, bajt zero, a dalej rekordy rosnąco po ID. Dzień ustala occurred_at w UTC, niezależnie od strefy interfejsu i kolejności czasów wpisów.

Plik YYYY-MM-DD.sha256.json zawiera version, day, count, last_id i sha256 (małe znaki hex). Inwentarz ma version, snapshot_id, count oraz mapę days z dokładnymi checkpointami wszystkich znanych dni. JSON plików używa tej samej kanonizacji i końcowego LF. Nazwa pliku powstaje wyłącznie z poprawnej daty ISO.

Brak plików nie przyjmuje aktualnej bazy jako zaufanej. Publikacja, jawna inicjalizacja i recovery należą do T067, panel do T068. Same obliczenia nie tworzą plików ani nie zmieniają bazy. Testy utrwalają literalny wektor bajtów/digest, wszystkie pola, Unicode/null, kolejność metadanych, północ UTC i wiele dni.
