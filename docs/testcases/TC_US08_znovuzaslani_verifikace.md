# Manuální Test Casy: US-08 – Znovuzaslání verifikačního e-mailu

## 1. Zadání User Story
**Jako** přihlášený uživatel s neověřeným účtem  
**chci** mít v uživatelském rozhraní možnost nechat si znovu zaslat ověřovací e-mail,  
**abych** mohl dokončit aktivaci účtu, pokud předchozí e-mail nedorazil, přičemž nepřihlášení uživatelé nesmí mít k této akci přístup.

### Akceptační kritéria:
* **AC1:** Přihlášený uživatel s neověřeným účtem má v sekci profilu dostupné tlačítko pro znovuzaslání ověřovacího e-mailu a po kliknutí se odešle žádost se zobrazením potvrzení.
* **AC2:** Nepřihlášený návštěvník je odmítnut při pokusu vyvolat znovuzaslání ověřovacího e-mailu (`POST /email/verification-notification`).

---

## 2. Přehled Test Casů

| ID | Název testovacího případu | Pokrytá AC | Typ testu |
| :--- | :--- | :---: | :--- |
| **TC-01** | Přihlášený neověřený uživatel může v UI požádat o znovuzaslání verifikačního e-mailu | AC1 | Pozitivní |
| **TC-02** | Nepřihlášený návštěvník nemůže vyvolat znovuzaslání verifikačního e-mailu | AC2 | Bezpečnostní / Negativní |

---

## 3. Detailní scénáře Test Casů

### TC-01: Přihlášený neověřený uživatel může v UI požádat o znovuzaslání verifikačního e-mailu
* **Pokrytá kritéria:** AC1
* **Typ testu:** Pozitivní
* **Předpoklady (Preconditions):**
  1. Uživatel je nově zaregistrován a přihlášen s neověřeným e-mailem.
* **Kroky testu (Steps):**
  1. Otevři stránku uživatelského profilu (`/profile`).
  2. Vyhledej ovládací prvek pro znovuzaslání ověřovacího e-mailu (`resend_verification_button`) a klikni na něj.
  3. Zkontroluj odeslání `POST /email/verification-notification` a zobrazení potvrzovací zprávy.
* **Očekávaný výsledek (Expected Result):**
  1. Tlačítko pro znovuzaslání ověřovacího e-mailu je pro neověřeného uživatele viditelné.
  2. Po kliknutí server vrátí HTTP 200 se statusem `verification-link-sent` a v UI se zobrazí potvrzovací hláška.

---

### TC-02: Nepřihlášený návštěvník nemůže vyvolat znovuzaslání verifikačního e-mailu
* **Pokrytá kritéria:** AC2
* **Typ testu:** Bezpečnostní / Negativní
* **Předpoklady (Preconditions):**
  1. Uživatel není přihlášen (anonymní relace).
* **Kroky testu (Steps):**
  1. Načti CSRF cookie aplikace a odešli `POST /email/verification-notification` bez přihlášené relace.
  2. Zkontroluj návratový HTTP status odpovědi.
* **Očekávaný výsledek (Expected Result):**
  1. Server odmítne neautentizovaný požadavek statusem HTTP 401 Unauthorized (nebo 419).
  2. Žádný verifikační e-mail není odeslán.
