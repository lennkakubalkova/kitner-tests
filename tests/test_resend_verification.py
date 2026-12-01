from playwright.sync_api import Page, expect
from pages import RegisterPage, ProfilePage, EmailVerificationPage
from data.test_data import EmailVerificationData
from utils.helpers import generate_user_data


class TestResendVerification:
    """
    Test suite for Modul 1 / US-08: Znovuzaslání verifikačního e-mailu.
    Zdrojem pravdy je zadání (docs/testcases/TC_US08_znovuzaslani_verifikace.md), nikoli aktuální chování aplikace.
    """

    def test_unverified_user_can_request_resend_verification_in_ui(self, page: Page):
        """
        TC-01 (US-08): Přihlášený neověřený uživatel může v UI požádat o znovuzaslání verifikačního e-mailu.
        Kroky:
        1. Zaregistruj nového uživatele s neověřeným e-mailem a ověř přihlášení.
        2. Otevři stránku profilu (/profile).
        3. Klikni na tlačítko pro znovuzaslání ověřovacího e-mailu (resend_verification_button).
        4. Ověř odpověď POST /email/verification-notification (HTTP 200 'verification-link-sent') a potvrzovací zprávu v UI.
        Očekávaný výsledek:
        V profilu je pro neověřeného uživatele viditelné tlačítko pro znovuzaslání verifikačního e-mailu, odešle POST požadavek s HTTP 200 a zobrazí potvrzení.
        """
        user_data = generate_user_data(name_prefix="Resend Verify")
        register_page = RegisterPage(page).open()
        register_page.register(
            name=user_data["name"],
            email=user_data["email"],
            password=user_data["password"],
            password_confirmation=user_data["password_confirmation"],
        )
        expect(register_page.nav_logout).to_be_visible()

        profile_page = ProfilePage(page).open()
        expect(profile_page.form).to_be_visible()

        with page.expect_response(
            lambda r: EmailVerificationData.RESEND_ENDPOINT in r.url and r.request.method == "POST",
            timeout=10000,
        ) as resp_info:
            profile_page.click_resend_verification()

        response = resp_info.value
        assert response.status == 200, (
            f"Očekáván HTTP status 200 při znovuzaslání verifikace, získáno: {response.status}"
        )
        assert EmailVerificationData.EXPECTED_RESEND_STATUS in response.text(), (
            f"Očekáván status '{EmailVerificationData.EXPECTED_RESEND_STATUS}', získáno: {response.text()}"
        )
        expect(profile_page.verification_status_message).to_be_visible()

    def test_guest_cannot_trigger_resend_verification_notification(self, page: Page):
        """
        TC-02 (US-08): Nepřihlášený návštěvník nemůže vyvolat znovuzaslání verifikačního e-mailu.
        Kroky:
        1. Bez přihlášení odešli POST požadavek na /email/verification-notification.
        2. Ověř, že server požadavek odmítne jako neautorizovaný (HTTP 401 nebo 419).
        Očekávaný výsledek:
        Server zamítne neautentizované volání endpointu pro znovuzaslání ověřovacího e-mailu (HTTP 401/419) a neodešle žádný e-mail.
        """
        verification_page = EmailVerificationPage(page)
        response = verification_page.request_resend_verification_notification()

        assert response.status in (401, 419), (
            f"Nepřihlášený POST na {EmailVerificationData.RESEND_ENDPOINT} musí vrátit HTTP 401 nebo 419, získáno: {response.status}"
        )
        assert EmailVerificationData.EXPECTED_RESEND_STATUS not in response.text()
