"""Helpers to set and remove the JWT auth cookies."""
from django.conf import settings
from rest_framework_simplejwt.settings import api_settings

COOKIE_LIFETIMES = {
    'access_token': api_settings.ACCESS_TOKEN_LIFETIME,
    'refresh_token': api_settings.REFRESH_TOKEN_LIFETIME,
}


def set_auth_cookie(response, name, value):
    """Store a token as HttpOnly cookie on the response."""
    response.set_cookie(
        name,
        str(value),
        max_age=int(COOKIE_LIFETIMES[name].total_seconds()),
        httponly=True,
        secure=settings.JWT_COOKIE_SECURE,
        samesite=settings.JWT_COOKIE_SAMESITE,
    )


def delete_auth_cookies(response):
    """Remove both auth cookies from the browser."""
    for name in COOKIE_LIFETIMES:
        response.delete_cookie(name, samesite=settings.JWT_COOKIE_SAMESITE)
