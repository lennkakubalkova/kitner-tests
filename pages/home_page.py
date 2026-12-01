from playwright.sync_api import Page
from pages.base_page import BasePage


class HomePage(BasePage):
    """Page Object for the Home dashboard page (/home) - US-17."""

    URL = f"{BasePage.BASE_URL}/home"

    def __init__(self, page: Page):
        super().__init__(page)
        self.home_section = page.locator('div[data-test="home_section"], div[data-testid="home_section"]')
        self.welcome_heading = self.home_section

    def open(self):
        """Navigate to home page."""
        self.page.goto(self.URL)
        self.page.wait_for_load_state("networkidle")
        return self

    def get_welcome_text(self) -> str:
        """Returns the welcome text if present."""
        if self.home_section.first.is_visible():
            return self.home_section.first.inner_text().strip()
        return ""


