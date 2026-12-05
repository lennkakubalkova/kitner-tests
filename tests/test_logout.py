import pytest
from playwright.sync_api import expect
from pages import LoginPage, CoursesPage, ProfilePage, HomePage
from data.test_data import LogoutData


class TestLogout:
    """Test suite for user logout scenarios according to AGENTS.md rules."""

    def test_user_logout_success(self, page, lector_credentials):
        """
        LGT-01: Successful user logout.
        Steps:
        1. Open login page and sign in with valid credentials.
        2. Verify that user is authenticated (logout button visible).
        3. Perform logout using Page Object method perform_logout().
        4. Assert that user is logged out (login button visible, logout button gone, lector actions gone).
        """
        login_page = LoginPage(page).open()
        login_page.login(lector_credentials["email"], lector_credentials["password"])

        courses_page = CoursesPage(page)
        expect(courses_page.nav_logout).to_be_visible()

        # Akce odhlášení zapouzdřená v Page Objectu
        courses_page.perform_logout()

        # Aserce stavu po odhlášení
        expect(courses_page.nav_login).to_be_visible()
        expect(courses_page.nav_logout).not_to_be_visible()
        expect(courses_page.add_course_button).not_to_be_visible()

    def test_lector_logout_hides_all_private_controls_and_invalidates_session(self, page, lector_credentials):
        """
        LGT-02 (US-04): Odhlášení lektora skryje všechny privátní funkce a ukončí uživatelskou relaci.
        Kroky:
        1. Přihlas se jako lektor a ověř přítomnost privátních položek menu i lektorských tlačítek.
        2. Klikni na 'Odhlásit se' pomocí perform_logout().
        3. Ověř, že zmizely všechny privátní odkazy menu (Můj Profil, Moje kurzy, Domů, Odhlásit se) i lektorská tlačítka (Přidat kurz, Přidat iteraci).
        4. Proved reload stránky a pokus se otevřít chráněné stránky /profile a /home.
        Očekávaný výsledek:
        Všechny privátní funkce a odkazy jsou skryté, relace zůstává ukončená i po reloadu a chráněné stránky /profile a /home jsou nedostupné.
        """
        login_page = LoginPage(page).open()
        login_page.login(lector_credentials["email"], lector_credentials["password"])

        courses_page = CoursesPage(page)
        expect(courses_page.nav_logout).to_be_visible()
        expect(courses_page.nav_profile).to_be_visible()
        expect(courses_page.nav_my_courses).to_be_visible()
        expect(courses_page.nav_home).to_be_visible()
        expect(courses_page.add_course_button).to_be_visible()
        assert courses_page.add_iteration_buttons.count() > 0, "Předpoklad: lektor vidí tlačítka Přidat iteraci"

        courses_page.perform_logout()

        expect(courses_page.nav_login).to_be_visible()
        expect(courses_page.nav_logout).not_to_be_visible()
        expect(courses_page.nav_profile).not_to_be_visible()
        expect(courses_page.nav_my_courses).not_to_be_visible()
        expect(courses_page.nav_home).not_to_be_visible()
        expect(courses_page.add_course_button).not_to_be_visible()
        expect(courses_page.add_iteration_buttons).to_have_count(0)

        # Ověření ukončení relace po reloadu a pokusu o přístup na chráněné stránky
        courses_page.reload_page()
        expect(courses_page.nav_login).to_be_visible()
        expect(courses_page.nav_logout).not_to_be_visible()

        profile_page = ProfilePage(page).open()
        expect(profile_page.form).not_to_be_visible()
        expect(profile_page.nav_login).to_be_visible()

        home_page = HomePage(page).open()
        expect(home_page.home_section).not_to_be_visible()
        expect(home_page.nav_login).to_be_visible()

    def test_student_logout_from_profile_clears_session(self, page, registered_user):
        """
        LGT-03 (US-04): Odhlášení běžného studenta ze stránky profilu ukončí relaci a skryje privátní položky.
        Kroky:
        1. Přihlas se jako běžný student a otevři stránku profilu (/profile).
        2. Ověř viditelnost formuláře profilu a privátních položek menu.
        3. Proved odhlášení ze stránky /profile a ověř skrytí všech privátních odkazů menu.
        4. Pokus se znovu otevřít /profile a ověř, že formulář není přístupný.
        Očekávaný výsledek:
        Student se bezpečně odhlásí z /profile, privátní odkazy zmizí a opětovné otevření /profile nezobrazí formulář profilu.
        """
        login_page = LoginPage(page).open()
        login_page.login(registered_user["email"], registered_user["password"])

        profile_page = ProfilePage(page).open()
        expect(profile_page.form).to_be_visible()
        expect(profile_page.nav_logout).to_be_visible()

        profile_page.perform_logout()

        expect(profile_page.nav_login).to_be_visible()
        expect(profile_page.nav_logout).not_to_be_visible()
        expect(profile_page.nav_profile).not_to_be_visible()
        expect(profile_page.nav_my_courses).not_to_be_visible()
        expect(profile_page.nav_home).not_to_be_visible()

        profile_page.open()
        expect(profile_page.form).not_to_be_visible()
        expect(profile_page.nav_login).to_be_visible()


