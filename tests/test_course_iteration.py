from playwright.sync_api import Page, expect
from pages import LoginPage, CoursesPage, CourseDetailPage
from data.test_data import CourseIterationData


class TestCourseIteration:
    """
    Test suite for Modul 2 / US05 (US-15): Vypsání nového termínu (iterace) kurzu lektorem.
    Zdrojem pravdy je zadání (docs/testcases/TC_US05_tvorba_terminu.md), nikoli aktuální chování aplikace.
    """

    def test_lector_can_create_new_course_iteration(self, page: Page, lector_credentials):
        """
        TC-01 (US05 / US-15): Lektor úspěšně vytvoří a vypíše nový termín kurzu.
        Kroky:
        1. Přihlas se jako lektor a otevři přehled kurzů (/courses).
        2. U vybraného kurzu klikni na 'Přidat iteraci' a otevři formulář pro vypsání nového termínu.
        3. Vyplň datum od, datum do, den v týdnu, čas konání a místo konání a formulář odešli.
        4. Ověř úspěšné vytvoření (HTTP 201), zavření formuláře a zobrazení nového termínu se zadanými parametry v detailu kurzu.
        Očekávaný výsledek:
        Nový termín je vytvořen (HTTP 201), formulář se zavře a v sekci termínů daného kurzu je nový běh zobrazen s vyplněnými parametry (včetně dne, času a místa konání).
        """
        login_page = LoginPage(page).open()
        login_page.login(lector_credentials["email"], lector_credentials["password"])

        course_id = CourseIterationData.TARGET_COURSE_ID
        courses_page = CoursesPage(page).open()

        with page.expect_response(
            lambda r: f"/courses/{course_id}/iterations" in r.url and r.request.method == "POST",
            timeout=10000,
        ) as resp_info:
            courses_page.create_iteration(
                start_date=CourseIterationData.START_DATE,
                end_date=CourseIterationData.END_DATE,
                day_index=CourseIterationData.DAY_INDEX,
                time_str=CourseIterationData.TIME_STR,
                location=CourseIterationData.LOCATION,
                course_id=course_id,
            )

        response = resp_info.value
        assert response.status == 201, f"Očekáván HTTP status 201 Created, získáno: {response.status}"

        created = response.json()
        created_id = created["id"]
        assert created["time_from"].startswith(CourseIterationData.START_DATE), (
            f"Datum zahájení v odpovědi neodpovídá: {created}"
        )
        assert created["time_to"].startswith(CourseIterationData.END_DATE), (
            f"Datum ukončení v odpovědi neodpovídá: {created}"
        )
        assert created["day_of_week"] == CourseIterationData.DAY_NAME, (
            f"Den v týdnu v odpovědi neodpovídá: {created}"
        )
        assert created["time"] == CourseIterationData.TIME_STR, (
            f"Čas konání v odpovědi neodpovídá: {created}"
        )
        assert created["location"] == CourseIterationData.LOCATION, (
            f"Místo konání v odpovědi neodpovídá: {created}"
        )

        detail_page = CourseDetailPage(page, course_id=course_id)
        expect(courses_page.iteration_modal_container).not_to_be_visible()
        expect(page).to_have_url(detail_page.URL)

        # Ověření, že nový termín se po vytvoření reálně zobrazí v detailu kurzu se zadanými parametry
        new_iteration_card = detail_page.get_iteration_card(created_id)
        expect(new_iteration_card).to_be_visible()
        expect(new_iteration_card).to_contain_text(CourseIterationData.DAY_NAME)
        expect(new_iteration_card).to_contain_text(CourseIterationData.TIME_STR)
        expect(new_iteration_card).to_contain_text(CourseIterationData.LOCATION)

    def test_regular_student_cannot_create_iteration(self, page: Page, registered_user):
        """
        TC-02 (US05 / US-15): Běžný student nemá přístup k vypsání nového termínu kurzu.
        Kroky:
        1. Přihlas se jako běžný student a otevři katalog kurzů (/courses).
        2. Ověř, že v katalogu kurzů nejsou zobrazena žádná tlačítka 'Přidat iteraci'.
        3. Pokus se otevřít formulář pro tvorbu termínu přímo na URL /courses/1/create-iteration.
        Očekávaný výsledek:
        Tlačítko 'Přidat iteraci' není pro studenta viditelné a student nemá možnost otevřít formulář pro vypsání nového běhu kurzu ani přes přímou URL.
        """
        login_page = LoginPage(page).open()
        login_page.login(registered_user["email"], registered_user["password"])

        courses_page = CoursesPage(page).open()
        expect(courses_page.nav_logout).to_be_visible()
        expect(courses_page.add_iteration_buttons).to_have_count(0)

        # Kontrola přímého přístupu k formuláři tvorby termínu (TC-02 očekávaný výsledek 2)
        courses_page.open_create_iteration_page(CourseIterationData.TARGET_COURSE_ID)
        expect(courses_page.iteration_form).not_to_be_visible()

    def test_guest_cannot_create_iteration_directly(self, page: Page):
        """
        TC-03 (US05 / US-15): Anonymní návštěvník nemá přístup k vypsání termínu ani přes přímou URL.
        Kroky:
        1. Jako nepřihlášený návštěvník otevři katalog kurzů (/courses) a ověř absenci tlačítka 'Přidat iteraci'.
        2. Otevři přímo URL /courses/1/create-iteration.
        3. Ověř, že formulář pro vypsání termínu není viditelný a uživatel zůstává nepřihlášen.
        Očekávaný výsledek:
        Návštěvník nevidí tlačítko 'Přidat iteraci' a ani přes přímou URL se mu neotevře formulář tvorby termínu.
        """
        courses_page = CoursesPage(page).open()
        expect(courses_page.nav_login).to_be_visible()
        expect(courses_page.add_iteration_buttons).to_have_count(0)

        courses_page.open_create_iteration_page(CourseIterationData.TARGET_COURSE_ID)
        expect(courses_page.iteration_form).not_to_be_visible()
        expect(courses_page.nav_login).to_be_visible()
