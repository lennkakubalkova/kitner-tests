from playwright.sync_api import Page, expect
from pages import LoginPage, RegisterPage, CoursesPage, CourseDetailPage, MyCoursesPage
from data.test_data import MyCoursesData, ProfileData, CourseEnrollmentData
from utils.helpers import generate_user_data


class TestMyCourses:
    """
    Test suite for Modul 3 / US-13: Zobrazení přihlášených kurzů (Moje kurzy).
    Zdrojem pravdy je zadání (docs/testcases/TC_US13_moje_kurzy.md), nikoli aktuální chování aplikace.
    """

    def test_guest_cannot_see_my_courses_nav_link(self, page: Page):
        """
        TC-01 (US-13): Odkaz Moje kurzy není dostupný pro nepřihlášeného návštěvníka.
        Kroky:
        1. Otevři stránku katalogu kurzů (/courses) jako nepřihlášený návštěvník.
        2. Zkontroluj položky horního navigačního menu.
        Očekávaný výsledek:
        V navigační liště se nezobrazuje odkaz 'Moje kurzy' ani privátní položky ('Odhlásit se', 'Můj Profil'); viditelné jsou pouze veřejné položky ('Kurzy', 'Přihlásit se').
        """
        courses_page = CoursesPage(page).open()
        expect(courses_page.nav_my_courses).not_to_be_visible()
        expect(courses_page.nav_logout).not_to_be_visible()
        expect(courses_page.nav_profile).not_to_be_visible()
        expect(courses_page.nav_courses).to_be_visible()
        expect(courses_page.nav_login).to_be_visible()

    def test_registered_user_can_open_my_courses_from_menu(self, page: Page, registered_user):
        """
        TC-02 (US-13): Přihlášený student může otevřít sekci Moje kurzy z hlavního menu.
        Kroky:
        1. Přihlas se jako registrovaný student.
        2. Ověř viditelnost odkazu 'Moje kurzy' v horní navigaci a klikni na něj.
        3. Zkontroluj cílovou URL a načtení obsahu stránky 'Mé zapsané kurzy'.
        Očekávaný výsledek:
        Odkaz 'Moje kurzy' je viditelný, prohlížeč přesměruje na /my-courses a zobrazí se kontejner, sekce kurzů i nadpis 'Mé zapsané kurzy'.
        """
        login_page = LoginPage(page).open()
        login_page.login(registered_user["email"], registered_user["password"])

        my_courses_page = MyCoursesPage(page)
        expect(my_courses_page.nav_logout).to_be_visible()
        expect(my_courses_page.nav_my_courses).to_be_visible()
        my_courses_page.navigate_from_menu()

        expect(page).to_have_url(my_courses_page.URL)
        expect(my_courses_page.page_container).to_be_visible()
        expect(my_courses_page.courses_section).to_be_visible()
        expect(my_courses_page.courses_title).to_have_text(MyCoursesData.EXPECTED_TITLE)

    def test_enrolled_course_visible_in_my_courses(self, page: Page):
        """
        TC-03 (US-13): Ověření zobrazení zapsaného termínu v přehledu Moje kurzy po registraci.
        Kroky:
        1. Zaregistruj nového studenta (čistý účet bez předchozích zápisů) a ověř prázdný přehled /my-courses.
        2. Otevři detail kurzu (/courses/1) a u volného termínu klikni na 'Nezávazná registrace'.
        3. Vyplň platný telefon a IČO a odešli přihlášku na termín.
        4. Přejdi v menu do sekce 'Moje kurzy' a ověř zobrazení zapsaného kurzu i detailů jeho termínu.
        Očekávaný výsledek:
        Po úspěšné registraci (HTTP 200) se na stránce /my-courses zobrazí konkrétní zapsaný kurz s přesným názvem, cenou a údaji termínu (První lekce, Poslední lekce, Kdy, Kde).
        """
        # Čistý účet zajišťuje, že zobrazení kurzu v 'Moje kurzy' je skutečným výsledkem tohoto zápisu
        fresh_user = generate_user_data(name_prefix="Student MyCourses")
        register_page = RegisterPage(page).open()
        register_page.register(
            name=fresh_user["name"],
            email=fresh_user["email"],
            password=fresh_user["password"],
            password_confirmation=fresh_user["password_confirmation"],
        )
        expect(register_page.nav_logout).to_be_visible()

        course_id = CourseEnrollmentData.TARGET_COURSE_ID
        my_courses_page = MyCoursesPage(page).open()
        expect(my_courses_page.get_course_card(course_id)).to_have_count(0)

        # Přihlášení na volný termín kurzu
        detail_page = CourseDetailPage(page, course_id=course_id).open()
        course_name = detail_page.course_name.inner_text().strip()
        course_price = detail_page.course_price.inner_text().strip()
        detail_page.open_enrollment_for_available_term()

        page.on("dialog", lambda dialog: dialog.accept())

        with page.expect_response(
            lambda r: "enroll" in r.url and r.request.method == "POST",
            timeout=10000,
        ) as resp_info:
            detail_page.submit_enrollment(
                phone=ProfileData.VALID_PHONE,
                ico=ProfileData.VALID_ICO,
            )

        response = resp_info.value
        assert response.status == 200, f"Očekáván HTTP status 200 OK při zápisu, získáno: {response.status}"
        assert CourseEnrollmentData.SUCCESS_API_MESSAGE in response.text()

        # Přechod do Moje kurzy z hlavního menu a kontrola zapsaného kurzu i detailů termínu
        my_courses_page.navigate_from_menu()

        expect(page).to_have_url(my_courses_page.URL)
        expect(my_courses_page.page_container).to_be_visible()
        expect(my_courses_page.courses_section).to_be_visible()
        expect(my_courses_page.courses_title).to_have_text(MyCoursesData.EXPECTED_TITLE)

        enrolled_card = my_courses_page.get_course_card(course_id)
        expect(enrolled_card).to_be_visible()
        expect(my_courses_page.get_course_name_by_id(course_id)).to_have_text(course_name)
        expect(my_courses_page.get_course_price_by_id(course_id)).to_have_text(course_price)
        expect(enrolled_card).to_contain_text("První lekce:")
        expect(enrolled_card).to_contain_text("Poslední lekce:")
        expect(enrolled_card).to_contain_text("Kdy:")
        expect(enrolled_card).to_contain_text("Kde:")
