import re
from playwright.sync_api import Page, expect
from pages import LoginPage, CourseDetailPage, MyCoursesPage
from data.test_data import ProfileData, ErrorMessages, CourseEnrollmentData


class TestCourseEnrollment:
    """
    Test suite for Modul 4 / US04 (US-12): Zápis studenta na vypsaný termín kurzu.
    Zdrojem pravdy je zadání (docs/testcases/TC_US04_zapis_na_kurz.md), nikoli aktuální chování aplikace.
    """

    def test_enrollment_success_with_valid_phone_and_ico(self, page: Page, registered_user):
        """
        TC-01 (US04 / US-12): Úspěšné přihlášení na volný termín s platným telefonem a IČO.
        Kroky:
        1. Přihlas se jako student a otevři detail kurzu (/courses/1).
        2. U volného termínu klikni na 'Nezávazná registrace'.
        3. Vyplň platný 9místný telefon a platné IČO a odešli přihlášku.
        4. Ověř potvrzení zápisu, přesměrování a zobrazení zapsaného kurzu v sekci 'Moje kurzy'.
        Očekávaný výsledek:
        Formulář se odešle (HTTP 200 'Successfully enrolled'), zobrazí se potvrzovací hláška a zapsaný kurz je viditelný na stránce /my-courses.
        """
        login_page = LoginPage(page).open()
        login_page.login(registered_user["email"], registered_user["password"])

        course_id = CourseEnrollmentData.TARGET_COURSE_ID
        detail_page = CourseDetailPage(page, course_id=course_id).open()
        course_name = detail_page.course_name.inner_text().strip()
        detail_page.open_enrollment_for_available_term()

        dialog_messages: list[str] = []

        def _handle_dialog(dialog):
            dialog_messages.append(dialog.message)
            dialog.accept()

        page.on("dialog", _handle_dialog)

        with page.expect_response(
            lambda r: "enroll" in r.url and r.request.method == "POST",
            timeout=10000,
        ) as resp_info:
            detail_page.submit_enrollment(
                phone=ProfileData.VALID_PHONE,
                ico=ProfileData.VALID_ICO,
            )

        response = resp_info.value
        assert response.status == 200, f"Očekáván HTTP status 200 OK, získáno: {response.status}"
        assert CourseEnrollmentData.SUCCESS_API_MESSAGE in response.text(), (
            f"Očekáváno potvrzení '{CourseEnrollmentData.SUCCESS_API_MESSAGE}', získáno: {response.text()}"
        )
        assert any(
            CourseEnrollmentData.SUCCESS_ALERT_TEXT in msg.lower() for msg in dialog_messages
        ), f"Očekávána potvrzovací hláška '{CourseEnrollmentData.SUCCESS_ALERT_TEXT}', zachyceno: {dialog_messages}"

        my_courses_page = MyCoursesPage(page)
        expect(page).to_have_url(my_courses_page.URL)
        expect(my_courses_page.get_course_card(course_id)).to_be_visible()
        expect(my_courses_page.get_course_name_by_id(course_id)).to_have_text(course_name)

    def test_enrollment_rejected_invalid_phone_format(self, page: Page, registered_user):
        """
        TC-02 (US04 / US-12): Odmítnutí registrace s neplatným formátem telefonního čísla.
        Kroky:
        1. Přihlas se jako student a otevři formulář pro zápis na volný termín.
        2. Vyplň neplatný formát telefonu ('123abc') a platné IČO.
        3. Odešli formulář a ověř zamítnutí odeslání i zobrazení validační chyby.
        Očekávaný výsledek:
        Formulář neodešle POST požadavek na zápis, pod polem telefonu se zobrazí validační chyba a uživatel zůstává na formuláři.
        """
        login_page = LoginPage(page).open()
        login_page.login(registered_user["email"], registered_user["password"])

        detail_page = CourseDetailPage(page, course_id=CourseEnrollmentData.TARGET_COURSE_ID).open()
        detail_page.open_enrollment_for_available_term()

        enroll_requests: list[str] = []
        page.on(
            "request",
            lambda req: enroll_requests.append(req.url)
            if "enroll" in req.url and req.method == "POST"
            else None,
        )

        detail_page.submit_enrollment(
            phone=CourseEnrollmentData.INVALID_PHONE,
            ico=ProfileData.VALID_ICO,
        )

        assert len(enroll_requests) == 0, (
            f"Při neplatném telefonu nesmí být odeslán POST požadavek na zápis, zachyceno: {enroll_requests}"
        )
        expect(page).to_have_url(re.compile(r"/courses/\d+/register"))
        expect(detail_page.phone_error).to_be_visible()
        expect(detail_page.phone_error).to_contain_text(ErrorMessages.INVALID_PHONE)
        expect(detail_page.registration_form).to_be_visible()

    def test_enrollment_empty_phone_validation(self, page: Page, registered_user):
        """
        TC-03 (US04 / US-12): Validace prázdného pole telefonu při odeslání přihlášky.
        Kroky:
        1. Přihlas se jako student a otevři formulář pro zápis na volný termín.
        2. Pole Telefon ponech prázdné, vyplň platné IČO a odešli formulář.
        3. Ověř zamítnutí požadavku a zobrazení validační chyby pro telefon.
        Očekávaný výsledek:
        Žádost o registraci je zamítnuta bez odeslání POST požadavku, zobrazí se validační hláška pro telefon a uživatel zůstává na formuláři.
        """
        login_page = LoginPage(page).open()
        login_page.login(registered_user["email"], registered_user["password"])

        detail_page = CourseDetailPage(page, course_id=CourseEnrollmentData.TARGET_COURSE_ID).open()
        detail_page.open_enrollment_for_available_term()

        enroll_requests: list[str] = []
        page.on(
            "request",
            lambda req: enroll_requests.append(req.url)
            if "enroll" in req.url and req.method == "POST"
            else None,
        )

        detail_page.submit_enrollment(
            phone=CourseEnrollmentData.EMPTY_PHONE,
            ico=ProfileData.VALID_ICO,
        )

        assert len(enroll_requests) == 0, (
            f"Při prázdném telefonu nesmí být odeslán POST požadavek na zápis, zachyceno: {enroll_requests}"
        )
        expect(page).to_have_url(re.compile(r"/courses/\d+/register"))
        expect(detail_page.phone_error).to_be_visible()
        expect(detail_page.phone_error).to_contain_text(ErrorMessages.INVALID_PHONE)
        expect(detail_page.registration_form).to_be_visible()

    def test_enrollment_full_capacity_disabled(self, page: Page, registered_user):
        """
        TC-04 (US04 / US-12): Znemožnění registrace na plně obsazený termín kurzu.
        Kroky:
        1. Přihlas se jako student a otevři detail kurzu (/courses/1).
        2. Vyhledej termín s plně obsazenou kapacitou (obsazeno >= kapacita).
        3. Ověř, že u tohoto plně obsazeného termínu není dostupné tlačítko 'Nezávazná registrace'.
        4. Pokus se otevřít registrační formulář pro tento plně obsazený termín přímo přes URL /courses/{id}/register.
        Očekávaný výsledek:
        U plně obsazeného termínu se tlačítko 'Nezávazná registrace' nezobrazuje (příp. je disabled) a uživatel nemá možnost otevřít registrační formulář ani odeslat přihlášku.
        """
        login_page = LoginPage(page).open()
        login_page.login(registered_user["email"], registered_user["password"])

        detail_page = CourseDetailPage(page, course_id=CourseEnrollmentData.TARGET_COURSE_ID).open()
        expect(detail_page.iterations_heading).to_be_visible()

        full_iteration_ids = detail_page.get_full_capacity_iteration_ids()
        available_iteration_ids = detail_page.get_available_capacity_iteration_ids()
        assert len(full_iteration_ids) > 0, (
            "Předpoklad TC-04 není splněn: kurz musí obsahovat alespoň jeden plně obsazený termín"
        )
        assert len(available_iteration_ids) > 0, (
            "Pro kontrolní srovnání musí kurz obsahovat alespoň jeden volný termín"
        )

        # Kontrolní důkaz, že přihlášený student vidí tlačítko registrace u volného termínu
        expect(detail_page.get_iteration_registration_button(available_iteration_ids[0])).to_be_visible()

        # Hlavní kontrola 1: u plně obsazeného termínu nesmí být tlačítko 'Nezávazná registrace'
        full_id = full_iteration_ids[0]
        expect(detail_page.get_iteration_card(full_id)).to_be_visible()
        expect(detail_page.get_iteration_registration_button(full_id)).to_have_count(0)

        # Hlavní kontrola 2 (TC-04 očekávaný výsledek 2): uživatel nesmí mít možnost otevřít formulář ani pro přímou URL obsazeného termínu
        detail_page.open_enrollment_url_directly(full_id)
        expect(detail_page.registration_form).not_to_be_visible()

    def test_enrollment_rejected_invalid_ico_format(self, page: Page, registered_user):
        """
        TC-05 (US04 / US-12): Odmítnutí registrace na termín s neplatným IČO.
        Kroky:
        1. Přihlas se jako student a otevři formulář pro zápis na volný termín kurzu.
        2. Vyplň platný 9místný telefon a neplatné IČO (ProfileData.INVALID_ICO).
        3. Odešli přihlášku a ověř, že požadavek na zápis není odeslán a zobrazí se validační chyba IČO.
        Očekávaný výsledek:
        Formulář neodešle POST požadavek na zápis, uživatel zůstává na /courses/{id}/register a pod polem IČO se zobrazí chyba ico_error.
        """
        login_page = LoginPage(page).open()
        login_page.login(registered_user["email"], registered_user["password"])

        detail_page = CourseDetailPage(page, course_id=CourseEnrollmentData.TARGET_COURSE_ID).open()
        detail_page.open_enrollment_for_available_term()

        enroll_requests: list[str] = []
        page.on(
            "request",
            lambda req: enroll_requests.append(req.url)
            if "enroll" in req.url and req.method == "POST"
            else None,
        )

        detail_page.submit_enrollment(
            phone=ProfileData.VALID_PHONE,
            ico=ProfileData.INVALID_ICO,
        )

        assert len(enroll_requests) == 0, (
            f"Při neplatném IČO nesmí být odeslán POST požadavek na zápis, zachyceno: {enroll_requests}"
        )
        expect(page).to_have_url(re.compile(r"/courses/\d+/register"))
        expect(detail_page.ico_error).to_be_visible()
        expect(detail_page.registration_form).to_be_visible()

    def test_guest_cannot_open_enrollment_form_directly(self, page: Page):
        """
        TC-06 (US04 / US-12): Nepřihlášený návštěvník nemá přístup k registračnímu formuláři termínu ani přes přímou URL.
        Kroky:
        1. Jako nepřihlášený návštěvník otevři detail kurzu (/courses/1) a zjisti ID volného termínu.
        2. Ověř, že v UI není zobrazeno žádné tlačítko 'Nezávazná registrace'.
        3. Otevři přímo URL /courses/{available_id}/register.
        Očekávaný výsledek:
        Nepřihlášený návštěvník nevidí tlačítko zápisu a ani přes přímou URL se mu nezobrazí formulář registration_form.
        """
        detail_page = CourseDetailPage(page, course_id=CourseEnrollmentData.TARGET_COURSE_ID).open()
        available_ids = detail_page.get_available_capacity_iteration_ids()
        assert len(available_ids) > 0, "Předpoklad: kurz musí obsahovat alespoň jeden volný termín"
        expect(detail_page.registration_buttons).to_have_count(0)

        detail_page.open_enrollment_url_directly(available_ids[0])
        expect(detail_page.registration_form).not_to_be_visible()
        expect(detail_page.nav_login).to_be_visible()
