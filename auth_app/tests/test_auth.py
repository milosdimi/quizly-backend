"""Tests for registration, login, logout, token refresh and cookie auth."""
from django.contrib.auth.models import User
from django.urls import reverse
from rest_framework import status
from rest_framework_simplejwt.token_blacklist.models import BlacklistedToken

from .helpers import PASSWORD, BaseAPITestCase, create_user


class RegistrationTests(BaseAPITestCase):
    """POST /api/register/"""

    def register(self, **changes):
        """Send the registration with valid data plus the given changes."""
        data = {
            'username': 'lisa', 'email': 'lisa@test.de',
            'password': PASSWORD, 'confirmed_password': PASSWORD,
        }
        data.update(changes)
        return self.client.post(reverse('register'), data, format='json')

    def test_register_success(self):
        """A new user is created with a hashed password."""
        response = self.register()
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(response.data['detail'], 'User created successfully!')
        self.assertTrue(User.objects.get(username='lisa').check_password(
            PASSWORD))

    def test_register_email_already_in_use(self):
        """A used email (any case) answers 400."""
        create_user('max')
        response = self.register(email='MAX@test.de')
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('email', response.data)

    def test_register_username_already_taken(self):
        """A used username answers 400."""
        create_user('lisa')
        response = self.register(email='other@test.de')
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('username', response.data)

    def test_register_passwords_do_not_match(self):
        """Different passwords answer 400."""
        response = self.register(confirmed_password='Other1234')
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('confirmed_password', response.data)

    def test_register_missing_fields(self):
        """An empty body names all four fields."""
        response = self.client.post(reverse('register'), {}, format='json')
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(len(response.data), 4)


class LoginTests(BaseAPITestCase):
    """POST /api/login/"""

    def setUp(self):
        """Create the user max."""
        self.user = create_user('max')

    def test_login_success_sets_http_only_cookies(self):
        """Login sets both tokens as HttpOnly cookies."""
        response = self.login()
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data['user']['id'], self.user.id)
        for name in ['access_token', 'refresh_token']:
            self.assertTrue(response.cookies[name]['httponly'])

    def test_login_wrong_password(self):
        """A wrong password answers 401 without cookies."""
        response = self.client.post(
            reverse('login'), {'username': 'max', 'password': 'Wrong123'},
            format='json',
        )
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)
        self.assertNotIn('access_token', response.cookies)

    def test_login_missing_fields(self):
        """Missing credentials answer 401."""
        response = self.client.post(reverse('login'), {}, format='json')
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)


class LogoutTests(BaseAPITestCase):
    """POST /api/logout/"""

    def setUp(self):
        """Create the user max."""
        create_user('max')

    def test_logout_success_blacklists_and_deletes_cookies(self):
        """Logout blacklists the refresh token and empties the cookies."""
        self.login()
        response = self.client.post(reverse('logout'))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(BlacklistedToken.objects.count(), 1)
        self.assertEqual(response.cookies['access_token'].value, '')
        self.assertEqual(response.cookies['refresh_token'].value, '')

    def test_logout_with_invalid_refresh_cookie(self):
        """A broken refresh cookie does not stop the logout."""
        self.login()
        self.client.cookies['refresh_token'] = 'invalid'
        response = self.client.post(reverse('logout'))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(BlacklistedToken.objects.count(), 0)

    def test_logout_not_authenticated(self):
        """Logout without login answers 401."""
        response = self.client.post(reverse('logout'))
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)


class TokenRefreshTests(BaseAPITestCase):
    """POST /api/token/refresh/"""

    def setUp(self):
        """Create the user max."""
        create_user('max')

    def test_refresh_success_sets_new_access_cookie(self):
        """A valid refresh cookie gives a new access cookie."""
        old_access = self.login().cookies['access_token'].value
        response = self.client.post(reverse('token-refresh'))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data['detail'], 'Token refreshed')
        self.assertNotEqual(response.cookies['access_token'].value,
                            old_access)

    def test_refresh_without_cookie(self):
        """Refresh without cookie answers 401."""
        response = self.client.post(reverse('token-refresh'))
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_refresh_with_invalid_cookie(self):
        """A broken refresh cookie answers 401."""
        self.client.cookies['refresh_token'] = 'invalid'
        response = self.client.post(reverse('token-refresh'))
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_refresh_with_blacklisted_token(self):
        """A refresh token is useless after logout."""
        refresh = self.login().cookies['refresh_token'].value
        self.client.post(reverse('logout'))
        self.client.cookies['refresh_token'] = refresh
        response = self.client.post(reverse('token-refresh'))
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)


class CookieAuthenticationTests(BaseAPITestCase):
    """The access cookie authenticates requests to protected endpoints."""

    def test_valid_access_cookie_is_accepted(self):
        """The access cookie from the login opens protected endpoints."""
        create_user('max')
        self.login()
        response = self.client.get(reverse('quiz-list'))
        self.assertEqual(response.status_code, status.HTTP_200_OK)

    def test_invalid_access_cookie_is_rejected(self):
        """A broken access cookie answers 401."""
        self.client.cookies['access_token'] = 'invalid'
        response = self.client.get(reverse('quiz-list'))
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)
