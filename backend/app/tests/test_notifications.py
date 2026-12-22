import datetime
import json
import smtplib
from decimal import Decimal
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core import mail
from django.db import transaction
from django.test import Client, TestCase, override_settings
from django.utils import timezone

from app.models import (
    ArtistProfile,
    ArtistServiceDistrict,
    Booking,
    Category,
    CollaborationPackage,
    CollaborationTeam,
    CollaborationTeamMember,
    Country,
    District,
    EmailNotificationLog,
    Payment,
    Refund,
    State,
    TeamBooking,
    TeamBookingMemberConfirmation,
)
from app.services.notification_service import (
    notify_booking_accepted,
    notify_booking_created,
    notify_payment_success,
    notify_team_booking_created,
    schedule_notification,
    send_pending_member_confirmation_reminders,
)
from app.views import (
    check_and_expire_reservations,
    check_and_expire_team_reservations,
    dispatch_payment_success_notifications,
    dispatch_refund_notifications,
)

User = get_user_model()

LOCMEM_MAILER = {
    "default": {
        "BACKEND": "django.core.mail.backends.locmem.EmailBackend",
    }
}


@override_settings(MAILERS=LOCMEM_MAILER, DEFAULT_FROM_EMAIL="noreply@talenthire.test")
class EmailNotificationSystemTests(TestCase):
    def setUp(self):
        self.client = Client()
        self.category = Category.objects.create(name="Live Band")

        self.customer = User.objects.create_user(
            username="cust_notif",
            email="customer@example.com",
            password="Password123!",
            first_name="Aarav",
            last_name="Mehta",
        )
        self.artist_user = User.objects.create_user(
            username="art_notif",
            email="artist@example.com",
            password="Password123!",
            first_name="Riya",
            last_name="Sen",
        )
        self.artist = ArtistProfile.objects.create(
            user=self.artist_user,
            stage_name="Riya Live",
            category=self.category,
            starting_price=Decimal("5000.00"),
            location="Mumbai",
            is_active=True,
            is_verified=True,
        )
        self.other_customer = User.objects.create_user(
            username="other_cust",
            email="othercust@example.com",
            password="Password123!",
        )
        self.member_user = User.objects.create_user(
            username="member_notif",
            email="member@example.com",
            password="Password123!",
        )
        self.member_artist = ArtistProfile.objects.create(
            user=self.member_user,
            stage_name="Kabir Percussion",
            category=self.category,
            starting_price=Decimal("3000.00"),
            location="Mumbai",
            is_active=True,
            is_verified=True,
        )
        self.unrelated_user = User.objects.create_user(
            username="unrelated_art",
            email="unrelated@example.com",
            password="Password123!",
        )
        self.unrelated_artist = ArtistProfile.objects.create(
            user=self.unrelated_user,
            stage_name="Unrelated Solo",
            category=self.category,
            starting_price=Decimal("4000.00"),
            location="Delhi",
            is_active=True,
            is_verified=True,
        )

        # Shared authoritative service district for collaboration eligibility
        self.india, _ = Country.objects.get_or_create(name="India", code="IN")
        self.maharashtra, _ = State.objects.get_or_create(
            country=self.india,
            name="Maharashtra",
            code="MH",
        )
        self.mumbai_district, _ = District.objects.get_or_create(
            state=self.maharashtra,
            name="Mumbai Suburban",
        )
        ArtistServiceDistrict.objects.create(artist=self.artist, district=self.mumbai_district)
        ArtistServiceDistrict.objects.create(artist=self.member_artist, district=self.mumbai_district)

        self.future_dt = timezone.now() + datetime.timedelta(days=10)
        self.future_day = self.future_dt.date()

    def _create_booking(self, customer=None, status=Booking.Status.PENDING, agreed_price=None):
        b = Booking.objects.create(
            customer=customer or self.customer,
            artist=self.artist,
            event_type="Wedding Reception",
            event_date=self.future_dt,
            event_day=self.future_day,
            event_location="Andheri West, Mumbai",
            event_area="Andheri West",
            venue_name="Grand Ballroom",
            customer_phone="9876543210",
            performance_duration="2 hours",
            expected_audience_size=150,
            customer_budget=Decimal("6000.00"),
            agreed_price=agreed_price,
            status=status,
        )
        Payment.objects.create(
            booking=b,
            amount=agreed_price or Decimal("0.00"),
            commission_percentage=Decimal("8.00"),
            commission_amount=Decimal("0.00"),
            artist_amount=Decimal("0.00"),
            status=Payment.Status.PENDING,
        )
        return b

    # 1 & 2. Customer & Artist Welcome Emails
    def test_customer_and_artist_welcome_emails(self):
        with self.captureOnCommitCallbacks(execute=True):
            res1 = self.client.post(
                "/api/auth/register/",
                data=json.dumps({
                    "username": "newcust_w",
                    "email": "newcust_w@example.com",
                    "password": "StrongPassword123!",
                    "role": "customer",
                }),
                content_type="application/json",
            )
            self.assertEqual(res1.status_code, 201)

            res2 = self.client.post(
                "/api/auth/register/",
                data=json.dumps({
                    "username": "newart_w",
                    "email": "newart_w@example.com",
                    "password": "StrongPassword123!",
                    "role": "artist",
                }),
                content_type="application/json",
            )
            self.assertEqual(res2.status_code, 201)

        recipients = [m.to[0] for m in mail.outbox]
        self.assertIn("newcust_w@example.com", recipients)
        self.assertIn("newart_w@example.com", recipients)

    # 3. Booking Created (Customer & Artist) + No Phone Exposure + HTML Escaping
    def test_booking_created_emails_and_privacy(self):
        self.client.force_login(self.customer)
        with self.captureOnCommitCallbacks(execute=True):
            res = self.client.post(
                "/api/bookings/",
                data=json.dumps({
                    "artist_id": self.artist.id,
                    "event_type": "<script>alert(1)</script> Gala",
                    "event_date": (timezone.now() + datetime.timedelta(days=12)).strftime("%Y-%m-%d"),
                    "event_time": "19:00",
                    "event_area": "Bandra West",
                    "venue_name": "Taj Lands End",
                    "customer_phone": "9988776655",
                    "performance_duration": "2 hours",
                    "expected_audience_size": 100,
                    "agreed_price": "6000",
                }),
                content_type="application/json",
            )
        self.assertEqual(res.status_code, 201)
        self.assertEqual(len(mail.outbox), 2)
        recipients = {m.to[0]: m for m in mail.outbox}
        self.assertIn("customer@example.com", recipients)
        self.assertIn("artist@example.com", recipients)
        # Ensure private customer phone is not exposed and HTML is escaped
        for msg in mail.outbox:
            self.assertNotIn("9988776655", msg.body)
            html_alt = msg.alternatives[0][0]
            self.assertNotIn("9988776655", html_alt)
            self.assertNotIn("<script>alert(1)</script>", html_alt)
            self.assertIn("&lt;script&gt;alert(1)&lt;/script&gt;", html_alt)

    # 4. Booking Accepted + Competing Booking Unavailable
    def test_booking_accepted_and_competing_unavailable_emails(self):
        b1 = self._create_booking(customer=self.customer)
        b2 = self._create_booking(customer=self.other_customer)

        self.client.force_login(self.artist_user)
        with self.captureOnCommitCallbacks(execute=True):
            res = self.client.post(
                f"/api/artist/bookings/{b1.id}/respond/",
                data=json.dumps({"action": "accept", "final_price": "7000"}),
                content_type="application/json",
            )
        self.assertEqual(res.status_code, 200)
        recipients = {m.to[0]: m for m in mail.outbox}
        self.assertIn("customer@example.com", recipients)
        self.assertIn("Accepted", recipients["customer@example.com"].subject)
        self.assertIn("othercust@example.com", recipients)
        self.assertIn("Unavailable", recipients["othercust@example.com"].subject)

    # 5. Booking Rejected
    def test_booking_rejected_email(self):
        b1 = self._create_booking(customer=self.customer)
        self.client.force_login(self.artist_user)
        with self.captureOnCommitCallbacks(execute=True):
            res = self.client.post(
                f"/api/artist/bookings/{b1.id}/respond/",
                data=json.dumps({"action": "reject", "reason": "Schedule conflict"}),
                content_type="application/json",
            )
        self.assertEqual(res.status_code, 200)
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, ["customer@example.com"])
        self.assertIn("Declined", mail.outbox[0].subject)

    # 6. Booking Cancellation (Customer & Artist)
    def test_booking_cancellation_emails(self):
        b1 = self._create_booking(customer=self.customer)
        self.client.force_login(self.customer)
        with self.captureOnCommitCallbacks(execute=True):
            res = self.client.post(
                f"/api/customer/bookings/{b1.id}/cancel/",
                data=json.dumps({"reason": "Plans changed"}),
                content_type="application/json",
            )
        self.assertEqual(res.status_code, 200)
        recipients = {m.to[0] for m in mail.outbox}
        self.assertEqual(recipients, {"customer@example.com", "artist@example.com"})

    # 7. Booking Expiry
    def test_booking_expiry_emails(self):
        b1 = self._create_booking(status=Booking.Status.ACCEPTED, agreed_price=Decimal("5500.00"))
        b1.accepted_at = timezone.now() - datetime.timedelta(hours=25)
        b1.payment_deadline = timezone.now() - datetime.timedelta(hours=1)
        b1.save(update_fields=["accepted_at", "payment_deadline"])

        with self.captureOnCommitCallbacks(execute=True):
            res = check_and_expire_reservations(booking=b1)
        self.assertEqual(res["expired"], 1)
        recipients = {m.to[0] for m in mail.outbox}
        self.assertEqual(recipients, {"customer@example.com", "artist@example.com"})

    # 8 & 14. Payment Success + Idempotency (No Duplicate Emails)
    def test_payment_success_emails_and_no_duplicates(self):
        b1 = self._create_booking(status=Booking.Status.ACCEPTED, agreed_price=Decimal("5500.00"))
        payment = b1.payment
        payment.amount = Decimal("5500.00")
        payment.commission_amount = Decimal("440.00")
        payment.artist_amount = Decimal("5060.00")
        payment.status = Payment.Status.SUCCESS
        payment.transaction_id = "pay_test_123"
        payment.save()

        with self.captureOnCommitCallbacks(execute=True):
            dispatch_payment_success_notifications(payment)
            # Simulate repeated webhook/verify call
            dispatch_payment_success_notifications(payment)
            notify_payment_success(payment)

        self.assertEqual(len(mail.outbox), 2)
        recipients = {m.to[0] for m in mail.outbox}
        self.assertEqual(recipients, {"customer@example.com", "artist@example.com"})
        self.assertEqual(
            EmailNotificationLog.objects.filter(payment=payment, status=EmailNotificationLog.Status.SENT).count(),
            2,
        )

    # 9. Refund Notification
    def test_refund_success_emails(self):
        b1 = self._create_booking(status=Booking.Status.CANCELLED, agreed_price=Decimal("5500.00"))
        payment = b1.payment
        payment.amount = Decimal("5500.00")
        payment.status = Payment.Status.REFUNDED
        payment.transaction_id = "pay_rfnd_123"
        payment.save()

        refund = Refund.objects.create(
            payment=payment,
            booking=b1,
            amount=Decimal("5500.00"),
            razorpay_refund_id="rfnd_test_999",
            status=Refund.Status.PROCESSED,
            reason="Artist cancelled",
        )
        with self.captureOnCommitCallbacks(execute=True):
            dispatch_refund_notifications(refund)

        recipients = {m.to[0] for m in mail.outbox}
        self.assertEqual(recipients, {"customer@example.com", "artist@example.com"})

    # 10, 11, 16. Team Booking Lifecycle + Member Confirmation + Reminder + No Unrelated Users
    def test_team_booking_notifications_and_isolation(self):
        team = CollaborationTeam.objects.create(
            name="Mumbai Grooves",
            owner=self.artist,
            description="Live band",
        )
        CollaborationTeamMember.objects.create(
            team=team,
            artist=self.artist,
            role=CollaborationTeamMember.Role.OWNER,
            status=CollaborationTeamMember.Status.ACTIVE,
        )
        CollaborationTeamMember.objects.create(
            team=team,
            artist=self.member_artist,
            role=CollaborationTeamMember.Role.MEMBER,
            status=CollaborationTeamMember.Status.ACTIVE,
        )
        # Another active team member who is NOT participating in this package
        CollaborationTeamMember.objects.create(
            team=team,
            artist=self.unrelated_artist,
            role=CollaborationTeamMember.Role.MEMBER,
            status=CollaborationTeamMember.Status.ACTIVE,
        )
        pkg = CollaborationPackage.objects.create(
            team=team,
            name="Gold Live Set",
            category=self.category,
            starting_price=Decimal("15000.00"),
            duration_minutes=120,
        )
        pkg.participating_members.add(self.artist, self.member_artist)

        tb = TeamBooking.objects.create(
            customer=self.customer,
            team=team,
            package=pkg,
            package_name=pkg.name,
            package_price=pkg.starting_price,
            package_duration_minutes=120,
            package_duration_display="2 hours",
            event_type="Corporate Gala",
            event_date=self.future_dt + datetime.timedelta(days=5),
            event_day=self.future_day + datetime.timedelta(days=5),
            event_location="Powai, Mumbai",
            status=TeamBooking.Status.PENDING_OWNER_REVIEW,
        )
        tb.participating_members.add(self.artist, self.member_artist)

        with self.captureOnCommitCallbacks(execute=True):
            schedule_notification(notify_team_booking_created, tb)

        self.assertEqual({m.to[0] for m in mail.outbox}, {"customer@example.com", "artist@example.com"})
        self.assertNotIn("unrelated@example.com", [m.to[0] for m in mail.outbox])
        mail.outbox.clear()

        # Owner approves -> customer + pending member receive emails
        self.client.force_login(self.artist_user)
        with self.captureOnCommitCallbacks(execute=True):
            res = self.client.post(
                f"/api/artist/teams/{team.id}/bookings/{tb.id}/respond/",
                data=json.dumps({"action": "approve", "message": "Let's do this!"}),
                content_type="application/json",
            )
        self.assertEqual(res.status_code, 200)
        self.assertEqual({m.to[0] for m in mail.outbox}, {"customer@example.com", "member@example.com"})
        self.assertNotIn("unrelated@example.com", [m.to[0] for m in mail.outbox])
        mail.outbox.clear()

        # Member confirmation reminder
        tb.refresh_from_db()
        tb.member_confirmation_deadline = timezone.now() + datetime.timedelta(hours=12)
        tb.save(update_fields=["member_confirmation_deadline"])
        rem_count = send_pending_member_confirmation_reminders(hours_before_deadline=24)
        self.assertEqual(rem_count, 1)
        self.assertEqual([m.to[0] for m in mail.outbox], ["member@example.com"])
        mail.outbox.clear()

        # Participating member accepts -> all confirmed -> customer, owner, member notified
        conf = TeamBookingMemberConfirmation.objects.get(team_booking=tb, artist=self.member_artist)
        self.client.force_login(self.member_user)
        with self.captureOnCommitCallbacks(execute=True):
            res2 = self.client.post(
                f"/api/artist/team-bookings/confirmations/{conf.id}/respond/",
                data=json.dumps({"action": "accept"}),
                content_type="application/json",
            )
        self.assertEqual(res2.status_code, 200)
        self.assertEqual(
            {m.to[0] for m in mail.outbox},
            {"customer@example.com", "artist@example.com", "member@example.com"},
        )
        self.assertNotIn("unrelated@example.com", [m.to[0] for m in mail.outbox])
        mail.outbox.clear()

        # Team booking expires if unpaid
        tb.refresh_from_db()
        tb.payment_deadline = timezone.now() - datetime.timedelta(hours=1)
        tb.save(update_fields=["payment_deadline"])
        with self.captureOnCommitCallbacks(execute=True):
            exp_res = check_and_expire_team_reservations(team_booking=tb)
        self.assertEqual(exp_res["awaiting_expired"], 1)
        self.assertEqual({m.to[0] for m in mail.outbox}, {"customer@example.com", "artist@example.com"})

    # 12. Collaboration Invitation & Accept/Decline
    def test_collaboration_invitation_and_status_emails(self):
        team = CollaborationTeam.objects.create(name="Acoustic Duo", owner=self.artist)
        CollaborationTeamMember.objects.create(
            team=team,
            artist=self.artist,
            role=CollaborationTeamMember.Role.OWNER,
            status=CollaborationTeamMember.Status.ACTIVE,
        )

        self.client.force_login(self.artist_user)
        # Negative check: artist without a shared service district is rejected with no email sent
        with self.captureOnCommitCallbacks(execute=True):
            denied = self.client.post(
                f"/api/artist/teams/{team.id}/invite/",
                data=json.dumps({"artist_id": self.unrelated_artist.id, "message": "Join us!"}),
                content_type="application/json",
            )
        self.assertEqual(denied.status_code, 400)
        self.assertIn("does not share any service districts", denied.json()["error"])
        self.assertEqual(len(mail.outbox), 0)

        with self.captureOnCommitCallbacks(execute=True):
            res = self.client.post(
                f"/api/artist/teams/{team.id}/invite/",
                data=json.dumps({"artist_id": self.member_artist.id, "message": "Join us!"}),
                content_type="application/json",
            )
        self.assertEqual(res.status_code, 201)
        self.assertEqual([m.to[0] for m in mail.outbox], ["member@example.com"])
        inv_id = res.json()["invitation_id"]
        mail.outbox.clear()

        self.client.force_login(self.member_user)
        with self.captureOnCommitCallbacks(execute=True):
            res2 = self.client.post(
                f"/api/artist/teams/invitations/{inv_id}/respond/",
                data=json.dumps({"action": "accept"}),
                content_type="application/json",
            )
        self.assertEqual(res2.status_code, 200)
        self.assertEqual([m.to[0] for m in mail.outbox], ["artist@example.com"])
        self.assertIn("Accepted", mail.outbox[0].subject)

    # 13. No Email on Transaction Rollback
    def test_no_email_sent_on_transaction_rollback(self):
        b1 = self._create_booking()
        with self.captureOnCommitCallbacks(execute=True):
            try:
                with transaction.atomic():
                    schedule_notification(notify_booking_created, b1)
                    raise RuntimeError("Simulated DB error triggering rollback")
            except RuntimeError:
                pass
        self.assertEqual(len(mail.outbox), 0)
        self.assertEqual(EmailNotificationLog.objects.count(), 0)

    # 15. SMTP Failure Does Not Break Booking/Payment Workflow
    def test_smtp_failure_isolated_from_booking_workflow(self):
        b1 = self._create_booking()
        with patch("app.services.email_service.EmailMultiAlternatives.send", side_effect=smtplib.SMTPException("SMTP down")):
            self.client.force_login(self.artist_user)
            with self.captureOnCommitCallbacks(execute=True):
                res = self.client.post(
                    f"/api/artist/bookings/{b1.id}/respond/",
                    data=json.dumps({"action": "accept", "final_price": "6000"}),
                    content_type="application/json",
                )
        self.assertEqual(res.status_code, 200)
        b1.refresh_from_db()
        self.assertEqual(b1.status, Booking.Status.ACCEPTED)
        log = EmailNotificationLog.objects.filter(booking=b1, event_type="booking_accepted_customer").first()
        self.assertIsNotNone(log)
        self.assertEqual(log.status, EmailNotificationLog.Status.FAILED)
        self.assertIn("SMTPException", log.error_message)
