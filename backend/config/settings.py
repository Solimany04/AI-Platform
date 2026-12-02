"""
Django settings for the AI Platform core.

Every value that changes between your laptop and production (secret key,
database URL, allowed hosts) is read from environment variables, so the
same file works everywhere. Copy .env.example to .env for local work.
"""

from pathlib import Path

import environ
from celery.schedules import crontab

BASE_DIR = Path(__file__).resolve().parent.parent

env = environ.Env(
    DJANGO_DEBUG=(bool, False),
    DJANGO_ALLOWED_HOSTS=(list, ["localhost", "127.0.0.1"]),
    DJANGO_CSRF_TRUSTED_ORIGINS=(list, ["http://localhost:3000"]),
)
# Load backend/.env if it exists. Real environment variables win over it.
environ.Env.read_env(BASE_DIR / ".env")

SECRET_KEY = env("DJANGO_SECRET_KEY")
DEBUG = env("DJANGO_DEBUG")
ALLOWED_HOSTS = env("DJANGO_ALLOWED_HOSTS")

# On Render, the service's own address (for example
# ai-platform-api.onrender.com) is given to us, so it never has to be typed.
RENDER_EXTERNAL_HOSTNAME = env("RENDER_EXTERNAL_HOSTNAME", default="")
if RENDER_EXTERNAL_HOSTNAME:
    ALLOWED_HOSTS.append(RENDER_EXTERNAL_HOSTNAME)

# The address a PC worker pairs with. Workers talk to Django directly,
# because Vercel cannot forward a WebSocket. Empty locally, where the CLI's
# default (http://localhost:8000) is right.
PUBLIC_API_URL = env("RENDER_EXTERNAL_URL", default="").rstrip("/")

# Telegram input (D-27, D-28): the public https address that reaches this
# server, so Telegram can post bot messages to it. start.bat opens a
# Cloudflare quick tunnel and sets this; it changes on every start. Empty
# means no Telegram input: bots only send polls.
TELEGRAM_WEBHOOK_URL = env("TELEGRAM_WEBHOOK_URL", default="").rstrip("/")
if TELEGRAM_WEBHOOK_URL:
    ALLOWED_HOSTS.append(TELEGRAM_WEBHOOK_URL.split("://", 1)[-1].split("/", 1)[0])

# Render ends HTTPS in front of Django and says so in this header. Without
# it, Django would think every request is plain HTTP.
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")

# The browser only ever talks to the Next.js domain, which forwards /api
# to Django (D-17). Django must trust that origin for CSRF checks.
CSRF_TRUSTED_ORIGINS = env("DJANGO_CSRF_TRUSTED_ORIGINS")

INSTALLED_APPS = [
    # daphne must come first: it replaces runserver with an ASGI server,
    # which Channels needs for WebSockets (D-14).
    "daphne",
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    # Third party
    "rest_framework",
    "channels",
    # Our apps
    "accounts",
    "core",
    "workers",
    "jobs",
    "destinations",
    "api",
    "drf_spectacular",
]

