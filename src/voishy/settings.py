"""One code base, two roles. `VOISHY_ROLE` is `web` (the default) or `scorer`."""

import os
from datetime import timedelta
from ipaddress import ip_network
from pathlib import Path


def _need(name: str) -> str:
    value = os.environ.get(name)
    if not value:
        raise RuntimeError(f"{name} is missing. See the README.")
    return value


def _number(name: str, default: int) -> int:
    return int(os.environ.get(name) or default)


def _list(name: str) -> list[str]:
    return [part.strip() for part in os.environ.get(name, "").split(",") if part.strip()]


ROLE = os.environ.get("VOISHY_ROLE") or "web"
if ROLE not in ("web", "scorer"):
    raise RuntimeError(f"VOISHY_ROLE is {ROLE!r}, and must be web or scorer.")

VOISHY = {
    # Part of the contract with the app.
    "max_upload_bytes": 3_000_000,
    "max_seconds": 15,
    "max_words": 30,
    "max_characters": 500,
    # May differ per server.
    "waiting": _number("VOISHY_WAITING", 2),
    "per_phone": _number("VOISHY_PER_PHONE", 100),
    "per_minute": _number("VOISHY_PER_MINUTE", 10),
    "per_day": _number("VOISHY_PER_DAY", 300),
    "total_per_day": _number("VOISHY_TOTAL_PER_DAY", 500),
}

DEBUG = False
SECRET_KEY = _need("VOISHY_SECRET_KEY")
# Docker and the other service use these names. 10.0.2.2 is the emulator's name for this computer.
HOSTS = _list("VOISHY_HOSTS")
ALLOWED_HOSTS = ["localhost", "127.0.0.1", "10.0.2.2", "scorer", *HOSTS]
# Addresses or networks of the web server in front. Nobody else may name a visitor's address.
TRUSTED_PROXIES = [ip_network(part) for part in _list("VOISHY_TRUSTED_PROXIES")]
SCORER_URL = os.environ.get("VOISHY_SCORER_URL") or "http://scorer:8000"
# The "API Read Access Token" of https://www.themoviedb.org/settings/api. Works without.
TMDB_KEY = os.environ.get("VOISHY_TMDB_KEY", "").strip()
ROOT_URLCONF = f"voishy.{ROLE}_urls"
WSGI_APPLICATION = "voishy.wsgi.application"
APPEND_SLASH = False
TIME_ZONE = "UTC"
USE_TZ = True

INSTALLED_APPS = ["rest_framework", "drf_spectacular", "voishy.practice", "voishy.scorer"]
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
MIDDLEWARE = [
    "voishy.practice.log.LogScores",
    "voishy.problems.Guard",
    "django.middleware.security.SecurityMiddleware",
    "django.middleware.common.CommonMiddleware",
    "voishy.throttle.Throttle",
]
if ROLE == "web":  # the scorer has no database and no dashboard
    INSTALLED_APPS += [
        "voishy.staff.apps.DashboardConfig",
        "django.contrib.auth",
        "django.contrib.contenttypes",
        "django.contrib.sessions",
        "django.contrib.messages",
        "django.contrib.staticfiles",
        "axes",
        "voishy.staff.apps.StaffConfig",
        "voishy.devices",
        "voishy.articles",
        "voishy.movies",
    ]
    MIDDLEWARE.insert(3, "whitenoise.middleware.WhiteNoiseMiddleware")  # right after Security
    MIDDLEWARE += [
        "django.contrib.sessions.middleware.SessionMiddleware",
        "django.middleware.csrf.CsrfViewMiddleware",
        "django.contrib.auth.middleware.AuthenticationMiddleware",
        "django.contrib.messages.middleware.MessageMiddleware",
        "django.middleware.clickjacking.XFrameOptionsMiddleware",
        "axes.middleware.AxesMiddleware",
    ]

