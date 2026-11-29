import json
import datetime
from decimal import Decimal
from unittest.mock import patch, MagicMock

from django.contrib.auth import get_user_model
from django.test import Client, TestCase
from django.utils import timezone
from zoneinfo import ZoneInfo

from app.models import (
    ArtistProfile,
    ArtistServiceDistrict,
    Category,
    CollaborationPackage,
    CollaborationTeam,
    CollaborationTeamMember,
    Country,
    District,
    State,
    TeamBooking,
    TeamBookingMemberConfirmation,
    Booking,
    Payment,
    CustomerProfile,
    Notification,
)

User = get_user_model()
from app.views import is_artist_date_occupied


class TeamBookingTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        # Geography
        cls.india = Country.objects.create(name="India", code="IN")
        cls.kerala = State.objects.create(
            name="Kerala", code="KL", country=cls.india, is_union_territory=False
        )
        cls.d_kozhikode = District.objects.create(name="Kozhikode", state=cls.kerala)
        cls.d_kannur = District.objects.create(name="Kannur", state=cls.kerala)

        # Categories
        cls.cat_band = Category.objects.create(name="Bands", description="Musical Bands")
        cls.cat_vocal = Category.objects.create(name="Singers", description="Vocalists")
        cls.cat_dj = Category.objects.create(name="DJs", description="Disc Jockeys")

        # 1. Customer User
        cls.u_customer = User.objects.create_user(
            username="customer_rahul", email="rahul@example.com", password="password123"
        )
        cls.cp_customer = CustomerProfile.objects.create(
            user=cls.u_customer, phone="9876543210", location="Kozhikode, Kerala"
        )

        # 2. Another Customer User
        cls.u_other_customer = User.objects.create_user(
            username="other_customer", email="other@example.com", password="password123"
        )

        # 3. Artist 1: Owner (Aarav)
        cls.u_aarav = User.objects.create_user(
            username="aarav_owner", email="aarav@example.com", password="password123"
        )
        cls.a_aarav = ArtistProfile.objects.create(
            user=cls.u_aarav,
            stage_name="Aarav Vocalist",
            category=cls.cat_vocal,
            country=cls.india,
            state=cls.kerala,
            district=cls.d_kozhikode,
            starting_price=Decimal("12000.00"),
            is_verified=True,
            is_active=True,
        )
        ArtistServiceDistrict.objects.create(artist=cls.a_aarav, district=cls.d_kozhikode)
        ArtistServiceDistrict.objects.create(artist=cls.a_aarav, district=cls.d_kannur)

        # 4. Artist 2: Active Member (Benny)
        cls.u_benny = User.objects.create_user(
            username="benny_artist", email="benny@example.com", password="password123"
        )
        cls.a_benny = ArtistProfile.objects.create(
            user=cls.u_benny,
            stage_name="DJ Benny",
            category=cls.cat_dj,
            country=cls.india,
            state=cls.kerala,
            district=cls.d_kozhikode,
            starting_price=Decimal("8000.00"),
            is_verified=True,
            is_active=True,
        )
        ArtistServiceDistrict.objects.create(artist=cls.a_benny, district=cls.d_kozhikode)
        ArtistServiceDistrict.objects.create(artist=cls.a_benny, district=cls.d_kannur)

        # 5. Artist 3: Active Member (Chitra)
        cls.u_chitra = User.objects.create_user(
            username="chitra_artist", email="chitra@example.com", password="password123"
        )
        cls.a_chitra = ArtistProfile.objects.create(
            user=cls.u_chitra,
            stage_name="Chitra Flutist",
            category=cls.cat_band,
            country=cls.india,
            state=cls.kerala,
            district=cls.d_kozhikode,
            starting_price=Decimal("10000.00"),
            is_verified=True,
            is_active=True,
        )
        ArtistServiceDistrict.objects.create(artist=cls.a_chitra, district=cls.d_kozhikode)

        # 6. Artist 4: Unrelated Artist (Dev)
        cls.u_dev = User.objects.create_user(
            username="dev_unrelated", email="dev@example.com", password="password123"
        )
        cls.a_dev = ArtistProfile.objects.create(
            user=cls.u_dev,
            stage_name="Dev Sitar",
            category=cls.cat_band,
            country=cls.india,
            state=cls.kerala,
            district=cls.d_kozhikode,
            starting_price=Decimal("5000.00"),
            is_verified=True,
            is_active=True,
        )

        # Collaboration Team (Tharangam)
        cls.team = CollaborationTeam.objects.create(
            name="Tharangam Ensemble",
            description="Leading fusion collective",
            owner=cls.a_aarav,
            category=cls.cat_band,
            is_active=True,
            is_publicly_visible=True,
        )
        # Owner membership
        CollaborationTeamMember.objects.create(
            team=cls.team,
            artist=cls.a_aarav,
            role=CollaborationTeamMember.Role.OWNER,
            status=CollaborationTeamMember.Status.ACTIVE,
        )
        # Benny membership
        CollaborationTeamMember.objects.create(
            team=cls.team,
            artist=cls.a_benny,
            role=CollaborationTeamMember.Role.MEMBER,
            status=CollaborationTeamMember.Status.ACTIVE,
        )
        # Chitra membership
        CollaborationTeamMember.objects.create(
            team=cls.team,
            artist=cls.a_chitra,
            role=CollaborationTeamMember.Role.MEMBER,
            status=CollaborationTeamMember.Status.ACTIVE,
        )

        # Performance Package (Aarav + Benny)
        cls.pkg = CollaborationPackage.objects.create(
            team=cls.team,
            name="Fusion Sunset Set",
            description="Vocal and live DJ fusion set",
            starting_price=Decimal("25000.00"),
            duration_minutes=90,
            category=cls.cat_band,
            included_services=["Live vocals", "DJ setup", "Sound check"],
            requirements="Stage monitors and 2 power sockets",
            is_active=True,
        )
        cls.pkg.participating_members.set([cls.a_aarav, cls.a_benny])

    def setUp(self):
        self.client = Client()

    def test_customer_creates_team_booking_success(self):
        """Authenticated customer can request a team booking."""
        self.client.force_login(self.u_customer)

        future_date = (timezone.now() + datetime.timedelta(days=10)).replace(hour=18, minute=0, second=0, microsecond=0)
        payload = {
            "event_type": "Wedding Sangeet",
            "event_date": future_date.isoformat(),
            "venue_name": "Taj Malabar Ballroom",
            "event_location": "Kochi",
            "city": "Kochi",
            "state": "Kerala",
            "expected_audience_size": 300,
            "additional_requirements": "Sound system provided by hotel.",
        }

        resp = self.client.post(
            f"/api/teams/{self.team.id}/packages/{self.pkg.id}/book/",
            data=json.dumps(payload),
            content_type="application/json",
        )
        self.assertEqual(resp.status_code, 201)
        data = resp.json()
        self.assertEqual(data["message"], "Team booking request submitted successfully. Awaiting team owner review.")

        tb_data = data["booking"]
        self.assertEqual(tb_data["status"], "pending_owner_review")
        self.assertEqual(tb_data["package"]["name"], "Fusion Sunset Set")
        self.assertEqual(tb_data["package"]["price"], 25000.0)

        # Verify DB record
        tb = TeamBooking.objects.get(id=tb_data["id"])
        self.assertEqual(tb.customer, self.u_customer)
        self.assertEqual(tb.team, self.team)
        self.assertEqual(tb.package, self.pkg)
        self.assertEqual(tb.package_price, Decimal("25000.00"))
        self.assertEqual(set(tb.participating_members.values_list("id", flat=True)), {self.a_aarav.id, self.a_benny.id})

        # Verify owner received notification
        notif = Notification.objects.filter(user=self.u_aarav, title__icontains="New Team Booking Request").first()
        self.assertIsNotNone(notif)

    def test_artist_cannot_book_team(self):
        """Artist accounts are blocked from booking teams (403 Forbidden)."""
        self.client.force_login(self.u_aarav)
        future_date = (timezone.now() + datetime.timedelta(days=10)).isoformat()
        payload = {"event_type": "Birthday", "event_date": future_date}

        resp = self.client.post(
            f"/api/teams/{self.team.id}/packages/{self.pkg.id}/book/",
            data=json.dumps(payload),
            content_type="application/json",
        )
        self.assertEqual(resp.status_code, 403)
        self.assertIn("Only customer accounts", resp.json()["error"])

    def test_inactive_package_or_team_rejected(self):
        """Booking inactive team or package returns 404."""
        self.client.force_login(self.u_customer)
        self.pkg.is_active = False
        self.pkg.save()

        future_date = (timezone.now() + datetime.timedelta(days=10)).isoformat()
        payload = {"event_type": "Birthday", "event_date": future_date}

        resp = self.client.post(
            f"/api/teams/{self.team.id}/packages/{self.pkg.id}/book/",
            data=json.dumps(payload),
            content_type="application/json",
        )
        self.assertEqual(resp.status_code, 404)

    def test_past_event_date_rejected(self):
        """Event dates in the past are rejected with 400."""
        self.client.force_login(self.u_customer)
        past_date = (timezone.now() - datetime.timedelta(days=2)).isoformat()
        payload = {"event_type": "Festival", "event_date": past_date}

        resp = self.client.post(
            f"/api/teams/{self.team.id}/packages/{self.pkg.id}/book/",
            data=json.dumps(payload),
            content_type="application/json",
        )
        self.assertEqual(resp.status_code, 400)
        self.assertIn("must be in the future", resp.json()["error"])

    def test_member_date_conflict_rejected(self):
        """If any participating member already has a confirmed booking on that date, request is rejected."""
        target_day = (timezone.now() + datetime.timedelta(days=15)).date()
        target_dt = timezone.make_aware(
            datetime.datetime.combine(target_day, datetime.time(19, 0)),
            ZoneInfo("Asia/Kolkata"),
        )

        # Book Benny on that day for a solo performance
        Booking.objects.create(
            artist=self.a_benny,
            customer=self.u_other_customer,
            event_type="Solo DJ Set",
            event_date=target_dt,
            event_location="Kozhikode",
            status=Booking.Status.ACCEPTED,
        )

        self.client.force_login(self.u_customer)
        payload = {"event_type": "Corporate Gala", "event_date": target_dt.isoformat()}

        resp = self.client.post(
            f"/api/teams/{self.team.id}/packages/{self.pkg.id}/book/",
            data=json.dumps(payload),
            content_type="application/json",
        )
        self.assertEqual(resp.status_code, 400)
        self.assertIn("DJ Benny", resp.json()["error"])

    def test_owner_approves_booking_triggers_member_confirmations(self):
        """
        When team owner approves booking:
        - Status becomes PENDING_MEMBER_CONFIRMATIONS.
        - TeamBookingMemberConfirmation records are created for all participating members.
        - Owner's confirmation is automatically accepted.
        - Other members (Benny) receive notification.
        """
        future_date = (timezone.now() + datetime.timedelta(days=20)).replace(hour=19, minute=0, second=0, microsecond=0)
        tb = TeamBooking.objects.create(
            customer=self.u_customer,
            team=self.team,
            package=self.pkg,
            package_name=self.pkg.name,
            package_price=self.pkg.starting_price,
            event_type="Festival Night",
            event_date=future_date,
            event_day=future_date.date(),
            event_location="Kozhikode",
            status=TeamBooking.Status.PENDING_OWNER_REVIEW,
        )
        tb.participating_members.set([self.a_aarav, self.a_benny])

        # Login as team owner (Aarav)
        self.client.force_login(self.u_aarav)
        resp = self.client.post(
            f"/api/artist/teams/{self.team.id}/bookings/{tb.id}/respond/",
            data=json.dumps({"action": "approve", "message": "Approved by Aarav"}),
            content_type="application/json",
        )
        self.assertEqual(resp.status_code, 200)

        tb.refresh_from_db()
        self.assertEqual(tb.status, TeamBooking.Status.PENDING_MEMBER_CONFIRMATIONS)
        self.assertIsNotNone(tb.owner_reviewed_at)
        self.assertEqual(tb.owner_response_message, "Approved by Aarav")

        # Confirmations check: Owner (Aarav) is automatically accepted, Benny is pending
        aarav_conf = TeamBookingMemberConfirmation.objects.get(team_booking=tb, artist=self.a_aarav)
        self.assertEqual(aarav_conf.status, "accepted")

        benny_conf = TeamBookingMemberConfirmation.objects.get(team_booking=tb, artist=self.a_benny)
        self.assertEqual(benny_conf.status, "pending")

        # Benny got notification
        notif = Notification.objects.filter(user=self.u_benny, title__icontains="Confirmation Request").first()
        self.assertIsNotNone(notif)

    def test_owner_rejects_booking(self):
        """Team owner rejection marks booking REJECTED and notifies customer."""
        future_date = (timezone.now() + datetime.timedelta(days=12)).replace(hour=18, minute=0)
        tb = TeamBooking.objects.create(
            customer=self.u_customer,
            team=self.team,
            package=self.pkg,
            package_name=self.pkg.name,
            package_price=self.pkg.starting_price,
            event_type="Birthday Bash",
            event_date=future_date,
            event_day=future_date.date(),
            event_location="Kannur",
            status=TeamBooking.Status.PENDING_OWNER_REVIEW,
        )
        tb.participating_members.set([self.a_aarav])

        self.client.force_login(self.u_aarav)
        resp = self.client.post(
            f"/api/artist/teams/{self.team.id}/bookings/{tb.id}/respond/",
            data=json.dumps({"action": "reject", "message": "Team has private commitments."}),
            content_type="application/json",
        )
        self.assertEqual(resp.status_code, 200)
        tb.refresh_from_db()
        self.assertEqual(tb.status, TeamBooking.Status.REJECTED)
        self.assertEqual(tb.rejection_reason, "Team has private commitments.")

        # Customer notified
        notif = Notification.objects.filter(user=self.u_customer, title__icontains="Declined").first()
        self.assertIsNotNone(notif)

    def test_unauthorized_artist_cannot_respond_to_owner_review(self):
        """Unrelated artist cannot approve/reject an owner booking review (403 Forbidden)."""
        future_date = (timezone.now() + datetime.timedelta(days=12)).replace(hour=18, minute=0)
        tb = TeamBooking.objects.create(
            customer=self.u_customer,
            team=self.team,
            package=self.pkg,
            package_name=self.pkg.name,
            package_price=self.pkg.starting_price,
            event_type="Birthday",
            event_date=future_date,
            event_day=future_date.date(),
            status=TeamBooking.Status.PENDING_OWNER_REVIEW,
        )

        self.client.force_login(self.u_dev)  # Dev is not team owner
        resp = self.client.post(
            f"/api/artist/teams/{self.team.id}/bookings/{tb.id}/respond/",
            data=json.dumps({"action": "approve"}),
            content_type="application/json",
        )
        self.assertEqual(resp.status_code, 403)

    def test_single_member_decline_rejects_entire_booking(self):
        """If ANY participating member declines their confirmation, the entire team booking is REJECTED."""
        future_date = (timezone.now() + datetime.timedelta(days=22)).replace(hour=18, minute=0)
        tb = TeamBooking.objects.create(
            customer=self.u_customer,
            team=self.team,
            package=self.pkg,
            package_name=self.pkg.name,
            package_price=self.pkg.starting_price,
            event_type="College Fest",
            event_date=future_date,
            event_day=future_date.date(),
            event_location="Kozhikode",
            status=TeamBooking.Status.PENDING_MEMBER_CONFIRMATIONS,
        )
        tb.participating_members.set([self.a_aarav, self.a_benny])

        # Setup confirmations
        TeamBookingMemberConfirmation.objects.create(
            team_booking=tb, artist=self.a_aarav, status="accepted"
        )
        benny_conf = TeamBookingMemberConfirmation.objects.create(
            team_booking=tb, artist=self.a_benny, status="pending"
        )

        # Benny declines
        self.client.force_login(self.u_benny)
        resp = self.client.post(
            f"/api/artist/team-bookings/confirmations/{benny_conf.id}/respond/",
            data=json.dumps({"action": "decline", "message": "DJ equipment under maintenance."}),
            content_type="application/json",
        )
        self.assertEqual(resp.status_code, 200)

        tb.refresh_from_db()
        self.assertEqual(tb.status, TeamBooking.Status.REJECTED)
        self.assertEqual(tb.declined_by_artist, self.a_benny)
        self.assertIn("DJ equipment under maintenance", tb.rejection_reason)

        benny_conf.refresh_from_db()
        self.assertEqual(benny_conf.status, "declined")

        # Both customer and owner notified
        cust_notif = Notification.objects.filter(user=self.u_customer, title__icontains="Team Booking Declined").first()
        self.assertIsNotNone(cust_notif)
        owner_notif = Notification.objects.filter(user=self.u_aarav, title__icontains="Team Member Declined").first()
        self.assertIsNotNone(owner_notif)

    def test_all_members_accept_triggers_awaiting_payment_with_24h_deadline(self):
        """
        When ALL participating members accept:
        - Status becomes AWAITING_PAYMENT.
        - Sets 24-hour payment deadline.
        - Creates pending Payment record with 8% commission.
        """
        future_date = (timezone.now() + datetime.timedelta(days=25)).replace(hour=20, minute=0)
        tb = TeamBooking.objects.create(
            customer=self.u_customer,
            team=self.team,
            package=self.pkg,
            package_name=self.pkg.name,
            package_price=Decimal("25000.00"),
            event_type="New Year Bash",
            event_date=future_date,
            event_day=future_date.date(),
            event_location="Kozhikode",
            status=TeamBooking.Status.PENDING_MEMBER_CONFIRMATIONS,
        )
        tb.participating_members.set([self.a_aarav, self.a_benny])

        # Aarav already accepted as owner
        TeamBookingMemberConfirmation.objects.create(
            team_booking=tb, artist=self.a_aarav, status="accepted"
        )
        benny_conf = TeamBookingMemberConfirmation.objects.create(
            team_booking=tb, artist=self.a_benny, status="pending"
        )

        # Benny accepts
        self.client.force_login(self.u_benny)
        resp = self.client.post(
            f"/api/artist/team-bookings/confirmations/{benny_conf.id}/respond/",
            data=json.dumps({"action": "accept", "message": "Ready to perform!"}),
            content_type="application/json",
        )
        self.assertEqual(resp.status_code, 200)

        tb.refresh_from_db()
        self.assertEqual(tb.status, TeamBooking.Status.AWAITING_PAYMENT)
        self.assertIsNotNone(tb.all_members_confirmed_at)
        self.assertIsNotNone(tb.payment_deadline)

        # Deadline should be roughly 24 hours from now
        deadline_diff = tb.payment_deadline - timezone.now()
        self.assertTrue(datetime.timedelta(hours=23) <= deadline_diff <= datetime.timedelta(hours=25))

        # Check Payment record created with 8% commission
        payment = Payment.objects.get(team_booking=tb)
        self.assertEqual(payment.amount, Decimal("25000.00"))
        expected_commission = round(Decimal("25000.00") * Decimal("0.08"), 2)
        expected_artist_share = Decimal("25000.00") - expected_commission
        self.assertEqual(payment.commission_amount, expected_commission)
        self.assertEqual(payment.artist_amount, expected_artist_share)
        self.assertEqual(payment.status, Payment.Status.PENDING)

        # Customer notified to pay
        notif = Notification.objects.filter(user=self.u_customer, title__icontains="Payment Required").first()
        self.assertIsNotNone(notif)

    def test_unrelated_artist_cannot_respond_to_others_confirmation(self):
        """Artist cannot accept or decline another artist's confirmation request (403 Forbidden)."""
        future_date = (timezone.now() + datetime.timedelta(days=18)).replace(hour=18, minute=0)
        tb = TeamBooking.objects.create(
            customer=self.u_customer,
            team=self.team,
            package=self.pkg,
            package_name=self.pkg.name,
            package_price=Decimal("25000.00"),
            event_type="Gig",
            event_date=future_date,
            event_day=future_date.date(),
            status=TeamBooking.Status.PENDING_MEMBER_CONFIRMATIONS,
        )
        benny_conf = TeamBookingMemberConfirmation.objects.create(
            team_booking=tb, artist=self.a_benny, status="pending"
        )

        self.client.force_login(self.u_dev)  # Dev is not Benny
        resp = self.client.post(
            f"/api/artist/team-bookings/confirmations/{benny_conf.id}/respond/",
            data=json.dumps({"action": "accept"}),
            content_type="application/json",
        )
        self.assertEqual(resp.status_code, 403)

    @patch("razorpay.Client")
    def test_create_razorpay_order_team_booking(self, mock_razorpay_cls):
        """Customer creates Razorpay order for booking in AWAITING_PAYMENT status."""
        mock_client = MagicMock()
        mock_razorpay_cls.return_value = mock_client
        mock_client.order.create.return_value = {"id": "order_team_123456"}

        future_date = (timezone.now() + datetime.timedelta(days=14)).replace(hour=18, minute=0)
        tb = TeamBooking.objects.create(
            customer=self.u_customer,
            team=self.team,
            package=self.pkg,
            package_name=self.pkg.name,
            package_price=Decimal("25000.00"),
            event_type="Concert",
            event_date=future_date,
            event_day=future_date.date(),
            status=TeamBooking.Status.AWAITING_PAYMENT,
            payment_deadline=timezone.now() + datetime.timedelta(hours=24),
        )
        tb.participating_members.set([self.a_aarav, self.a_benny])

        self.client.force_login(self.u_customer)
        resp = self.client.post(
            f"/api/team-bookings/{tb.id}/create-order/",
            content_type="application/json",
        )
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertEqual(data["order_id"], "order_team_123456")
        self.assertEqual(data["amount"], 2500000)  # Paise

        payment = Payment.objects.get(team_booking=tb)
        self.assertEqual(payment.razorpay_order_id, "order_team_123456")

    @patch("razorpay.Client")
    def test_verify_razorpay_payment_team_booking_success(self, mock_razorpay_cls):
        """
        Verify payment endpoint confirms team booking:
        - Signature verified.
        - Payment marked SUCCESS.
        - TeamBooking marked CONFIRMED.
        - Notifications sent to Customer, Owner, and Participating Artists.
        """
        mock_client = MagicMock()
        mock_razorpay_cls.return_value = mock_client
        mock_client.utility.verify_payment_signature.return_value = True
        mock_client.payment.fetch.return_value = {
            "id": "pay_team_999",
            "order_id": "order_team_123456",
            "amount": 2500000,
            "currency": "INR",
            "status": "captured",
            "created_at": int(timezone.now().timestamp()),
        }

        future_date = (timezone.now() + datetime.timedelta(days=14)).replace(hour=18, minute=0)
        tb = TeamBooking.objects.create(
            customer=self.u_customer,
            team=self.team,
            package=self.pkg,
            package_name=self.pkg.name,
            package_price=Decimal("25000.00"),
            event_type="Concert",
            event_date=future_date,
            event_day=future_date.date(),
            status=TeamBooking.Status.AWAITING_PAYMENT,
            payment_deadline=timezone.now() + datetime.timedelta(hours=24),
        )
        tb.participating_members.set([self.a_aarav, self.a_benny])

        Payment.objects.create(
            team_booking=tb,
            amount=Decimal("25000.00"),
            razorpay_order_id="order_team_123456",
            status=Payment.Status.PENDING,
        )

        self.client.force_login(self.u_customer)
        resp = self.client.post(
            "/api/payments/verify/",
            data=json.dumps({
                "razorpay_order_id": "order_team_123456",
                "razorpay_payment_id": "pay_team_999",
                "razorpay_signature": "mock_sig_123",
            }),
            content_type="application/json",
        )
        self.assertEqual(resp.status_code, 200)

        tb.refresh_from_db()
        self.assertEqual(tb.status, TeamBooking.Status.CONFIRMED)

        payment = Payment.objects.get(team_booking=tb)
        self.assertEqual(payment.status, Payment.Status.SUCCESS)
        self.assertEqual(payment.transaction_id, "pay_team_999")

        # Verify idempotency: calling again returns success without error
        resp2 = self.client.post(
            "/api/payments/verify/",
            data=json.dumps({
                "razorpay_order_id": "order_team_123456",
                "razorpay_payment_id": "pay_team_999",
                "razorpay_signature": "mock_sig_123",
            }),
            content_type="application/json",
        )
        self.assertEqual(resp2.status_code, 200)
        self.assertIn("already verified", resp2.json()["message"])

    def test_payment_deadline_expiry_releases_reservation(self):
        """Bookings with payment deadline in the past transition to EXPIRED."""
        past_deadline = timezone.now() - datetime.timedelta(minutes=30)
        future_date = (timezone.now() + datetime.timedelta(days=10)).replace(hour=18, minute=0)

        tb = TeamBooking.objects.create(
            customer=self.u_customer,
            team=self.team,
            package=self.pkg,
            package_name=self.pkg.name,
            package_price=Decimal("25000.00"),
            event_type="Show",
            event_date=future_date,
            event_day=future_date.date(),
            status=TeamBooking.Status.AWAITING_PAYMENT,
            payment_deadline=past_deadline,
        )
        tb.participating_members.set([self.a_aarav])

        # Attempt to create payment order
        self.client.force_login(self.u_customer)
        resp = self.client.post(
            f"/api/team-bookings/{tb.id}/create-order/",
            content_type="application/json",
        )
        self.assertEqual(resp.status_code, 409)
        self.assertIn("expired", resp.json()["error"])

        tb.refresh_from_db()
        self.assertEqual(tb.status, TeamBooking.Status.EXPIRED)

    def test_customer_cancels_team_booking(self):
        """Customer can cancel a pending or awaiting-payment team booking."""
        future_date = (timezone.now() + datetime.timedelta(days=8)).replace(hour=18, minute=0)
        tb = TeamBooking.objects.create(
            customer=self.u_customer,
            team=self.team,
            package=self.pkg,
            package_name=self.pkg.name,
            package_price=Decimal("25000.00"),
            event_type="Party",
            event_date=future_date,
            event_day=future_date.date(),
            status=TeamBooking.Status.PENDING_OWNER_REVIEW,
        )

        self.client.force_login(self.u_customer)
        resp = self.client.post(
            f"/api/customer/team-bookings/{tb.id}/cancel/",
            data=json.dumps({"reason": "Event venue unavailable."}),
            content_type="application/json",
        )
        self.assertEqual(resp.status_code, 200)

        tb.refresh_from_db()
        self.assertEqual(tb.status, TeamBooking.Status.CANCELLED)
        self.assertEqual(tb.rejection_reason, "Event venue unavailable.")

    def test_package_edits_do_not_alter_booking_snapshot(self):
        """
        Editing a package after a booking is submitted does not alter the booking's
        saved snapshot of price, duration, inclusions, or requirements.
        """
        future_date = (timezone.now() + datetime.timedelta(days=12)).replace(hour=18, minute=0)
        tb = TeamBooking.objects.create(
            customer=self.u_customer,
            team=self.team,
            package=self.pkg,
            package_name=self.pkg.name,
            package_price=self.pkg.starting_price,
            package_duration_minutes=self.pkg.duration_minutes,
            package_inclusions=self.pkg.included_services,
            event_type="Sangeet",
            event_date=future_date,
            event_day=future_date.date(),
            status=TeamBooking.Status.PENDING_OWNER_REVIEW,
        )

        # Team owner changes package price and services
        self.pkg.starting_price = Decimal("35000.00")
        self.pkg.duration_minutes = 120
        self.pkg.included_services = ["Different services"]
        self.pkg.save()

        # Booking snapshot remains intact
        tb.refresh_from_db()
        self.assertEqual(tb.package_price, Decimal("25000.00"))
        self.assertEqual(tb.package_duration_minutes, 90)
        self.assertEqual(tb.package_inclusions, ["Live vocals", "DJ setup", "Sound check"])

    def test_owner_approval_automatically_confirms_owner_as_participating_artist(self):
        """
        Automatic owner confirmation simplification:
        - When the owner is included as a participating artist, owner approval automatically marks
          their confirmation as ACCEPTED.
        - Other participating artists are created with status PENDING.
        - Owner is never required to confirm twice (responding again returns 400).
        - Non-participating owner gets NO confirmation record.
        """
        future_date = (timezone.now() + datetime.timedelta(days=15)).replace(hour=18, minute=0)

        # Case A: Owner is participant
        tb_owner_part = TeamBooking.objects.create(
            customer=self.u_customer,
            team=self.team,
            package=self.pkg,
            package_name=self.pkg.name,
            package_price=self.pkg.starting_price,
            event_type="Owner Participant Test",
            event_date=future_date,
            event_day=future_date.date(),
            status=TeamBooking.Status.PENDING_OWNER_REVIEW,
        )
        tb_owner_part.participating_members.set([self.a_aarav, self.a_benny])

        self.client.force_login(self.u_aarav)
        resp = self.client.post(
            f"/api/artist/teams/{self.team.id}/bookings/{tb_owner_part.id}/respond/",
            data=json.dumps({"action": "approve", "message": "Owner approves request"}),
            content_type="application/json",
        )
        self.assertEqual(resp.status_code, 200)

        # Owner's confirmation is AUTOMATICALLY ACCEPTED
        aarav_conf = TeamBookingMemberConfirmation.objects.get(team_booking=tb_owner_part, artist=self.a_aarav)
        self.assertEqual(aarav_conf.status, "accepted")
        self.assertIsNotNone(aarav_conf.responded_at)

        # Other participating artist (Benny) is PENDING
        benny_conf = TeamBookingMemberConfirmation.objects.get(team_booking=tb_owner_part, artist=self.a_benny)
        self.assertEqual(benny_conf.status, "pending")

        # Owner cannot/does not confirm twice - already accepted
        resp_conf = self.client.post(
            f"/api/artist/team-bookings/confirmations/{aarav_conf.id}/respond/",
            data=json.dumps({"action": "accept", "message": "I confirm as singer"}),
            content_type="application/json",
        )
        self.assertEqual(resp_conf.status_code, 400)
        self.assertIn("already accepted", resp_conf.json()["error"])

        # Benny confirms -> all members accepted -> advances to AWAITING_PAYMENT
        self.client.force_login(self.u_benny)
        resp_benny = self.client.post(
            f"/api/artist/team-bookings/confirmations/{benny_conf.id}/respond/",
            data=json.dumps({"action": "accept", "message": "Benny confirms"}),
            content_type="application/json",
        )
        self.assertEqual(resp_benny.status_code, 200)
        tb_owner_part.refresh_from_db()
        self.assertEqual(tb_owner_part.status, TeamBooking.Status.AWAITING_PAYMENT)
        self.assertIsNotNone(tb_owner_part.payment_deadline)

        # Case B: Owner is NOT a participating member
        future_date_b = (timezone.now() + datetime.timedelta(days=16)).replace(hour=18, minute=0)
        tb_no_owner = TeamBooking.objects.create(
            customer=self.u_customer,
            team=self.team,
            package=self.pkg,
            package_name=self.pkg.name,
            package_price=self.pkg.starting_price,
            event_type="Solo Member Package",
            event_date=future_date_b,
            event_day=future_date_b.date(),
            status=TeamBooking.Status.PENDING_OWNER_REVIEW,
        )
        # Only Benny participates, not Aarav
        tb_no_owner.participating_members.set([self.a_benny])

        self.client.force_login(self.u_aarav)
        resp_b = self.client.post(
            f"/api/artist/teams/{self.team.id}/bookings/{tb_no_owner.id}/respond/",
            data=json.dumps({"action": "approve", "message": "Owner approves solo package"}),
            content_type="application/json",
        )
        self.assertEqual(resp_b.status_code, 200)

        # Benny got confirmation record, Aarav did NOT get a confirmation record
        self.assertTrue(TeamBookingMemberConfirmation.objects.filter(team_booking=tb_no_owner, artist=self.a_benny).exists())
        self.assertFalse(TeamBookingMemberConfirmation.objects.filter(team_booking=tb_no_owner, artist=self.a_aarav).exists())

        # Case C: Owner is the SOLE participating member -> transitions directly to AWAITING_PAYMENT
        future_date_c = (timezone.now() + datetime.timedelta(days=17)).replace(hour=18, minute=0)
        tb_sole_owner = TeamBooking.objects.create(
            customer=self.u_customer,
            team=self.team,
            package=self.pkg,
            package_name=self.pkg.name,
            package_price=self.pkg.starting_price,
            event_type="Sole Owner Package",
            event_date=future_date_c,
            event_day=future_date_c.date(),
            status=TeamBooking.Status.PENDING_OWNER_REVIEW,
        )
        tb_sole_owner.participating_members.set([self.a_aarav])

        resp_c = self.client.post(
            f"/api/artist/teams/{self.team.id}/bookings/{tb_sole_owner.id}/respond/",
            data=json.dumps({"action": "approve", "message": "Owner approves sole package"}),
            content_type="application/json",
        )
        self.assertEqual(resp_c.status_code, 200)
        tb_sole_owner.refresh_from_db()
        self.assertEqual(tb_sole_owner.status, TeamBooking.Status.AWAITING_PAYMENT)
        self.assertIsNotNone(tb_sole_owner.all_members_confirmed_at)
        self.assertIsNotNone(tb_sole_owner.payment_deadline)
        self.assertTrue(Payment.objects.filter(team_booking=tb_sole_owner).exists())
        conf_sole = TeamBookingMemberConfirmation.objects.get(team_booking=tb_sole_owner, artist=self.a_aarav)
        self.assertEqual(conf_sole.status, "accepted")

    def test_member_confirmation_deadline_enforced(self):
        """
        Audit Fix 2:
        - Calling confirmation response API past 48-hour deadline is rejected with 400.
        - Booking transitions to EXPIRED.
        """
        past_deadline = timezone.now() - datetime.timedelta(hours=50)
        future_date = (timezone.now() + datetime.timedelta(days=18)).replace(hour=18, minute=0)
        tb = TeamBooking.objects.create(
            customer=self.u_customer,
            team=self.team,
            package=self.pkg,
            package_name=self.pkg.name,
            package_price=self.pkg.starting_price,
            event_type="Expired Conf Test",
            event_date=future_date,
            event_day=future_date.date(),
            status=TeamBooking.Status.PENDING_MEMBER_CONFIRMATIONS,
            member_confirmation_deadline=past_deadline,
        )
        tb.participating_members.set([self.a_benny])
        conf = TeamBookingMemberConfirmation.objects.create(
            team_booking=tb,
            artist=self.a_benny,
            status="pending",
        )

        self.client.force_login(self.u_benny)
        resp = self.client.post(
            f"/api/artist/team-bookings/confirmations/{conf.id}/respond/",
            data=json.dumps({"action": "accept", "message": "Too late"}),
            content_type="application/json",
        )
        self.assertEqual(resp.status_code, 400)
        self.assertIn("expired", resp.json()["error"].lower())

        tb.refresh_from_db()
        self.assertEqual(tb.status, TeamBooking.Status.EXPIRED)

    def test_concurrency_protection_during_final_member_acceptance(self):
        """
        Audit Fix 3:
        - When last member accepts, if any member became occupied in the interim,
          booking is rejected and does NOT advance to AWAITING_PAYMENT.
        """
        future_date = (timezone.now() + datetime.timedelta(days=22)).replace(hour=19, minute=0)
        tb = TeamBooking.objects.create(
            customer=self.u_customer,
            team=self.team,
            package=self.pkg,
            package_name=self.pkg.name,
            package_price=self.pkg.starting_price,
            event_type="Concurrency Test",
            event_date=future_date,
            event_day=future_date.date(),
            status=TeamBooking.Status.PENDING_MEMBER_CONFIRMATIONS,
            member_confirmation_deadline=timezone.now() + datetime.timedelta(hours=48),
        )
        tb.participating_members.set([self.a_aarav, self.a_benny])
        TeamBookingMemberConfirmation.objects.create(
            team_booking=tb, artist=self.a_aarav, status="accepted"
        )
        benny_conf = TeamBookingMemberConfirmation.objects.create(
            team_booking=tb, artist=self.a_benny, status="pending"
        )

        # In between, Aarav accepts an individual booking on this date
        Booking.objects.create(
            customer=self.u_other_customer,
            artist=self.a_aarav,
            event_type="Solo Gig Conflict",
            event_date=future_date,
            event_day=future_date.date(),
            status=Booking.Status.ACCEPTED,
            accepted_at=timezone.now(),
        )

        # Benny tries to confirm
        self.client.force_login(self.u_benny)
        resp = self.client.post(
            f"/api/artist/team-bookings/confirmations/{benny_conf.id}/respond/",
            data=json.dumps({"action": "accept", "message": "Accepting"}),
            content_type="application/json",
        )
        self.assertEqual(resp.status_code, 409)
        self.assertIn("Aarav Vocalist", resp.json()["error"])

        tb.refresh_from_db()
        self.assertEqual(tb.status, TeamBooking.Status.REJECTED)
        self.assertIn("unavailable", tb.rejection_reason.lower())

    def test_accepted_member_confirmation_blocks_conflicting_individual_and_team_bookings(self):
        """
        Audit Fix 4:
        - An accepted member confirmation for a pending team booking blocks conflicting
          individual bookings and other team bookings for that artist on that date.
        """
        kolkata = ZoneInfo("Asia/Kolkata")
        future_date = (timezone.now() + datetime.timedelta(days=28)).astimezone(kolkata).replace(hour=20, minute=0, second=0, microsecond=0)
        target_day = future_date.date()

        tb = TeamBooking.objects.create(
            customer=self.u_customer,
            team=self.team,
            package=self.pkg,
            package_name=self.pkg.name,
            package_price=self.pkg.starting_price,
            event_type="Reservation Protection Test",
            event_date=future_date,
            event_day=target_day,
            status=TeamBooking.Status.PENDING_MEMBER_CONFIRMATIONS,
            member_confirmation_deadline=timezone.now() + datetime.timedelta(hours=48),
        )
        tb.participating_members.set([self.a_aarav, self.a_benny])

        # Aarav accepts his confirmation
        TeamBookingMemberConfirmation.objects.create(
            team_booking=tb, artist=self.a_aarav, status="accepted"
        )
        # Benny is still pending
        TeamBookingMemberConfirmation.objects.create(
            team_booking=tb, artist=self.a_benny, status="pending"
        )

        # 1. is_artist_date_occupied reports Aarav as occupied on tb.event_day
        occ, reason, _ = is_artist_date_occupied(self.a_aarav, tb.event_day)
        self.assertTrue(occ)
        self.assertIn("accepted confirmation", reason)

        # 2. Benny is not yet accepted, so Benny is not occupied
        occ_benny, _, _ = is_artist_date_occupied(self.a_benny, tb.event_day)
        self.assertFalse(occ_benny)

        # 3. Another customer attempts to book Aarav individually for that day: BLOCKED
        self.client.force_login(self.u_other_customer)
        resp_solo = self.client.post(
            "/api/bookings/",
            data=json.dumps({
                "artist_id": self.a_aarav.id,
                "event_type": "Solo Wedding",
                "event_date": tb.event_day.isoformat(),
                "event_time": "20:00",
                "venue_name": "Grand Palace",
                "event_area": "Kozhikode Beach",
                "performance_duration": "2 hours",
            }),
            content_type="application/json",
        )
        self.assertEqual(resp_solo.status_code, 409)

    def test_management_command_expires_both_individual_and_team_bookings(self):
        """
        Audit Fix 5:
        - expire_unpaid_reservations management command expires overdue team bookings
          (awaiting payment and member confirmations) as well as individual bookings.
        """
        from django.core.management import call_command
        from io import StringIO

        future_date = (timezone.now() + datetime.timedelta(days=10)).replace(hour=18, minute=0)

        # 1. Overdue awaiting payment team booking
        tb_unpaid = TeamBooking.objects.create(
            customer=self.u_customer,
            team=self.team,
            package=self.pkg,
            package_name=self.pkg.name,
            package_price=Decimal("20000.00"),
            event_type="Overdue Payment Event",
            event_date=future_date,
            event_day=future_date.date(),
            status=TeamBooking.Status.AWAITING_PAYMENT,
            payment_deadline=timezone.now() - datetime.timedelta(hours=2),
        )
        tb_unpaid.participating_members.set([self.a_aarav])
        Payment.objects.create(
            team_booking=tb_unpaid,
            amount=Decimal("20000.00"),
            status=Payment.Status.PENDING,
        )

        # 2. Overdue member confirmation team booking (different date to avoid customer package daily constraint)
        future_date_2 = future_date + datetime.timedelta(days=2)
        tb_unconfirmed = TeamBooking.objects.create(
            customer=self.u_customer,
            team=self.team,
            package=self.pkg,
            package_name=self.pkg.name,
            package_price=Decimal("20000.00"),
            event_type="Overdue Confirmation Event",
            event_date=future_date_2,
            event_day=future_date_2.date(),
            status=TeamBooking.Status.PENDING_MEMBER_CONFIRMATIONS,
            member_confirmation_deadline=timezone.now() - datetime.timedelta(hours=5),
        )
        tb_unconfirmed.participating_members.set([self.a_aarav])
        TeamBookingMemberConfirmation.objects.create(
            team_booking=tb_unconfirmed, artist=self.a_aarav, status="pending"
        )

        out = StringIO()
        call_command("expire_unpaid_reservations", stdout=out)
        output = out.getvalue()
        self.assertIn("Expiry check complete", output)

        tb_unpaid.refresh_from_db()
        self.assertEqual(tb_unpaid.status, TeamBooking.Status.EXPIRED)
        self.assertEqual(tb_unpaid.payment.status, Payment.Status.FAILED)

        tb_unconfirmed.refresh_from_db()
        self.assertEqual(tb_unconfirmed.status, TeamBooking.Status.EXPIRED)
        conf = TeamBookingMemberConfirmation.objects.get(team_booking=tb_unconfirmed, artist=self.a_aarav)
        self.assertEqual(conf.status, "expired")

    def test_shared_team_calendar_availability_when_all_members_free(self):
        """Team package availability API returns empty unavailable_dates when all members are free."""
        future_dt = (timezone.now() + datetime.timedelta(days=40)).replace(hour=18, minute=0, second=0, microsecond=0)
        month_str = future_dt.strftime("%Y-%m")
        resp = self.client.get(f"/api/teams/{self.team.id}/packages/{self.pkg.id}/availability/?month={month_str}")
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertEqual(data["team_id"], self.team.id)
        self.assertEqual(data["package_id"], self.pkg.id)
        self.assertEqual(set(data["participating_artist_ids"]), {self.a_aarav.id, self.a_benny.id})
        self.assertEqual(data["unavailable_dates"], [])

    def test_shared_calendar_blocks_individual_and_team_bookings_and_releases_on_cancel_reject_expire(self):
        """
        Verifies bidirectional shared calendar availability:
        - Individual booking blocks team package availability.
        - Active team booking blocks individual artist availability.
        - Rejected, cancelled, and expired team bookings release the date on both calendars.
        """
        from zoneinfo import ZoneInfo
        kolkata = ZoneInfo("Asia/Kolkata")
        d1 = (timezone.now() + datetime.timedelta(days=45)).astimezone(kolkata).replace(hour=18, minute=0, second=0, microsecond=0)
        d1_str = d1.date().isoformat()
        month_str = d1.strftime("%Y-%m")

        # 1. Individual ACCEPTED booking for Benny blocks Team availability on d1
        ind_b = Booking.objects.create(
            customer=self.u_customer,
            artist=self.a_benny,
            event_type="Solo",
            event_date=d1,
            event_location="Kochi",
            status=Booking.Status.ACCEPTED,
            accepted_at=timezone.now(),
        )
        res_team = self.client.get(f"/api/teams/{self.team.id}/packages/{self.pkg.id}/availability/?month={month_str}")
        self.assertEqual(res_team.status_code, 200)
        self.assertIn(d1_str, res_team.json()["unavailable_dates"])

        # Cancel individual booking -> Team date released
        ind_b.status = Booking.Status.CANCELLED
        ind_b.save()
        res_team_free = self.client.get(f"/api/teams/{self.team.id}/packages/{self.pkg.id}/availability/?month={month_str}")
        self.assertNotIn(d1_str, res_team_free.json()["unavailable_dates"])

        # 2. Active CONFIRMED team booking blocks individual artist calendar for both Aarav & Benny
        tb = TeamBooking.objects.create(
            customer=self.u_customer,
            team=self.team,
            package=self.pkg,
            package_name=self.pkg.name,
            package_price=Decimal("25000.00"),
            event_type="Gala",
            event_date=d1,
            event_day=d1.date(),
            status=TeamBooking.Status.CONFIRMED,
        )
        tb.participating_members.set([self.a_aarav, self.a_benny])

        res_aarav = self.client.get(f"/api/artists/{self.a_aarav.id}/availability/?month={month_str}")
        res_benny = self.client.get(f"/api/artists/{self.a_benny.id}/availability/?month={month_str}")
        self.assertIn(d1_str, res_aarav.json()["unavailable_dates"])
        self.assertIn(d1_str, res_benny.json()["unavailable_dates"])

        # 3. Rejected, Cancelled, and Expired team bookings release availability
        for terminal_status in [TeamBooking.Status.REJECTED, TeamBooking.Status.CANCELLED, TeamBooking.Status.EXPIRED]:
            tb.status = terminal_status
            tb.save()
            res_a_free = self.client.get(f"/api/artists/{self.a_aarav.id}/availability/?month={month_str}")
            res_t_free = self.client.get(f"/api/teams/{self.team.id}/packages/{self.pkg.id}/availability/?month={month_str}")
            self.assertNotIn(d1_str, res_a_free.json()["unavailable_dates"])
            self.assertNotIn(d1_str, res_t_free.json()["unavailable_dates"])

    def test_overlapping_vs_non_overlapping_teams_availability(self):
        """
        Overlapping team sharing Aarav is blocked when Team 1 has an active booking;
        non-overlapping team without Aarav or Benny remains available.
        """
        from zoneinfo import ZoneInfo
        kolkata = ZoneInfo("Asia/Kolkata")
        d1 = (timezone.now() + datetime.timedelta(days=50)).astimezone(kolkata).replace(hour=19, minute=0, second=0, microsecond=0)
        d1_str = d1.date().isoformat()
        month_str = d1.strftime("%Y-%m")

        # Create Team B sharing Aarav (+ Charlie)
        self.a_charlie = ArtistProfile.objects.create(
            user=User.objects.create_user(username="charlie_t", email="charlie_t@example.com", password="password123"),
            stage_name="Charlie Keys",
            category=self.cat_band,
            country=self.india,
            state=self.kerala,
            district=self.d_kozhikode,
            is_verified=True,
            is_active=True,
        )
        ArtistServiceDistrict.objects.create(artist=self.a_charlie, district=self.d_kozhikode)

        team_b = CollaborationTeam.objects.create(
            name="Aarav & Charlie Duo",
            owner=self.a_aarav,
            category=self.cat_band,
            is_active=True,
            is_publicly_visible=True,
        )
        CollaborationTeamMember.objects.create(
            team=team_b, artist=self.a_aarav, role=CollaborationTeamMember.Role.OWNER, status=CollaborationTeamMember.Status.ACTIVE, invited_by=self.a_aarav
        )
        CollaborationTeamMember.objects.create(
            team=team_b, artist=self.a_charlie, role=CollaborationTeamMember.Role.MEMBER, status=CollaborationTeamMember.Status.ACTIVE, invited_by=self.a_aarav
        )
        pkg_b = CollaborationPackage.objects.create(
            team=team_b, name="Keys & Vocals", starting_price=Decimal("18000.00"), duration_minutes=60, is_active=True
        )
        pkg_b.participating_members.set([self.a_aarav, self.a_charlie])

        # Create Team C with non-overlapping artist (Charlie only)
        team_c = CollaborationTeam.objects.create(
            name="Charlie Solo Crew",
            owner=self.a_charlie,
            category=self.cat_band,
            is_active=True,
            is_publicly_visible=True,
        )
        CollaborationTeamMember.objects.create(
            team=team_c, artist=self.a_charlie, role=CollaborationTeamMember.Role.OWNER, status=CollaborationTeamMember.Status.ACTIVE, invited_by=self.a_charlie
        )
        pkg_c = CollaborationPackage.objects.create(
            team=team_c, name="Solo Keys Set", starting_price=Decimal("10000.00"), duration_minutes=60, is_active=True
        )
        pkg_c.participating_members.set([self.a_charlie])

        # Active team booking on Team 1 (Aarav + Benny)
        tb = TeamBooking.objects.create(
            customer=self.u_customer,
            team=self.team,
            package=self.pkg,
            package_name=self.pkg.name,
            package_price=Decimal("25000.00"),
            event_type="Concert",
            event_date=d1,
            event_day=d1.date(),
            status=TeamBooking.Status.AWAITING_PAYMENT,
            payment_deadline=timezone.now() + datetime.timedelta(hours=12),
        )
        tb.participating_members.set([self.a_aarav, self.a_benny])

        # Team B (shares Aarav) -> Blocked on d1
        res_b = self.client.get(f"/api/teams/{team_b.id}/packages/{pkg_b.id}/availability/?month={month_str}")
        self.assertIn(d1_str, res_b.json()["unavailable_dates"])

        # Team C (no overlap) -> Free on d1
        res_c = self.client.get(f"/api/teams/{team_c.id}/packages/{pkg_c.id}/availability/?month={month_str}")
        self.assertNotIn(d1_str, res_c.json()["unavailable_dates"])

    def test_package_service_coverage_and_district_validation_on_submit(self):
        """
        Public team API exposes common service_coverage on each package, and booking
        submission enforces that selected district_id is within common coverage.
        """
        # Add another district covered ONLY by Aarav (not Benny)
        d_trivandrum = District.objects.create(name="Thiruvananthapuram", state=self.kerala)
        ArtistServiceDistrict.objects.create(artist=self.a_aarav, district=d_trivandrum)

        res_pub = self.client.get(f"/api/teams/{self.team.id}/")
        self.assertEqual(res_pub.status_code, 200)
        pkg_data = res_pub.json()["packages"][0]
        cov_district_ids = [d["id"] for d in pkg_data["service_coverage"]["districts"]]
        self.assertIn(self.d_kozhikode.id, cov_district_ids)
        self.assertNotIn(d_trivandrum.id, cov_district_ids)

        # Submitting with non-common district (Thiruvananthapuram) -> 400
        self.client.force_login(self.u_customer)
        future_dt = (timezone.now() + datetime.timedelta(days=55)).replace(hour=18, minute=0, second=0, microsecond=0)
        bad_payload = {
            "event_type": "Wedding",
            "event_date": future_dt.isoformat(),
            "district_id": d_trivandrum.id,
            "event_address": "MG Road",
            "customer_phone": "9876543210",
            "expected_audience_size": 200,
        }
        res_bad = self.client.post(
            f"/api/teams/{self.team.id}/packages/{self.pkg.id}/book/",
            data=json.dumps(bad_payload),
            content_type="application/json",
        )
        self.assertEqual(res_bad.status_code, 400)
        self.assertIn("not covered by all participating artists", res_bad.json()["error"])

        # Submitting with common district (Kozhikode) -> 201
        good_payload = {**bad_payload, "district_id": self.d_kozhikode.id}
        res_good = self.client.post(
            f"/api/teams/{self.team.id}/packages/{self.pkg.id}/book/",
            data=json.dumps(good_payload),
            content_type="application/json",
        )
        self.assertEqual(res_good.status_code, 201)
        self.assertEqual(res_good.json()["booking"]["event"]["district_id"], self.d_kozhikode.id)

    def test_team_booking_data_display_and_approval_permissions(self):
        """
        Targeted test suite verifying:
        1. Serializer returns both participating artists before confirmation records exist.
        2. Owner sees correct package name and price.
        3. Owner sees correct event date, location and duration.
        4. Customer name displays correctly.
        5. Authorized owner sees can_owner_approve=True.
        6. Unauthorized artists cannot use owner approval actions (403).
        7. Customer sees both participating artists before owner approval.
        8. Confirmation statuses update correctly after owner approval.
        9. Customer booking details API returns participating_members and confirmation statuses.
        """
        from app.collaboration_service import serialize_team_booking

        # Step 1: Customer creates team booking
        self.client.force_login(self.u_customer)
        future_dt = (timezone.now() + datetime.timedelta(days=40)).replace(hour=14, minute=30, second=0, microsecond=0)
        payload = {
            "event_type": "Corporate Gala",
            "event_date": future_dt.isoformat(),
            "event_location": "Grand Ballroom, Kozhikode",
            "venue_name": "Grand Ballroom",
            "district_id": self.d_kozhikode.id,
            "event_address": "Beach Road, Kozhikode",
            "customer_phone": "9876543210",
            "expected_audience_size": 350,
            "performance_duration": "120 min",
            "additional_requirements": "Sound system required",
        }
        res_create = self.client.post(
            f"/api/teams/{self.team.id}/packages/{self.pkg.id}/book/",
            data=json.dumps(payload),
            content_type="application/json",
        )
        self.assertEqual(res_create.status_code, 201)
        tb_id = res_create.json()["booking"]["id"]
        tb = TeamBooking.objects.get(id=tb_id)

        # 1. Serializer returns participating_members before confirmation records exist
        self.assertEqual(tb.member_confirmations.count(), 0)
        data_serialized = serialize_team_booking(tb, current_user=self.u_aarav)
        self.assertIn("participating_members", data_serialized)
        self.assertEqual(len(data_serialized["participating_members"]), 2)
        member_ids = [m["id"] for m in data_serialized["participating_members"]]
        self.assertIn(self.a_aarav.id, member_ids)
        self.assertIn(self.a_benny.id, member_ids)
        for m in data_serialized["participating_members"]:
            self.assertTrue(m["stage_name"])
            self.assertTrue(m["category"])

        # 2. Owner sees correct package name and price
        self.assertEqual(data_serialized["package"]["name"], self.pkg.name)
        self.assertEqual(data_serialized["package"]["price"], float(self.pkg.starting_price))

        # 3. Owner sees correct event date, location and duration
        self.assertEqual(data_serialized["event"]["type"], "Corporate Gala")
        self.assertEqual(data_serialized["event"]["location"], "Grand Ballroom, Kozhikode")
        self.assertEqual(data_serialized["event"]["performance_duration"], "120 min")
        self.assertTrue(data_serialized["event"]["date_display"])

        # 4. Customer name displays correctly
        self.assertEqual(data_serialized["customer"]["username"], self.u_customer.username)
        self.assertEqual(data_serialized["customer"]["full_name"], self.u_customer.get_full_name() or self.u_customer.username)

        # 5. Authorized owner sees can_owner_approve=True
        self.assertTrue(data_serialized["permissions"]["can_owner_approve"])
        self.assertTrue(data_serialized["permissions"]["is_owner"])

        # 6. Unauthorized artists cannot see or use owner approval actions
        data_as_benny = serialize_team_booking(tb, current_user=self.u_benny)
        self.assertFalse(data_as_benny["permissions"]["can_owner_approve"])
        self.assertFalse(data_as_benny["permissions"]["is_owner"])

        # Benny tries to POST approve -> 403 Forbidden
        self.client.force_login(self.u_benny)
        res_unauth = self.client.post(
            f"/api/artist/teams/{self.team.id}/bookings/{tb.id}/respond/",
            data=json.dumps({"action": "approve"}),
            content_type="application/json",
        )
        self.assertEqual(res_unauth.status_code, 403)

        # 7. Customer sees both participating artists before owner approval
        self.client.force_login(self.u_customer)
        res_cust_list = self.client.get("/api/customer/team-bookings/")
        self.assertEqual(res_cust_list.status_code, 200)
        cust_bookings = res_cust_list.json()["team_bookings"]
        my_tb = next(b for b in cust_bookings if b["id"] == tb.id)
        self.assertEqual(len(my_tb["participating_members"]), 2)
        self.assertEqual(len(my_tb["member_confirmations"]), 0)

        # 8. Owner approves -> Confirmation statuses update correctly
        self.client.force_login(self.u_aarav)
        res_approve = self.client.post(
            f"/api/artist/teams/{self.team.id}/bookings/{tb.id}/respond/",
            data=json.dumps({"action": "approve", "message": "All set!"}),
            content_type="application/json",
        )
        self.assertEqual(res_approve.status_code, 200)
        tb.refresh_from_db()
        self.assertEqual(tb.status, TeamBooking.Status.PENDING_MEMBER_CONFIRMATIONS)
        self.assertEqual(tb.member_confirmations.count(), 2)

        # 9. Customer booking details API returns participating_members and confirmation statuses
        self.client.force_login(self.u_customer)
        res_detail = self.client.get(f"/api/customer/team-bookings/{tb.id}/")
        self.assertEqual(res_detail.status_code, 200)
        detail_data = res_detail.json()["booking"]
        self.assertEqual(len(detail_data["participating_members"]), 2)
        self.assertEqual(len(detail_data["member_confirmations"]), 2)
        conf_map = {c["artist_id"]: c["status"] for c in detail_data["member_confirmations"]}
        self.assertEqual(conf_map[self.a_aarav.id], "accepted")
        self.assertEqual(conf_map[self.a_benny.id], "pending")

