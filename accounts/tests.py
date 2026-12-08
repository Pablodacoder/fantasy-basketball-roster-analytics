"""Tests for signing up, logging in, and logging out."""
from django.conf import settings
from django.contrib.auth import get_user_model
from django.test import TestCase

User = get_user_model()
PASSWORD = "Hoops-and-dreams-42"


class AccountTests(TestCase):

    def sign_up(self, username="isaac", email="isaac@example.com"):
        return self.client.post("/accounts/signup/", {"username": username, "email": email,
                                                      "password1": PASSWORD, "password2": PASSWORD})

    def log_in(self, email, password):
        return self.client.post("/accounts/login/", {"username": email, "password": password})

    def test_sign_up_creates_account_and_logs_in(self):
        response = self.sign_up()
        self.assertRedirects(response, "/")
        self.assertTrue(User.objects.filter(username="isaac").exists())
        self.assertIn("Hi, isaac", self.client.get("/").content.decode())

    def test_email_must_be_unique(self):
        self.sign_up()
        self.client.post("/accounts/logout/")
        self.sign_up(username="other", email="ISAAC@example.com")
        self.assertEqual(User.objects.count(), 1)

    def test_log_in_with_email(self):
        User.objects.create_user("isaac", "isaac@example.com", PASSWORD)
        response = self.log_in("isaac@example.com", PASSWORD)
        self.assertRedirects(response, "/")

    def test_wrong_password_and_unknown_email_get_the_same_message(self):
        User.objects.create_user("isaac", "isaac@example.com", PASSWORD)
        wrong_password = self.log_in("isaac@example.com", "nope").content.decode()
        unknown_email = self.log_in("nobody@example.com", PASSWORD).content.decode()
        self.assertIn("Wrong email or password.", wrong_password)
        self.assertIn("Wrong email or password.", unknown_email)

    def test_two_accounts_with_the_same_email_dont_crash_the_login(self):
        # This can happen if someone makes an account in the admin
        User.objects.create_user("isaac", "isaac@example.com", PASSWORD)
        User.objects.create_user("twin", "ISAAC@EXAMPLE.COM", PASSWORD)
        response = self.log_in("isaac@example.com", PASSWORD)
        self.assertEqual(response.status_code, 200)

    def test_log_out(self):
        self.sign_up()
        self.client.post("/accounts/logout/")
        self.assertIn("Log in", self.client.get("/").content.decode())

    def test_session_ends_after_30_minutes(self):
        self.assertEqual(settings.SESSION_COOKIE_AGE, 30 * 60)
        self.assertTrue(settings.SESSION_SAVE_EVERY_REQUEST)   # each visit starts the 30 minutes again