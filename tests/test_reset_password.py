from playwright.sync_api import Page, expect
from pages import ResetPasswordPage
from data.test_data import ResetPasswordData, ErrorMessages


class TestResetPassword:
    """
    Test suite for Modul 1 / US-06: Nastavení nového hesla pomocí tokenu (/password-reset/:token).
    Zdrojem pravdy je zadání (docs/testcases/TC_US06_reset_hesla.md), nikoli aktuální chování aplikace.
    """

    def test_reset_password_form_displays_required_fields(self, page: Page):
        """
        TC-01 (US-06): Zobrazení formuláře pro nastavení nového hesla.
        Kroky:
        1. Jako nepřihlášený uživatel otevři stránku /password-reset/{token}?email={email}.
        2. Ověř viditelnost sekce formuláře, nadpisu, polí pro heslo a potvrzení hesla i tlačítka odeslání.
        Očekávaný výsledek:
        Formulář pro reset hesla je zobrazen včetně nadpisu 'Zadejte své nové heslo', polí pro nové heslo, potvrzení hesla a odesílacího tlačítka.
        """
        reset_page = ResetPasswordPage(page).open(
            token=ResetPasswordData.SAMPLE_TOKEN,
            email=ResetPasswordData.SAMPLE_EMAIL,
        )

        expect(reset_page.section).to_be_visible()
        expect(reset_page.heading).to_be_visible()
        expect(reset_page.heading).to_contain_text(ResetPasswordData.EXPECTED_HEADING)
        expect(reset_page.form).to_be_visible()
        expect(reset_page.password_input).to_be_visible()
        expect(reset_page.password_again_input).to_be_visible()
        expect(reset_page.submit_button).to_be_visible()

    def test_reset_password_empty_form_validation(self, page: Page):
        """
        TC-02 (US-06): Validace prázdného formuláře pro reset hesla.
        Kroky:
        1. Otevři stránku /password-reset/{token}?email={email}.
        2. Ponech obě pole hesla prázdná a klikni na 'Změnit heslo'.
        3. Ověř návratový HTTP status 422 a zobrazení validační chyby v UI.
        Očekávaný výsledek:
        Backend vrátí HTTP 422, v UI se zobrazí chyba 'The password field is required.' a potvrzení úspěchu se nezobrazí.
        """
        reset_page = ResetPasswordPage(page).open(
            token=ResetPasswordData.SAMPLE_TOKEN,
            email=ResetPasswordData.SAMPLE_EMAIL,
        )

        with page.expect_response(
            lambda r: "/reset-password" in r.url and r.request.method == "POST",
            timeout=10000,
        ) as resp_info:
            reset_page.submit_new_password(password="", password_confirmation="")

        assert resp_info.value.status == 422, (
            f"Při prázdném formuláři resetu hesla očekáván HTTP 422, získáno: {resp_info.value.status}"
        )
        expect(reset_page.password_errors).to_be_visible()
        expect(reset_page.password_errors).to_have_text(ErrorMessages.REQUIRED_PASSWORD)
        expect(reset_page.status_div).not_to_be_visible()

    def test_reset_password_mismatch_validation(self, page: Page):
        """
        TC-03 (US-06): Odmítnutí resetu při neshodě nového hesla a potvrzení hesla.
        Kroky:
        1. Otevři stránku /password-reset/{token}?email={email}.
        2. Vyplň odlišné hodnoty do pole Heslo a Potvrzení hesla a formulář odešli.
        3. Ověř HTTP 422 a zobrazení validační hlášky o neshodě hesel.
        Očekávaný výsledek:
        Požadavek je zamítnut (HTTP 422), v UI se zobrazí 'The password field confirmation does not match.' a status úspěchu se nezobrazí.
        """
        reset_page = ResetPasswordPage(page).open(
            token=ResetPasswordData.SAMPLE_TOKEN,
            email=ResetPasswordData.SAMPLE_EMAIL,
        )

        with page.expect_response(
            lambda r: "/reset-password" in r.url and r.request.method == "POST",
            timeout=10000,
        ) as resp_info:
            reset_page.submit_new_password(
                password=ResetPasswordData.NEW_PASSWORD,
                password_confirmation=ResetPasswordData.MISMATCHED_PASSWORD,
            )

        assert resp_info.value.status == 422, (
            f"Při neshodě hesel očekáván HTTP 422, získáno: {resp_info.value.status}"
        )
        expect(reset_page.password_errors).to_be_visible()
        expect(reset_page.password_errors).to_have_text(ErrorMessages.PASSWORD_CONFIRMATION_MISMATCH)
        expect(reset_page.status_div).not_to_be_visible()

    def test_reset_password_invalid_token_shows_error_in_ui(self, page: Page):
        """
        TC-04 (US-06): Odmítnutí resetu s neplatným tokenem a zobrazení chyby v UI.
        Kroky:
        1. Otevři stránku /password-reset/{neplatny_token}?email={email}.
        2. Vyplň shodné nové heslo a potvrzení hesla a klikni na 'Změnit heslo'.
        3. Ověř odmítnutí na backendu (HTTP 422) a zobrazení chybové zprávy o neplatném tokenu v UI.
        Očekávaný výsledek:
        POST /reset-password vrátí HTTP 422 s chybou neplatného tokenu, uživateli se chyba zobrazí v UI a status úspěchu se nezobrazí.
        """
        reset_page = ResetPasswordPage(page).open(
            token=ResetPasswordData.SAMPLE_TOKEN,
            email=ResetPasswordData.SAMPLE_EMAIL,
        )

        with page.expect_response(
            lambda r: "/reset-password" in r.url and r.request.method == "POST",
            timeout=10000,
        ) as resp_info:
            reset_page.submit_new_password(
                password=ResetPasswordData.NEW_PASSWORD,
                password_confirmation=ResetPasswordData.NEW_PASSWORD,
            )

        response = resp_info.value
        assert response.status == 422, (
            f"Při neplatném resetovacím tokenu očekáván HTTP 422, získáno: {response.status}"
        )
        assert ResetPasswordData.INVALID_TOKEN_ERROR in response.text(), (
            f"Odpověď serveru musí indikovat neplatný token, získáno: {response.text()}"
        )
        expect(reset_page.status_div).not_to_be_visible()
        expect(reset_page.token_error).to_be_visible()
        expect(reset_page.token_error).to_contain_text(ResetPasswordData.INVALID_TOKEN_ERROR)
