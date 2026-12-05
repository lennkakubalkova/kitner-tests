from playwright.sync_api import Page, expect
from config.config import Config
from pages.base_page import BasePage

class CoursesPage(BasePage):
    """Page Object for the Courses overview page (/courses) with full data-test/data-testid locators."""

    URL = f"{BasePage.BASE_URL}/courses"

    def __init__(self, page: Page):
        super().__init__(page)
        self.courses_section = page.locator('div[data-test="courses_section"], div[data-testid="courses_section"]')
        self.courses_title = page.locator('h1[data-test="courses_title"], h1[data-testid="courses_title"]')

        # Search and capacity filter controls (US03 / US-11)
        self.search_input = page.locator('input[data-test="course_search_input"], input[data-testid="course_search_input"]')
        self.capacity_filter_input = page.locator('input[data-test="course_capacity_filter_input"], input[data-testid="course_capacity_filter_input"]')
        self.empty_results_message = page.locator('[data-test="courses_empty_state"], [data-testid="courses_empty_state"]')
        
        # Lector action buttons
        self.add_course_button = page.locator('button[data-test="registration_link"]:has-text("Přidat kurz")')
        self.add_iteration_buttons = page.locator('button[data-test="registration_link"]:has-text("Přidat iteraci")')
        
        # Course card element locators
        self.course_cards = page.locator('div[data-test^="course_"], div[data-testid^="course_"]')
        self.course_names = page.locator('h2[data-test="course_name"], h2[data-testid="course_name"]')
        self.course_descriptions = page.locator('p[data-test="course_description"], p[data-testid="course_description"]')
        self.course_capacities = page.locator('p[data-test="course_capacity"], p[data-testid="course_capacity"]')
        self.course_prices = page.locator('p[data-test="course_price"], p[data-testid="course_price"]')
        self.detail_buttons = page.locator('button[data-test="registration_link"]:has-text("Chci vidět více")')

        # Modal 'Vytvořit kurz' locators
        self.modal_container = page.locator('div[data-test="course_form_container"], div[data-testid="course_form_container"]')
        self.modal_title = page.locator('h1[data-test="create_course_title"], h1[data-testid="create_course_title"]')
        self.modal_name_input = page.locator('input[data-test="course_name_input"], input[data-testid="course_name_input"]')
        self.modal_description_input = page.locator('textarea[data-test="course_description_input"], textarea[data-testid="course_description_input"]')
        self.modal_capacity_input = page.locator('input[data-test="course_capacity_input"], input[data-testid="course_capacity_input"]')
        self.modal_price_input = page.locator('input[data-test="course_price_input"], input[data-testid="course_price_input"]')
        self.modal_file_input = page.locator('input[data-test="course_file_input"], input[data-testid="course_file_input"]')
        self.modal_submit_button = page.locator('div[data-test="course_form_submit_button_container"] button, button[data-test="registration_link"]:has-text("Vytvořit kurz")')

        # Modal 'Přidat iteraci' locators (US-15)
        self.iteration_modal_container = page.locator('div[data-test="create_course_iteration_container"]')
        self.iteration_form = page.locator('form[data-test="course_iteration_form"]')
        self.iteration_start_input = page.locator('input[data-test="course_start_input"]')
        self.iteration_end_input = page.locator('input[data-test="course_end_input"]')
        self.iteration_day_select = page.locator('select[data-test="course_day_select"]')
        self.iteration_time_input = page.locator('input[data-test="course_time_input"]')
        self.iteration_location_input = page.locator('input[data-test="course_location_input"]')
        self.iteration_submit_button = page.locator('form[data-test="course_iteration_form"] button[data-test="registration_link"]')


    def open(self):
        """Navigate to the courses page."""
        self.page.goto(self.URL)
        self.course_cards.first.wait_for(state="visible", timeout=Config.DEFAULT_TIMEOUT)
        return self

    def has_lector_controls(self) -> bool:
        """Returns True if lector-specific controls (add course, add iteration) are visible."""
        return self.add_course_button.is_visible() and self.add_iteration_buttons.count() > 0

    def create_course(self, name: str, description: str, capacity: int, price: int, image_file: dict | None = None):
        """Opens modal and creates a new course, optionally uploading a cover image (US-14)."""
        self.add_course_button.click()
        self.modal_name_input.wait_for(state="visible", timeout=Config.DEFAULT_TIMEOUT)
        self.modal_name_input.fill(name)
        self.modal_description_input.fill(description)
        self.modal_capacity_input.fill(str(capacity))
        self.modal_price_input.fill(str(price))
        if image_file is not None:
            expect(self.modal_file_input).to_be_visible()
            self.modal_file_input.set_input_files(image_file)
        self.modal_submit_button.click()
        try:
            self.modal_container.wait_for(state="hidden", timeout=Config.DEFAULT_TIMEOUT)
        except Exception:
            self.page.wait_for_load_state("networkidle")

    def get_course_card_by_name(self, course_name: str):
        """Returns locator for a specific course card in catalog matching course_name via data-test locators."""
        return self.course_cards.filter(
            has=self.page.locator('h2[data-test="course_name"], h2[data-testid="course_name"]', has_text=course_name)
        ).first

    def create_iteration(
        self,
        start_date: str,
        end_date: str,
        day_index: int = 1,
        time_str: str = "18:00",
        location: str = "Online MS Teams",
        course_id: int | None = None,
    ):
        """Opens form and creates a new course iteration (term) for a course (US-15 / US05)."""
        if course_id is not None:
            trigger = self.page.locator(
                f'div[data-test="course_{course_id}"] button[data-test="registration_link"]:has-text("Přidat iteraci")'
            )
        else:
            trigger = self.add_iteration_buttons.first
        trigger.wait_for(state="visible", timeout=Config.DEFAULT_TIMEOUT)
        trigger.click()
        self.iteration_modal_container.wait_for(state="visible", timeout=Config.DEFAULT_TIMEOUT)
        self.iteration_start_input.fill(start_date)
        self.iteration_end_input.fill(end_date)
        self.iteration_day_select.select_option(index=day_index)
        self.iteration_time_input.fill(time_str)
        self.iteration_location_input.fill(location)
        self.iteration_submit_button.click()
        try:
            self.iteration_modal_container.wait_for(state="hidden", timeout=Config.DEFAULT_TIMEOUT)
        except Exception:
            self.page.wait_for_load_state("networkidle")

    def open_create_iteration_page(self, course_id: int):
        """Navigates directly to /courses/{course_id}/create-iteration to verify access control."""
        self.page.goto(f"{self.BASE_URL}/courses/{course_id}/create-iteration")
        self.page.wait_for_load_state("networkidle")
        return self

    def get_all_course_names(self) -> list[str]:
        """Returns all visible course names currently rendered on the page."""
        self.course_names.first.wait_for(state="visible", timeout=Config.DEFAULT_TIMEOUT)
        return [name.strip() for name in self.course_names.all_inner_texts() if name.strip()]

    def get_displayed_courses_with_capacity(self) -> list[dict]:
        """Reads all course cards currently rendered in the DOM without any Python-side filtering."""
        return self.page.evaluate('''
            () => {
                const cards = document.querySelectorAll('div[data-test^="course_"], div[data-testid^="course_"]');
                const list = [];
                for (const card of cards) {
                    const capEl = card.querySelector('p[data-test="course_capacity"], p[data-testid="course_capacity"]');
                    const nameEl = card.querySelector('h2[data-test="course_name"], h2[data-testid="course_name"]');
                    if (capEl && nameEl) {
                        const text = capEl.innerText || "";
                        const match = text.match(/\\d+/);
                        if (match) {
                            list.push({
                                name: (nameEl.innerText || "").trim(),
                                capacity: parseInt(match[0], 10)
                            });
                        }
                    }
                }
                return list;
            }
        ''')

    def search_courses(self, keyword: str) -> list[str]:
        """Types keyword into the UI search input and returns course names actually displayed by the app (US-11 / US03)."""
        expect(self.search_input).to_be_visible()
        self.search_input.fill(keyword)
        self.page.wait_for_load_state("networkidle")
        return [name.strip() for name in self.course_names.all_inner_texts() if name.strip()]

    def filter_courses_by_capacity(self, min_capacity: int) -> list[dict]:
        """Enters min_capacity into the UI capacity filter input and returns courses actually displayed by the app (US-11 / US03)."""
        expect(self.capacity_filter_input).to_be_visible()
        self.capacity_filter_input.fill(str(min_capacity))
        self.page.wait_for_load_state("networkidle")
        return self.get_displayed_courses_with_capacity()
