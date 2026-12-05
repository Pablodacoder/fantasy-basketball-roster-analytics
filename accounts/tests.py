"""Tests for signing up, logging in and out."""
from django.conf import settings
from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings

User = get_user_model()
PASSWORD = "Hoops-and-dreams-42"

# A fast password hasher just for tests. The real site
# still uses Argon2, which test_passwords_use_argon2 checks.
FAST_HASHER = override_settings(PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"])


def signup_data(**changes):
    data = {"username": "isaac", "email": "isaac@example.com",
            "password1": PASSWORD, "password2": PASSWORD}
    data.update(changes)
    return data


@FAST_HASHER
class SignUpTests(TestCase):

    def test_sign_up_creates_account_and_logs_in(self):
        response = self.client.post("/accounts/signup/", signup_data())
        self.assertRedirects(response, "/")
        self.assertTrue(User.objects.filter(username="isaac", email="isaac@example.com").exists())
        self.assertIn("_auth_user_id", self.client.session)          # logged in right away

    def test_username_email_and_password_are_required(self):
        response = self.client.post("/accounts/signup/", {})
        form = response.context["form"]
        for field in ("username", "email", "password1", "password2"):
            self.assertIn(field, form.errors)
        self.assertEqual(User.objects.count(), 0)

    def test_email_must_be_unique_ignoring_capitals(self):
        self.client.post("/accounts/signup/", signup_data())
        self.client.post("/accounts/logout/")
        response = self.client.post("/accounts/signup/", signup_data(username="other",
                                                                     email="ISAAC@Example.com"))
        self.assertIn("email", response.context["form"].errors)
        self.assertEqual(User.objects.count(), 1)

    def test_username_must_be_unique_ignoring_capitals(self):
        self.client.post("/accounts/signup/", signup_data())
        self.client.post("/accounts/logout/")
        response = self.client.post("/accounts/signup/", signup_data(username="ISAAC",
                                                                     email="other@example.com"))
        self.assertIn("username", response.context["form"].errors)
        self.assertEqual(User.objects.count(), 1)

    def test_logged_in_user_is_sent_home(self):
        self.client.post("/accounts/signup/", signup_data())
        self.assertRedirects(self.client.get("/accounts/signup/"), "/")


@FAST_HASHER
class LoginTests(TestCase):

    def setUp(self):
        self.user = User.objects.create_user("isaac", "isaac@example.com", PASSWORD)

    def login(self, email, password):
        return self.client.post("/accounts/login/", {"username": email, "password": password})

    def test_log_in_with_email_any_capitals(self):
        response = self.login("ISAAC@example.com", PASSWORD)
        self.assertRedirects(response, "/")
        self.assertEqual(int(self.client.session["_auth_user_id"]), self.user.id)

    def test_wrong_password_and_unknown_email_get_the_same_message(self):
        wrong_password = self.login("isaac@example.com", "nope").context["form"].non_field_errors()
        unknown_email = self.login("nobody@example.com", PASSWORD).context["form"].non_field_errors()
        self.assertEqual(wrong_password, unknown_email)             # never says which part was wrong
        self.assertEqual(list(wrong_password), ["Wrong email or password."])

    def test_two_accounts_with_same_email_in_different_capitals_dont_crash(self):
        # Can happen if someone makes an account in the admin. Login should fail politely.
        User.objects.create_user("twin", "ISAAC@EXAMPLE.COM", PASSWORD)
        response = self.login("isaac@example.com", PASSWORD)
        self.assertEqual(response.status_code, 200)
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_logout(self):
        self.login("isaac@example.com", PASSWORD)
        self.assertRedirects(self.client.post("/accounts/logout/"), "/")
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_session_ends_after_30_idle_minutes_and_resets_on_activity(self):
        self.login("isaac@example.com", PASSWORD)
        self.assertEqual(self.client.session.get_expiry_age(), 30 * 60)
        self.assertTrue(settings.SESSION_SAVE_EVERY_REQUEST)        # each visit restarts the 30 minutes
        response = self.client.get("/")
        self.assertEqual(response.cookies[settings.SESSION_COOKIE_NAME]["max-age"], 30 * 60)

    def test_nav_shows_name_and_logout_when_logged_in(self):
        self.login("isaac@example.com", PASSWORD)
        page = self.client.get("/").content.decode()
        self.assertIn("Hi, isaac", page)
        self.assertIn("Log out", page)


class PasswordStorageTests(TestCase):

    def test_passwords_use_argon2(self):
        self.assertEqual(settings.PASSWORD_HASHERS[0], "django.contrib.auth.hashers.Argon2PasswordHasher")