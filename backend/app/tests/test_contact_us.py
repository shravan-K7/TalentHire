import json
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import Client, TestCase

from app.models import ContactMessage

User = get_user_model()


class ContactUsTests(TestCase):
    def setUp(self):
        cache.clear()
        self.client = Client()
        self.admin_user = User.objects.create_user(
            username="contact_admin", email="admin@talenthire.local", password="Password123!", is_staff=True
        )
        self.cust_a = User.objects.create_user(
            username="contact_cust_a", email="custa@example.com", password="Password123!"
        )
        self.cust_b = User.objects.create_user(
            username="contact_cust_b", email="custb@example.com", password="Password123!"
        )

    @patch("app.services.email_service.send_contact_admin_notification_email")
    @patch("app.services.email_service.send_contact_acknowledgement_email")
    def test_guest_submission_and_emails(self, mock_ack, mock_admin_notify):
        mock_ack.return_value = (True, None)
        mock_admin_notify.return_value = (True, None)

        res = self.client.post(
            "/api/contact/submit/",
            data=json.dumps(
                {
                    "full_name": "Guest Visitor",
                    "email": "guest@example.com",
                    "category": "general_enquiry",
                    "message": "Hello TalentHire team, I have a question about booking artists.",
                }
            ),
            content_type="application/json",
        )
        self.assertEqual(res.status_code, 201)
        sub = res.json()["submission"]
        self.assertTrue(sub["reference_number"].startswith("TH-CON-"))
        self.assertEqual(ContactMessage.objects.count(), 1)
        mock_ack.assert_called_once()
        mock_admin_notify.assert_called_once()

    def test_validation_and_honeypot_spam_protection(self):
        # Honeypot filled
        spam_res = self.client.post(
            "/api/contact/submit/",
            data=json.dumps(
                {
                    "full_name": "Spam Bot",
                    "email": "bot@example.com",
                    "category": "general_enquiry",
                    "message": "This is a spam message with honeypot filled.",
                    "website": "http://spam.example.com",
                }
            ),
            content_type="application/json",
        )
        self.assertEqual(spam_res.status_code, 400)

        # Invalid email & short message & invalid category
        bad_email = self.client.post(
            "/api/contact/submit/",
            data=json.dumps(
                {
                    "full_name": "Valid Name",
                    "email": "not-an-email",
                    "category": "general_enquiry",
                    "message": "Valid length message here.",
                }
            ),
            content_type="application/json",
        )
        self.assertEqual(bad_email.status_code, 400)

        bad_cat = self.client.post(
            "/api/contact/submit/",
            data=json.dumps(
                {
                    "full_name": "Valid Name",
                    "email": "valid@example.com",
                    "category": "nonexistent_category",
                    "message": "Valid length message here.",
                }
            ),
            content_type="application/json",
        )
        self.assertEqual(bad_cat.status_code, 400)

        short_msg = self.client.post(
            "/api/contact/submit/",
            data=json.dumps(
                {
                    "full_name": "Valid Name",
                    "email": "valid@example.com",
                    "category": "other",
                    "message": "Too short",
                }
            ),
            content_type="application/json",
        )
        self.assertEqual(short_msg.status_code, 400)

    @patch("app.services.email_service.send_contact_admin_notification_email", side_effect=RuntimeError("SMTP down"))
    @patch("app.services.email_service.send_contact_acknowledgement_email", side_effect=RuntimeError("SMTP down"))
    def test_email_failure_does_not_lose_submission_and_duplicate_blocked(self, _mock_ack, _mock_admin):
        payload = {
            "full_name": "Resilient User",
            "email": "resilient@example.com",
            "category": "booking_issue",
            "message": "My booking payment did not reflect yet, please check.",
        }
        res1 = self.client.post(
            "/api/contact/submit/",
            data=json.dumps(payload),
            content_type="application/json",
        )
        self.assertEqual(res1.status_code, 201)
        self.assertEqual(ContactMessage.objects.count(), 1)

        # Duplicate within 5 minutes is blocked with 409
        res2 = self.client.post(
            "/api/contact/submit/",
            data=json.dumps(payload),
            content_type="application/json",
        )
        self.assertEqual(res2.status_code, 409)
        self.assertEqual(ContactMessage.objects.count(), 1)

    def test_authenticated_submission_privacy_and_admin_workflow(self):
        # Guest cannot view my-submissions
        self.assertEqual(self.client.get("/api/contact/my-submissions/").status_code, 401)

        # Customer A submits
        self.client.force_login(self.cust_a)
        res_a = self.client.post(
            "/api/contact/submit/",
            data=json.dumps(
                {
                    "full_name": "Customer A",
                    "email": "custa@example.com",
                    "category": "payment_refund_issue",
                    "message": "Checking refund timeline for my cancelled event.",
                }
            ),
            content_type="application/json",
        )
        self.assertEqual(res_a.status_code, 201)
        msg_id = res_a.json()["submission"]["id"]

        # Customer B cannot see Customer A's submission
        self.client.force_login(self.cust_b)
        b_list = self.client.get("/api/contact/my-submissions/").json()
        self.assertEqual(b_list["count"], 0)
        # Customer B cannot access admin endpoints
        self.assertEqual(self.client.get("/api/admin/contact-messages/").status_code, 403)

        # Admin inspects, adds internal notes, updates status, and sends response
        self.client.force_login(self.admin_user)
        admin_list = self.client.get("/api/admin/contact-messages/?status=new&category=payment_refund_issue")
        self.assertEqual(admin_list.status_code, 200)
        self.assertEqual(admin_list.json()["total_count"], 1)

        with patch("app.services.email_service.send_contact_admin_response_email", return_value=(True, None)) as mock_reply:
            upd = self.client.post(
                f"/api/admin/contact-messages/{msg_id}/update/",
                data=json.dumps(
                    {
                        "status": "resolved",
                        "admin_notes": "Secret internal moderator note",
                        "admin_response": "Your 100% refund has been processed via Razorpay.",
                        "send_response": True,
                    }
                ),
                content_type="application/json",
            )
            self.assertEqual(upd.status_code, 200)
            self.assertTrue(upd.json()["email_sent"])
            mock_reply.assert_called_once()

        # Customer A sees admin_response, NEVER admin_notes
        self.client.force_login(self.cust_a)
        a_list = self.client.get("/api/contact/my-submissions/").json()
        self.assertEqual(a_list["count"], 1)
        sub_item = a_list["submissions"][0]
        self.assertEqual(sub_item["status"], "resolved")
        self.assertIn("Razorpay", sub_item["admin_response"])
        self.assertNotIn("admin_notes", sub_item)
