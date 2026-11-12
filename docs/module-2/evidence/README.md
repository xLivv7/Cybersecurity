# Dowody odbioru alertów E10

Demonstracja odbyła się 12 listopada 2026 w strefie Europe/Warsaw, CET (UTC+01:00). Użytkowniczka zgodziła się na wyzwolenie obu alertów, potwierdziła odbiór wiadomości i przekazała poniższe zrzuty.

| Mechanizm | Zdarzenie aplikacji | Godzina wiadomości | Dowód |
|---|---|---|---|
| Konto-pułapka i token HTTP | Próba logowania e10-proba odrzucona, sygnał sent po pierwszej próbie o 15:09:41 CET | 15:12 | [Web bug](e10-http-alert.png) |
| Dokument Word bez makr | Plik przygotowano i zweryfikowano w T045, potwierdzono odbiór alertu jego użycia | 15:18 | [MS Word](e10-word-alert.png) |

Zrzuty przedstawiają dwa różne typy tokenów oraz godziny w nagłówkach wiadomości. Data i strefa czasowa wynikają z udokumentowanego przebiegu demonstracji. Dokładna godzina otwarcia dokumentu pozostaje nieustalona. Godzina odpowiedzi HTTP aplikacji i godzina wiadomości są odrębnymi pomiarami.

Obrazy zachowano zgodnie z przesłanymi oryginałami. Zawierają publiczny adres nadawcy Canarytokens. Obszar z wartościami adresów IP, danymi odbiorcy i aktywnymi linkami znajduje się poza kadrem. Sygnał HTTP wyzwalał backend aplikacji, więc ewentualny adres IP w pełnym alercie może wskazywać serwer dostarczający sygnał.

Dowody zamykają T046 oraz kryteria M2-AC-08 i M2-AC-09.
