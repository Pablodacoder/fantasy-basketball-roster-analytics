"""Tests for resetting a password and deleting an account."""
from django.contrib.auth import get_user_model
from django.core import mail
from django.test import TestCase

from league.models import Roster, ScoringProfile

User = get_user_model()
PASSWORD = "Hoops-and-dreams-42"
NEW_PASSWORD = "Fresh-start-2026!"


class PasswordResetTests(TestCase):

    def setUp(self):
        User.objects.create_user("isaac", "isaac@example.com", PASSWORD)

    def get_link_from_email(self):
        """Find the reset link in the email Django sent."""
        for line in mail.outbox[0].body.splitlines():
            if "/accounts/password-reset/" in line:
                return line.replace("http://testserver", "")

    def use_link(self, link):
        """Open the link and pick a new password, like a person would."""
        page = self.client.get(link, follow=True)
        form_url = page.redirect_chain[-1][0] if page.redirect_chain else link
        self.client.post(form_url, {"new_password1": NEW_PASSWORD, "new_password2": NEW_PASSWORD})

    def test_reset_link_is_emailed(self):
        self.client.post("/accounts/password-reset/", {"email": "isaac@example.com"})
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, ["isaac@example.com"])

    def test_unknown_email_gets_no_email(self):
        response = self.client.post("/accounts/password-reset/", {"email": "nobody@example.com"})
        self.assertRedirects(response, "/accounts/password-reset/sent/")   # same page as a real email
        self.assertEqual(len(mail.outbox), 0)

    def test_link_changes_the_password(self):
        self.client.post("/accounts/password-reset/", {"email": "isaac@example.com"})
        self.use_link(self.get_link_from_email())
        self.assertTrue(self.client.login(username="isaac@example.com", password=NEW_PASSWORD))

    def test_link_only_works_once(self):
        self.client.post("/accounts/password-reset/", {"email": "isaac@example.com"})
        link = self.get_link_from_email()
        self.use_link(link)
        page = self.client.get(link, follow=True).content.decode()
        self.assertIn("This link doesn't work anymore", page)


class DeleteAccountTests(TestCase):

    def setUp(self):
        self.isaac = User.objects.create_user("isaac", "isaac@example.com", PASSWORD)
        self.mike = User.objects.create_user("mike", "mike@example.com", PASSWORD)
        for user in (self.isaac, self.mike):
            Roster.objects.create(user=user, name="Main")
            ScoringProfile.objects.create(user=user, name="My league", type="points")
        self.client.force_login(self.isaac)

    def test_wrong_password_keeps_the_account(self):
        page = self.client.post("/accounts/delete/", {"password": "wrong"}).content.decode()
        self.assertIn("That password isn&#x27;t right.", page)
        self.assertTrue(User.objects.filter(username="isaac").exists())

    def test_right_password_deletes_the_account_and_only_that_account(self):
        page = self.client.post("/accounts/delete/", {"password": PASSWORD}).content.decode()
        self.assertIn("Your account was deleted", page)
        self.assertFalse(User.objects.filter(username="isaac").exists())
        self.assertFalse(Roster.objects.filter(user_id=self.isaac.id).exists())
        self.assertFalse(ScoringProfile.objects.filter(user_id=self.isaac.id).exists())
        self.assertTrue(User.objects.filter(username="mike").exists())
        self.assertEqual(Roster.objects.filter(user=self.mike).count(), 1)