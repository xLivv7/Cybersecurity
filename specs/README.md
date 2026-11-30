# Dokumentacja SDD projektu

Stan na 2026-11-30. Każdy moduł ma własną specyfikację zachowania, plan techniczny i listę zadań. Najpierw aktualizujemy wymagania, potem plan i zadania, a następnie implementację i dowody weryfikacji.

| Moduł | Stan | Dokumenty | Zadania |
|---|---|---|---|
| 1 — tożsamość i dostęp | Ukończony lokalnie; 265 testów po korekcie sesji | [Specyfikacja](001-identity-access/spec.md), [plan](001-identity-access/plan.md), [zadania](001-identity-access/tasks.md) | E1–E7, T001–T035, 35/35 |
| 2 — ochrona przed botami i wyciekiem danych | E8–E13 ukończone lokalnie | [Specyfikacja](002-attack-protection/spec.md), [plan](002-attack-protection/plan.md), [zadania](002-attack-protection/tasks.md), [źródło i decyzje](002-attack-protection/source.md) | E8–E13, T036–T055, 20/20; 2 zadania dodatkowe |
| 3 — monitorowanie zdarzeń, wariant 7 | E14–E19 ukończone, CI Windows/Linux PASS | [Specyfikacja](003-security-monitoring/spec.md), [plan](003-security-monitoring/plan.md), [zadania](003-security-monitoring/tasks.md), [źródło i decyzje](003-security-monitoring/source.md) | T056–T073 wykonane, 18/18; E20/T074–T075 pominięte decyzją użytkowniczki |

Numeracja etapów i zadań jest ciągła w całym projekcie. Wymagania i kryteria modułu 2 mają prefiks `M2-`, aby nie myliły się z identyfikatorami modułu 1. Moduł 2 rozszerza aplikację i zmienia wskazane zasady logowania; nie otwiera ponownie ukończonych zadań modułu 1.

Moduł 3 ma prefiks `M3-` i kontynuuje numerację po T055. Wariant 7: tabela audytu, dzienne SHA-256 w osobnych plikach, reguły 5 nieudanych logowań w 5 minut i 3 nieudanych zmian hasła w 10 minut, komunikaty w panelu ADMIN. Podstawa obejmuje 18 zadań; webhook Canarytokens był opcjonalnym rozszerzeniem. **Podstawa T056–T073 zakończona**; E20/T074–T075 pominięto decyzją użytkowniczki z 2026-11-30. Brak pozostałych zadań w przyjętym zakresie. E15 rejestruje zdarzenia logowania/sesji, haseł, administracji i odmów; E16 udostępnia ADMIN listę, filtry i eksport CSV. E17 dodaje dzienne sumy SHA-256, pending/recovery i kontrolę całej historii; E18 dodaje obie reguły i trwałe komunikaty ADMIN. T072 dostarcza powtarzalne laboratorium, dowody interfejsu/CSV i kontrolowane ingerencje; [macierz odbioru](../docs/module-3/acceptance.md) potwierdza M3-AC-01–14 PASS. [Instrukcja](../docs/module-3/setup.md), [katalog zdarzeń](../docs/module-3/events.md), [odbiór interfejsu](../docs/module-3/ui-acceptance.md). Ostatnia pełna regresja: **838 Python i 8 JavaScript PASS na Windows oraz Linux**. [GitHub Actions 46488394554](https://github.com/xLivv7/Cybersecurity/actions/runs/46488394554) potwierdził również po 838 Python i 8 JavaScript PASS na obu systemach. E19 i podstawa modułu 3 są zamknięte.

Brak pozostałych zadań modułu 2. **T036–T055 ukończono**, w tym końcowy odbiór T055. Podstawowy zakres modułu 2 obejmuje 18 zadań; T050–T051 dotyczą dodatkowej ochrony według adresu IP.

Odbiór modułu 1 opisują [wyniki weryfikacji](../docs/verification.md) oraz [odbiór lokalny](../docs/final-verification.md). Bazą implementacji modułu 2 jest commit `1cf5075`.

Bieżący stan odbioru modułu 2: [macierz kryteriów](../docs/module-2/acceptance.md).

Wynik odbioru modułu 2: 437 testów Python i 8 JavaScript PASS. [Macierz odbioru modułu 2](../docs/module-2/acceptance.md).
