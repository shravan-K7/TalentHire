import json

from django.contrib.auth import get_user_model
from django.test import TestCase
from rest_framework.test import APIClient

from app.models import Notification

User = get_user_model()


class DRFSupportInquiryAPITests(TestCase):
    def setUp(self):
        self.drf_url = "/api/drf/support/inquiry/"
        self.legacy_url = "/api/customer/support/"

        self.user = User.objects.create_user(
            username="drf_support_customer",
            email="drf_support@talenthire.in",
            password="Password@123",
        )
        self.anon_client = APIClient()
        self.auth_client = APIClient()
        self.auth_client.force_authenticate(user=self.user)

    def test_unauthenticated_request_rejected(self):
        response = self.anon_client.post(
            self.drf_url,
            {"subject": "Need help", "message": "Please help with my account."},
            format="json",
        )
        self.assertIn(response.status_code, (401, 403))
        self.assertEqual(Notification.objects.filter(user=self.user).count(), 0)

    def test_valid_request_creates_notification(self):
        response = self.auth_client.post(
            self.drf_url,
            {
                "subject": "  Booking reschedule question  ",
                "message": "  I would like to confirm the steps to reschedule.  ",
            },
            format="json",
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.json(),
            {
                "message": "Support request submitted successfully. Our team will get back to you shortly."
            },
        )

        notifications = Notification.objects.filter(user=self.user)
        self.assertEqual(notifications.count(), 1)
        notif = notifications.first()
        self.assertEqual(notif.title, "Support Request: Booking reschedule question")
        self.assertEqual(notif.notification_type, Notification.NotificationType.GENERAL)

    def test_missing_required_fields(self):
        response = self.auth_client.post(self.drf_url, {}, format="json")
        self.assertEqual(response.status_code, 400)
        data = response.json()
        self.assertIn("subject", data)
        self.assertIn("message", data)
        self.assertEqual(Notification.objects.filter(user=self.user).count(), 0)

    def test_empty_and_whitespace_values_rejected(self):
        response = self.auth_client.post(
            self.drf_url,
            {"subject": "   ", "message": ""},
            format="json",
        )
        self.assertEqual(response.status_code, 400)
        data = response.json()
        self.assertIn("subject", data)
        self.assertIn("message", data)
        self.assertEqual(Notification.objects.filter(user=self.user).count(), 0)

    def test_max_length_validation(self):
        response = self.auth_client.post(
            self.drf_url,
            {
                "subject": "S" * 121,
                "message": "M" * 2001,
            },
            format="json",
        )
        self.assertEqual(response.status_code, 400)
        data = response.json()
        self.assertIn("subject", data)
        self.assertIn("message", data)
        self.assertEqual(Notification.objects.filter(user=self.user).count(), 0)

    def test_invalid_input_types_rejected(self):
        response = self.auth_client.post(
            self.drf_url,
            {
                "subject": 12345,
                "message": ["not", "a", "string"],
            },
            format="json",
        )
        self.assertEqual(response.status_code, 400)
        data = response.json()
        self.assertIn("subject", data)
        self.assertIn("message", data)
        self.assertEqual(Notification.objects.filter(user=self.user).count(), 0)

    def test_unsupported_http_methods_return_405(self):
        for method in ("get", "put", "patch", "delete"):
            response = getattr(self.auth_client, method)(self.drf_url)
            self.assertEqual(
                response.status_code,
                405,
                f"Expected 405 for {method.upper()}, got {response.status_code}",
            )

    def test_legacy_support_endpoint_remains_functional(self):
        session_client = APIClient()
        session_client.force_login(self.user)
        response = session_client.post(
            self.legacy_url,
            data=json.dumps(
                {"subject": "Legacy support check", "message": "Testing legacy view."}
            ),
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.json(),
            {
                "message": "Support request submitted successfully. Our team will get back to you shortly."
            },
        )
        self.assertTrue(
            Notification.objects.filter(
                user=self.user, title="Support Request: Legacy support check"
            ).exists()
        )
