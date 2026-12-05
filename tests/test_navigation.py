import pytest
from playwright.sync_api import expect
from pages import LoginPage, CoursesPage, HomePage
from config.config import Config


class TestNavigation:
    """
    Test suite for verifying navigation links according to kitner-locators skill and AGENTS.md.
    Strictly uses data-test/data-testid attributes and Page Object encapsulation.
    """

    def test_navigate_to_home_page_via_navbar(self, page, lector_credentials):
        """
        NAV-01: Verify navigation to /home via navbar Home link.
        Steps:
        1. Log in with valid credentials to make navbar links available.
        2. Verify that 'nav_home' link (using data-test="home_link") is visible.
        3. Click 'nav_home' via Page Object method click_home_navigation().
        4. Assert that page redirects to /home.
        """
        login_page = LoginPage(page).open()
        login_page.login(lector_credentials["email"], lector_credentials["password"])

        courses_page = CoursesPage(page)
        expect(courses_page.nav_home).to_be_visible()

        # Interakce přes metodu Page Objectu
        courses_page.click_home_navigation()

        # Aserce bez přímých selektorů
        expect(page).to_have_url(f"{Config.BASE_URL}/home")

    def test_navbar_items_for_guest_and_public_links(self, page):
        """
        NAV-02 (US-19): Kompletní kontrola horního menu pro anonymního návštěvníka a funkčnost veřejných odkazů.
        Kroky:
        1. Otevři /courses jako nepřihlášený návštěvník.
        2. Ověř viditelnost veřejných položek menu (navigation, nav_brand, nav_courses, nav_login) a skrytí privátních (nav_home, nav_profile, nav_my_courses, nav_logout).
        3. Klikni na 'Přihlásit se' a ověř přesměrování na /login; následně klikni na 'Kurzy' a ověř návrat na /courses.
        Očekávaný výsledek:
        Návštěvník vidí výhradně veřejné položky horního menu a odkazy 'Přihlásit se' i 'Kurzy' spolehlivě navigují na cílové URL.
        """
        courses_page = CoursesPage(page).open()

        expect(courses_page.navigation).to_be_visible()
        expect(courses_page.nav_brand).to_be_visible()
        expect(courses_page.nav_courses).to_be_visible()
        expect(courses_page.nav_login).to_be_visible()

        expect(courses_page.nav_home).not_to_be_visible()
        expect(courses_page.nav_profile).not_to_be_visible()
        expect(courses_page.nav_my_courses).not_to_be_visible()
        expect(courses_page.nav_logout).not_to_be_visible()

        courses_page.click_login_navigation()
        expect(page).to_have_url(f"{Config.BASE_URL}/login")

        courses_page.click_courses_navigation()
        expect(page).to_have_url(f"{Config.BASE_URL}/courses")

    def test_navbar_items_for_student(self, page, registered_user):
        """
        NAV-03 (US-19): Kompletní kontrola horního menu pro přihlášeného studenta a proklik na Kurzy z /home.
        Kroky:
        1. Přihlas se jako běžný student.
        2. Ověř viditelnost všech položek horního menu pro studenta (nav_brand, nav_courses, nav_home, nav_my_courses, nav_profile, nav_logout) a skrytí nav_login.
        3. Přejdi přes 'Domů' na /home a zpět přes 'Kurzy' na /courses.
        Očekávaný výsledek:
        Student vidí všechny přihlášené položky menu, nevidí 'Přihlásit se' ani lektorské akce a navigace mezi /home a /courses funguje.
        """
        login_page = LoginPage(page).open()
        login_page.login(registered_user["email"], registered_user["password"])

        courses_page = CoursesPage(page)
        expect(courses_page.navigation).to_be_visible()
        expect(courses_page.nav_brand).to_be_visible()
        expect(courses_page.nav_courses).to_be_visible()
        expect(courses_page.nav_home).to_be_visible()
        expect(courses_page.nav_my_courses).to_be_visible()
        expect(courses_page.nav_profile).to_be_visible()
        expect(courses_page.nav_logout).to_be_visible()
        expect(courses_page.nav_login).not_to_be_visible()
        expect(courses_page.add_course_button).not_to_be_visible()

        courses_page.click_home_navigation()
        home_page = HomePage(page)
        expect(home_page.home_section).to_be_visible()

        home_page.click_courses_navigation()
        expect(page).to_have_url(f"{Config.BASE_URL}/courses")

    def test_navbar_items_for_lector(self, page, lector_credentials):
        """
        NAV-04 (US-19): Kompletní kontrola horního menu a rolových akcí pro přihlášeného lektora.
        Kroky:
        1. Přihlas se jako lektor.
        2. Ověř viditelnost kompletní sady položek horního menu (nav_brand, nav_courses, nav_home, nav_my_courses, nav_profile, nav_logout) a skrytí nav_login.
        3. Ověř přítomnost lektorských akcí (Přidat kurz, Přidat iteraci) v katalogu kurzů.
        Očekávaný výsledek:
        Lektor vidí kompletní přihlášenou navigaci bez tlačítka 'Přihlásit se' a zároveň lektorské ovládací prvky.
        """
        login_page = LoginPage(page).open()
        login_page.login(lector_credentials["email"], lector_credentials["password"])

        courses_page = CoursesPage(page)
        expect(courses_page.navigation).to_be_visible()
        expect(courses_page.nav_brand).to_be_visible()
        expect(courses_page.nav_courses).to_be_visible()
        expect(courses_page.nav_home).to_be_visible()
        expect(courses_page.nav_my_courses).to_be_visible()
        expect(courses_page.nav_profile).to_be_visible()
        expect(courses_page.nav_logout).to_be_visible()
        expect(courses_page.nav_login).not_to_be_visible()

        expect(courses_page.add_course_button).to_be_visible()
        assert courses_page.add_iteration_buttons.count() > 0, "Lektor musí vidět tlačítka Přidat iteraci"
