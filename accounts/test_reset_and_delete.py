"""Password reset (S9.4) and deleting an account."""
import re
from datetime import timedelta
from unittest import mock

from django.contrib.auth import get_user_model
from django.contrib.auth.tokens import default_token_generator
from django.core import mail
from django.test import TestCase, override_settings

from league.models import Roster, ScoringProfile

User = get_user_model()
PASSWORD = "Hoops-and-dreams-42"
NEW_PASSWORD = "Fresh-start-2026!"

FAST_HASHER = override_settings(PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"])


@FAST_HASHER
class PasswordResetTests(TestCase):

    def setUp(self):
        self.user = User.objects.create_user("isaac", "isaac@example.com", PASSWORD)

    def ask_for_link(self, email="isaac@example.com"):
        return self.client.post("/accounts/password-reset/", {"email": email})

    def link_from_email(self):
        return re.search(r"https?://[^/]+(/accounts/password-reset/\S+)", mail.outbox[-1].body).group(1)

    def use_link(self, link):
        """Open the link and pick a new password, like a person would."""
        page = self.client.get(link, follow=True)            # Django moves the token into the session
        form_url = page.redirect_chain[-1][0] if page.redirect_chain else link
        return self.client.post(form_url, {"new_password1": NEW_PASSWORD, "new_password2": NEW_PASSWORD})

    def can_log_in(self, password):
        return self.client.login(username="isaac@example.com", password=password)

    def test_reset_link_is_emailed(self):
        response = self.ask_for_link()
        self.assertRedirects(response, "/accounts/password-reset/sent/")
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, ["isaac@example.com"])
        self.assertIn("/accounts/password-reset/", mail.outbox[0].body)
        self.assertIn("expires in 1 hour", mail.outbox[0].body)

    def test_unknown_email_looks_the_same_but_sends_nothing(self):
        response = self.ask_for_link("nobody@example.com")
        self.assertRedirects(response, "/accounts/password-reset/sent/")    # same page either way
        self.assertEqual(len(mail.outbox), 0)

    def test_link_changes_the_password(self):
        self.ask_for_link()
        response = self.use_link(self.link_from_email())
        self.assertRedirects(response, "/accounts/password-reset/done/")
        self.assertTrue(self.can_log_in(NEW_PASSWORD))
        self.assertFalse(self.can_log_in(PASSWORD))

    def test_link_only_works_once(self):
        self.ask_for_link()
        link = self.link_from_email()
        self.use_link(link)
        self.client.logout()
        page = self.client.get(link, follow=True).content.decode()
        self.assertIn("This link doesn't work anymore", page)

    def test_link_expires_after_1_hour(self):
        self.ask_for_link()
        link = self.link_from_email()
        token = link.rstrip("/").split("/")[-1]
        later = default_token_generator._now() + timedelta(hours=1, minutes=1)
        with mock.patch.object(default_token_generator, "_now", return_value=later):
            self.assertFalse(default_token_generator.check_token(self.user, token))
            page = self.client.get(link, follow=True).content.decode()
        self.assertIn("This link doesn't work anymore", page)

    def test_link_still_works_at_59_minutes(self):
        self.ask_for_link()
        token = self.link_from_email().rstrip("/").split("/")[-1]
        later = default_token_generator._now() + timedelta(minutes=59)
        with mock.patch.object(default_token_generator, "_now", return_value=later):
            self.assertTrue(default_token_generator.check_token(self.user, token))

    def test_login_page_links_to_reset(self):
        page = self.client.get("/accounts/login/").content.decode()
        self.assertIn('href="/accounts/password-reset/"', page)


@FAST_HASHER
class DeleteAccountTests(TestCase):

    def setUp(self):
        self.user = User.objects.create_user("isaac", "isaac@example.com", PASSWORD)
        self.other = User.objects.create_user("mike", "mike@example.com", PASSWORD)
        for owner in (self.user, self.other):
            Roster.objects.create(user=owner, name="Main")
            ScoringProfile.objects.create(user=owner, name="My league", type="points")
        self.client.login(username="isaac@example.com", password=PASSWORD)

    def test_must_be_logged_in(self):
        self.client.logout()
        response = self.client.get("/accounts/delete/")
        self.assertRedirects(response, "/accounts/login/?next=/accounts/delete/")

    def test_wrong_password_keeps_the_account(self):
        page = self.client.post("/accounts/delete/", {"password": "wrong"}).content.decode()
        self.assertIn("That password isn&#x27;t right.", page)
        self.assertTrue(User.objects.filter(id=self.user.id).exists())

    def test_blank_password_keeps_the_account(self):
        self.client.post("/accounts/delete/", {"password": ""})
        self.assertTrue(User.objects.filter(id=self.user.id).exists())

    def test_right_password_deletes_account_rosters_and_profiles(self):
        page = self.client.post("/accounts/delete/", {"password": PASSWORD}).content.decode()
        self.assertIn("Your account was deleted", page)
        self.assertFalse(User.objects.filter(id=self.user.id).exists())
        self.assertFalse(Roster.objects.filter(user_id=self.user.id).exists())
        self.assertFalse(ScoringProfile.objects.filter(user_id=self.user.id).exists())
        self.assertNotIn("_auth_user_id", self.client.session)    # logged out too

    def test_other_users_are_not_touched(self):
        self.client.post("/accounts/delete/", {"password": PASSWORD})
        self.assertTrue(User.objects.filter(id=self.other.id).exists())
        self.assertEqual(Roster.objects.filter(user=self.other).count(), 1)
        self.assertEqual(ScoringProfile.objects.filter(user=self.other).count(), 1)

    def test_nav_name_links_to_account_page(self):
        page = self.client.get("/").content.decode()
        self.assertIn('href="/accounts/">Hi, isaac</a>', page)
        account = self.client.get("/accounts/").content.decode()
        self.assertIn("isaac@example.com", account)
        self.assertIn('href="/accounts/delete/"', account)