MIDDLEWARE = [
    # Through the Telegram tunnel, only the webhook answers (D-28).
    "destinations.middleware.TunnelOnlyServesWebhooks",
    "django.middleware.security.SecurityMiddleware",
    # Serves the admin's CSS and JS from Django itself in production.
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"
ASGI_APPLICATION = "config.asgi.application"

# PostgreSQL (D-18), given as one URL, for example
# postgres://user:password@localhost:5432/aiplatform
# On Neon the URL ends with ?sslmode=require.
DATABASES = {"default": env.db("DATABASE_URL")}

# Redis (D-31) does three jobs: the Celery broker, the cache (API rate
# limits, Telegram pacing) and the Channels layer, which lets more than one
# server process send WebSocket messages to each other's workers. On this
# PC docker compose runs it: redis://localhost:6379/0.
#
# Without REDIS_URL (tests, a quick look without Docker) everything falls
# back to one process: memory for the cache and channel layer, and Celery
# tasks run inline instead of in a worker.
REDIS_URL = env("REDIS_URL", default="")

if REDIS_URL:
    CHANNEL_LAYERS = {
        "default": {"BACKEND": "channels_redis.core.RedisChannelLayer", "CONFIG": {"hosts": [REDIS_URL]}}
    }
    CACHES = {"default": {"BACKEND": "django.core.cache.backends.redis.RedisCache", "LOCATION": REDIS_URL}}
else:
    CHANNEL_LAYERS = {"default": {"BACKEND": "channels.layers.InMemoryChannelLayer"}}
    CACHES = {"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}}

# Celery (config/celery.py).
CELERY_BROKER_URL = REDIS_URL or "memory://"
CELERY_TASK_ALWAYS_EAGER = not REDIS_URL  # no broker: run the task right away, in this process
CELERY_TASK_EAGER_PROPAGATES = True
# A task is removed from the queue only after it finished, not when a
# worker took it. If the worker dies mid-task, Redis hands it to another.
# Tasks must be safe to run twice for this; delivery is (sent_count).
CELERY_TASK_ACKS_LATE = True
CELERY_TASK_REJECT_ON_WORKER_LOST = True
# Take one task at a time, so a long delivery does not hold others back.
CELERY_WORKER_PREFETCH_MULTIPLIER = 1
CELERY_TASK_SERIALIZER = "json"
CELERY_ACCEPT_CONTENT = ["json"]
CELERY_TIMEZONE = "UTC"
# Redis redelivers an unacknowledged task after this long. It must be
# longer than the longest task (delivery: 15 minutes, destinations/tasks.py).
CELERY_BROKER_TRANSPORT_OPTIONS = {"visibility_timeout": 3600}

# Celery beat: the scheduler that queues these tasks on time (D-32). It
# runs as its own process (docker compose service "celery-beat").
CELERY_BEAT_SCHEDULE = {
    "reap-stuck-jobs": {"task": "jobs.tasks.reap_stuck_jobs", "schedule": 60.0},
    "reap-stuck-deliveries": {"task": "destinations.tasks.reap_stuck_deliveries", "schedule": 300.0},
    "delete-old-attachments": {
        "task": "jobs.tasks.delete_old_attachments",
        "schedule": crontab(hour=3, minute=0),  # daily, 03:00 UTC
    },
    "delete-expired-idempotency-keys": {
        "task": "api.tasks.delete_expired_idempotency_keys",
        "schedule": crontab(hour=3, minute=15),
    },
}

# Our own User model (accounts.User). Set before the first migration,
# because swapping it later means rebuilding the database.
AUTH_USER_MODEL = "accounts.User"

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

# REST framework: logged-in users are identified by the Django session
# cookie (D-17). Everything is private unless a view says otherwise.
REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": [
        "rest_framework.authentication.SessionAuthentication",
    ],
    "DEFAULT_PERMISSION_CLASSES": [
        "rest_framework.permissions.IsAuthenticated",
        "accounts.permissions.DemoIsReadOnly",
    ],
    # OpenAPI docs for the public API at /api/v1/docs/ (api/schema.py).
    "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",
    # Limits for endpoints that take guesses, like pairing codes.
    "DEFAULT_THROTTLE_RATES": {
        "worker_pair": "10/min",
        # The public API, per API key (api/throttling.py, D-33).
        "api_key": env("API_RATE_LIMIT", default="120/min"),
        "api_job_create": env("API_JOB_CREATE_RATE_LIMIT", default="30/min"),
    },
}

SPECTACULAR_SETTINGS = {
    "TITLE": "AI Platform API",
    "DESCRIPTION": (
        "Submit AI jobs that run on your own PC worker. "
        "Authenticate with `Authorization: Bearer <API key>`; make a key on the website. "
        "Each key may send 120 requests and create 30 jobs a minute; over that you get 429 with Retry-After."
    ),
    "VERSION": "1.0.0",
    "PREPROCESSING_HOOKS": ["api.schema.only_v1"],
    "SERVE_INCLUDE_SCHEMA": False,
    "COMPONENT_SPLIT_REQUEST": True,  # file uploads show as a file picker
    # Job and Delivery both have a "status" field with different choices.
    "ENUM_NAME_OVERRIDES": {
        "JobStatusEnum": "jobs.models.Job.Status",
        "DeliveryStatusEnum": "destinations.models.Delivery.Status",
    },
}

# Cookies. The session cookie is HttpOnly (JavaScript cannot read it).
# The CSRF cookie must stay readable so the website can copy it into the
# X-CSRFToken header. Outside DEBUG both cookies are HTTPS-only.
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = "Lax"
CSRF_COOKIE_HTTPONLY = False
CSRF_COOKIE_SAMESITE = "Lax"
SESSION_COOKIE_SECURE = not DEBUG
CSRF_COOKIE_SECURE = not DEBUG

LANGUAGE_CODE = "en-us"
TIME_ZONE = "UTC"
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"  # filled by collectstatic at build time
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {
        "BACKEND": (
            "django.contrib.staticfiles.storage.StaticFilesStorage"
            if DEBUG
            else "whitenoise.storage.CompressedManifestStaticFilesStorage"
        )
    },
}

# Key for encrypting saved secrets like bot tokens (destinations/crypto.py).
# Make one with: python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
FIELD_ENCRYPTION_KEY = env("FIELD_ENCRYPTION_KEY", default="")

# Telegram Bot API address. Only tests and local fakes change it.
TELEGRAM_API_BASE = env("TELEGRAM_API_BASE", default="https://api.telegram.org").rstrip("/")

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# The public demo account (D-24). Its login is shown on the website's login
# page, so it is not a secret; the account is read-only.
DEMO_EMAIL = "demo@example.com"
DEMO_PASSWORD = "try-the-demo"

# Errors go to the console, which is what Render's log page shows.
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "handlers": {"console": {"class": "logging.StreamHandler"}},
    "root": {"handlers": ["console"], "level": "INFO"},
    "loggers": {"django": {"handlers": ["console"], "level": "INFO", "propagate": False}},
}
