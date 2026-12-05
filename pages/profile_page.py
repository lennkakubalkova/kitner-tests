from playwright.sync_api import Page, expect
from pages.base_page import BasePage

class ProfilePage(BasePage):
    """Page Object for User Profile page (/profile) - US-18, US-08."""

    URL = f"{BasePage.BASE_URL}/profile"

    def __init__(self, page: Page):
        super().__init__(page)
        self.form = page.locator('form[data-test="profile_form"]')
        self.name_input = page.locator('input[data-test="profile_name_input"]')
        self.email_input = page.locator('input[data-test="profile_email_input"]')
        self.ico_label = page.locator('label[data-test="profile_ico_label"], label[data-testid="profile_ico_label"]')
        self.ico_input = page.locator('input[data-test="profile_ico_input"]')
        self.phone_label = page.locator('label[data-test="profile_phone_label"], label[data-testid="profile_phone_label"]')
        self.phone_input = page.locator('input[data-test="profile_phone_input"]')
        self.save_button = page.locator('form[data-test="profile_form"] button[data-test="registration_link"]:has-text("Uložit")')
        self.resend_verification_button = page.locator(
            'button[data-test="resend_verification_button"], button[data-testid="resend_verification_button"]'
        )
        self.verification_status_message = page.locator(
            '[data-test="verification_status"], [data-testid="verification_status"]'
        )

    def click_resend_verification(self):
        """Clicks the resend verification email button in the profile UI (US-08)."""
        expect(self.resend_verification_button).to_be_visible()
        self.resend_verification_button.click()

    def open(self):
        """Navigate to profile page."""
        self.page.goto(self.URL)
        self.page.wait_for_load_state("networkidle")
        try:
            self.name_input.wait_for(state="visible", timeout=10000)
        except Exception:
            pass
        return self

    def update_profile(self, name: str = None, email: str = None, ico: str = None, phone: str = None):
        """Update profile fields and save."""
        if name is not None:
            self.name_input.fill(name)
        if email is not None:
            self.email_input.fill(email)
        if ico is not None:
            self.ico_input.fill(ico)
        if phone is not None:
            self.phone_input.fill(phone)
        self.save_button.click()
        try:
            self.page.wait_for_url("**/home*", timeout=5000)
        except Exception:
            self.page.wait_for_load_state("networkidle")

    def get_values(self) -> dict:
        """Return currently loaded input values in profile."""
        return {
            "name": self.name_input.input_value(),
            "email": self.email_input.input_value(),
            "ico": self.ico_input.input_value(),
            "phone": self.phone_input.input_value()
        }

