---
name: tc-to-at
description: Použij vždy, když máš schválené manuální test casy a chceš z nich vytvořit nebo upravit automatizované testy v Playwrightu a pytestu podle architektury projektu. Při rozporu aplikace se specifikací neblokuje práci a předává deterministicky padající test do skillu bug-report.
---

# Pracovní postup: Převod Test Casů na automatizované testy (TC -> AT)

Tento skill definuje standardizovaný 5krokový proces, kterým agent přetváří schválené manuální test casy na plně automatizované testy rozdělené do 5vrstvé architektury projektu, a ověřuje jejich kvalitu pomocí skriptu „Definice hotovo“.

---

## Zlaté pravidlo: Zdrojem pravdy je zadání, ne chování aplikace

* **Jediným zdrojem pravdy je schválené zadání (User Story, akceptační kritéria a manuální test casy) – NIKOLI aktuální chování nebo zdrojový kód aplikace.**
* **Každý test musí skutečně ověřovat to, co má v názvu, docstringu a zadání.** Je zakázáno psát zástupné „kouřové“ kontroly (např. ověřit jen načtení nadpisu nebo `count() > 0` v testu pojmenovaném `*_full_capacity_disabled`).
* **Zákaz obcházení chybějící funkcionality v Pythonu / JS:** Page Object nesmí nahrazovat chybějící UI prvek aplikace lokálním filtrováním v paměti (např. filtrovat pole kurzů v Pythonu místo zadání hodnoty do vyhledávacího/filtrovacího pole v UI). Test musí ověřovat skutečnou interakci v aplikaci.
* **Rozpor aplikace se specifikací neblokuje práci:** Pokud aplikace požadavek nesplňuje nebo prvek v aplikaci chybí, test se **neoslabuje ani nepřepisuje podle aplikace** – deterministicky padající test se zachová a předá se do skillu **`bug-report`**.

---

## Přehled fází pracovního postupu

| Krok | Název kroku | Kdo ho dělá | Vstup | Výstup |
| :---: | :--- | :---: | :--- | :--- |
| **1.** | **Příprava vstupů** | **Vy + Agent** | Schválené manuální test casy (`TC_*.md`), `AGENTS.md` | Mapování kroků na 5 vrstev projektu (`data/`, `pages/`, `tests/`) |
| **2.** | **Generování a implementace testů** | **Agent** | Schválené zadání | Kód v příslušných vrstvách (`data/test_data.py`, `pages/`, `tests/`) |
| **3.** | **Review lokátorů a assertů** | **Vy + Agent** | Vygenerovaný kód | Kontrola dodržení skillu `kitner-locators`, `AGENTS.md` a věrnosti specifikaci |
| **4.** | **Spuštění skriptu „Definice hotovo“** | **Agent** | Cesta k TC a testovacímu souboru | `✅ PASS` (3× zelený běh), `⚠️ PASS_WITH_BUGS` (předání do `bug-report`) nebo `❌ FAIL` |
| **5.** | **Předání vad (pokud existují) & uložení do Gitu** | **Agent / Vy** | Ověřené testy (+ případný defect report z `bug-report`) | Report vad v `docs/bug_report.html` (při rozporu) a Git commit/push |

---

## Detailní popis jednotlivých kroků

### Krok 1: Příprava vstupů
* **Kdo:** Uživatel předá test casy, Agent zanalyzuje vstupy a projekt.
* **Vstup:** Markdown soubor se schválenými test casy (např. `docs/testcases/TC_US04_zapis_na_kurz.md`).
* **Činnost agenta:**
  1. Identifikuje všechny test casy (`TC-01`, `TC-02`...) a jejich kroky.
  2. Zkontroluje existující Page Objecty v `pages/`, zda již obsahují potřebné lokátory a metody.
  3. Identifikuje nová testovací data, která je třeba doplnit do `data/test_data.py`.
  4. Určí cílový testovací soubor v `tests/test_*.py`.
