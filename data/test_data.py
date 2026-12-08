class ErrorMessages:
    """Expected validation and error messages across all modules."""
    REQUIRED_NAME = "The name field is required."
    REQUIRED_EMAIL = "The email field is required."
    REQUIRED_PASSWORD = "The password field is required."
    PASSWORD_CONFIRMATION_MISMATCH = "The password field confirmation does not match."
    EMAIL_ALREADY_TAKEN = "The email has already been taken."
    INVALID_CREDENTIALS = "These credentials do not match our records."
    USER_NOT_FOUND = "We can't find a user with that email address."
    RATE_LIMIT_WAIT = "Please wait before retrying."
    INVALID_PHONE = "Telefonní číslo musí obsahovat alespoň 9 číslic"
    INVALID_ICO = "Neplatné IČO"


class StatusMessages:
    """Expected success and status notification messages."""
    RESET_PASSWORD_SUCCESS = "We have emailed your password reset link."


class UserData:
    """Static and template user data for testing."""
    DEFAULT_PASSWORD = "ValidPassword123!"
    INVALID_PASSWORD = "ZcelaSpatneHeslo999!"
    NONEXISTENT_EMAIL_PREFIX = "nonexistent_qa_user"


class CourseData:
    """Templates for course management testing."""
    DEFAULT_TITLE_PREFIX = "QA Kurz"
    DEFAULT_DESCRIPTION = "Komplexni kurz automatizace testovani s Playwright a pytest."
    DEFAULT_CAPACITY = 16
    DEFAULT_PRICE = 3990
    SAMPLE_IMAGE_NAME = "qa_course_cover.png"
    SAMPLE_IMAGE_MIME = "image/png"
    PARTICIPANTS_TITLE = "Seznam přihlášených"
    NONEXISTENT_COURSE_ID = 999999999


class ProfileData:
    """Test data for customer profile module (US-18)."""
    VALID_ICO = "27082440"  # Valid Czech IČO with modulo 11 weighted checksum
    INVALID_ICO = "12345678"
    VALID_PHONE = "777123456"


class LogoutData:
    """Test data and expectations for user logout scenarios."""
    LOGOUT_SUCCESS_URL_KEYWORD = "login"
    EXPECTED_LOGIN_BUTTON_TEXT = "Přihlásit se"


class MyCoursesData:
    """Test data and expectations for US-13 My Courses module."""
    EXPECTED_TITLE = "Mé zapsané kurzy"
    URL_PATH = "/my-courses"


class CourseFilterData:
    """Test data for US03 (US-11) course catalog search and capacity filtering."""
    SEARCH_KEYWORD = "GIT"
    NONEXISTENT_KEYWORD = "NeexistujiciKurzXYZ999"
    MIN_CAPACITY = 10


class CourseEnrollmentData:
    """Test data for US04 (US-12) course iteration enrollment."""
    TARGET_COURSE_ID = 1
    INVALID_PHONE = "123abc"
    EMPTY_PHONE = ""
    SUCCESS_API_MESSAGE = "Successfully enrolled"
    SUCCESS_ALERT_TEXT = "proběhla úspěšná registrace"


class CourseIterationData:
    """Test data for US05 (US-15) course iteration creation by lector."""
    TARGET_COURSE_ID = 1
    START_DATE = "2026-12-01"
    END_DATE = "2026-12-15"
    DAY_INDEX = 1
    DAY_NAME = "Pondělí"
    TIME_STR = "18:00"
    LOCATION = "Online MS Teams"


class ResetPasswordData:
    """Test data for US-06 password reset with token."""
    SAMPLE_TOKEN = "neplatny-token-123"
    SAMPLE_EMAIL = "lector@lector.com"
    NEW_PASSWORD = "NewValidPassword123!"
    MISMATCHED_PASSWORD = "DifferentPassword999!"
    EXPECTED_HEADING = "Zadejte své nové heslo"
    INVALID_TOKEN_ERROR = "This password reset token is invalid."


class EmailVerificationData:
    """Test data for US-07 and US-08 email verification endpoints and UI."""
    INVALID_USER_ID = 1
    INVALID_HASH = "tampered-invalid-hash"
    VERIFIED_QUERY_PARAM = "verified=1"
    RESEND_ENDPOINT = "/email/verification-notification"
    EXPECTED_RESEND_STATUS = "verification-link-sent"


class HomeWelcomeData:
    """Test data for US-17 personalized user welcome on /home."""
    WELCOME_PREFIX = "Vítej uživateli"





