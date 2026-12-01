# Manuální Test Casy: US-07 – Ověření e-mailu odkazem (Aktivace účtu)

## 1. Zadání User Story
**Jako** registrovaný uživatel  
**chci** ověřit svou e-mailovou adresu kliknutím na bezpečně podepsaný odkaz `/verify-email/{id}/{hash}`,  
**abych** aktivoval svůj účet a současně nebylo možné účet aktivovat neoprávněně bez přihlášení či s podvrženým podpisem.

### Akceptační kritéria:
* **AC1:** Nepřihlášený návštěvník nemá přístup k ověřovacímu odkazu `/verify-email/{id}/{hash}` bez autentizace.
* **AC2:** Ověřovací odkaz s neplatným nebo chybějícím podpisem (`signature`) je pro přihlášeného uživatele zamítnut (HTTP 403) a účet není označen jako ověřený.

---

## 2. Přehled Test Casů

| ID | Název testovacího případu | Pokrytá AC | Typ testu |
| :--- | :--- | :---: | :--- |
| **TC-01** | Odmítnutí ověření e-mailu pro nepřihlášeného uživatele | AC1 | Bezpečnostní / Negativní |
| **TC-02** | Odmítnutí neplatného nebo nepodepsaného ověřovacího odkazu | AC2 | Bezpečnostní / Negativní |

---

## 3. Detailní scénáře Test Casů

### TC-01: Odmítnutí ověření e-mailu pro nepřihlášeného uživatele
* **Pokrytá kritéria:** AC1
* **Typ testu:** Bezpečnostní / Negativní
* **Předpoklady (Preconditions):**
  1. Uživatel není přihlášen (anonymní relace).
* **Kroky testu (Steps):**
  1. Odešli HTTP GET požadavek na `/verify-email/1/neplatny-hash` s hlavičkou `Accept: application/json` bez autentizační relace.
  2. Zkontroluj návratový HTTP status a to, že uživatel není přihlášen.
* **Očekávaný výsledek (Expected Result):**
  1. Server odmítne neautentizovaný přístup statusem HTTP 401 Unauthorized.
  2. Nedojde k aktivaci účtu ani k přesměrování s parametrem `?verified=1`.

---

### TC-02: Odmítnutí neplatného nebo nepodepsaného ověřovacího odkazu
* **Pokrytá kritéria:** AC2
* **Typ testu:** Bezpečnostní / Negativní
* **Předpoklady (Preconditions):**
  1. Uživatel je nově zaregistrován a přihlášen v aplikaci.
* **Kroky testu (Steps):**
  1. Jako přihlášený uživatel otevři neplatný / nepodepsaný ověřovací odkaz `/verify-email/1/tampered-invalid-hash`.
  2. Zkontroluj HTTP status odpovědi serveru a výslednou URL.
* **Očekávaný výsledek (Expected Result):**
  1. Server odmítne odkaz s neplatným podpisem statusem HTTP 403 Forbidden.
  2. Prohlížeč není přesměrován na `/home?verified=1` a účet zůstává neověřený.
