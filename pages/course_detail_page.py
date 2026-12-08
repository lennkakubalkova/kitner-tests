import re
from playwright.sync_api import Page, expect
from pages.base_page import BasePage

class CourseDetailPage(BasePage):
    """Page Object for Course Detail page (/courses/{id}) - US-10, US-11, US-16."""

    def __init__(self, page: Page, course_id: int = 1):
        super().__init__(page)
        self.course_id = course_id
        self.URL = f"{BasePage.BASE_URL}/courses/{course_id}"
        self.course_name = page.locator('h1[data-test="course_name"]')
        self.course_description = page.locator('p[data-test="course_description"]')
        self.course_price = page.locator('p[data-test="course_price"]')
        self.iterations_heading = page.locator('h2[data-test="iterations_heading"]')
        self.iterations = page.locator('div[data-test^="iteration_"]')
        self.registration_buttons = page.locator('button[data-test="registration_link"]:has-text("Nezávazná registrace")')
        self.participants_buttons = page.locator('button[data-test="registration_link"]:has-text("Přihlášení")')

        # Enrollment registration form elements (/courses/{id}/register - US-12 / US04)
        self.phone_input = page.locator('input[data-test="phone_input"]')
        self.ico_input = page.locator('input[data-test="ico_input"]')
        self.phone_error = page.locator('[data-test="phone_error"]')
        self.ico_error = page.locator('[data-test="ico_error"]')
        self.registration_form = page.locator('form[data-test="registration_form"]')
        self.submit_enrollment_button = page.locator('form[data-test="registration_form"] button[data-test="registration_link"]')

        # Participants list page elements (/courses/{iteration_id}/participants - US-16)
        self.participants_title = page.locator('h1[data-test="header_title"], h1[data-testid="header_title"]')
        self.participants_table = page.locator('table[data-test="participants_table"], table[data-testid="participants_table"]')
        self.participants_name_header = page.locator('th[data-test="name_header"]')
        self.participants_email_header = page.locator('th[data-test="email_header"]')
        self.participants_phone_header = page.locator('th[data-test="phone_header"]')
        self.participants_ico_header = page.locator('th[data-test="ico_header"]')
        self.participant_rows = page.locator('tr[data-test^="participant_row_"]')
        self.participant_names = page.locator('td[data-test^="participant_name_"]')
        self.participant_emails = page.locator('td[data-test^="participant_email_"]')

    def open_participants_for_first_iteration(self):
        """Clicks the first 'Přihlášení' button as lector and waits for participants table to load (US-16)."""
        expect(self.participants_buttons.first).to_be_visible()
        self.participants_buttons.first.click()
        self.page.wait_for_url("**/courses/*/participants", timeout=10000)
        expect(self.participants_table).to_be_visible()

    def open_enrollment_for_available_term(self) -> int | None:
        """Clicks on the first available iteration's 'Nezávazná registrace' button and waits for registration page."""
        self.registration_buttons.first.wait_for(state="visible", timeout=10000)
        self.registration_buttons.first.click()
        self.page.wait_for_url("**/courses/*/register", timeout=10000)
        self.phone_input.wait_for(state="visible", timeout=10000)
        match = re.search(r"/courses/(\d+)/register", self.page.url)
        return int(match.group(1)) if match else None

    def open_enrollment_url_directly(self, iteration_id: int):
        """Navigates directly to /courses/{iteration_id}/register to verify capacity/access enforcement."""
        self.page.goto(f"{self.BASE_URL}/courses/{iteration_id}/register")
        self.page.wait_for_load_state("networkidle")
        return self

    def get_iteration_card(self, iteration_id: int):
        """Returns locator for a specific course iteration card by ID."""
        return self.page.locator(f'div[data-test="iteration_{iteration_id}"]')

    def get_iteration_registration_button(self, iteration_id: int):
        """Returns locator for the enrollment button inside a specific iteration card."""
        return self.get_iteration_card(iteration_id).locator(
            'button[data-test="registration_link"]:has-text("Nezávazná registrace")'
        )

    def get_iteration_capacity_stats(self) -> list[dict]:
        """Reads all rendered iteration cards and parses their enrolled/capacity counts."""
        self.iterations.first.wait_for(state="visible", timeout=10000)
        return self.page.evaluate('''
            () => {
                const cards = document.querySelectorAll('div[data-test^="iteration_"]');
                const stats = [];
                for (const card of cards) {
                    const attr = card.getAttribute('data-test') || '';
                    const idMatch = attr.match(/^iteration_(\\d+)$/);
                    const text = card.innerText || '';
                    const capMatch = text.match(/Kapacita:\\s*(\\d+)\\s*\\/\\s*(\\d+)/i);
                    if (idMatch && capMatch) {
                        const enrolled = parseInt(capMatch[1], 10);
                        const capacity = parseInt(capMatch[2], 10);
                        stats.push({
                            id: parseInt(idMatch[1], 10),
                            enrolled,
                            capacity,
                            is_full: enrolled >= capacity
                        });
                    }
                }
                return stats;
            }
        ''')

    def get_full_capacity_iteration_ids(self) -> list[int]:
        """Returns IDs of all iterations whose enrolled count reached or exceeded capacity."""
        return [item["id"] for item in self.get_iteration_capacity_stats() if item["is_full"]]

    def get_available_capacity_iteration_ids(self) -> list[int]:
        """Returns IDs of all iterations that still have available seats."""
        return [item["id"] for item in self.get_iteration_capacity_stats() if not item["is_full"]]

    def submit_enrollment(self, phone: str, ico: str | None = None):
        """Fills enrollment form and submits registration for the iteration."""
        self.phone_input.fill(phone)
        if ico:
            self.ico_input.fill(ico)
        self.submit_enrollment_button.click()
        self.page.wait_for_load_state("networkidle")

    def open(self):
        """Navigate directly to course detail."""
        self.page.goto(self.URL)
        self.page.wait_for_load_state("networkidle")
        try:
            self.course_name.wait_for(state="visible", timeout=10000)
        except Exception:
            pass
        return self

    def open_with_response(self):
        """Navigate directly to course detail and return the HTTP navigation response."""
        response = self.page.goto(self.URL)
        self.page.wait_for_load_state("domcontentloaded")
        return response

