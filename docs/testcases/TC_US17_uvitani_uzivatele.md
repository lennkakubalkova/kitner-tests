# Manuální Test Casy: US-17 – Personalizované uvítání nového uživatele

## 1. Zadání User Story
**Jako** nově registrovaný a přihlášený uživatel  
**chci** na domovské stránce `/home` vidět personalizovanou uvítací hlášku se svým jménem,  
**abych** měl jasné potvrzení své identity v aplikaci, zatímco nepřihlášený návštěvník tuto sekci nevidí.

### Akceptační kritéria:
* **AC1:** Po vytvoření nového účtu je uživatel přesměrován na `/home` a vidí uvítací zprávu `Vítej uživateli <Jméno>!`.
* **AC2:** Přihlášený uživatel se může z jiné sekce vrátit na `/home` přes navigační odkaz „Domů“ a uvítací zpráva nadále zobrazuje jeho jméno.
* **AC3:** Nepřihlášený návštěvník při otevření `/home` nevidí personalizovanou uvítací sekci `home_section`.

---

## 2. Přehled Test Casů

| ID | Název testovacího případu | Pokrytá AC | Typ testu |
| :--- | :--- | :---: | :--- |
| **TC-01** | Personalizované uvítání se jménem po založení nového účtu | AC1 | Pozitivní |
| **TC-02** | Návrat přihlášeného uživatele na uvítací stránku přes navigaci Domů | AC2 | Pozitivní |
| **TC-03** | Nepřihlášený návštěvník nevidí uvítací sekci na stránce /home | AC3 | Bezpečnostní / Negativní |

---

## 3. Detailní scénáře Test Casů

### TC-01: Personalizované uvítání se jménem po založení nového účtu
* **Pokrytá kritéria:** AC1
* **Typ testu:** Pozitivní
* **Předpoklady (Preconditions):**
  1. Uživatel není přihlášen.
  2. Je připraven unikátní testovací e-mail a unikátní jméno nového uživatele.
* **Kroky testu (Steps):**
  1. Otevři stránku `/register` a vyplň unikátní jméno, e-mail a shodná hesla.
  2. Odešli formulář a vyčkej na přesměrování na `/home`.
  3. Zkontroluj obsah uvítací sekce `home_section`.
* **Očekávaný výsledek (Expected Result):**
  1. Prohlížeč přejde na `/home`.
  2. Sekce `home_section` je viditelná a obsahuje přesný text `Vítej uživateli <Jméno>!`.

---

### TC-02: Návrat přihlášeného uživatele na uvítací stránku přes navigaci Domů
* **Pokrytá kritéria:** AC2
* **Typ testu:** Pozitivní
* **Předpoklady (Preconditions):**
  1. Uživatel je nově zaregistrován a přihlášen v aplikaci.
* **Kroky testu (Steps):**
  1. Přejdi do katalogu kurzů (`/courses`).
  2. V horní navigační liště klikni na odkaz „Domů“.
  3. Zkontroluj URL a text uvítací sekce `home_section`.
* **Očekávaný výsledek (Expected Result):**
  1. Prohlížeč přejde na `/home`.
  2. Sekce `home_section` je viditelná a zobrazuje text `Vítej uživateli <Jméno>!`.

---

### TC-03: Nepřihlášený návštěvník nevidí uvítací sekci na stránce /home
* **Pokrytá kritéria:** AC3
* **Typ testu:** Bezpečnostní / Negativní
* **Předpoklady (Preconditions):**
  1. Uživatel není přihlášen (anonymní relace).
* **Kroky testu (Steps):**
  1. Otevři přímo adresu `/home`.
  2. Zkontroluj, že sekce `home_section` není viditelná a v navigaci zůstává odkaz „Přihlásit se“.
* **Očekávaný výsledek (Expected Result):**
  1. Personalizovaná sekce `home_section` není v DOM zobrazena.
  2. Uživatel zůstává v nepřihlášeném stavu a místo uvítání vidí veřejný katalog kurzů.