* **Výstup:** Plán implementace rozdělený do vrstev `data`, `pages` a `tests`.

---

### Krok 2: Generování a implementace testů
* **Kdo:** Agent.
* **Vstup:** Schválené vstupy a test casy.
* **Pravidla implementace:**
  1. **Vrstva `data/`:** Všechny vstupy (jména, telefony, IČO, chybové hlášky) definuj v `data/test_data.py`.
  2. **Vrstva `pages/`:** Veškeré selektory a interakce (vyplnění, kliknutí, odeslání) zapouzdři do metod příslušného Page Objectu.
  3. **Vrstva `tests/`:** Testovací funkce obsahují výhradně volání Page Object metod a Playwright web-first aserce (`expect(...)`). Každý test v docstringu uvádí ID manuálního test casu (např. `TC-01`), User Story (`US-xx`), číslované kroky (`Kroky:` / `Kontroly:`) a očekávaný výsledek (`Očekávaný výsledek:`), aby mohl skill `bug-report` při selhání automaticky sestavit plnohodnotnou kartu vady.
  4. **Věrnost specifikaci:** Aserce vždy vyjadřují očekávané chování podle specifikace a manuálních TC. Pokud aplikace ve skutečnosti chování nesplňuje, test musí poctivě selhat.
* **Přísné zákazy:**
  * Žádné volání `page.locator(...)` ani `page.get_by_*` přímo v testech.
  * Zákaz pevných čekání `time.sleep()` a `wait_for_timeout()`.
  * Zákaz simulace serverových odpovědí (`page.route()`) – testy musí volat reálné prostředí.
  * Zákaz maskování padajících testů přes `pytest.skip`, `pytest.xfail`, `@pytest.mark.skip`, `@pytest.mark.xfail` nebo oslabování/přepisování asercí podle chybného chování aplikace.
  * Žádné XPath ani selektory mimo `data-test` / `data-testid`.
* **Výstup:** Nový nebo rozšířený kód v souborech projektu.

---

### Krok 3: Review lokátorů a assertů
* **Kdo:** Uživatel (Tester) + Agent.
* **Vstup:** Implementovaný kód.
* **Činnost:**
  * Zkontroluje se dodržení pravidel skillu `kitner-locators` (pouze `data-test` a `data-testid`).
  * Zkontroluje se, zda **název každého testu přesně odpovídá tomu, co test skutečně ověřuje** (žádné prázdné/zástupné kontroly ani obcházení chybějících prvků v Pythonu).
  * Zkontroluje se, zda aserce jednoznačně ověřují všechny body očekávaného výsledku ze zadání bez podmíněného větvení (`if/else assert`) a nebyly oslabeny kvůli chybě v aplikaci.
* **Výstup:** Kód schválený k automatickému ověření.

---

### Krok 4: Skript „Definice hotovo“ (Definition of Done)
* **Kdo:** Agent.
* **Vstup:** Cesta k souboru s manuálními test casy a cesta k testovacímu souboru pytestu.
* **Činnost agenta:**
  Spustí validační skript ze složky skillu:
  ```bash
  python .agents/skills/tc-to-at/scripts/verify_automated_tests.py --tc-file <cesta_k_tc.md> --test-file <cesta_k_testu.py>
  ```
  *(Volitelné parametry: `--runs <N>` pro změnu počtu běhů, výchozí 3; `--strict` vrátí nenulový exit kód i při `PASS_WITH_BUGS`.)*

