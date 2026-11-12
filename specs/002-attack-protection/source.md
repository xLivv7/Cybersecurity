# Źródło wymagań i decyzje modułu 2

Data: 2026-10-29. Status: analiza załącznika i przyjęte założenia do implementacji.

SHA-256 źródła: `cbe0cf52b5da495c9f2c620a81e0659838a92648010e06ba467de3005980da22`.

## Powiązanie z załącznikiem

| Miejsce w załączniku | Wymaganie | Dokumentacja projektu |
|---|---|---|
| Rozdz. 2, limit błędnych logowań | Próg ustawiany przez administratora, blokada 15 minut, pozostały czas | M2-LOCK-01–06; T036–T038 |
| Rozdz. 2–3, CAPTCHA logowania | Gotowy dostawca lub własny wariant, jednorazowość i termin | M2-CAP-01–05; T039–T040, T042 |
| Rozdz. 2, zmiana hasła | Zewnętrzna CAPTCHA i odrzucenie formularza bez poprawnego tokenu | M2-CAP-06; T041–T042 |
| Rozdz. 2, pułapka na boty | Ukryte pole logowania wykrywa automat | M2-HONEY-01–02; T040 |
| Rozdz. 2, Canarytokens | Dwa różne typy, w tym konto-pułapka i otrzymany alert | M2-CAN-01–05; T043–T046 |
| Rozdz. 2, test | Bot na własnej aplikacji i zestawienie działania zabezpieczeń | M2-TEST-01–04; T047–T049 |
| Rozdz. 2, zadanie dodatkowe | Limit per IP niezależny od loginu | M2-IP-01–03; T050–T051, dodatkowe |

## Przyjęte decyzje i granice zakresu

2. **Domyślny próg pięciu błędów.** Załącznik nie podaje wartości; administrator może ustawić dodatnią liczbę całkowitą. Blokada ma stałe 15 minut, niezależnie od 15-minutowego limitu bezczynności sesji z modułu 1.
3. **Dwa typy Canarytokens: HTTP powiązany z kontem-pułapką i dokument Word bez makr.** Konto jest odrębnym wpisem pułapki, bez możliwości uzyskania sesji użytkownika. Jego użycie tworzy incydent i uruchamia token HTTP przez serwer. Drugi token jest prawdziwym dokumentem wygenerowanym przez Canarytokens, przechowywanym w izolowanym katalogu demonstracyjnym, poza zwykłą listą dokumentów aplikacji.
4. **IP jako zakres dodatkowy.** Zaplanowany osobno, bez przedstawiania go jako obowiązkowego warunku ukończenia podstawy. Nie obejmuje konfiguracji reverse proxy bez znanej topologii.

## Sprawdzone źródła techniczne

Sprawdzono 2026-10-29. To dokumentacja integracji; zakres ocenianych ćwiczeń wynika z załącznika.

- [Turnstile — walidacja na serwerze](https://developers.cloudflare.com/turnstile/get-started/server-side-validation/): Siteverify, jednorazowy token ważny 300 sekund, kontrola `hostname` i `action`.
- [Turnstile — testowanie](https://developers.cloudflare.com/turnstile/troubleshooting/testing/): oddzielne klucze do kontrolowanych testów; nie stanowią rzeczywistej ochrony demonstracji.
- [Canarytokens — token HTTP](https://docs.canarytokens.org/guide/http-token): wywołanie unikatowego adresu uruchamia alert. Integracja konta-pułapki z takim adresem jest rozwiązaniem naszej aplikacji.
- [Canarytokens — dokumenty Office](https://help.canary.tools/hc/en-gb/articles/10905485310109-Canarytoken-Overview-and-Use-Cases): zależność działania od aplikacji i dostępu do DNS/HTTP. Odbiór dokumentu sprawdzamy w obsługiwanym programie, nie w podglądzie HTML.

## Dokumentacja techniczna

Zakres repozytorium obejmuje kod, instrukcje operatora, specyfikacje oraz dowody testów. M2-DOC-01–03 opisują konfigurację, procedury i weryfikację. T054 sprawdza spójność tej dokumentacji przed końcowym odbiorem.
