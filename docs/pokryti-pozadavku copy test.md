# Přehled User Stories a pokrytí E2E testy

Tento dokument popisuje funkcionalitu aplikace **Demo login / Kurzy** čistě **z pohledu uživatele** (návštěvník, student, lektor) pro účely E2E testování. Neobsahuje technické detaily implementace, interní API ani unit testy.

---

## 1. Uživatelské scénáře v rozsahu E2E testování (`US-02`–`US-19`)

| ID | Role | User Story (co uživatel v aplikaci dělá) | Stav pokrytí |
| :--- | :---: | :--- | :---: |
| **US-02** | Návštěvník | **Registrace účtu:** Vytvořím si nový uživatelský účet zadáním jména, e-mailu a hesla; systém odmítne prázdné údaje, neshodná hesla i již použitý e-mail. | 🟢 Plně |
| **US-03** | Student / Lektor | **Přihlášení a role:** Přihlásím se svými údaji a získám přístup k funkcím podle své role; neplatné přihlašovací údaje systém odmítne. | 🟢 Plně |
| **US-04** | Přihlášený | **Odhlášení:** Kdykoliv se bezpečně odhlásím, ukončím svou relaci a skryjí se privátní funkce. | 🟡 Částečně |
| **US-05** | Návštěvník / Uživatel | **Žádost o obnovu hesla:** Při zapomenutém hesle zadám svůj e-mail a požádám o zaslání odkazu pro obnovu hesla. | 🟢 Plně |
| **US-06** | Uživatel s odkazem | **Nastavení nového hesla:** Přes odkaz pro obnovu si zadám a potvrdím nové heslo; neplatný odkaz nebo neshodná hesla systém odmítne. | 🟢 Plně |
| **US-07** | Registrovaný | **Ověření e-mailu:** Potvrdím svou e-mailovou adresu přes ověřovací odkaz; neověřený nebo podvržený odkaz systém odmítne. | 🟢 Plně |
| **US-08** | Neověřený uživatel | **Znovuzaslání ověřovacího e-mailu:** Nechám si znovu poslat ověřovací e-mail, pokud předchozí nedorazil. | 🟢 Plně |
| **US-09** | Kdokoli | **Prohlížení katalogu kurzů:** Bez nutnosti přihlášení vidím nabídku všech kurzů včetně názvu, popisu, kapacity a ceny. | 🟢 Plně |
| **US-10** | Kdokoli | **Detail kurzu a termíny:** Otevřu detail vybraného kurzu a prohlédnu si jeho popis, cenu a seznam vypsaných termínů s obsazeností. | 🟡 Částečně |
| **US-11** | Kdokoli | **Vyhledávání a filtrování kurzů:** Vyhledám kurz podle názvu a vyfiltruju nabídku podle minimální volné kapacity; při nenalezení vidím prázdný stav. | 🟢 Plně |
| **US-12** | Student | **Přihlášení na termín kurzu:** Zapíšu se na volný termín kurzu zadáním telefonu a IČO; neplatné údaje i plně obsazený termín systém odmítne. | 🟢 Plně |
| **US-13** | Student | **Moje kurzy:** V sekci *Moje kurzy* vidím přehled kurzů a termínů, na které jsem se přihlásil; mohu zrušit svůj zápis z termnínu kurzu a anonymní návštěvník tento odkaz nevidí. | 🟢 Plně |
| **US-14** | Lektor | **Vytvoření nového kurzu:** Jako lektor založím nový kurz (název, popis, kapacita, cena, obrázek); běžný student ani návštěvník tuto možnost nemá. | 🟢 Plně |
| **US-15** | Lektor | **Vypsání termínu kurzu:** Jako lektor vypíšu k existujícímu kurzu nový termín (datum od/do, den, čas, místo); běžný student ani návštěvník nemá přístup. | 🟢 Plně |
| **US-16** | Lektor | **Přehled přihlášených účastníků:** Jako lektor si u vypsaného termínu zobrazím seznam přihlášených studentů. | 🟡 Částečně |
| **US-17** | Přihlášený | **Uvítací domovská stránka:** Po přihlášení či registraci vidím osobní uvítání se svým jménem; návštěvník tuto sekci nevidí. | 🟢 Plně |
| **US-18** | Přihlášený | **Úprava uživatelského profilu:** V profilu vidím své uložené údaje a mohu aktualizovat kontaktní telefon a fakturační IČO. | 🟢 Plně |
| **US-19** | Kdokoli | **Navigace podle přihlášení a role:** V horním menu vidím pouze odkazy odpovídající tomu, zda jsem návštěvník, student nebo lektor. | 🟡 Částečně |

---

## 2. Mimo rozsah E2E testování

| Položka | Popis | Stav | Důvod vyřazení z E2E pokrytí |
| :--- | :--- | :---: | :--- |
| **US-01** | **Základní přehled / rozcestník na `http://testovani.kitner.cz/`** | ⚪ Mimo rozsah | Statický úvodní rozcestník projektů nepatří do pokrytí E2E testů aplikace kurzů. |
| **Technické a servisní akce** | Interní údržba (migrace, mazání cache), interní API kontrakty a unit testy validací | ⚪ Mimo rozsah | Technické detaily nepatří do uživatelských E2E scénářů. |

---

## 3. Souhrn pokrytí

* **User Stories v rozsahu E2E:** `18` (`US-02` až `US-19`) – **100 % pokryto automatizovanými testy** (`14` plně, `4` částečně, `0` chybí test).
* **Mimo rozsah:** `US-01` (základní přehled na `http://testovani.kitner.cz/`).
* Živé HTML reporty: [coverage_report.html](./coverage_report.html) · [tests_asserts_overview.html](./tests_asserts_overview.html) · [bug_report.html](./bug_report.html).