# The dashboard. A domain name means that a web server with HTTPS stands in front.
AUTH_USER_MODEL = "staff.Admin"
AUTHENTICATION_BACKENDS = [
    "axes.backends.AxesStandaloneBackend",
    "django.contrib.auth.backends.ModelBackend",
]
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": f"django.contrib.auth.password_validation.{name}"}
    for name in ("MinimumLengthValidator", "CommonPasswordValidator")
]
SESSION_COOKIE_SECURE = CSRF_COOKIE_SECURE = bool(HOSTS)
CSRF_TRUSTED_ORIGINS = [f"https://{name}" for name in HOSTS]
# Counting in memory keeps addresses out of the database. A restart ends a lock.
SILENCED_SYSTEM_CHECKS = ["axes.W001"]  # it warns about several processes, and there is one
AXES_ENABLE_ADMIN = False  # its lists read the database, so they would always be empty
AXES_HANDLER = "axes.handlers.cache.AxesCacheHandler"
AXES_USERNAME_FORM_FIELD = "username"  # so the form calls it. Without this nothing locks.
AXES_FAILURE_LIMIT = 5
AXES_COOLOFF_TIME = timedelta(minutes=15)
AXES_RESET_COOL_OFF_ON_FAILURE_DURING_LOCKOUT = False
AXES_LOCKOUT_PARAMETERS = [["username", "ip_address"]]
AXES_CLIENT_IP_CALLABLE = "voishy.practice.visitor.home"
# The style files of the dashboard, collected while the image is built.
STATIC_URL = "/static/"
STATIC_ROOT = Path(__file__).parents[2] / "static"
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.InMemoryStorage"},
    "staticfiles": {"BACKEND": "whitenoise.storage.CompressedManifestStaticFilesStorage"},
}

# Both count in the memory of the one process, see the Dockerfile.
CACHES = {
    name: {
        "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
        "LOCATION": name,
        "OPTIONS": {"MAX_ENTRIES": 10_000},
    }
    for name in ("default", "addresses")
}

DATABASES = {}
if ROLE == "web":
    DATABASES["default"] = {
        "ENGINE": "django.db.backends.postgresql",
        "HOST": os.environ.get("VOISHY_DB_HOST") or "database",
        "PORT": os.environ.get("VOISHY_DB_PORT") or "5432",
        "NAME": os.environ.get("VOISHY_DB_NAME") or "voishy",
        "USER": os.environ.get("VOISHY_DB_USER") or "voishy",
        "PASSWORD": _need("VOISHY_DB_PASSWORD"),
        "CONN_MAX_AGE": 60,
        "CONN_HEALTH_CHECKS": True,
        "OPTIONS": {"connect_timeout": 5},
    }

# Recordings stay in memory. This handler silently drops a file above the limit, so the limit
# is a little higher than the one that `Guard` answers with an error.
FILE_UPLOAD_HANDLERS = ["django.core.files.uploadhandler.MemoryFileUploadHandler"]
FILE_UPLOAD_MAX_MEMORY_SIZE = DATA_UPLOAD_MAX_MEMORY_SIZE = 3_100_000

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ]
        },
    }
]
SPECTACULAR_SETTINGS = {
    "TITLE": "Voishy API",
    "DESCRIPTION": "The server of the Voishy app. No recording is stored.",
    "VERSION": "1.0.0",
    "SERVE_INCLUDE_SCHEMA": False,
    "SERVE_AUTHENTICATION": [],
    "COMPONENT_SPLIT_REQUEST": True,
    "COMPONENT_SPLIT_PATCH": False,
}

REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": (
        ["voishy.devices.key.KeyAuthentication"] if ROLE == "web" else []
    ),
    "DEFAULT_PERMISSION_CLASSES": [],
    "UNAUTHENTICATED_USER": None,
    "DEFAULT_RENDERER_CLASSES": ["rest_framework.renderers.JSONRenderer"],
    "DEFAULT_CONTENT_NEGOTIATION_CLASS": "voishy.negotiation.First",
    "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",
    "EXCEPTION_HANDLER": "voishy.problems.answer",
}

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {"line": {"format": "%(asctime)s %(levelname)s %(message)s"}},
    "handlers": {
        "console": {"class": "logging.StreamHandler", "formatter": "line"},
    },
    "root": {"handlers": ["console"], "level": "INFO"},
    "loggers": {
        # It writes whole errors, and those may hold the user's text. `problems.py` logs instead.
        "django.request": {"level": "CRITICAL"},
        # Strangers try wrong names all day, and each try would fill a screen.
        "django.security.DisallowedHost": {"level": "CRITICAL"},
        "httpx2": {"level": "WARNING"},
    },
}
