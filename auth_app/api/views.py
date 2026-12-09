"""Views for registration, login, logout and token refresh."""
from rest_framework import status
from rest_framework.exceptions import AuthenticationFailed
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.exceptions import InvalidToken, TokenError
from rest_framework_simplejwt.tokens import RefreshToken

from .serializers import (
    LoginSerializer, RegistrationSerializer, UserSerializer,
)
from .utils import delete_auth_cookies, set_auth_cookie


class PublicAPIView(APIView):
    """Base view without login; auth errors still answer with 401."""

    authentication_classes = []
    permission_classes = [AllowAny]

    def get_authenticate_header(self, request):
        """Send a WWW-Authenticate header so DRF keeps the status 401."""
        return 'Bearer realm="api"'


class RegistrationView(PublicAPIView):
    """POST /api/register/ – create a new user account."""

    def post(self, request):
        """Validate the data and save the new user."""
        serializer = RegistrationSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(
            {'detail': 'User created successfully!'},
            status=status.HTTP_201_CREATED,
        )


class LoginView(PublicAPIView):
    """POST /api/login/ – log in and set the JWT cookies."""

    def post(self, request):
        """Check the credentials and send access and refresh cookies."""
        serializer = LoginSerializer(data=request.data)
        if not serializer.is_valid():
            raise AuthenticationFailed('Invalid username or password.')
        user = serializer.validated_data['user']
        refresh = RefreshToken.for_user(user)
        response = Response({
            'detail': 'Login successfully!',
            'user': UserSerializer(user).data,
        })
        set_auth_cookie(response, 'access_token', refresh.access_token)
        set_auth_cookie(response, 'refresh_token', refresh)
        return response


class LogoutView(APIView):
    """POST /api/logout/ – blacklist the refresh token, delete cookies."""

    def post(self, request):
        """Invalidate the refresh token and remove both cookies."""
        raw_refresh = request.COOKIES.get('refresh_token')
        if raw_refresh:
            try:
                RefreshToken(raw_refresh).blacklist()
            except TokenError:
                pass
        response = Response({
            'detail': 'Log-Out successfully! All Tokens will be deleted. '
                      'Refresh token is now invalid.'
        })
        delete_auth_cookies(response)
        return response


class TokenRefreshView(PublicAPIView):
    """POST /api/token/refresh/ – new access cookie from refresh cookie."""

    def post(self, request):
        """Create a new access token if the refresh cookie is valid."""
        raw_refresh = request.COOKIES.get('refresh_token')
        if raw_refresh is None:
            raise AuthenticationFailed('Refresh token missing.')
        try:
            access = RefreshToken(raw_refresh).access_token
        except TokenError:
            raise InvalidToken('Refresh token is invalid or expired.')
        response = Response({'detail': 'Token refreshed'})
        set_auth_cookie(response, 'access_token', access)
        return response
