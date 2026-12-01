from playwright.sync_api import Page
from config.config import Config
from pages.base_page import BasePage


class ResetPasswordPage(BasePage):
    """Page Object for the Reset Password page (/password-reset/:token) - US-06."""

    def __init__(self, page: Page):
        super().__init__(page)
        self.section = page.locator('section[data-test="reset_password_section"], section[data-testid="reset_password_section"]')
        self.heading = page.locator('div[data-test="reset_password_text"], div[data-testid="reset_password_text"]')
        self.form = page.locator('form[data-test="reset_password_form"], form[data-testid="reset_password_form"]')
        self.password_input = page.locator('input[data-test="password_input"], input[data-testid="password_input"]')
        self.password_again_input = page.locator('input[data-test="password_again_input"], input[data-testid="password_again_input"]')
        self.submit_button = page.locator('button[data-test="submit_button"], button[data-testid="submit_button"]')
        self.password_errors = page.locator('span[data-test="password_input_errors"], span[data-testid="password_input_errors"]')
        self.token_error = page.locator(
            '[data-test="email_input_errors"], [data-test="token_error"], [data-test="reset_password_error"]'
        )
        self.status_div = page.locator('div[data-test="status_div"], div[data-testid="status_div"]')
        self.login_link = page.locator('a[data-test="login_link"], a[data-testid="login_link"]')

    def open(self, token: str, email: str):
        """Navigates to /password-reset/{token}?email={email}."""
        self.page.goto(f"{self.BASE_URL}/password-reset/{token}?email={email}")
        self.form.wait_for(state="visible", timeout=Config.DEFAULT_TIMEOUT)
        return self

    def submit_new_password(self, password: str, password_confirmation: str):
        """Fills password fields and submits the reset password form."""
        self.password_input.fill(password)
        self.password_again_input.fill(password_confirmation)
        self.submit_button.click()
