"""
Django settings for the Campus Compass project.

All environment-specific values (secret key, debug flag, allowed hosts, database
URL) are read from environment variables so the same code runs unchanged on a
developer laptop and on Render. Local development loads those variables from a
`.env` file via python-dotenv; Render injects them directly.

See docs/setup.md for the from-fresh-clone setup steps.
"""

import os
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import dj_database_url
from django.core.exceptions import ImproperlyConfigured
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent

# Load a local .env if present. On Render there is no .env file and the platform
# supplies the variables, so a missing file here is expected, not an error.
load_dotenv(BASE_DIR / ".env")


def _env_bool(name: str, default: str = "False") -> bool:
    """Read an environment variable as a boolean.

    Accepts the common truthy spellings ("1", "true", "yes", "on"), case
    insensitively. Any other value (including unset) resolves to False unless a
    different ``default`` string is passed.
    """
    return os.environ.get(name, default).strip().lower() in {"1", "true", "yes", "on"}


# --- Core security settings -------------------------------------------------

# SECRET_KEY has no default on purpose: a shared fallback key is a security
# footgun. Developers copy .env.example (which ships a throwaway dev key) and
# Render sets a generated value.
SECRET_KEY = os.environ.get("SECRET_KEY")
if not SECRET_KEY:
    raise ImproperlyConfigured(
        "SECRET_KEY is not set. Copy .env.example to .env for local development, "
        "or set SECRET_KEY in the environment (see docs/setup.md)."
    )

DEBUG = _env_bool("DEBUG", default="False")

# Comma-separated list, e.g. "campus-compass.onrender.com,localhost,127.0.0.1".
# Unset is fine in development (defaults to localhost) but a hard error in a
# deployed environment, matching the SECRET_KEY / DATABASE_URL guards — an
# unset value there otherwise surfaces as opaque DisallowedHost 400s. Render
# injects RENDER_EXTERNAL_HOSTNAME on every deploy, so the first deploy works
# before anyone sets ALLOWED_HOSTS by hand.
_allowed_hosts_raw = os.environ.get("ALLOWED_HOSTS")
if _allowed_hosts_raw is None:
    render_hostname = os.environ.get("RENDER_EXTERNAL_HOSTNAME")
    if render_hostname:
        _allowed_hosts_raw = render_hostname
    elif DEBUG:
        _allowed_hosts_raw = "localhost,127.0.0.1"
    else:
        raise ImproperlyConfigured(
            "ALLOWED_HOSTS is not set. A deployed environment must list its "
            "hostname(s), e.g. ALLOWED_HOSTS=campus-compass.onrender.com "
            "(see docs/setup.md)."
        )

ALLOWED_HOSTS = [host.strip() for host in _allowed_hosts_raw.split(",") if host.strip()]

# Render terminates TLS at its proxy; trust the forwarded host for CSRF.
CSRF_TRUSTED_ORIGINS = [
    origin.strip()
    for origin in os.environ.get("CSRF_TRUSTED_ORIGINS", "").split(",")
    if origin.strip()
]


# --- Application definition ------------------------------------------------

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "resources",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "resources.request_guards.RefuseNulMiddleware",
    # WhiteNoise serves collected static files in every environment so the
    # single Render service needs no separate static host or CDN.
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "resources.request_guards.SignOutSuspendedMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "resources.demo_middleware.DemoDateRollMiddleware",
]

ROOT_URLCONF = "campus_compass.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.debug",
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

WSGI_APPLICATION = "campus_compass.wsgi.application"


# --- Database ------------------------------------------------------------------

# PostgreSQL is the project database (see the build plan tech-stack table).
# It is configured entirely through DATABASE_URL, e.g.
#   postgres://USER:PASSWORD@HOST:5432/campus_compass
# Render's managed Postgres sets this automatically (wired in render.yaml).
#
# When DATABASE_URL is unset we fall back to a local SQLite file. This is a
# deliberate, documented convenience for a zero-config local start and for CI
# smoke tests; it is NOT for production. When DEBUG is False (i.e. a deployed
# environment) a missing DATABASE_URL is a hard error instead of a silent
# downgrade.
DATABASE_URL = os.environ.get("DATABASE_URL")
if not DATABASE_URL:
    if not DEBUG:
        raise ImproperlyConfigured(
            "DATABASE_URL is not set. A deployed environment must point at a "
            "PostgreSQL database (see docs/setup.md and render.yaml). "
            "For a local SQLite start, set DEBUG=True instead."
        )
    DATABASE_URL = f"sqlite:///{BASE_DIR / 'db.sqlite3'}"

DATABASES = {
    "default": dj_database_url.parse(
        DATABASE_URL,
        conn_max_age=600,
        conn_health_checks=True,
    )
}


