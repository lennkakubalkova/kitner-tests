# Manuální Test Casy: US-06 – Nastavení nového hesla pomocí tokenu (Reset hesla)

## 1. Zadání User Story
**Jako** uživatel s resetovacím odkazem a tokenem  
**chci** nastavit nové heslo na stránce `/password-reset/:token`,  
**abych** mohl bezpečně obnovit přístup ke svému účtu, přičemž neplatné vstupy či expirovaný token jsou srozumitelně odmítnuty.

### Akceptační kritéria:
* **AC1:** Stránka `/password-reset/:token` zobrazuje formulář pro zadání nového hesla a potvrzení hesla včetně odesílacího tlačítka.
* **AC2:** Odeslání prázdného formuláře nebo neshoda hesla a potvrzení hesla je odmítnuta se zobrazením validační chyby v UI.
* **AC3:** Odeslání resetu s neplatným nebo expirovaným tokenem je odmítnuto a uživateli je v UI zobrazena srozumitelná chybová zpráva.

---

## 2. Přehled Test Casů

| ID | Název testovacího případu | Pokrytá AC | Typ testu |
| :--- | :--- | :---: | :--- |
| **TC-01** | Zobrazení formuláře pro nastavení nového hesla | AC1 | Pozitivní |
| **TC-02** | Validace prázdného formuláře pro reset hesla | AC2 | Negativní |
| **TC-03** | Odmítnutí resetu při neshodě nového hesla a potvrzení hesla | AC2 | Negativní |
| **TC-04** | Odmítnutí resetu s neplatným tokenem a zobrazení chyby v UI | AC3 | Negativní / Bezpečnostní |

---

## 3. Detailní scénáře Test Casů

### TC-01: Zobrazení formuláře pro nastavení nového hesla
* **Pokrytá kritéria:** AC1
* **Typ testu:** Pozitivní
* **Předpoklady (Preconditions):**
  1. Uživatel není přihlášen (host).
  2. Uživatel má URL odkazu `/password-reset/{token}?email={email}`.
* **Kroky testu (Steps):**
  1. Otevři stránku `/password-reset/test-token?email=student@example.com`.
  2. Zkontroluj přítomnost nadpisu formuláře a vstupních polí.
* **Očekávaný výsledek (Expected Result):**
  1. Zobrazí se sekce pro reset hesla a formulář.
  2. Viditelné je pole pro nové heslo, pole pro potvrzení hesla a tlačítko „Změnit heslo“.

---

### TC-02: Validace prázdného formuláře pro reset hesla
* **Pokrytá kritéria:** AC2
* **Typ testu:** Negativní (Validace)
* **Předpoklady (Preconditions):**
  1. Uživatel není přihlášen a nachází se na stránce `/password-reset/invalid-token?email=lector@lector.com`.
* **Kroky testu (Steps):**
  1. Ponech pole pro nové heslo i potvrzení hesla prázdná.
  2. Klikni na tlačítko „Změnit heslo“.
* **Očekávaný výsledek (Expected Result):**
  1. Backend odmítne požadavek (`POST /reset-password` vrátí HTTP 422).
  2. V UI se zobrazí validační chybová hláška „The password field is required.“.
  3. Zpráva o úspěšné změně hesla se nezobrazí.

---

### TC-03: Odmítnutí resetu při neshodě nového hesla a potvrzení hesla
* **Pokrytá kritéria:** AC2
* **Typ testu:** Negativní (Validace)
* **Předpoklady (Preconditions):**
  1. Uživatel není přihlášen a nachází se na stránce `/password-reset/invalid-token?email=lector@lector.com`.
* **Kroky testu (Steps):**
  1. Do pole Heslo zadej platné nové heslo (např. `NewValidPass123!`).
  2. Do pole Potvrzení hesla zadej odlišné heslo (např. `DifferentPass999!`).
  3. Klikni na tlačítko „Změnit heslo“.
* **Očekávaný výsledek (Expected Result):**
  1. Požadavek je zamítnut (HTTP 422).
  2. V UI se zobrazí validační hláška „The password field confirmation does not match.“.
  3. Zpráva o úspěšné změně hesla se nezobrazí.

---

### TC-04: Odmítnutí resetu s neplatným tokenem a zobrazení chyby v UI
* **Pokrytá kritéria:** AC3
* **Typ testu:** Negativní / Bezpečnostní
* **Předpoklady (Preconditions):**
  1. Uživatel není přihlášen a otevře stránku `/password-reset/neplatny-token-123?email=lector@lector.com`.
* **Kroky testu (Steps):**
  1. Do polí Heslo a Potvrzení hesla zadej shodné platné nové heslo (např. `NewValidPass123!`).
  2. Klikni na tlačítko „Změnit heslo“.
* **Očekávaný výsledek (Expected Result):**
  1. Požadavek `POST /reset-password` je odmítnut (HTTP 422) s chybou neplatného tokenu.
  2. Uživateli se v UI zobrazí srozumitelná chybová hláška o neplatném resetovacím tokenu.
  3. Zpráva o úspěšné změně hesla se nezobrazí.
