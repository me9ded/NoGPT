import re

from django.contrib.auth import get_user_model
from django.core import mail
from django.test import TestCase, override_settings
from django.urls import reverse

from nogpt.testing import PASSWORD, make_user, test_settings

User = get_user_model()


@test_settings
class RegistrationTests(TestCase):
    url = reverse("account_signup")

    def signup(self, email="new@example.com", password1=PASSWORD, password2=PASSWORD):
        return self.client.post(self.url, {"email": email, "password1": password1, "password2": password2})

    def test_signup_page_renders(self):
        response = self.client.get(self.url)
        self.assertContains(response, 'name="email"')
        self.assertContains(response, "csrfmiddlewaretoken")

    def test_signup_creates_user_with_hashed_password_and_logs_in(self):
        response = self.signup()
        self.assertRedirects(response, reverse("dashboard:home"), fetch_redirect_response=False)
        user = User.objects.get(email="new@example.com")
        self.assertNotEqual(user.password, PASSWORD)
        self.assertTrue(user.password.startswith(("pbkdf2_", "argon2", "bcrypt", "scrypt")))
        self.assertTrue(user.check_password(PASSWORD))
        self.assertEqual(int(self.client.session["_auth_user_id"]), user.pk)

    def test_weak_password_is_rejected(self):
        response = self.signup(password1="password", password2="password")
        self.assertEqual(response.status_code, 200)
        self.assertFalse(User.objects.exists())
        self.assertContains(response, "too common")

    def test_mismatched_passwords_are_rejected(self):
        response = self.signup(password2=PASSWORD + "x")
        self.assertEqual(response.status_code, 200)
        self.assertFalse(User.objects.exists())

    def test_invalid_email_is_rejected(self):
        response = self.signup(email="not-an-email")
        self.assertEqual(response.status_code, 200)
        self.assertFalse(User.objects.exists())

    def test_duplicate_email_is_rejected(self):
        make_user("taken@example.com")
        self.signup(email="taken@example.com")
        self.assertEqual(User.objects.filter(email__iexact="taken@example.com").count(), 1)


@test_settings
class LoginLogoutTests(TestCase):
    def setUp(self):
        self.user = make_user("alice@example.com")

    def test_login_with_email_and_password(self):
        response = self.client.post(
            reverse("account_login"), {"login": "alice@example.com", "password": PASSWORD}
        )
        self.assertRedirects(response, reverse("dashboard:home"), fetch_redirect_response=False)
        self.assertEqual(int(self.client.session["_auth_user_id"]), self.user.pk)

    def test_wrong_password_shows_error(self):
        response = self.client.post(
            reverse("account_login"), {"login": "alice@example.com", "password": "wrong-password"}
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "errorlist")
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_logout_requires_post(self):
        self.client.force_login(self.user)
        self.client.get(reverse("account_logout"))
        self.assertIn("_auth_user_id", self.client.session)
        response = self.client.post(reverse("account_logout"))
        self.assertRedirects(response, reverse("dashboard:landing"), fetch_redirect_response=False)
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_dashboard_requires_login(self):
        response = self.client.get(reverse("dashboard:home"))
        self.assertRedirects(
            response, f"{reverse('account_login')}?next={reverse('dashboard:home')}", fetch_redirect_response=False
        )

    def test_google_button_hidden_without_credentials(self):
        response = self.client.get(reverse("account_login"))
        self.assertNotContains(response, "Google")


@test_settings
class PasswordResetTests(TestCase):
    def setUp(self):
        self.user = make_user("bob@example.com")

    def test_full_password_reset_flow(self):
        response = self.client.post(reverse("account_reset_password"), {"email": "bob@example.com"})
        self.assertRedirects(response, reverse("account_reset_password_done"), fetch_redirect_response=False)
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, ["bob@example.com"])

        link = re.search(r"https?://[^/\s]+(/accounts/password/reset/key/\S+/)", mail.outbox[0].body).group(1)
        response = self.client.get(link, follow=True)
        set_url = response.redirect_chain[-1][0] if response.redirect_chain else link
        new_password = "Another-Strong-Pass-77"
        response = self.client.post(set_url, {"password1": new_password, "password2": new_password})
        self.assertEqual(response.status_code, 302)

        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password(new_password))
        self.assertFalse(self.user.check_password(PASSWORD))

    def test_unknown_email_does_not_reveal_account_existence(self):
        response = self.client.post(reverse("account_reset_password"), {"email": "nobody@example.com"})
        self.assertRedirects(response, reverse("account_reset_password_done"), fetch_redirect_response=False)


@test_settings
class LoginRateLimitTests(TestCase):
    @override_settings(ACCOUNT_RATE_LIMITS={"login_failed": "3/m/ip"})
    def test_repeated_failed_logins_are_throttled(self):
        make_user("carol@example.com")
        for _ in range(3):
            self.client.post(reverse("account_login"), {"login": "carol@example.com", "password": "nope"})
        # Even the correct password is refused while throttled.
        response = self.client.post(reverse("account_login"), {"login": "carol@example.com", "password": PASSWORD})
        self.assertContains(response, "Too many failed login attempts")
        self.assertNotIn("_auth_user_id", self.client.session)


@test_settings
class SecurityHeaderTests(TestCase):
    def test_security_headers_present(self):
        response = self.client.get(reverse("dashboard:landing"))
        self.assertEqual(response.status_code, 200)
        self.assertIn("default-src 'self'", response["Content-Security-Policy"])
        self.assertIn("frame-ancestors 'none'", response["Content-Security-Policy"])
        self.assertEqual(response["X-Frame-Options"], "DENY")
        self.assertEqual(response["X-Content-Type-Options"], "nosniff")
        self.assertEqual(response["Referrer-Policy"], "same-origin")


class UserModelTests(TestCase):
    def test_str_is_email(self):
        self.assertEqual(str(make_user("dave@example.com")), "dave@example.com")

    def test_str_falls_back_to_username(self):
        self.assertEqual(str(User(username="erin", email="")), "erin")
