from playwright.sync_api import Page, expect
from pages import CoursesPage
from data.test_data import CourseFilterData


class TestCourseFilter:
    """
    Test suite for Modul 2 / US03 (US-11): Vyhledávání a filtrování kurzů v katalogu.
    Zdrojem pravdy je zadání (docs/testcases/TC_US03_filtrovani_kurzu.md), nikoli aktuální chování aplikace.
    """

    def test_courses_search_by_keyword(self, page: Page):
        """
        TC-01 (US03 / US-11): Úspěšné vyhledání kurzu podle klíčového slova v katalogu.
        Kroky:
        1. Otevři stránku s katalogem kurzů (/courses).
        2. Zjisti výchozí seznam kurzů v katalogu.
        3. Do vyhledávacího pole pro název kurzu v UI zadej klíčové slovo ('GIT').
        4. Zkontroluj vyfiltrovaný seznam kurzů zobrazený aplikací v DOM.
        Očekávaný výsledek:
        Vyhledávací pole je viditelné, seznam kurzů se dynamicky vyfiltruje v UI a zobrazují se pouze kurzy obsahující hledané klíčové slovo.
        """
        courses_page = CoursesPage(page).open()
        all_courses = courses_page.get_all_course_names()
        assert len(all_courses) > 0, "Katalog kurzů musí před vyhledáváním obsahovat alespoň jeden kurz"

        filtered_courses = courses_page.search_courses(CourseFilterData.SEARCH_KEYWORD)
        assert len(filtered_courses) > 0, (
            f"V katalogu musí být po zadání '{CourseFilterData.SEARCH_KEYWORD}' do vyhledávacího pole zobrazen alespoň jeden kurz"
        )
        assert all(
            CourseFilterData.SEARCH_KEYWORD.lower() in name.lower() for name in filtered_courses
        ), f"Všechny zobrazené kurzy po vyhledání musí obsahovat '{CourseFilterData.SEARCH_KEYWORD}'"

    def test_courses_filter_by_minimum_capacity(self, page: Page):
        """
        TC-02 (US03 / US-11): Filtrování nabídky kurzů podle minimální volné kapacity.
        Kroky:
        1. Otevři stránku katalogu kurzů (/courses).
        2. Do pole filtru minimální kapacity v UI zadej požadovanou hodnotu (10).
        3. Ověř seznam kurzů skutečně zobrazených v DOM po aplikaci filtru.
        Očekávaný výsledek:
        Pole filtru kapacity je dostupné v UI, zobrazují se výhradně kurzy s kapacitou >= 10 a kurzy s nižší kapacitou jsou skryty.
        """
        courses_page = CoursesPage(page).open()
        filtered = courses_page.filter_courses_by_capacity(min_capacity=CourseFilterData.MIN_CAPACITY)
        assert len(filtered) > 0, (
            f"Po filtrování podle minimální kapacity >= {CourseFilterData.MIN_CAPACITY} musí zůstat zobrazen alespoň jeden kurz"
        )
        assert all(
            c["capacity"] >= CourseFilterData.MIN_CAPACITY for c in filtered
        ), f"Všechny zobrazené kurzy po filtraci musí mít kapacitu >= {CourseFilterData.MIN_CAPACITY}"

    def test_courses_search_nonexistent_keyword(self, page: Page):
        """
        TC-03 (US03 / US-11): Vyhledání neexistujícího výrazu a zobrazení prázdného výsledku.
        Kroky:
        1. Otevři stránku katalogu kurzů (/courses).
        2. Do vyhledávacího pole v UI zadej neexistující řetězec ('NeexistujiciKurzXYZ999').
        3. Ověř, že zmizí všechny karty kurzů a zobrazí se indikace prázdného výsledku.
        Očekávaný výsledek:
        V katalogu se nezobrazí žádná karta kurzu (0 karet) a stránka zobrazí informaci o nenalezení žádných kurzů.
        """
        courses_page = CoursesPage(page).open()
        results = courses_page.search_courses(CourseFilterData.NONEXISTENT_KEYWORD)
        assert len(results) == 0, "Vyhledání neexistujícího kurzu musí v UI vrátit 0 kurzů"
        expect(courses_page.course_cards).to_have_count(0)
        expect(courses_page.empty_results_message).to_be_visible()
