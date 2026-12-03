import json
import smtplib
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core import mail
from django.db import transaction
from django.test import Client, TestCase, override_settings
from django.urls import reverse

from app.services.email_service import send_email, send_welcome_email, verify_smtp_connection

User = get_user_model()


class EmailServiceTests(TestCase):
    @override_settings(
        MAILERS={"default": {"BACKEND": "django.core.mail.backends.locmem.EmailBackend"}},
        DEFAULT_FROM_EMAIL="TalentHire <noreply@talenthire.local>",
    )
    def test_send_email_plain_and_html_success(self):
        ok, err = send_email(
            subject="TalentHire Test",
            recipient_list=["test@example.com"],
            message="Hello plain",
            html_message="<p>Hello HTML</p>",
        )
        self.assertTrue(ok)
        self.assertIsNone(err)
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].subject, "TalentHire Test")
        self.assertEqual(mail.outbox[0].to, ["test@example.com"])
        self.assertEqual(mail.outbox[0].alternatives[0][0], "<p>Hello HTML</p>")

    @override_settings(
        MAILERS={
            "default": {
                "BACKEND": "django.core.mail.backends.smtp.EmailBackend",
                "OPTIONS": {
                    "host": "smtp.gmail.com",
                    "port": 587,
                    "use_tls": True,
                    "use_ssl": False,
                    "timeout": 20,
                    "username": "",
                    "password": "",
                },
            }
        },
    )
    def test_send_email_missing_smtp_credentials_fails_gracefully(self):
        ok, err = send_email(
            subject="Missing Creds",
            recipient_list="test@example.com",
            message="Body",
        )
        self.assertFalse(ok)
        self.assertIn("not configured", err)

    @override_settings(
        MAILERS={
            "default": {
                "BACKEND": "django.core.mail.backends.smtp.EmailBackend",
                "OPTIONS": {
                    "host": "smtp.gmail.com",
                    "port": 587,
                    "use_tls": True,
                    "use_ssl": False,
                    "timeout": 20,
                    "username": "bot@gmail.com",
                    "password": "app_password_16ch",
                },
            }
        },
    )
    @patch("app.services.email_service.EmailMultiAlternatives.send", side_effect=smtplib.SMTPAuthenticationError(535, b"Auth failed"))
    def test_send_email_smtp_auth_error_handled_without_crashing(self, _mock_send):
        ok, err = send_email(
            subject="Auth Fail",
            recipient_list=["test@example.com"],
            message="Body",
        )
        self.assertFalse(ok)
        self.assertIn("authentication failed", err.lower())
        self.assertNotIn("app_password_16ch", err)

    @override_settings(
        MAILERS={
            "default": {
                "BACKEND": "django.core.mail.backends.smtp.EmailBackend",
                "OPTIONS": {
                    "host": "smtp.gmail.com",
                    "port": 587,
                    "username": "",
                    "password": "",
                },
            }
        },
    )
    def test_verify_smtp_connection_missing_credentials(self):
        ok, msg = verify_smtp_connection()
        self.assertFalse(ok)
        self.assertIn("not configured", msg)


class WelcomeEmailIntegrationTests(TestCase):
    def setUp(self):
        self.client = Client()

    @override_settings(
        MAILERS={"default": {"BACKEND": "django.core.mail.backends.locmem.EmailBackend"}},
        DEFAULT_FROM_EMAIL="TalentHire <noreply@talenthire.local>",
    )
    def test_customer_registration_sends_customer_welcome_email(self):
        with self.captureOnCommitCallbacks(execute=True):
            res = self.client.post(
                reverse("register"),
                data=json.dumps({
                    "username": "cust_welcome_1",
                    "email": "cust_welcome_1@example.com",
                    "password": "StrongPassword123!",
                    "role": "customer",
                }),
                content_type="application/json",
            )
        self.assertEqual(res.status_code, 201)
        self.assertEqual(len(mail.outbox), 1)
        msg = mail.outbox[0]
        self.assertEqual(msg.to, ["cust_welcome_1@example.com"])
        self.assertIn("Discover & Book", msg.subject)
        html_body = msg.alternatives[0][0]
        self.assertIn("Explore Artists", html_body)
        self.assertIn("/artists", html_body)
        self.assertIn("#FF5722", html_body)

    @override_settings(
        MAILERS={"default": {"BACKEND": "django.core.mail.backends.locmem.EmailBackend"}},
        DEFAULT_FROM_EMAIL="TalentHire <noreply@talenthire.local>",
    )
    def test_artist_registration_sends_artist_welcome_email(self):
        with self.captureOnCommitCallbacks(execute=True):
            res = self.client.post(
                reverse("register"),
                data=json.dumps({
                    "username": "art_welcome_1",
                    "email": "art_welcome_1@example.com",
                    "password": "StrongPassword123!",
                    "role": "artist",
                }),
                content_type="application/json",
            )
        self.assertEqual(res.status_code, 201)
        self.assertEqual(len(mail.outbox), 1)
        msg = mail.outbox[0]
        self.assertEqual(msg.to, ["art_welcome_1@example.com"])
        self.assertIn("Artist Studio", msg.subject)
        html_body = msg.alternatives[0][0]
        self.assertIn("Go to Artist Dashboard", html_body)
        self.assertIn("/profile", html_body)

    @override_settings(
        MAILERS={"default": {"BACKEND": "django.core.mail.backends.locmem.EmailBackend"}},
    )
    def test_failed_registration_does_not_send_welcome_email(self):
        with self.captureOnCommitCallbacks(execute=True):
            res = self.client.post(
                reverse("register"),
                data=json.dumps({
                    "username": "bad_user",
                    "email": "not-an-email",
                    "password": "StrongPassword123!",
                    "role": "customer",
                }),
                content_type="application/json",
            )
        self.assertEqual(res.status_code, 400)
        self.assertEqual(len(mail.outbox), 0)

    @override_settings(
        MAILERS={"default": {"BACKEND": "django.core.mail.backends.locmem.EmailBackend"}},
    )
    def test_rolled_back_transaction_does_not_send_welcome_email(self):
        with self.captureOnCommitCallbacks(execute=True):
            try:
                with transaction.atomic():
                    user = User.objects.create_user(
                        username="rollback_user",
                        email="rollback@example.com",
                        password="StrongPassword123!",
                    )
                    transaction.on_commit(lambda: send_welcome_email(user, "customer"))
                    raise RuntimeError("Simulated rollback")
            except RuntimeError:
                pass
        self.assertEqual(len(mail.outbox), 0)

    @override_settings(
        MAILERS={
            "default": {
                "BACKEND": "django.core.mail.backends.smtp.EmailBackend",
                "OPTIONS": {
                    "host": "smtp.gmail.com",
                    "port": 587,
                    "username": "bot@gmail.com",
                    "password": "app_password_16ch",
                },
            }
        },
    )
    @patch(
        "app.services.email_service.EmailMultiAlternatives.send",
        side_effect=smtplib.SMTPException("SMTP down"),
    )
    def test_email_delivery_failure_does_not_break_registration(self, _mock_send):
        with self.captureOnCommitCallbacks(execute=True):
            res = self.client.post(
                reverse("register"),
                data=json.dumps({
                    "username": "resilient_user",
                    "email": "resilient@example.com",
                    "password": "StrongPassword123!",
                    "role": "customer",
                }),
                content_type="application/json",
            )
        self.assertEqual(res.status_code, 201)
        self.assertTrue(User.objects.filter(username="resilient_user").exists())
