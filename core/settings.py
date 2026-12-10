"""
Django settings for the Quizly backend.

Every value that differs between the local machine and the server is read
from environment variables (or a local .env file). Without any settings the
project runs locally with safe development defaults.
"""

import os
from datetime import timedelta
from pathlib import Path

from dotenv import load_dotenv

# Build paths inside the project like this: BASE_DIR / 'subdir'.
BASE_DIR = Path(__file__).resolve().parent.parent

# Load variables from a local .env file (never committed).
load_dotenv(BASE_DIR / '.env')


def env_list(name, default):
    """Read a comma separated list from an environment variable."""
    value = os.environ.get(name, default)
    return [item.strip() for item in value.split(',') if item.strip()]


def env_bool(name, default):
    """Read a True/False value from an environment variable."""
    return os.environ.get(name, default) == 'True'


# SECURITY WARNING: keep the secret key used in production secret!
# Set DJANGO_SECRET_KEY in the environment; the fallback is for local
# development only.
SECRET_KEY = os.environ.get(
    'DJANGO_SECRET_KEY',
    'django-insecure-hh7h^+j^e-z9$5)m5kz4+w1m$g%n0v=p@o(^+^)5pj840!+5i4',
)

# SECURITY WARNING: don't run with debug turned on in production!
# Set DJANGO_DEBUG=False on the server.
DEBUG = env_bool('DJANGO_DEBUG', 'True')

# Domains this backend answers to, e.g. "quizly-api.join-dimit.cc".
ALLOWED_HOSTS = env_list('DJANGO_ALLOWED_HOSTS', '127.0.0.1,localhost')

# Needed for the admin login over HTTPS on the server.
CSRF_TRUSTED_ORIGINS = env_list('DJANGO_CSRF_TRUSTED_ORIGINS', '')


# Application definition

INSTALLED_APPS = [
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',
    'rest_framework',
    'rest_framework_simplejwt.token_blacklist',
    'corsheaders',
    'auth_app',
    'quiz_app',
]

MIDDLEWARE = [
    'django.middleware.security.SecurityMiddleware',
    'corsheaders.middleware.CorsMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
]

ROOT_URLCONF = 'core.urls'

TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [],
        'APP_DIRS': True,
        'OPTIONS': {
            'context_processors': [
                'django.template.context_processors.request',
                'django.contrib.auth.context_processors.auth',
                'django.contrib.messages.context_processors.messages',
            ],
        },
    },
]

WSGI_APPLICATION = 'core.wsgi.application'


# Database
# https://docs.djangoproject.com/en/6.1/ref/settings/#databases

DATABASES = {
    'default': {
        'ENGINE': 'django.db.backends.sqlite3',
        'NAME': BASE_DIR / 'db.sqlite3',
    }
}


# Password validation
# https://docs.djangoproject.com/en/6.1/ref/settings/#auth-password-validators

VALIDATOR_PREFIX = 'django.contrib.auth.password_validation.'

AUTH_PASSWORD_VALIDATORS = [
    {'NAME': VALIDATOR_PREFIX + 'UserAttributeSimilarityValidator'},
    {'NAME': VALIDATOR_PREFIX + 'MinimumLengthValidator'},
    {'NAME': VALIDATOR_PREFIX + 'CommonPasswordValidator'},
    {'NAME': VALIDATOR_PREFIX + 'NumericPasswordValidator'},
]


# Internationalization
# https://docs.djangoproject.com/en/6.1/topics/i18n/

LANGUAGE_CODE = 'en-us'

TIME_ZONE = 'UTC'

USE_I18N = True

USE_TZ = True


# Static files (CSS, JavaScript, Images)
# https://docs.djangoproject.com/en/6.1/howto/static-files/

STATIC_URL = 'static/'
STATIC_ROOT = BASE_DIR / 'staticfiles'


# Django REST Framework: JWT from the HttpOnly cookie, login required.
REST_FRAMEWORK = {
    'DEFAULT_AUTHENTICATION_CLASSES': [
        'auth_app.api.authentication.CookieJWTAuthentication',
    ],
    'DEFAULT_PERMISSION_CLASSES': [
        'rest_framework.permissions.IsAuthenticated',
    ],
}


# JWT: lifetimes of the tokens; a refresh token is blacklisted on logout.
SIMPLE_JWT = {
    'ACCESS_TOKEN_LIFETIME': timedelta(minutes=30),
    'REFRESH_TOKEN_LIFETIME': timedelta(days=1),
    'BLACKLIST_AFTER_ROTATION': True,
}

# Auth cookies. Locally (http) they are not "Secure" and use SameSite=Lax.
# On the server (frontend and API on different domains) set
# JWT_COOKIE_SECURE=True and JWT_COOKIE_SAMESITE=None.
JWT_COOKIE_SECURE = env_bool('JWT_COOKIE_SECURE', 'False')
JWT_COOKIE_SAMESITE = os.environ.get('JWT_COOKIE_SAMESITE', 'Lax')


# CORS: frontends that may call this API with cookies.
# Default: VS Code Live Server; on the server set DJANGO_CORS_ALLOWED_ORIGINS.
CORS_ALLOWED_ORIGINS = env_list(
    'DJANGO_CORS_ALLOWED_ORIGINS',
    'http://127.0.0.1:5500,http://localhost:5500',
)
CORS_ALLOW_CREDENTIALS = True


# Quiz generation: Gemini API key (required), model choices and the
# longest accepted video (Whisper needs time on weak CPUs).
GEMINI_API_KEY = os.environ.get('GEMINI_API_KEY', '')
GEMINI_MODEL = os.environ.get('GEMINI_MODEL', 'gemini-3.5-flash-lite')
GEMINI_FALLBACK_MODELS = env_list(
    'GEMINI_FALLBACK_MODELS', 'gemini-3.5-flash,gemini-3.1-flash-lite'
)
WHISPER_MODEL = os.environ.get('WHISPER_MODEL', 'base')
MAX_VIDEO_MINUTES = int(os.environ.get('MAX_VIDEO_MINUTES', '10'))
# The whole quiz creation must end before the proxy timeout (Cloudflare
# closes requests after 100 seconds).
QUIZ_TIME_LIMIT_SECONDS = int(os.environ.get('QUIZ_TIME_LIMIT_SECONDS', '90'))


# Logging: errors of the quiz pipeline and every 5xx response are written
# to the console (on the server: the Gunicorn error log).
LOGGING = {
    'version': 1,
    'disable_existing_loggers': False,
    'formatters': {
        'simple': {
            'format': '{asctime} {levelname} {name}: {message}',
            'style': '{',
        },
    },
    'handlers': {
        'console': {
            'class': 'logging.StreamHandler',
            'formatter': 'simple',
        },
    },
    'loggers': {
        'quiz_app': {'handlers': ['console'], 'level': 'INFO'},
        'django.request': {
            'handlers': ['console'], 'level': 'ERROR', 'propagate': False,
        },
    },
}


# Email
# https://docs.djangoproject.com/en/6.1/topics/email/#topic-email-configuration

MAILERS = {
    'default': {
        'BACKEND': 'django.core.mail.backends.console.EmailBackend',
    },
}
