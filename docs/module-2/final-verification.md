# E13 — kontrole końcowe i otwarte zależności

Stan 2026-11-12: **moduł nie ma jeszcze pełnego odbioru**. T052 ukończono; T053–T055 pozostają otwarte. Poniższe kontrole wykonano niezależnie od oczekiwania na klucze Turnstile.

| Kontrola | Wynik |
|---|---|
| Pełny pytest | 437 PASS w 127,21 s |
| JavaScript obu rzeczywistych skryptów | 8 PASS |
| Django check, lokalna konfiguracja | PASS |
| Zgodność modeli i migracji | PASS, brak nowych migracji |
| Workflow Windows/Linux, actionlint 1.7.12 | PASS lokalnie, bez zdalnego wykonania CI |
| Nowa venv z uv.lock offline i pusta baza | PASS, [dowód](evidence/e13-setup.json) |
| Retencja | PASS: dwa przypadki, podgląd/usuwanie, granica i zachowanie niedostarczonych incydentów |
| Pulpit, telefon, klawiatura i odmowa bez kluczy | Częściowy odbiór, [protokół](ui-acceptance.md) |

## Do zamknięcia

1. T053: rzeczywista konfiguracja Turnstile i logowanie, zwykła zmiana hasła oraz INITIAL/RESET/EXPIRED, z dowodami i odbiorem interfejsu widgetu.
3. T055: potwierdzenie pełnej macierzy M2-AC-01–12 i wykonanego zakresu dodatkowego M2-AC-13, zamknięcie SDD i lokalny commit. Bieżące testy są ważne dla sprawdzonego stanu kodu; zmiany kodu przy odbiorze wymagają odpowiedniej ponownej regresji.

Nie uruchamiano ponownie rzeczywistych Canarytokens, nie zmieniano haseł ani kont użytkowniczki, nie wykonywano push ani wdrożenia. Odrębna instancja QA nie kopiuje jej danych. Zachowano wcześniejsze zmiany README i `.vscode`; do commita T052 dołączono wyłącznie nowy odsyłacz w README.
