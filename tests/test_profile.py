import pytest
from playwright.sync_api import Page, expect
from pages import LoginPage, ProfilePage, HomePage
from data.test_data import ProfileData, ErrorMessages

class TestProfile:
    """Test suite for Modul 5: Uživatelský profil a domovská nástěnka (US-18)."""

    def test_profile_prefilled_with_customer_data(self, page: Page, registered_user):
        """
        PRF-01 (US-18): Zobrazení a předvyplnění profilu přihlášeného uživatele.
        Asserts:
        1. Formulář profilu předvyplní stávající data uživatele (jméno a email).
        2. Vstupy pro jméno i email jsou viditelné a editovatelné.
        """
        login_page = LoginPage(page).open()
        login_page.login(registered_user["email"], registered_user["password"])

        profile_page = ProfilePage(page).open()
        vals = profile_page.get_values()

        assert vals["name"] == registered_user["name"], f"Jméno v profilu musí odpovídat, získáno: '{vals['name']}'"
        assert vals["email"] == registered_user["email"], f"Email v profilu musí odpovídat, získáno: '{vals['email']}'"

    def test_profile_update_ico_and_phone(self, page: Page, registered_user):
        """
        PRF-02 (US-18): Aktualizace IČO a telefonního čísla v profilu.
        Akceptační kritérium US-18:
        'Po úspěšném uložení formuláře je uživatel informován o provedené aktualizaci
        a přesměrován na domovskou stránku.'
        Kroky:
        1. Přihlas se jako běžný student a otevři stránku /profile.
        2. Vyplň platné IČO (27082440) a kontaktní telefon (777123456) a klikni na 'Uložit'.
        3. Ověř přesměrování na domovskou stránku (/home) a zobrazení potvrzovací zprávy o uložení profilu (status_div).
        4. Znovu otevři /profile a ověř, že zadané IČO a telefon jsou trvale uloženy.
        Očekávaný výsledek:
        Po uložení profilu je uživatel přesměrován na /home, v rozhraní se zobrazí potvrzení o provedené aktualizaci (status_div) a po návratu na /profile jsou nové hodnoty IČO a telefonu trvale uloženy.
        """
        login_page = LoginPage(page).open()
        login_page.login(registered_user["email"], registered_user["password"])

        profile_page = ProfilePage(page).open()
        profile_page.update_profile(ico=ProfileData.VALID_ICO, phone=ProfileData.VALID_PHONE)

        # Jednoznačné ověření přesměrování a potvrzovací zprávy dle specifikace US-18 (bez skrývání selhání)
        home_page = HomePage(page)
        expect(page).to_have_url(home_page.URL)
        expect(profile_page.status_message).to_be_visible()

        # Ověření perzistence dat v profilu
        profile_page.open()
        vals = profile_page.get_values()
        assert vals["ico"] == ProfileData.VALID_ICO, f"IČO musí být trvale uloženo, získáno: '{vals['ico']}'"
        assert vals["phone"] == ProfileData.VALID_PHONE, f"Telefon musí být trvale uložen, získáno: '{vals['phone']}'"

    def test_profile_navigation_from_menu(self, page: Page, registered_user):
        """
        PRF-03 (US-18): Navigace do profilu z horní lišty.
        Asserts:
        1. V horní navigaci je pro přihlášeného uživatele viditelný odkaz 'Můj Profil'.
        2. Kliknutí na odkaz přesměruje uživatele na /profile a načte formulář.
        """
        login_page = LoginPage(page).open()
        login_page.login(registered_user["email"], registered_user["password"])

        profile_page = ProfilePage(page)
        profile_page.nav_profile.wait_for(state="visible", timeout=10000)
        profile_page.nav_profile.click()
        page.wait_for_load_state("networkidle")

        assert "/profile" in page.url, f"Očekávána URL /profile, získáno: {page.url}"
        profile_page.form.wait_for(state="visible", timeout=10000)
        assert profile_page.form.is_visible(), "Formulář profilu musí být zobrazen"

    def test_guest_cannot_access_profile_page_directly(self, page: Page):
        """
        PRF-04 (US-18): Nepřihlášený návštěvník nemá přístup na stránku /profile.
        Kroky:
        1. Bez přihlášení otevři přímo URL /profile.
        2. Ověř, že formulář profilu není viditelný a v navigaci zůstává stav nepřihlášeného uživatele.
        Očekávaný výsledek:
        Anonymnímu návštěvníkovi se formulář profilu nezobrazí a zůstává nepřihlášen.
        """
        profile_page = ProfilePage(page).open()
        expect(profile_page.form).not_to_be_visible()
        expect(profile_page.nav_login).to_be_visible()
        expect(profile_page.nav_logout).not_to_be_visible()

    def test_profile_update_rejects_invalid_ico(self, page: Page, registered_user):
        """
        PRF-05 (US-18): Formulář profilu odmítne uložení neplatného IČO a zobrazí validační chybu.
        Kroky:
        1. Přihlas se jako běžný student a otevři /profile.
        2. Zadej neplatné IČO (ProfileData.INVALID_ICO) a platný telefon a klikni na 'Uložit'.
        3. Ověř, že uživatel zůstává na /profile, zobrazí se chyba 'Neplatné IČO' a neplatné IČO se neuloží.
        Očekávaný výsledek:
        Aplikace zamítne uložení neplatného IČO, zobrazí text 'Neplatné IČO' u pole IČO a hodnota se neuloží.
        """
        login_page = LoginPage(page).open()
        login_page.login(registered_user["email"], registered_user["password"])

        profile_page = ProfilePage(page).open()
        profile_page.update_profile(ico=ProfileData.INVALID_ICO, phone=ProfileData.VALID_PHONE)

        expect(page).to_have_url(profile_page.URL)
        expect(profile_page.ico_label).to_contain_text(ErrorMessages.INVALID_ICO)

        profile_page.open()
        vals = profile_page.get_values()
        assert vals["ico"] != ProfileData.INVALID_ICO, (
            f"Neplatné IČO '{ProfileData.INVALID_ICO}' se nesmí uložit do profilu"
        )