# --- Password validation -----------------------------------------------------

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {
        "NAME": "django.contrib.auth.password_validation.MinimumLengthValidator",
        "OPTIONS": {"min_length": 10},
    },
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

# --- Demo dates (Phase 20i) --------------------------------------------------------------------

# Set DEMO_MODE=True on the site that serves the class demo. It turns on the daily roll of the seed's
# events and showtimes (resources/demo_dates.py, run on the first request each day); DEMO_AUTO_ROLL
# overrides that on its own. Off by default: a normal deployment never rewrites event dates.
DEMO_MODE = _env_bool("DEMO_MODE", default="False")
DEMO_AUTO_ROLL = _env_bool("DEMO_AUTO_ROLL", default="True" if DEMO_MODE else "False")


# --- Email (task 10) ---------------------------------------------------------------------------

# Which service sends the app's email: "brevo" or "resend" (their HTTPS APIs; Render blocks SMTP) or
# "console" (the default: Django's console backend in development, the in-memory outbox in tests, so
# nothing is ever sent by accident). resources/emailing.py explains the rest; every send is also
# listed in the admin Outbox.
EMAIL_PROVIDER = os.environ.get("EMAIL_PROVIDER", "").strip().lower() or "console"
if EMAIL_PROVIDER not in ("console", "brevo", "resend"):
    raise ImproperlyConfigured(
        f"EMAIL_PROVIDER={EMAIL_PROVIDER!r} is not one of console, brevo, resend."
    )
BREVO_API_KEY = os.environ.get("BREVO_API_KEY", "")
RESEND_API_KEY = os.environ.get("RESEND_API_KEY", "")
# The From address: with Brevo it must be a verified sender, with Resend an address on a verified domain.
DEFAULT_FROM_EMAIL = os.environ.get("DEFAULT_FROM_EMAIL", "Campus Compass <no-reply@localhost>")
# Optional emails stop after this many are sent in a day (Brevo's free plan allows 300).
EMAIL_DAILY_CAP = int(os.environ.get("EMAIL_DAILY_CAP", "300"))
# The public address of the site, for the links inside emails.
SITE_URL = os.environ.get("SITE_URL") or (
    f"https://{os.environ['RENDER_EXTERNAL_HOSTNAME']}"
    if os.environ.get("RENDER_EXTERNAL_HOSTNAME")
    else "http://localhost:8000"
)
# Send in a background thread where a page must not reveal, by how long it takes, whether an address
# has an account (the password reset form). Off in tests so they can see the result at once.
EMAIL_IN_BACKGROUND = _env_bool("EMAIL_IN_BACKGROUND", default="True")
# How long a password reset link works (Django's setting; the Verify-Reset board says one hour).
PASSWORD_RESET_TIMEOUT = 60 * 60
# The safety net for email confirmation (task 11): set EMAIL_VERIFICATION_REQUIRED=false and nobody is held
# back from posting tips, registering for events or joining clubs, the "Confirm your email" banner is
# hidden and event emails go to unconfirmed accounts too. Use it if mail delivery fails. Confirmation
# links still work and the confirmation email is still sent.
EMAIL_VERIFICATION_REQUIRED = _env_bool("EMAIL_VERIFICATION_REQUIRED", default="True")
# Only the "console" provider uses Django's own backend.
EMAIL_BACKEND = "django.core.mail.backends.console.EmailBackend"


# Where a suspended student is told to write (the suspended page and the notice email). Empty means
# those say "contact the Campus Compass team" without an address.
SUPPORT_EMAIL = os.environ.get("SUPPORT_EMAIL", "")

# The YouTube video id of the tutorial on the homepage. Empty shows a placeholder instead. Only an id
# that is exactly 11 letters, digits, "-" or "_" is ever embedded (resources.home_page.valid_video_id).
TUTORIAL_VIDEO_ID = os.environ.get("TUTORIAL_VIDEO_ID", "").strip()

# ``seed_study_demo`` refuses to run unless this is exactly "true".
DEMO_SEED_ENABLED = os.environ.get("DEMO_SEED_ENABLED") == "true"


# Reports: how long after a fix a student may reopen it (staff always can), and how long a fixed
# report stays visible on its place's page.
REPORT_REOPEN_DAYS = int(os.environ.get("REPORT_REOPEN_DAYS", "7"))
# New reports one student may send in an hour.
REPORT_MAX_PER_HOUR = int(os.environ.get("REPORT_MAX_PER_HOUR", "5"))
REPORT_FIXED_VISIBLE_DAYS = int(os.environ.get("REPORT_FIXED_VISIBLE_DAYS", "3"))


