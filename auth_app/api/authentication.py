"""Authentication class that reads the JWT access token from a cookie."""
from rest_framework_simplejwt.authentication import JWTAuthentication


class CookieJWTAuthentication(JWTAuthentication):
    """Authenticates a request by the HttpOnly cookie "access_token"."""

    def authenticate(self, request):
        """Return (user, token) or None when no access cookie is sent."""
        raw_token = request.COOKIES.get('access_token')
        if raw_token is None:
            return None
        validated_token = self.get_validated_token(raw_token)
        return self.get_user(validated_token), validated_token
