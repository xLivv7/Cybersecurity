# E12 — dodatkowy limit logowania według IP

Wykonano T050–T051 dnia 2026-11-12. Limit jest niezależny od licznika konta i domyślnie wyłączony. ADMIN może go włączyć w ustawieniach bezpieczeństwa oraz zmienić dodatni próg, domyślnie 20 błędów. Czas blokady jest stały: 900 sekund.

## Działanie i uruchomienie

1. Zastosuj migracje: `.venv/Scripts/python.exe manage.py migrate`.
2. Zaloguj się jako ADMIN i otwórz ustawienia bezpieczeństwa.
3. Włącz dodatkowy limit IP, ustaw próg i zapisz formularz. Nie zmienia to limitu bezczynności sesji ani niezależnego progu konta.

Licznik IP rośnie dopiero po błędnej weryfikacji poświadczeń, niezależnie od podanego loginu. Odmowa CSRF, honeypotu lub CAPTCHA go nie zwiększa. Aktywna blokada IP odrzuca próbę przed CAPTCHA i sprawdzeniem hasła. Pułapka Canarytokens nadal jest wykrywana wcześniej. Poprawne logowanie zeruje licznik konta, lecz zachowuje licznik IP. Istniejąca sesja pozostaje aktywna zgodnie z regułami modułu 1.

Kolejne próby nie przesuwają końca blokady. Przy dwóch aktywnych blokadach formularz pokazuje późniejszy termin. Dokładnie od `teraz >= blocked_until` kolejna próba rozpoczyna nowy okres liczenia. Obniżenie progu działa przy następnej próbie, a już ustanowiony termin pozostaje stały. Wyłączenie ochrony zatrzymuje jej egzekwowanie i naliczanie; zachowany stan znów obowiązuje po włączeniu.

Źródłem adresu jest wyłącznie `REMOTE_ADDR`. IPv4 i IPv6 są kanonizowane; IPv4-mapped IPv6 współdzieli stan z odpowiadającym IPv4. Nagłówek `X-Forwarded-For` nie zmienia licznika. Brak lub niepoprawny adres, również adres ze strefą, powoduje odmowę przed CAPTCHA przy włączonej opcji. Baza przechowuje klucz HMAC-SHA256 z osobnym przeznaczeniem, a nie surowy adres. Rotacja klucza Django zmienia korelację stanów.

Wspólny adres, np. sieć uczelni, domowa sieć lub NAT, oznacza wspólny limit dla wielu osób. Jedna osoba może spowodować odmowę nowych logowań pozostałym na 15 minut. Za reverse proxy `REMOTE_ADDR` może wskazywać proxy; ta wersja nie interpretuje nagłówków przekazujących adres klienta. Przed włączeniem należy uwzględnić rzeczywisty sposób połączenia i dobrać próg do wspólnego ruchu.

## Powtarzalny test HTTP

```powershell
.venv/Scripts/python.exe scripts/simulate_bot.py --ip-protection --output .tools/e12-ip-results.json
```

Skrypt tworzy własną tymczasową bazę, konta i serwer loopback. Nie odczytuje lokalnego `.env`, nie używa kont użytkowniczki i nie wysyła zewnętrznych alertów. Używa kontrolowanego transportu Siteverify z rzeczywistym adapterem, rejestrem tokenów i przepływem HTTP. Zegar przesuwany jest jawnie na granicach blokad; test nie oznacza oczekiwania przez 30 minut ani odbioru rzeczywistego widgetu.

Zapisany [wynik JSON](evidence/e12-ip-bot-results.json) potwierdza **16 scenariuszy PASS i 19 żądań HTTP**: 11 scenariuszy podstawowych oraz pięć poniższych. Przed osobnym scenariuszem spraying skrypt zeruje wyłącznie liczniki własnego laboratorium, ustawia próg konta na 10 i IP na 2. Każde żądanie pochodzi z jednego adresu loopback.

| Scenariusz | HTTP | Licznik podanego loginu | Licznik IP | Dowód / wynik |
|---|---|---|---|---|
| Błędne hasło dla spray-a | 200 | 1 | 1 | credential_failure, PASS |
| Poprawne logowanie konta testowego | 302 | 0 | 1 | Sukces zachowuje licznik IP, PASS |
| Błędne hasło dla spray-b | 200 | 1 | 2 | credential_failure i ip_locked, PASS |
| Próba dla spray-c podczas blokady | 200 | 0 | 2 | Bez weryfikacji poświadczeń, nowych zdarzeń i przedłużania terminu, PASS |
| Poprawne hasło dokładnie po 900 sekundach | 302 | 0 | 0 | Sukces po końcu blokady, PASS |

Testy [polityki](../../tests/security/test_ip_policy.py) i [integracji](../../tests/security/test_ip_limits.py) dodatkowo obejmują role i CSRF, migrację zachowującą dane, zmianę nagłówka, różne i równoważne adresy, brak adresu, granice ±1 mikrosekunda, późniejszy termin, przełączanie opcji, wcześniejsze bramki, istniejącą sesję i równoległość. Dwa połączenia SQLite potwierdzają brak utraty inkrementacji oraz odmowę poprawnego logowania, jeżeli inne żądanie zdąży ustanowić blokadę IP.

Odbiór rzeczywistego Turnstile pozostaje zadaniem T053. Wyniki E12 rozszerzają [macierz regresji](regression.md) i kryterium M2-AC-13 w [macierzy odbioru](acceptance.md).
