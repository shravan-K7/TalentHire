from datetime import timedelta

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import TestCase
from django.utils import timezone

from app.models import (
    AccountDeactivationRequest,
    ArtistProfile,
    Booking,
    Category,
    Notification,
)


User = get_user_model()


class AccountDeactivationApprovalTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_user(
            username="deact_admin",
            email="deact_admin@example.com",
            password="AdminPassword123!",
            is_staff=True,
        )
        self.customer = User.objects.create_user(
            username="deact_cust",
            email="deact_cust@example.com",
            password="CustPassword123!",
        )
        self.customer2 = User.objects.create_user(
            username="deact_cust2",
            email="deact_cust2@example.com",
            password="CustPassword123!",
        )
        self.cat = Category.objects.create(name="Test Singers")
        self.artist_user = User.objects.create_user(
            username="deact_artist",
            email="deact_artist@example.com",
            password="ArtistPassword123!",
        )
        self.artist = ArtistProfile.objects.create(
            user=self.artist_user,
            stage_name="Test Singer",
            category=self.cat,
            location="Kochi",
            starting_price=10000,
            is_verified=True,
        )

    def test_submit_requires_valid_password_and_creates_admin_notification(self):
        self.client.force_login(self.customer)

        bad = self.client.post(
            "/api/customer/deactivate/",
            {"password": "WrongPassword!", "confirm": True},
            content_type="application/json",
        )
        self.assertEqual(bad.status_code, 400)

        ok = self.client.post(
            "/api/customer/deactivate/",
            {"password": "CustPassword123!", "reason": "Taking a break", "confirm": True},
            content_type="application/json",
        )
        self.assertEqual(ok.status_code, 200)
        data = ok.json()
        self.assertIn("7 days", data["message"])
        self.assertEqual(data["deactivation_request"]["status"], "pending")
        self.assertEqual(AccountDeactivationRequest.objects.filter(user=self.customer).count(), 1)
        self.assertTrue(
            Notification.objects.filter(user=self.admin, title="Account Deactivation Request").exists()
        )

        # Idempotent duplicate submit returns same pending request
        dup = self.client.post(
            "/api/customer/deactivate/",
            {"password": "CustPassword123!", "confirm": True},
            content_type="application/json",
        )
        self.assertEqual(dup.status_code, 200)
        self.assertEqual(AccountDeactivationRequest.objects.filter(user=self.customer).count(), 1)

        # User can cancel pending request
        cancel = self.client.post(
            "/api/customer/deactivate/cancel/",
            {},
            content_type="application/json",
        )
        self.assertEqual(cancel.status_code, 200)
        self.assertEqual(cancel.json()["deactivation_request"]["status"], "cancelled")

    def test_admin_permissions_reject_and_approve(self):
        # Non-admin blocked
        self.client.force_login(self.customer)
        res_forbidden = self.client.get("/api/admin/deactivation-requests/")
        self.assertEqual(res_forbidden.status_code, 403)

        self.client.post(
            "/api/customer/deactivate/",
            {"password": "CustPassword123!", "confirm": True},
            content_type="application/json",
        )
        req = AccountDeactivationRequest.objects.get(user=self.customer)

        # Admin rejects
        self.client.force_login(self.admin)
        rej = self.client.post(
            f"/api/admin/deactivation-requests/{req.id}/respond/",
            {"action": "reject", "admin_notes": "Pending refund"},
            content_type="application/json",
        )
        self.assertEqual(rej.status_code, 200)
        req.refresh_from_db()
        self.assertEqual(req.status, AccountDeactivationRequest.Status.REJECTED)
        self.customer.refresh_from_db()
        self.assertTrue(self.customer.is_active)

        # Customer with booking -> approved deactivation anonymizes & disables while keeping booking intact
        Booking.objects.create(
            customer=self.customer2,
            artist=self.artist,
            event_type="Wedding",
            event_date=timezone.now() + timedelta(days=15),
            event_location="Kochi",
            status=Booking.Status.PENDING,
        )
        self.client.force_login(self.customer2)
        self.client.post(
            "/api/customer/deactivate/",
            {"password": "CustPassword123!", "confirm": True},
            content_type="application/json",
        )
        req2 = AccountDeactivationRequest.objects.get(user=self.customer2)

        self.client.force_login(self.admin)
        app = self.client.post(
            f"/api/admin/deactivation-requests/{req2.id}/respond/",
            {"action": "approve"},
            content_type="application/json",
        )
        self.assertEqual(app.status_code, 200)
        req2.refresh_from_db()
        self.assertEqual(req2.status, AccountDeactivationRequest.Status.APPROVED)
        self.customer2.refresh_from_db()
        self.assertFalse(self.customer2.is_active)
        self.assertEqual(Booking.objects.filter(customer=self.customer2).count(), 1)

    def test_auto_delete_after_7_days_when_unreviewed(self):
        self.client.force_login(self.customer)
        self.client.post(
            "/api/customer/deactivate/",
            {"password": "CustPassword123!", "confirm": True},
            content_type="application/json",
        )
        req = AccountDeactivationRequest.objects.get(user=self.customer)
        req.scheduled_deletion_at = timezone.now() - timedelta(hours=1)
        req.save(update_fields=["scheduled_deletion_at"])

        call_command("process_deactivation_requests")
        req.refresh_from_db()
        self.assertEqual(req.status, AccountDeactivationRequest.Status.AUTO_DELETED)
        self.assertFalse(User.objects.filter(username="deact_cust").exists())
