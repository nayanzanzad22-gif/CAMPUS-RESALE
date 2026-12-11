"""Central configuration. Values come from the .env file (see .env.example)."""
import os
from dotenv import load_dotenv

BASE_DIR = os.path.abspath(os.path.dirname(__file__))
load_dotenv(os.path.join(BASE_DIR, ".env"))


def _bool(name, default):
    return os.getenv(name, str(default)).strip().lower() in ("1", "true", "yes", "on")


class Config:
    SECRET_KEY = os.getenv("SECRET_KEY", "dev-only-secret-change-me")
    DEBUG = _bool("FLASK_DEBUG", True)

    # --- Database ---
    DB_BACKEND = os.getenv("DB_BACKEND", "mysql").lower()      # mysql | sqlite
    MYSQL_HOST = os.getenv("MYSQL_HOST", "localhost")
    MYSQL_PORT = int(os.getenv("MYSQL_PORT", "3306"))
    MYSQL_USER = os.getenv("MYSQL_USER", "root")
    MYSQL_PASSWORD = os.getenv("MYSQL_PASSWORD", "")
    MYSQL_DB = os.getenv("MYSQL_DB", "campusresale")
    SQLITE_PATH = os.getenv("SQLITE_PATH", os.path.join(BASE_DIR, "database", "campusresale.db"))

    # --- Sessions / cookies ---
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    SESSION_COOKIE_SECURE = _bool("SESSION_COOKIE_SECURE", False)   # set true when using HTTPS
    PERMANENT_SESSION_LIFETIME_DAYS = 7

    # --- Uploads ---
    UPLOAD_FOLDER = os.path.join(BASE_DIR, "static", "uploads")
    MAX_CONTENT_LENGTH = 16 * 1024 * 1024        # 16 MB per request
    ALLOWED_IMAGE_EXTENSIONS = {"jpg", "jpeg", "png", "webp", "gif"}
    MAX_IMAGES_PER_PRODUCT = 5

    # --- College email verification ---
    ALLOWED_EMAIL_DOMAINS = [d.strip().lower() for d in
                             os.getenv("ALLOWED_EMAIL_DOMAINS", ".edu,.edu.in,.ac.in,college.edu").split(",") if d.strip()]
    VERIFY_TOKEN_MAX_AGE = 60 * 60 * 24          # 24 hours
    RESET_TOKEN_MAX_AGE = 60 * 60                # 1 hour

    # --- Marketplace behaviour ---
    REQUIRE_LISTING_APPROVAL = _bool("REQUIRE_LISTING_APPROVAL", True)
    ITEMS_PER_PAGE = 12

    # --- Email ---
    MAIL_SERVER = os.getenv("MAIL_SERVER", "")
    MAIL_PORT = int(os.getenv("MAIL_PORT", "587"))
    MAIL_USERNAME = os.getenv("MAIL_USERNAME", "")
    MAIL_PASSWORD = os.getenv("MAIL_PASSWORD", "")
    MAIL_FROM = os.getenv("MAIL_FROM", "CampusResale <no-reply@campusresale.local>")

    # --- Site info (footer / contact) ---
    SITE_NAME = "CampusResale"
    SITE_TAGLINE = "Buy Smart. Sell Easy. Reuse More."
    SUPPORT_EMAIL = os.getenv("SUPPORT_EMAIL", "support@campusresale.local")
    SUPPORT_PHONE = os.getenv("SUPPORT_PHONE", "+91 98765 43210")
    CAMPUS_ADDRESS = os.getenv("CAMPUS_ADDRESS", "Student Activity Centre, Main Campus")

    # --- Fixed choices used by forms ---
    CONDITIONS = ["New", "Like New", "Good", "Used"]
    RENT_PERIODS = {"day": "per day", "week": "per week", "month": "per month"}
    REPORT_REASONS = ["Fake or misleading listing", "Inappropriate content", "Suspicious seller",
                      "Prohibited item", "Wrong category", "Other"]