# The map's Satellite view. Esri World Imagery, because USGS imagery stops short of zoom 18 here.
# Use of it falls under Esri's Master License Agreement; set these to move to another provider.
# Past MAX_NATIVE_ZOOM the map enlarges the last tiles instead of asking for ones that don't exist.
MAP_SATELLITE_TILE_URL = os.environ.get(
    "MAP_SATELLITE_TILE_URL",
    "https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}",
)
# Plain text: it is shown as written, never as HTML.
MAP_SATELLITE_ATTRIBUTION = os.environ.get(
    "MAP_SATELLITE_ATTRIBUTION",
    "Powered by Esri | Source: Esri, Vantor, Earthstar Geographics, and the GIS User Community",
)
MAP_SATELLITE_MAX_NATIVE_ZOOM = int(os.environ.get("MAP_SATELLITE_MAX_NATIVE_ZOOM", "19"))


# --- Accounts (Phase 19h) ----------------------------------------------------

# Email domains that may sign up. Exact match on the part after the "@": mail.charlotte.edu or
# evil-charlotte.edu is refused. Lowercase, no "@".
#
# TESTING ONLY: SIGNUP_EMAIL_ALLOWED_DOMAINS (comma-separated, case-insensitive) replaces this list,
# e.g. "uncc.edu,charlotte.edu,example.edu", and "*" allows any domain. Unset or blank keeps the
# campus list. It is read here once at start-up and applies to sign-up and "change email" alike.
ALLOWED_EMAIL_DOMAINS = ("charlotte.edu", "uncc.edu")
_signup_domains_raw = os.environ.get("SIGNUP_EMAIL_ALLOWED_DOMAINS", "").strip()
if _signup_domains_raw:
    ALLOWED_EMAIL_DOMAINS = tuple(
        domain.strip().lower().lstrip("@")
        for domain in _signup_domains_raw.split(",")
        if domain.strip().lstrip("@")
    )
    if not ALLOWED_EMAIL_DOMAINS:
        # e.g. "," : fail at start-up rather than silently refusing every sign-up
        raise ImproperlyConfigured(
            "SIGNUP_EMAIL_ALLOWED_DOMAINS has no domains in it. Unset it for the campus list."
        )

# How many reverse proxies in front of Django append to X-Forwarded-For, which decides whose IP the
# log-in and sign-up limits count. 0 = no proxy: use REMOTE_ADDR and ignore the header (anyone can
# send any X-Forwarded-For). N > 0 = use the Nth entry from the right, the one our own outermost
# proxy added; entries to its left are whatever the client claimed and are never trusted. Render
# puts one proxy in front and appends the client's address, so it defaults to 1 there.
# Note the limit counters live in the default cache, which is local memory per process.
TRUSTED_PROXY_HOPS = int(
    os.environ.get("TRUSTED_PROXY_HOPS", "1" if os.environ.get("RENDER_EXTERNAL_HOSTNAME") else "0")
)


# --- Internationalization --------------------------------------------------

LANGUAGE_CODE = "en-us"
TIME_ZONE = "America/New_York"
USE_I18N = True
USE_TZ = True

# Reports filed before this are shown only to staff and to whoever filed them. ISO format, e.g.
# 2026-12-08T09:00:00-05:00; without an offset it is read in TIME_ZONE. Unset (None) means from
# when this feature was deployed (see ReportQuerySet.shown_to).
REPORTS_PUBLIC_FROM = None
_reports_public_from = os.environ.get("REPORTS_PUBLIC_FROM", "").strip()
if _reports_public_from:
    try:
        REPORTS_PUBLIC_FROM = datetime.fromisoformat(_reports_public_from)
    except ValueError as error:
        raise ImproperlyConfigured(
            f"REPORTS_PUBLIC_FROM is not an ISO date and time: {_reports_public_from!r}"
        ) from error
    if REPORTS_PUBLIC_FROM.tzinfo is None:
        REPORTS_PUBLIC_FROM = REPORTS_PUBLIC_FROM.replace(tzinfo=ZoneInfo(TIME_ZONE))


# --- Static and media files ----------------------------------------------------

STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
STATICFILES_DIRS = [BASE_DIR / "static"]

# Compressed, hash-named static files served by WhiteNoise.
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {
        "BACKEND": "whitenoise.storage.CompressedManifestStaticFilesStorage",
    },
}

# Uploaded resource photos. On Render's ephemeral disk these do not survive a
# redeploy; a persistent disk or object storage is a later concern, out of
# scope for Phase 1.
MEDIA_URL = "media/"
MEDIA_ROOT = BASE_DIR / "media"

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

LOGIN_URL = "login"
LOGIN_REDIRECT_URL = "map"
LOGOUT_REDIRECT_URL = "landing"


# --- Production hardening ---------------------------------------------------

# Applied only when DEBUG is off so local HTTP development is unaffected.
if not DEBUG:
    SECURE_SSL_REDIRECT = True
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
