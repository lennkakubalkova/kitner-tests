from playwright.sync_api import Page, expect
from pages import RegisterPage, EmailVerificationPage
from data.test_data import EmailVerificationData
from utils.helpers import generate_user_data


class TestEmailVerification:
    """
    Test suite for Modul 1 / US-07: Ověření e-mailu odkazem (/verify-email/{id}/{hash}).
    Zdrojem pravdy je zadání (docs/testcases/TC_US07_overeni_emailu.md), nikoli aktuální chování aplikace.
    """

    def test_guest_cannot_verify_email_without_authentication(self, page: Page):
        """
        TC-01 (US-07): Odmítnutí ověření e-mailu pro nepřihlášeného uživatele.
        Kroky:
        1. Bez přihlášení odešli GET požadavek na /verify-email/1/tampered-invalid-hash s hlavičkou Accept: application/json.
        2. Zkontroluj, že server požadavek zamítne jako neautentizovaný (HTTP 401).
        Očekávaný výsledek:
        Nepřihlášený uživatel obdrží HTTP 401 Unauthorized a nedojde k aktivaci účtu ani k přesměrování na ?verified=1.
        """
        verification_page = EmailVerificationPage(page)
        response = verification_page.request_verification_link_as_json(
            user_id=EmailVerificationData.INVALID_USER_ID,
            hash_value=EmailVerificationData.INVALID_HASH,
        )

        assert response.status == 401, (
            f"Nepřihlášený požadavek na /verify-email musí vrátit HTTP 401, získáno: {response.status}"
        )
        assert EmailVerificationData.VERIFIED_QUERY_PARAM not in response.url

    def test_authenticated_user_invalid_verification_signature_rejected(self, page: Page):
        """
        TC-02 (US-07): Odmítnutí neplatného nebo nepodepsaného ověřovacího odkazu.
        Kroky:
        1. Zaregistruj nového uživatele a ověř, že je přihlášen v aplikaci.
        2. Otevři neplatný (nepodepsaný) verifikační odkaz /verify-email/1/tampered-invalid-hash.
        3. Ověř, že server odkaz odmítne statusem HTTP 403 a nedojde k přesměrování na ?verified=1.
        Očekávaný výsledek:
        Server odmítne nepodepsaný nebo podvržený ověřovací odkaz statusem HTTP 403 Forbidden a účet není označen jako ověřený.
        """
        user_data = generate_user_data(name_prefix="Verify Reject")
        register_page = RegisterPage(page).open()
        register_page.register(
            name=user_data["name"],
            email=user_data["email"],
            password=user_data["password"],
            password_confirmation=user_data["password_confirmation"],
        )
        expect(register_page.nav_logout).to_be_visible()

        verification_page = EmailVerificationPage(page)
        response = verification_page.open_verification_link(
            user_id=EmailVerificationData.INVALID_USER_ID,
            hash_value=EmailVerificationData.INVALID_HASH,
        )

        assert response is not None, "Navigace na /verify-email musí vrátit HTTP odpověď"
        assert response.status == 403, (
            f"Neplatný / nepodepsaný verifikační odkaz musí být odmítnut s HTTP 403, získáno: {response.status}"
        )
        assert EmailVerificationData.VERIFIED_QUERY_PARAM not in page.url, (
            f"Při neplatném podpisu nesmí URL obsahovat '{EmailVerificationData.VERIFIED_QUERY_PARAM}': {page.url}"
        )
