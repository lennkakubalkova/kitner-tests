from playwright.sync_api import Page, expect
from pages import RegisterPage, LoginPage, CoursesPage, HomePage
from data.test_data import HomeWelcomeData
from utils.helpers import generate_user_data


class TestHomeWelcome:
    """
    Test suite for Modul 5 / US-17: Personalizované uvítání nového uživatele na /home.
    Zdrojem pravdy je zadání (docs/testcases/TC_US17_uvitani_uzivatele.md), nikoli aktuální chování aplikace.
    """

    def test_new_user_sees_personalized_welcome_after_registration(self, page: Page):
        """
        TC-01 (US-17): Personalizované uvítání se jménem po založení nového účtu.
        Kroky:
        1. Otevři registrační stránku (/register) a založ nový účet s unikátním jménem a e-mailem.
        2. Vyčkej na automatické přesměrování na /home.
        3. Ověř viditelnost sekce home_section a zobrazení přesného personalizovaného uvítání se jménem uživatele.
        Očekávaný výsledek:
        Uživatel je přesměrován na /home, sekce home_section je viditelná a obsahuje text 'Vítej uživateli <Jméno>!'.
        """
        user_data = generate_user_data(name_prefix="Welcome Student")
        register_page = RegisterPage(page).open()
        register_page.register(
            name=user_data["name"],
            email=user_data["email"],
            password=user_data["password"],
            password_confirmation=user_data["password_confirmation"],
        )

        home_page = HomePage(page)
        expect(page).to_have_url(home_page.URL)
        expect(home_page.nav_logout).to_be_visible()
        expect(home_page.home_section).to_be_visible()
        expect(home_page.home_section).to_have_text(
            f"{HomeWelcomeData.WELCOME_PREFIX} {user_data['name']}!"
        )

    def test_authenticated_user_returns_to_home_welcome_via_navigation(self, page: Page):
        """
        TC-02 (US-17): Návrat přihlášeného uživatele na uvítací stránku přes navigaci Domů.
        Kroky:
        1. Zaregistruj nového uživatele a přejdi do katalogu kurzů (/courses).
        2. V horní navigační liště klikni na odkaz 'Domů'.
        3. Ověř návrat na /home a zobrazení personalizovaného uvítání se jménem uživatele.
        Očekávaný výsledek:
        Navigace 'Domů' přesměruje zpět na /home a sekce home_section zobrazuje přesné uvítání 'Vítej uživateli <Jméno>!'.
        """
        user_data = generate_user_data(name_prefix="NavHome Student")
        register_page = RegisterPage(page).open()
        register_page.register(
            name=user_data["name"],
            email=user_data["email"],
            password=user_data["password"],
            password_confirmation=user_data["password_confirmation"],
        )

        courses_page = CoursesPage(page).open()
        courses_page.click_home_navigation()

        home_page = HomePage(page)
        expect(page).to_have_url(home_page.URL)
        expect(home_page.home_section).to_be_visible()
        expect(home_page.home_section).to_have_text(
            f"{HomeWelcomeData.WELCOME_PREFIX} {user_data['name']}!"
        )

    def test_guest_cannot_see_personalized_welcome_on_home(self, page: Page):
        """
        TC-03 (US-17): Nepřihlášený návštěvník nevidí uvítací sekci na stránce /home.
        Kroky:
        1. Jako nepřihlášený návštěvník otevři přímo URL /home.
        2. Ověř, že sekce home_section není zobrazena a v navigaci zůstává stav nepřihlášeného uživatele.
        Očekávaný výsledek:
        Personalizovaná uvítací sekce home_section není viditelná, v navigaci zůstává odkaz 'Přihlásit se' a zobrazuje se veřejný katalog kurzů.
        """
        home_page = HomePage(page).open()
        courses_page = CoursesPage(page)

        expect(home_page.home_section).not_to_be_visible()
        expect(home_page.nav_login).to_be_visible()
        expect(home_page.nav_logout).not_to_be_visible()
        expect(courses_page.courses_section).to_be_visible()

    def test_logged_in_user_sees_personalized_welcome_on_home(self, page: Page, registered_user):
        """
        TC-04 (US-17): Přihlášený existující uživatel vidí po přechodu na /home osobní uvítání se svým jménem.
        Kroky:
        1. Přihlas se existujícím studentským účtem přes /login.
        2. Přejdi v horní navigaci na 'Domů' (/home).
        3. Ověř viditelnost sekce home_section a přesný text 'Vítej uživateli <Jméno>!'.
        Očekávaný výsledek:
        Po standardním přihlášení zobrazí stránka /home personalizované uvítání se jménem přihlášeného uživatele.
        """
        login_page = LoginPage(page).open()
        login_page.login(registered_user["email"], registered_user["password"])

        courses_page = CoursesPage(page)
        courses_page.click_home_navigation()

        home_page = HomePage(page)
        expect(page).to_have_url(home_page.URL)
        expect(home_page.home_section).to_be_visible()
        expect(home_page.home_section).to_have_text(
            f"{HomeWelcomeData.WELCOME_PREFIX} {registered_user['name']}!"
        )