* **Kritéria, která skript automaticky ověřuje:**
  1. **100% pokrytí TC:** Každé ID test casu z manuálního dokumentu (`TC-01`, `TC-02`...) má svůj test v testovacím souboru.
  2. **Zákaz pevných čekání:** Statická analýza kódu ověří absenci `time.sleep` a `wait_for_timeout`.
  3. **Žádné přímé lokátory v testech:** Ověří, že testovací soubor nevolá `page.locator(` ani `page.get_by_`.
  4. **Zákaz mockování a skrývání chyb:** Ověří absenci `page.route` a zákaz obcházení přes `pytest.skip` / `pytest.xfail` / `pytest.mark.skip` / `skipif` / `xfail` (staticky i za běhu).
  5. **Stabilita a determinismus (3× běh):** Spustí pytest **3× po sobě** a vyhodnotí výsledky jednotlivých testů z JUnit XML. Rozlišuje mezi technickou chybou/nestabilitou testu a deterministickým selháním způsobeným vadou v aplikaci.

* **Možné výsledky skriptu DoD:**
  1. **`✅ PASS` (exit kód `0`)**
     * Všechny statické kontroly prošly a všechny testy prošly stabilně 3× po sobě.
     * Pokračuj přímo na **Krok 5 (Merge a uložení do Gitu)**.
  2. **`⚠️ PASS_WITH_BUGS` (exit kód `0`, neblokující)**
     * Všechny statické kontroly a pokrytí TC jsou v pořádku, v testech nejsou žádné technické/kódové chyby ani flakiness – **přesně stejná množina testů deterministicky selhává ve všech 3 bězích** na aserci nebo očekávaném chování aplikace (rozpor aplikace se specifikací).
     * **Práce NENÍ zablokována.** Skript vypíše padající testy a příkaz pro předání do skillu **`bug-report`**.
     * **Následující povinný krok:** Neupravuj padající test tak, aby prošel proti chybné aplikaci – předej jej rovnou do skillu **`bug-report`** (viz sekce níže).
  3. **`❌ FAIL` (exit kód `1`, blokující)**
     * Selhala statická pravidla, chybí pokrytí TC, došlo k technické/kódové chybě v testu (`SyntaxError`, `ImportError`, `AttributeError`, `TypeError`, `NameError`, chyba kolekce/fixtury, Playwright `strict mode violation`) nebo byla odhalena **flakiness** (mezi 3 běhy selhávají různé testy / výsledky kolísají).
     * Chybu v testech nebo Page Objectech je nutné opravit a skript DoD spustit znovu.

---

### Postup při rozporu aplikace se specifikací (Předání do skillu `bug-report`)

Pokud aplikace odporuje specifikaci a skript DoD vrátí **`⚠️ PASS_WITH_BUGS`**:

1. **Zachovej padající test beze změny aserce:** Test plní svou roli – spolehlivě a reprodukovatelně odhaluje skutečnou vadu aplikace.
2. **Zkontroluj kvalitu docstringu padajícího testu:** Ověř, že obsahuje ID (`TC-xx`, `US-xx`), číslované kroky (`Kroky:` / `Kontroly:`) a `Očekávaný výsledek:`, aby měl report vad veškerý kontext.
3. **Předej test do skillu `bug-report`:** Spusť generování defect reportu a důkazů (screenshot + Playwright trace) pro daný testovací soubor:
   ```bash
   python .agents/skills/bug-report/scripts/generate_bug_report.py --test-path <cesta_k_testu.py>
   ```
4. **Ověř vygenerovaný report:** Zkontroluj, že `docs/bug_report.html` a důkazy v `docs/evidence/` obsahují kompletní kartu vady pro každý padající test (v souladu s Definicí hotovo skillu `bug-report`).
5. **Pokračuj na Krok 5:** Padající regresní test i aktualizovaný defect report můžeš uložit do Gitu a uživateli jasně reportovat nalezenou vadu.

---

### Krok 5: Merge a uložení do Gitu
* **Kdo:** Agent (po schválení).
* **Vstup:** Ověřené změny se statusem `✅ PASS` nebo `⚠️ PASS_WITH_BUGS` (v případě `PASS_WITH_BUGS` společně s vygenerovaným reportem vad ze skillu `bug-report`).
* **Činnost:** Provede Git commit a push do vzdáleného repozitáře.
* **Výstup:** Čistý Git pracovní strom a aktualizovaný repozitář na GitHubu.
