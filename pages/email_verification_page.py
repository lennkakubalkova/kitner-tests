from playwright.sync_api import Page
from pages.base_page import BasePage


class EmailVerificationPage(BasePage):
    """Page Object / helper encapsulating email verification flows (/verify-email, /email/verification-notification) - US-07, US-08."""

    def __init__(self, page: Page):
        super().__init__(page)

    def open_verification_link(self, user_id: int, hash_value: str):
        """Opens /verify-email/{user_id}/{hash_value} in the browser and returns the navigation response."""
        return self.page.goto(f"{self.BASE_URL}/verify-email/{user_id}/{hash_value}")

    def request_verification_link_as_json(self, user_id: int, hash_value: str):
        """Sends an HTTP GET request to /verify-email/{user_id}/{hash_value} expecting JSON."""
        return self.page.request.get(
            f"{self.BASE_URL}/verify-email/{user_id}/{hash_value}",
            headers={"Accept": "application/json"},
        )

    def request_resend_verification_notification(self):
        """Sends POST /email/verification-notification using the current browser context request state."""
        return self.page.request.post(
            f"{self.BASE_URL}/email/verification-notification",
            headers={"Accept": "application/json"},
        )
