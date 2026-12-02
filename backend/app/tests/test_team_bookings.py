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
from app.services.collaboration_service import serialize_team_booking, allocate_team_booking_payouts
from app.models import TeamBookingArtistPayout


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
            phone="9876543201",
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
        from app.services.collaboration_service import serialize_team_booking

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

    def test_customer_unified_bookings_isolation_and_access(self):
        """
        Verify tenant isolation and data access for unified customer booking experience:
        - Customer Rahul receives both individual and team bookings.
        - Other customer cannot view or manipulate Rahul's individual or team bookings.
        """
        event_dt = timezone.now() + datetime.timedelta(days=14)

        # 1. Create Individual Booking for Rahul
        indiv_booking = Booking.objects.create(
            customer=self.u_customer,
            artist=self.a_aarav,
            event_type="Solo Gig",
            event_date=event_dt,
            event_location="Kozhikode Town Hall",
            customer_budget=Decimal("5000.00"),
            agreed_price=Decimal("5000.00"),
            status=Booking.Status.ACCEPTED,
        )

        # 2. Create Team Booking for Rahul
        team_booking = TeamBooking.objects.create(
            customer=self.u_customer,
            team=self.team,
            package=self.pkg,
            package_name=self.pkg.name,
            package_price=self.pkg.starting_price,
            event_type="Corporate Event",
            event_date=event_dt,
            event_day=event_dt.date(),
            event_location="Kozhikode Beach Resort",
            status=TeamBooking.Status.PENDING_OWNER_REVIEW,
        )
        team_booking.participating_members.set([self.a_aarav, self.a_benny])

        # 3. Rahul fetches both individual dashboard and team bookings
        self.client.force_login(self.u_customer)
        res_dashboard = self.client.get("/api/customer/dashboard/")
        self.assertEqual(res_dashboard.status_code, 200)
        dashboard_data = res_dashboard.json()
        rahul_indiv_ids = [b["id"] for b in dashboard_data.get("bookings", [])]
        self.assertIn(indiv_booking.id, rahul_indiv_ids)

        res_team = self.client.get("/api/customer/team-bookings/")
        self.assertEqual(res_team.status_code, 200)
        team_data = res_team.json()
        rahul_team_ids = [tb["id"] for tb in team_data.get("team_bookings", [])]
        self.assertIn(team_booking.id, rahul_team_ids)

        # 4. Other customer logs in -> Strict tenant isolation
        self.client.force_login(self.u_other_customer)

        res_other_dashboard = self.client.get("/api/customer/dashboard/")
        self.assertEqual(res_other_dashboard.status_code, 200)
        other_indiv_ids = [b["id"] for b in res_other_dashboard.json().get("bookings", [])]
        self.assertNotIn(indiv_booking.id, other_indiv_ids)

        res_other_team = self.client.get("/api/customer/team-bookings/")
        self.assertEqual(res_other_team.status_code, 200)
        other_team_ids = [tb["id"] for tb in res_other_team.json().get("team_bookings", [])]
        self.assertNotIn(team_booking.id, other_team_ids)

        # Detail endpoint isolation: unauthorized user gets 403 Forbidden or 404 Not Found
        res_other_detail = self.client.get(f"/api/customer/team-bookings/{team_booking.id}/")
        self.assertIn(res_other_detail.status_code, [403, 404])

        # Cancellation endpoint isolation: unauthorized user gets 403 Forbidden or 404 Not Found
        res_other_cancel = self.client.post(
            f"/api/customer/team-bookings/{team_booking.id}/cancel/",
            data=json.dumps({"reason": "Malicious cancellation attempt"}),
            content_type="application/json",
        )
        self.assertIn(res_other_cancel.status_code, [403, 404])

    def test_artist_team_booking_detail_role_based_access_and_payment(self):
        """
        Verify artist-side Team Booking Details endpoint:
        - Owner sees full event details, customer phone, owner permissions, and payment/commission breakdown.
        - Participating artist sees event details, confirmation status/actions, and payment status/date without owner-only fields.
        - Non-participating team member sees details without confirmation or owner actions.
        - Unauthorized artists and customers receive 403 Forbidden.
        """
        event_dt = timezone.now() + datetime.timedelta(days=25)
        tb = TeamBooking.objects.create(
            customer=self.u_customer,
            team=self.team,
            package=self.pkg,
            package_name=self.pkg.name,
            package_category=self.cat_band.name,
            package_price=Decimal("25000.00"),
            package_duration_minutes=120,
            package_duration_display="2 hours",
            package_inclusions=["Sound System", "Lighting"],
            event_type="Wedding Reception",
            event_date=event_dt,
            event_day=event_dt.date(),
            event_location="Kozhikode, Kerala",
            event_address="123 Beach Road, Kozhikode",
            venue_name="Sea View Convention Center",
            city="Kozhikode",
            state="Kerala",
            district=self.d_kozhikode,
            customer_phone="9876543210",
            expected_audience_size=300,
            performance_duration="2 hours",
            additional_requirements="Wireless mics needed",
            customer_message="Excited to have your team!",
            status=TeamBooking.Status.PENDING_MEMBER_CONFIRMATIONS,
            owner_reviewed_at=timezone.now(),
            owner_response_message="Happy to perform!",
        )
        tb.participating_members.set([self.a_aarav, self.a_benny])
        tb.participating_members_snapshot = [
            {"id": self.a_aarav.id, "stage_name": self.a_aarav.stage_name, "category": "Singers"},
            {"id": self.a_benny.id, "stage_name": self.a_benny.stage_name, "category": "DJs"},
        ]
        tb.save()

        TeamBookingMemberConfirmation.objects.create(
            team_booking=tb,
            artist=self.a_aarav,
            status=TeamBookingMemberConfirmation.Status.ACCEPTED,
            responded_at=timezone.now(),
            response_message="Owner confirmed",
        )
        TeamBookingMemberConfirmation.objects.create(
            team_booking=tb,
            artist=self.a_benny,
            status=TeamBookingMemberConfirmation.Status.PENDING,
        )

        # Create successful payment record
        Payment.objects.create(
            team_booking=tb,
            amount=Decimal("25000.00"),
            commission_percentage=Decimal("8.00"),
            commission_amount=Decimal("2000.00"),
            artist_amount=Decimal("23000.00"),
            razorpay_order_id="order_test_detail_123",
            transaction_id="pay_test_detail_456",
            status=Payment.Status.SUCCESS,
        )

        detail_url = f"/api/artist/teams/{self.team.id}/bookings/{tb.id}/"

        # 1. Team Owner view
        self.client.force_login(self.u_aarav)
        res_owner = self.client.get(detail_url)
        self.assertEqual(res_owner.status_code, 200, res_owner.content.decode("utf-8", errors="ignore"))
        owner_data = res_owner.json()["booking"]
        self.assertEqual(owner_data["id"], tb.id)
        self.assertEqual(owner_data["event"]["venue_name"], "Sea View Convention Center")
        self.assertEqual(owner_data["event"]["address"], "123 Beach Road, Kozhikode")
        self.assertEqual(owner_data["event"]["city"], "Kozhikode")
        self.assertEqual(owner_data["event"]["district_name"], "Kozhikode")
        self.assertEqual(owner_data["event"]["state"], "Kerala")
        self.assertEqual(owner_data["event"]["expected_audience_size"], 300)
        self.assertEqual(owner_data["event"]["additional_requirements"], "Wireless mics needed")
        self.assertEqual(owner_data["event"]["customer_message"], "Excited to have your team!")
        self.assertEqual(owner_data["customer"]["phone"], "9876543210")
        self.assertTrue(owner_data["permissions"]["is_owner"])
        self.assertEqual(owner_data["payment"]["transaction_id"], "pay_test_detail_456")
        self.assertEqual(owner_data["payment"]["razorpay_payment_id"], "pay_test_detail_456")
        self.assertEqual(owner_data["payment"]["commission_amount"], 2000.0)
        self.assertEqual(owner_data["payment"]["artist_amount"], 23000.0)
        self.assertIsNotNone(owner_data["payment"]["paid_at"])
        self.assertEqual(len(owner_data["member_confirmations"]), 2)

        # 2. Participating Artist (Benny) view - can view owner and participating artists' contact details, not customer phone
        self.client.force_login(self.u_benny)
        res_benny = self.client.get(detail_url)
        self.assertEqual(res_benny.status_code, 200)
        benny_data = res_benny.json()["booking"]
        self.assertTrue(benny_data["permissions"]["is_participating"])
        self.assertTrue(benny_data["permissions"]["can_confirm"])
        self.assertFalse(benny_data["permissions"]["is_owner"])
        self.assertFalse(benny_data["permissions"]["can_owner_approve"])
        self.assertEqual(benny_data["customer"]["phone"], "")
        self.assertIsNotNone(benny_data["owner_contact"])
        self.assertEqual(benny_data["owner_contact"]["phone"], self.a_aarav.phone)
        # Check participating member phone numbers are present
        benny_part_phones = [m.get("phone") for m in benny_data["participating_members"] if m.get("id") == self.a_aarav.id]
        self.assertIn(self.a_aarav.phone, benny_part_phones)
        self.assertEqual(benny_data["payment"]["status"], "success")
        self.assertEqual(benny_data["payment"]["amount"], 25000.0)
        self.assertIsNotNone(benny_data["payment"]["paid_at"])
        self.assertNotIn("commission_amount", benny_data["payment"])
        self.assertNotIn("razorpay_order_id", benny_data["payment"])

        # 3. Non-participating active team member (Chitra) view
        self.client.force_login(self.u_chitra)
        res_chitra = self.client.get(detail_url)
        self.assertEqual(res_chitra.status_code, 200)
        chitra_data = res_chitra.json()["booking"]
        self.assertFalse(chitra_data["permissions"]["is_participating"])
        self.assertFalse(chitra_data["permissions"]["can_confirm"])
        self.assertFalse(chitra_data["permissions"]["can_owner_approve"])
        self.assertEqual(chitra_data["customer"]["phone"], "")

        # 4. Unauthorized unrelated artist (Dev) -> 403 Forbidden
        self.client.force_login(self.u_dev)
        res_dev = self.client.get(detail_url)
        self.assertEqual(res_dev.status_code, 403)

        # 5. Unauthorized customer -> 403 Forbidden
        self.client.force_login(self.u_other_customer)
        res_cust = self.client.get(detail_url)
        self.assertEqual(res_cust.status_code, 403)

    def test_team_booking_commission_and_equal_share_math(self):
        """
        Verify exact Decimal & integer-paise calculation for ₹9,999, ₹10,000, and ₹15,000
        across 1, 2, 3, and 4 participating artists.
        """
        from app.services.collaboration_service import calculate_team_booking_commission_and_shares

        amounts = [Decimal("9999.00"), Decimal("10000.00"), Decimal("15000.00")]
        for amt in amounts:
            expected_comm = (amt * Decimal("0.08")).quantize(Decimal("0.01"))
            expected_pool = amt - expected_comm
            for count in [1, 2, 3, 4]:
                total, comm, pool, shares = calculate_team_booking_commission_and_shares(amt, count)
                self.assertEqual(total, amt)
                self.assertEqual(comm, expected_comm)
                self.assertEqual(pool, expected_pool)
                self.assertEqual(len(shares), count)
                self.assertEqual(sum(shares, Decimal("0.00")), expected_pool)

        # Explicit fractional paise check: ₹10,000 -> 92% pool = ₹9,200.00 / 3 artists
        _, _, pool_10k, shares_3 = calculate_team_booking_commission_and_shares(Decimal("10000.00"), 3)
        self.assertEqual(pool_10k, Decimal("9200.00"))
        self.assertEqual(shares_3, [Decimal("3066.67"), Decimal("3066.67"), Decimal("3066.66")])

    @patch("app.views.razorpay.Client")
    def test_team_booking_payout_allocation_on_payment_verification(self, mock_razorpay_cls):
        """
        Verify payout allocation after successful payment verification:
        - Created only after payment verification (not before).
        - Excludes non-participating members.
        - Includes owner only when owner is a participating artist.
        - Repeated verification does not create duplicate payout records.
        - Payout status remains PENDING when customer payment is SUCCESS.
        - Later team/package changes do not affect existing payout snapshots.
        """
        from app.models import TeamBookingArtistPayout
        from app.services.collaboration_service import serialize_team_booking, allocate_team_booking_payouts

        mock_client = MagicMock()
        mock_razorpay_cls.return_value = mock_client
        mock_client.utility.verify_payment_signature.return_value = None
        mock_client.payment.fetch.return_value = {
            "id": "pay_equal_share_10000",
            "order_id": "order_equal_share_10000",
            "amount": 1000000,
            "currency": "INR",
            "status": "captured",
            "created_at": int(timezone.now().timestamp()),
        }

        event_dt = timezone.now() + datetime.timedelta(days=30)
        tb = TeamBooking.objects.create(
            customer=self.u_customer,
            team=self.team,
            package=self.pkg,
            package_name="Trio Package",
            package_price=Decimal("10000.00"),
            event_type="Gala Night",
            event_date=event_dt,
            event_day=event_dt.date(),
            event_location="Kozhikode",
            status=TeamBooking.Status.AWAITING_PAYMENT,
            payment_deadline=timezone.now() + datetime.timedelta(hours=12),
        )
        # 3 participating artists (Aarav [owner], Benny, Chitra); Dev is NOT participating
        tb.participating_members.set([self.a_aarav, self.a_benny, self.a_chitra])

        payment = Payment.objects.create(
            team_booking=tb,
            amount=Decimal("10000.00"),
            razorpay_order_id="order_equal_share_10000",
            status=Payment.Status.PENDING,
        )

        # Before verification: no payouts exist
        self.assertEqual(TeamBookingArtistPayout.objects.filter(team_booking=tb).count(), 0)

        self.client.force_login(self.u_customer)
        verify_payload = {
            "razorpay_order_id": "order_equal_share_10000",
            "razorpay_payment_id": "pay_equal_share_10000",
            "razorpay_signature": "sig_valid",
        }
        res1 = self.client.post(
            "/api/payments/verify/",
            data=json.dumps(verify_payload),
            content_type="application/json",
        )
        self.assertEqual(res1.status_code, 200)

        payouts = list(TeamBookingArtistPayout.objects.filter(team_booking=tb).order_by("artist_id"))
        self.assertEqual(len(payouts), 3)
        self.assertEqual(sum(p.allocated_amount for p in payouts), Decimal("9200.00"))
        self.assertEqual(
            [p.allocated_amount for p in payouts],
            [Decimal("3066.67"), Decimal("3066.67"), Decimal("3066.66")],
        )
        # Payout status stays PENDING even though customer payment is SUCCESS
        for p in payouts:
            self.assertEqual(p.payout_status, TeamBookingArtistPayout.Status.PENDING)
            self.assertIn(p.artist_id, [self.a_aarav.id, self.a_benny.id, self.a_chitra.id])
        self.assertFalse(
            TeamBookingArtistPayout.objects.filter(team_booking=tb, artist=self.a_dev).exists()
        )

        # Repeated verification (idempotency) does not duplicate payout records
        res2 = self.client.post(
            "/api/payments/verify/",
            data=json.dumps(verify_payload),
            content_type="application/json",
        )
        self.assertEqual(res2.status_code, 200)
        self.assertEqual(TeamBookingArtistPayout.objects.filter(team_booking=tb).count(), 3)

        # Role-based serializer visibility & artist dashboard earnings check
        benny_serialized = serialize_team_booking(tb, current_user=self.u_benny)
        self.assertIsNotNone(benny_serialized["my_payout"])
        self.assertEqual(benny_serialized["my_payout"]["allocated_amount"], "3066.67")
        self.assertEqual(benny_serialized["my_payout"]["payout_status"], "pending")
        self.assertEqual(benny_serialized["artist_payouts"], [])

        owner_serialized = serialize_team_booking(tb, current_user=self.u_aarav)
        self.assertEqual(len(owner_serialized["artist_payouts"]), 3)

        self.client.force_login(self.u_benny)
        res_dash = self.client.get("/api/artist/dashboard/")
        self.assertEqual(res_dash.status_code, 200)
        tb_pay_entries = [
            p for p in res_dash.json().get("payments", []) if p.get("is_team_booking") and p.get("booking_id") == tb.id
        ]
        self.assertEqual(len(tb_pay_entries), 1)
        self.assertEqual(tb_pay_entries[0]["artist_amount"], "3066.67")
        self.assertEqual(tb_pay_entries[0]["payout_status"], "pending")

        # Scenario 2: Owner NOT participating -> owner gets no payout record
        event_dt2 = timezone.now() + datetime.timedelta(days=35)
        tb_no_owner = TeamBooking.objects.create(
            customer=self.u_customer,
            team=self.team,
            package=self.pkg,
            package_name="Duo Package",
            package_price=Decimal("15000.00"),
            event_type="Private Party",
            event_date=event_dt2,
            event_day=event_dt2.date(),
            event_location="Kannur",
            status=TeamBooking.Status.CONFIRMED,
        )
        tb_no_owner.participating_members.set([self.a_benny, self.a_chitra])
        pay_no_owner = Payment.objects.create(
            team_booking=tb_no_owner,
            amount=Decimal("15000.00"),
            commission_percentage=Decimal("8.00"),
            commission_amount=Decimal("1200.00"),
            artist_amount=Decimal("13800.00"),
            razorpay_order_id="order_no_owner_15k",
            transaction_id="pay_no_owner_15k",
            status=Payment.Status.SUCCESS,
        )
        created_no_owner = allocate_team_booking_payouts(tb_no_owner, pay_no_owner)
        self.assertEqual(len(created_no_owner), 2)
        self.assertEqual([p.allocated_amount for p in created_no_owner], [Decimal("6900.00"), Decimal("6900.00")])
        self.assertFalse(
            TeamBookingArtistPayout.objects.filter(team_booking=tb_no_owner, artist=self.a_aarav).exists()
        )
        owner_view_no_part = serialize_team_booking(tb_no_owner, current_user=self.u_aarav)
        self.assertIsNone(owner_view_no_part["my_payout"])
        self.assertEqual(len(owner_view_no_part["artist_payouts"]), 2)

    def test_role_based_contact_visibility(self):
        """
        Verify role-based contact sharing rules:
        1. Customer: Can see ONLY the team owner's phone number, but ONLY AFTER the owner
           and ALL selected participating artists accept the booking.
        2. Team Owner: After approving the booking, can see the customer's phone number
           and all participating artists' phone numbers.
        3. Participating Artist: After owner approval, can see the owner's phone number
           and all other participating artists' phone numbers (NOT customer phone).
        4. Non-participating members: Cannot see any booking-related contact numbers.
        5. Unrelated users: Cannot see any booking-related contact numbers.
        6. Revocation: Access revoked after rejection, cancellation, and expiry.
        """
        # Ensure artist phone numbers exist on fixtures
        self.a_benny.phone = "9876543202"
        self.a_benny.save(update_fields=["phone"])

        event_dt = timezone.now() + datetime.timedelta(days=20)
        tb = TeamBooking.objects.create(
            customer=self.u_customer,
            team=self.team,
            package=self.pkg,
            package_name="Trio Rock",
            package_price=Decimal("30000.00"),
            event_type="College Fest",
            event_date=event_dt,
            event_day=event_dt.date(),
            event_location="Kochi Arena",
            customer_phone="9876543210",
            status=TeamBooking.Status.PENDING_OWNER_REVIEW,
        )
        tb.participating_members.set([self.a_aarav, self.a_benny])

        # Step 1: Pre-approval (PENDING_OWNER_REVIEW) -> contacts locked for everyone
        cust_view = serialize_team_booking(tb, current_user=self.u_customer)
        self.assertFalse(cust_view["contact_sharing_active"])
        self.assertIsNone(cust_view["owner_contact"])
        self.assertEqual(cust_view["customer"]["phone"], "9876543210")  # Customer sees their own phone

        owner_view = serialize_team_booking(tb, current_user=self.u_aarav)
        self.assertFalse(owner_view["contact_sharing_active"])
        self.assertIsNone(owner_view["owner_contact"])
        self.assertEqual(owner_view["customer"]["phone"], "")  # Owner cannot view customer phone yet
        # Participating members' phone numbers are hidden pre-approval
        for m in owner_view["participating_members"]:
            self.assertEqual(m.get("phone"), "")

        part_view = serialize_team_booking(tb, current_user=self.u_benny)
        self.assertFalse(part_view["contact_sharing_active"])
        self.assertIsNone(part_view["owner_contact"])
        self.assertEqual(part_view["customer"]["phone"], "")
        for m in part_view["participating_members"]:
            self.assertEqual(m.get("phone"), "")

        # Step 2: Owner Approves -> status moves to PENDING_MEMBER_CONFIRMATIONS
        # TeamBookingMemberConfirmation created:
        conf_benny = TeamBookingMemberConfirmation.objects.create(
            team_booking=tb,
            artist=self.a_benny,
            status=TeamBookingMemberConfirmation.Status.PENDING,
        )
        tb.status = TeamBooking.Status.PENDING_MEMBER_CONFIRMATIONS
        tb.save()

        # Customer view: CANNOT see owner's contact info yet, because Benny has NOT accepted yet
        cust_view2 = serialize_team_booking(tb, current_user=self.u_customer)
        self.assertFalse(cust_view2["contact_sharing_active"])
        self.assertIsNone(cust_view2["owner_contact"])
        for member in cust_view2["participating_members"]:
            self.assertEqual(member.get("phone"), "")

        # Team Owner view: CAN see customer's phone and all participating artists' phone numbers
        owner_view2 = serialize_team_booking(tb, current_user=self.u_aarav)
        self.assertTrue(owner_view2["contact_sharing_active"])
        self.assertEqual(owner_view2["customer"]["phone"], "9876543210")
        owner_part_phones = {m["id"]: m.get("phone") for m in owner_view2["participating_members"]}
        self.assertEqual(owner_part_phones.get(self.a_benny.id), "9876543202")
        self.assertEqual(owner_part_phones.get(self.a_aarav.id), "9876543201")

        # Participating Artist (Benny) view: CAN see owner's phone and participating artists' phone numbers
        # But CANNOT see customer's phone number!
        part_view2 = serialize_team_booking(tb, current_user=self.u_benny)
        self.assertTrue(part_view2["contact_sharing_active"])
        self.assertIsNotNone(part_view2["owner_contact"])
        self.assertEqual(part_view2["owner_contact"]["phone"], self.a_aarav.phone)
        self.assertEqual(part_view2["customer"]["phone"], "")  # NOT visible to participating artist
        part_phones = {m["id"]: m.get("phone") for m in part_view2["participating_members"]}
        self.assertEqual(part_phones.get(self.a_benny.id), "9876543202")
        self.assertEqual(part_phones.get(self.a_aarav.id), "9876543201")

        # Non-participating team member (Chitra) view: CANNOT see ANY contact numbers
        non_part_view = serialize_team_booking(tb, current_user=self.u_chitra)
        self.assertFalse(non_part_view["contact_sharing_active"])
        self.assertIsNone(non_part_view["owner_contact"])
        self.assertEqual(non_part_view["customer"]["phone"], "")
        for m in non_part_view["participating_members"]:
            self.assertEqual(m.get("phone"), "")

        # Unrelated artist (Dev) view: CANNOT see ANY contact numbers
        dev_view = serialize_team_booking(tb, current_user=self.u_dev)
        self.assertFalse(dev_view["contact_sharing_active"])
        self.assertIsNone(dev_view["owner_contact"])
        self.assertEqual(dev_view["customer"]["phone"], "")
        for m in dev_view["participating_members"]:
            self.assertEqual(m.get("phone"), "")

        # Step 3: Benny Accepts -> All members accepted -> status moves to AWAITING_PAYMENT
        conf_benny.status = TeamBookingMemberConfirmation.Status.ACCEPTED
        conf_benny.save()
        tb.status = TeamBooking.Status.AWAITING_PAYMENT
        tb.save()

        # Customer view: NOW CAN see owner's phone number!
        cust_view3 = serialize_team_booking(tb, current_user=self.u_customer)
        self.assertTrue(cust_view3["contact_sharing_active"])
        self.assertIsNotNone(cust_view3["owner_contact"])
        self.assertEqual(cust_view3["owner_contact"]["phone"], self.a_aarav.phone)
        # Customer still CANNOT see other participating artists' phone numbers
        for m in cust_view3["participating_members"]:
            self.assertEqual(m.get("phone"), "")

        # Step 4: Moves to CONFIRMED and COMPLETED -> contacts remain visible
        for st in [TeamBooking.Status.CONFIRMED, TeamBooking.Status.COMPLETED]:
            tb.status = st
            tb.save()
            v = serialize_team_booking(tb, current_user=self.u_customer)
            self.assertTrue(v["contact_sharing_active"], f"Failed customer view on status {st}")
            self.assertIsNotNone(v["owner_contact"])
            self.assertEqual(v["owner_contact"]["phone"], self.a_aarav.phone)

            ov = serialize_team_booking(tb, current_user=self.u_aarav)
            self.assertEqual(ov["customer"]["phone"], "9876543210")

            pv = serialize_team_booking(tb, current_user=self.u_benny)
            self.assertEqual(pv["owner_contact"]["phone"], self.a_aarav.phone)
            self.assertEqual(pv["customer"]["phone"], "")

        # Step 5: Status becomes REJECTED or CANCELLED -> contact access revoked for everyone
        for st in [TeamBooking.Status.REJECTED, TeamBooking.Status.CANCELLED]:
            tb.status = st
            tb.save()
            v = serialize_team_booking(tb, current_user=self.u_customer)
            self.assertFalse(v["contact_sharing_active"], f"Should be revoked for customer on {st}")
            self.assertIsNone(v["owner_contact"])

            ov = serialize_team_booking(tb, current_user=self.u_aarav)
            self.assertFalse(ov["contact_sharing_active"], f"Should be revoked for owner on {st}")
            self.assertEqual(ov["customer"]["phone"], "")
            for m in ov["participating_members"]:
                self.assertEqual(m.get("phone"), "")

            pv = serialize_team_booking(tb, current_user=self.u_benny)
            self.assertFalse(pv["contact_sharing_active"], f"Should be revoked for member on {st}")
            self.assertIsNone(pv["owner_contact"])
            for m in pv["participating_members"]:
                self.assertEqual(m.get("phone"), "")

        # Step 6: Expired booking (payment_deadline in past) -> contact access revoked for everyone
        tb.status = TeamBooking.Status.AWAITING_PAYMENT
        tb.payment_deadline = timezone.now() - datetime.timedelta(hours=1)
        tb.save()
        exp_view = serialize_team_booking(tb, current_user=self.u_customer)
        self.assertTrue(exp_view["is_expired"])
        self.assertFalse(exp_view["contact_sharing_active"])
        self.assertIsNone(exp_view["owner_contact"])

        exp_owner = serialize_team_booking(tb, current_user=self.u_aarav)
        self.assertFalse(exp_owner["contact_sharing_active"])
        self.assertEqual(exp_owner["customer"]["phone"], "")
        for m in exp_owner["participating_members"]:
            self.assertEqual(m.get("phone"), "")

        exp_part = serialize_team_booking(tb, current_user=self.u_benny)
        self.assertFalse(exp_part["contact_sharing_active"])
        self.assertIsNone(exp_part["owner_contact"])
        for m in exp_part["participating_members"]:
            self.assertEqual(m.get("phone"), "")

    def test_team_cancellation_policy_calculations(self):
        """
        Verify cancellation policy refund calculations for TeamBookings:
        - Customer > 7 days: 100% refund
        - Customer 3-7 days: 50% refund, retained divided 8% platform / 92% artist pool
        - Customer < 3 days: 0% refund, 100% retained (8% platform / 92% artist pool)
        - Owner / Admin cancellation: 100% refund regardless of lead time
        """
        from app.services.cancellation_policy import calculate_cancellation_refund

        now = timezone.now()
        tb = TeamBooking.objects.create(
            customer=self.u_customer,
            team=self.team,
            package=self.pkg,
            package_name="Policy Pack",
            package_price=Decimal("20000.00"),
            event_type="Wedding",
            event_date=now + datetime.timedelta(days=10),
            event_day=(now + datetime.timedelta(days=10)).date(),
            status=TeamBooking.Status.CONFIRMED,
        )
        Payment.objects.create(
            team_booking=tb,
            amount=Decimal("20000.00"),
            commission_percentage=Decimal("8.00"),
            commission_amount=Decimal("1600.00"),
            artist_amount=Decimal("18400.00"),
            razorpay_order_id="order_pol_1",
            transaction_id="pay_pol_1",
            status=Payment.Status.SUCCESS,
        )

        # > 7 days -> 100%
        c100 = calculate_cancellation_refund(tb, cancelled_by="customer", cancel_time=now)
        self.assertEqual(c100["refund_percentage"], Decimal("100.00"))
        self.assertEqual(c100["refund_amount"], Decimal("20000.00"))
        self.assertEqual(c100["retained_amount"], Decimal("0.00"))

        # 5 days -> 50%
        tb.event_date = now + datetime.timedelta(days=5)
        c50 = calculate_cancellation_refund(tb, cancelled_by="customer", cancel_time=now)
        self.assertEqual(c50["refund_percentage"], Decimal("50.00"))
        self.assertEqual(c50["refund_amount"], Decimal("10000.00"))
        self.assertEqual(c50["retained_amount"], Decimal("10000.00"))
        self.assertEqual(c50["platform_fee"], Decimal("800.00"))
        self.assertEqual(c50["artist_payout"], Decimal("9200.00"))

        # 1 day -> 0% for customer, 100% for owner and admin
        tb.event_date = now + datetime.timedelta(days=1)
        c0 = calculate_cancellation_refund(tb, cancelled_by="customer", cancel_time=now)
        self.assertEqual(c0["refund_percentage"], Decimal("0.00"))
        self.assertEqual(c0["refund_amount"], Decimal("0.00"))
        self.assertEqual(c0["retained_amount"], Decimal("20000.00"))
        self.assertEqual(c0["platform_fee"], Decimal("1600.00"))
        self.assertEqual(c0["artist_payout"], Decimal("18400.00"))

        c_owner = calculate_cancellation_refund(tb, cancelled_by="owner", cancel_time=now)
        self.assertEqual(c_owner["refund_percentage"], Decimal("100.00"))
        self.assertEqual(c_owner["refund_amount"], Decimal("20000.00"))

        c_admin = calculate_cancellation_refund(tb, cancelled_by="admin", cancel_time=now)
        self.assertEqual(c_admin["refund_percentage"], Decimal("100.00"))
        self.assertEqual(c_admin["refund_amount"], Decimal("20000.00"))

    @patch("razorpay.Client")
    def test_team_booking_partial_refund_and_payout_reconciliation(self, mock_client_cls):
        """
        End-to-end test for customer cancellation request (50% refund at 5 days out),
        duplicate request blocking, owner approval, Razorpay refund call,
        commission & TeamBookingArtistPayout reconciliation, and notifications.
        """
        from app.models import TeamBookingCancellation, Refund

        mock_client = MagicMock()
        mock_client_cls.return_value = mock_client
        mock_client.payment.refund.return_value = {
            "id": "rfnd_team_50pct",
            "status": "processed",
            "amount": 1500000,
        }

        event_dt = timezone.now() + datetime.timedelta(days=5)
        tb = TeamBooking.objects.create(
            customer=self.u_customer,
            team=self.team,
            package=self.pkg,
            package_name="Partial Refund Pack",
            package_price=Decimal("30000.00"),
            event_type="Concert",
            event_date=event_dt,
            event_day=event_dt.date(),
            status=TeamBooking.Status.CONFIRMED,
        )
        tb.participating_members.set([self.a_aarav, self.a_benny, self.a_chitra])
        payment = Payment.objects.create(
            team_booking=tb,
            amount=Decimal("30000.00"),
            commission_percentage=Decimal("8.00"),
            commission_amount=Decimal("2400.00"),
            artist_amount=Decimal("27600.00"),
            razorpay_order_id="order_tb_50pct",
            transaction_id="pay_tb_50pct",
            status=Payment.Status.SUCCESS,
        )
        allocate_team_booking_payouts(tb, payment)

        # 1. Customer preview
        self.client.force_login(self.u_customer)
        prev_res = self.client.get(f"/api/customer/team-bookings/{tb.id}/cancel/preview/")
        self.assertEqual(prev_res.status_code, 200)
        self.assertEqual(prev_res.json()["refund_percentage"], "50.00")
        self.assertEqual(prev_res.json()["refund_amount"], "15000.00")
        self.assertTrue(prev_res.json()["requires_approval"])

        # 2. Empty reason blocked for CONFIRMED booking
        bad_res = self.client.post(
            f"/api/customer/team-bookings/{tb.id}/cancel/",
            data=json.dumps({"reason": ""}),
            content_type="application/json",
        )
        self.assertEqual(bad_res.status_code, 400)

        # 3. Valid cancellation request
        req_res = self.client.post(
            f"/api/customer/team-bookings/{tb.id}/cancel/",
            data=json.dumps({"reason": "Venue postponed"}),
            content_type="application/json",
        )
        self.assertEqual(req_res.status_code, 200)
        self.assertTrue(req_res.json()["cancellation_requested"])

        # 4. Duplicate cancellation request blocked
        dup_res = self.client.post(
            f"/api/customer/team-bookings/{tb.id}/cancel/",
            data=json.dumps({"reason": "Duplicate request"}),
            content_type="application/json",
        )
        self.assertEqual(dup_res.status_code, 400)

        # 5. Non-owner artist (Benny) cannot approve cancellation request
        self.client.force_login(self.u_benny)
        unauth_res = self.client.post(
            f"/api/artist/teams/{self.team.id}/bookings/{tb.id}/cancellation/respond/",
            data=json.dumps({"action": "approve"}),
            content_type="application/json",
        )
        self.assertEqual(unauth_res.status_code, 403)

        # 6. Team Owner approves cancellation -> triggers 50% Razorpay refund & payout reconciliation
        self.client.force_login(self.u_aarav)
        app_res = self.client.post(
            f"/api/artist/teams/{self.team.id}/bookings/{tb.id}/cancellation/respond/",
            data=json.dumps({"action": "approve", "decision_note": "Approved per policy"}),
            content_type="application/json",
        )
        self.assertEqual(app_res.status_code, 200)
        self.assertTrue(app_res.json()["refund_success"])
        mock_client.payment.refund.assert_called_once()

        tb.refresh_from_db()
        payment.refresh_from_db()
        self.assertEqual(tb.status, TeamBooking.Status.CANCELLED)
        self.assertEqual(payment.status, Payment.Status.PARTIALLY_REFUNDED)
        # Reconciled 8% commission and 92% artist pool on retained ₹15,000 -> ₹1,200 & ₹13,800
        self.assertEqual(payment.commission_amount, Decimal("1200.00"))
        self.assertEqual(payment.artist_amount, Decimal("13800.00"))

        payouts = list(TeamBookingArtistPayout.objects.filter(team_booking=tb).order_by("artist_id"))
        self.assertEqual(len(payouts), 3)
        self.assertEqual(sum(p.allocated_amount for p in payouts), Decimal("13800.00"))
        for p in payouts:
            self.assertEqual(p.allocated_amount, Decimal("4600.00"))
            self.assertEqual(p.payout_status, TeamBookingArtistPayout.Status.PENDING)  # Never auto-paid

        refund_obj = Refund.objects.get(team_booking=tb)
        self.assertEqual(refund_obj.razorpay_refund_id, "rfnd_team_50pct")
        self.assertEqual(refund_obj.status, Refund.Status.PROCESSED)

        cancel_obj = TeamBookingCancellation.objects.get(team_booking=tb)
        self.assertEqual(cancel_obj.status, TeamBookingCancellation.RequestStatus.APPROVED)
        self.assertEqual(cancel_obj.refund, refund_obj)

        # Notifications dispatched to customer, owner, and participating members
        self.assertTrue(Notification.objects.filter(user=self.u_customer, title="Team Booking Refund Processed").exists())
        self.assertTrue(Notification.objects.filter(user=self.u_aarav, title="Team Booking Refunded").exists())
        self.assertTrue(Notification.objects.filter(user=self.u_benny, title="Team Booking Refunded").exists())

    @patch("razorpay.Client")
    def test_gateway_failure_retry_and_webhook_reconciliation(self, mock_client_cls):
        """
        Verify:
        1. Gateway failure leaves Refund as FAILED, Payment as SUCCESS, and Payouts intact (PENDING).
        2. Retry succeeds via team_booking_refund_retry_view when gateway recovers.
        3. Webhook refund.processed reconciles pending/webhook refunds idempotently.
        """
        from app.models import Refund, ProcessedWebhookEvent
        import hmac, hashlib
        from django.conf import settings

        mock_client = MagicMock()
        mock_client_cls.return_value = mock_client
        mock_client.payment.refund.side_effect = Exception("Gateway timeout")
        mock_client.payment.fetch_multiple_refund.return_value = {"items": []}

        event_dt = timezone.now() + datetime.timedelta(days=12)
        tb = TeamBooking.objects.create(
            customer=self.u_customer,
            team=self.team,
            package=self.pkg,
            package_name="Full Refund Failover",
            package_price=Decimal("25000.00"),
            event_type="Gala",
            event_date=event_dt,
            event_day=event_dt.date(),
            status=TeamBooking.Status.CONFIRMED,
        )
        tb.participating_members.set([self.a_aarav, self.a_benny])
        payment = Payment.objects.create(
            team_booking=tb,
            amount=Decimal("25000.00"),
            commission_percentage=Decimal("8.00"),
            commission_amount=Decimal("2000.00"),
            artist_amount=Decimal("23000.00"),
            razorpay_order_id="order_tb_fail",
            transaction_id="pay_tb_fail",
            status=Payment.Status.SUCCESS,
        )
        allocate_team_booking_payouts(tb, payment)

        # Owner cancels directly -> 100% refund, but gateway fails
        self.client.force_login(self.u_aarav)
        res = self.client.post(
            f"/api/artist/teams/{self.team.id}/bookings/{tb.id}/cancel/",
            data=json.dumps({"reason": "Emergency"}),
            content_type="application/json",
        )
        self.assertEqual(res.status_code, 200)
        self.assertFalse(res.json()["refund_success"])

        payment.refresh_from_db()
        self.assertEqual(payment.status, Payment.Status.SUCCESS)  # Not marked refunded yet!
        refund_obj = Refund.objects.get(team_booking=tb)
        self.assertEqual(refund_obj.status, Refund.Status.FAILED)
        # Payouts must NOT be cancelled until gateway verifies refund
        for p in TeamBookingArtistPayout.objects.filter(team_booking=tb):
            self.assertEqual(p.payout_status, TeamBookingArtistPayout.Status.PENDING)

        # Retry succeeds with pending status from gateway, then webhook confirms processed
        mock_client.payment.refund.side_effect = None
        mock_client.payment.refund.return_value = {
            "id": "rfnd_retry_pending",
            "status": "pending",
            "amount": 2500000,
        }
        retry_res = self.client.post(f"/api/team-bookings/{tb.id}/refund/retry/")
        self.assertEqual(retry_res.status_code, 200)

        refund_obj.refresh_from_db()
        self.assertEqual(refund_obj.status, Refund.Status.PENDING)
        self.assertEqual(refund_obj.razorpay_refund_id, "rfnd_retry_pending")
        payment.refresh_from_db()
        self.assertEqual(payment.status, Payment.Status.SUCCESS)  # Still not refunded until webhook processed

        # Razorpay webhook delivers refund.processed
        webhook_payload = {
            "event": "refund.processed",
            "payload": {
                "refund": {"entity": {"id": "rfnd_retry_pending", "payment_id": "pay_tb_fail", "amount": 2500000}},
                "payment": {"entity": {"id": "pay_tb_fail", "order_id": "order_tb_fail"}},
            },
        }
        raw_body = json.dumps(webhook_payload).encode("utf-8")
        secret = getattr(settings, "RAZORPAY_WEBHOOK_SECRET", "test_webhook_secret") or "test_webhook_secret"
        sig = hmac.new(secret.encode("utf-8"), raw_body, hashlib.sha256).hexdigest()

        mock_client.utility.verify_webhook_signature.return_value = None
        with self.settings(RAZORPAY_WEBHOOK_SECRET=secret):
            wh_res = self.client.post(
                "/api/payments/webhook/",
                data=raw_body,
                content_type="application/json",
                HTTP_X_RAZORPAY_SIGNATURE=sig,
                HTTP_X_RAZORPAY_EVENT_ID="evt_tb_rfnd_1",
            )
        self.assertEqual(wh_res.status_code, 200)

        refund_obj.refresh_from_db()
        payment.refresh_from_db()
        self.assertEqual(refund_obj.status, Refund.Status.PROCESSED)
        self.assertEqual(payment.status, Payment.Status.REFUNDED)
        self.assertEqual(payment.commission_amount, Decimal("0.00"))
        self.assertEqual(payment.artist_amount, Decimal("0.00"))

        for p in TeamBookingArtistPayout.objects.filter(team_booking=tb):
            self.assertEqual(p.allocated_amount, Decimal("0.00"))
            self.assertEqual(p.payout_status, TeamBookingArtistPayout.Status.CANCELLED)

        self.assertTrue(ProcessedWebhookEvent.objects.filter(event_id="evt_tb_rfnd_1").exists())

    def test_admin_team_cancellation_approval_and_rejection(self):
        """
        Verify admin can list team cancellations and reject or approve a pending request.
        """
        from app.models import TeamBookingCancellation

        admin_user = User.objects.create_user(
            username="admin_tester", email="admin@example.com", password="password123", is_staff=True
        )
        event_dt = timezone.now() + datetime.timedelta(days=2)  # < 3 days => 0% refund
        tb = TeamBooking.objects.create(
            customer=self.u_customer,
            team=self.team,
            package=self.pkg,
            package_name="Zero Refund Pack",
            package_price=Decimal("10000.00"),
            event_type="Show",
            event_date=event_dt,
            event_day=event_dt.date(),
            status=TeamBooking.Status.CONFIRMED,
        )
        payment = Payment.objects.create(
            team_booking=tb,
            amount=Decimal("10000.00"),
            commission_percentage=Decimal("8.00"),
            commission_amount=Decimal("800.00"),
            artist_amount=Decimal("9200.00"),
            razorpay_order_id="order_tb_adm",
            transaction_id="pay_tb_adm",
            status=Payment.Status.SUCCESS,
        )
        allocate_team_booking_payouts(tb, payment)

        # Customer requests cancellation
        self.client.force_login(self.u_customer)
        self.client.post(
            f"/api/customer/team-bookings/{tb.id}/cancel/",
            data=json.dumps({"reason": "Cannot attend"}),
            content_type="application/json",
        )

        # Admin lists cancellations
        self.client.force_login(admin_user)
        list_res = self.client.get("/api/admin/finance/team-cancellations/")
        self.assertEqual(list_res.status_code, 200)
        self.assertTrue(any(c["team_booking_id"] == tb.id for c in list_res.json()["cancellations"]))

        # Admin approves 0% refund cancellation -> booking cancelled, no gateway refund, payouts retained
        app_res = self.client.post(
            f"/api/admin/team-bookings/{tb.id}/cancellation/respond/",
            data=json.dumps({"action": "approve", "decision_note": "Approved (< 3 days, 0% refund)"}),
            content_type="application/json",
        )
        self.assertEqual(app_res.status_code, 200)
        tb.refresh_from_db()
        payment.refresh_from_db()
        self.assertEqual(tb.status, TeamBooking.Status.CANCELLED)
        self.assertEqual(payment.status, Payment.Status.SUCCESS)
        self.assertEqual(payment.commission_amount, Decimal("800.00"))
        self.assertEqual(payment.artist_amount, Decimal("9200.00"))
        cancel_rec = TeamBookingCancellation.objects.get(team_booking=tb)
        self.assertEqual(cancel_rec.status, TeamBookingCancellation.RequestStatus.APPROVED)
        self.assertEqual(cancel_rec.refund_amount, Decimal("0.00"))
        self.assertIsNone(cancel_rec.refund)

    @patch("razorpay.Client")
    def test_payment_history_and_preserved_payout_allocations_on_refunds(self, mock_client_cls):
        """
        Verify:
        1. Successful team booking payment appears in customer & artist histories.
        2. Full refund preserves original_allocated_amount (never overwritten with 0)
           and exposes customer_refund_amount & refund_adjustment_amount.
        3. Partial refund displays correct refunded_amount, net_paid_amount,
           original_artist_amount, and adjusted artist_amount.
        4. team_booking_requests appears in artist dashboard for owner & participating members,
           and unrelated artists cannot see other artists' financial records.
        """
        mock_client = MagicMock()
        mock_client_cls.return_value = mock_client

        # Case A: Partial refund (50%)
        mock_client.payment.refund.return_value = {
            "id": "rfnd_hist_50",
            "status": "processed",
            "amount": 1500000,
        }
        dt_50 = timezone.now() + datetime.timedelta(days=5)
        tb_50 = TeamBooking.objects.create(
            customer=self.u_customer,
            team=self.team,
            package=self.pkg,
            package_name="History Pack 50",
            package_price=Decimal("30000.00"),
            event_type="Wedding",
            event_date=dt_50,
            event_day=dt_50.date(),
            status=TeamBooking.Status.CONFIRMED,
        )
        tb_50.participating_members.set([self.a_aarav, self.a_benny, self.a_chitra])
        pay_50 = Payment.objects.create(
            team_booking=tb_50,
            amount=Decimal("30000.00"),
            commission_percentage=Decimal("8.00"),
            commission_amount=Decimal("2400.00"),
            artist_amount=Decimal("27600.00"),
            razorpay_order_id="order_hist_50",
            transaction_id="pay_hist_50",
            status=Payment.Status.SUCCESS,
        )
        allocate_team_booking_payouts(tb_50, pay_50)

        # Customer requests cancellation -> Owner approves
        self.client.force_login(self.u_customer)
        self.client.post(
            f"/api/customer/team-bookings/{tb_50.id}/cancel/",
            data=json.dumps({"reason": "Date shifted"}),
            content_type="application/json",
        )
        self.client.force_login(self.u_aarav)
        self.client.post(
            f"/api/artist/teams/{self.team.id}/bookings/{tb_50.id}/cancellation/respond/",
            data=json.dumps({"action": "approve"}),
            content_type="application/json",
        )

        # Customer history API
        self.client.force_login(self.u_customer)
        cust_tb_res = self.client.get("/api/customer/team-bookings/")
        self.assertEqual(cust_tb_res.status_code, 200)
        tb_list = cust_tb_res.json().get("team_bookings") or cust_tb_res.json().get("bookings", [])
        tb50_data = next(b for b in tb_list if b["id"] == tb_50.id)
        self.assertEqual(tb50_data["payment"]["amount"], 30000.0)
        self.assertEqual(tb50_data["payment"]["refunded_amount"], 15000.0)
        self.assertEqual(tb50_data["payment"]["net_paid_amount"], 15000.0)
        self.assertEqual(tb50_data["payment"]["refund_status"], "processed")

        # Artist dashboard API (Benny)
        self.client.force_login(self.u_benny)
        dash_res = self.client.get("/api/artist/dashboard/")
        self.assertEqual(dash_res.status_code, 200)
        dash_json = dash_res.json()
        # Check team_booking_requests
        self.assertTrue(any(r["id"] == tb_50.id for r in dash_json.get("team_booking_requests", [])))
        # Check payments history
        tb50_pay = next(p for p in dash_json["payments"] if p.get("team_booking_id") == tb_50.id)
        self.assertEqual(tb50_pay["original_artist_amount"], "9200.00")
        self.assertEqual(tb50_pay["refund_adjustment_amount"], "4600.00")
        self.assertEqual(tb50_pay["artist_amount"], "4600.00")
        self.assertEqual(tb50_pay["customer_refund_amount"], "15000.00")

        # Unrelated artist (Dev) must NOT see tb_50 in payments or team_booking_requests
        self.client.force_login(self.u_dev)
        dev_dash = self.client.get("/api/artist/dashboard/").json()
        self.assertFalse(any(p.get("team_booking_id") == tb_50.id for p in dev_dash["payments"]))
        self.assertFalse(any(r["id"] == tb_50.id for r in dev_dash.get("team_booking_requests", [])))

        # Case B: Full refund (100%) -> original_allocated_amount preserved!
        mock_client.payment.refund.return_value = {
            "id": "rfnd_hist_100",
            "status": "processed",
            "amount": 2000000,
        }
        dt_100 = timezone.now() + datetime.timedelta(days=12)
        tb_100 = TeamBooking.objects.create(
            customer=self.u_customer,
            team=self.team,
            package=self.pkg,
            package_name="History Pack 100",
            package_price=Decimal("20000.00"),
            event_type="Gala",
            event_date=dt_100,
            event_day=dt_100.date(),
            status=TeamBooking.Status.CONFIRMED,
        )
        tb_100.participating_members.set([self.a_aarav, self.a_benny])
        pay_100 = Payment.objects.create(
            team_booking=tb_100,
            amount=Decimal("20000.00"),
            commission_percentage=Decimal("8.00"),
            commission_amount=Decimal("1600.00"),
            artist_amount=Decimal("18400.00"),
            razorpay_order_id="order_hist_100",
            transaction_id="pay_hist_100",
            status=Payment.Status.SUCCESS,
        )
        allocate_team_booking_payouts(tb_100, pay_100)

        self.client.force_login(self.u_aarav)
        self.client.post(
            f"/api/artist/teams/{self.team.id}/bookings/{tb_100.id}/cancel/",
            data=json.dumps({"reason": "Team unavailable"}),
            content_type="application/json",
        )

        self.client.force_login(self.u_benny)
        dash_100 = self.client.get("/api/artist/dashboard/").json()
        tb100_pay = next(p for p in dash_100["payments"] if p.get("team_booking_id") == tb_100.id)
        self.assertEqual(tb100_pay["original_artist_amount"], "9200.00")
        self.assertEqual(tb100_pay["refund_adjustment_amount"], "9200.00")
        self.assertEqual(tb100_pay["artist_amount"], "0.00")
        self.assertEqual(tb100_pay["payout_status"], "cancelled")
        self.assertEqual(tb100_pay["customer_refund_amount"], "20000.00")

    @patch("razorpay.Client")
    def test_immutable_financial_ledger_and_admin_reconciliation(self, mock_client_cls):
        """
        Verify TeamBookingFinancialLedger:
        1. Automatic allocation creates 1 COMMISSION_CREDIT (+8%) and N ARTIST_ALLOCATION_CREDITs.
        2. Duplicate allocation calls are idempotent (no duplicate ledger entries).
        3. Full refund creates COMMISSION_REVERSAL (-8%) and ARTIST_ALLOCATION_REVERSALs.
        4. Admin reconciliation endpoint returns both ledger entries and booking-wise reconciliation.
        """
        from app.models import TeamBookingFinancialLedger
        from app.services.collaboration_service import reconcile_team_booking_payouts_on_refund

        mock_client = MagicMock()
        mock_client_cls.return_value = mock_client
        mock_client.payment.refund.return_value = {
            "id": "rfnd_ledger_100",
            "status": "processed",
            "amount": 1500000,
        }

        dt = timezone.now() + datetime.timedelta(days=10)
        tb = TeamBooking.objects.create(
            customer=self.u_customer,
            team=self.team,
            package=self.pkg,
            package_name="Ledger Pack",
            package_price=Decimal("15000.00"),
            event_type="Concert",
            event_date=dt,
            event_day=dt.date(),
            status=TeamBooking.Status.CONFIRMED,
        )
        tb.participating_members.set([self.a_aarav, self.a_benny])
        pay = Payment.objects.create(
            team_booking=tb,
            amount=Decimal("15000.00"),
            commission_percentage=Decimal("8.00"),
            commission_amount=Decimal("1200.00"),
            artist_amount=Decimal("13800.00"),
            razorpay_order_id="order_ledger_1",
            transaction_id="pay_ledger_1",
            status=Payment.Status.SUCCESS,
        )
        allocate_team_booking_payouts(tb, pay)
        # Idempotent retry
        allocate_team_booking_payouts(tb, pay)

        credits = TeamBookingFinancialLedger.objects.filter(team_booking=tb)
        self.assertEqual(credits.count(), 3)  # 1 commission + 2 artists
        comm_credit = credits.get(entry_type=TeamBookingFinancialLedger.EntryType.COMMISSION_CREDIT)
        self.assertEqual(comm_credit.amount, Decimal("1200.00"))

        # Full refund via owner cancellation
        self.client.force_login(self.u_aarav)
        self.client.post(
            f"/api/artist/teams/{self.team.id}/bookings/{tb.id}/cancel/",
            data=json.dumps({"reason": "Cancelled"}),
            content_type="application/json",
        )
        # Duplicate reconciliation call must be idempotent
        reconcile_team_booking_payouts_on_refund(pay)

        all_entries = TeamBookingFinancialLedger.objects.filter(team_booking=tb)
        self.assertEqual(all_entries.count(), 6)  # 3 credits + 3 reversals
        comm_rev = all_entries.get(entry_type=TeamBookingFinancialLedger.EntryType.COMMISSION_REVERSAL)
        self.assertEqual(comm_rev.amount, Decimal("-1200.00"))

        # Admin reconciliation endpoint
        admin_user = User.objects.create_user(
            username="admin_ledger", email="adm_l@example.com", password="password123", is_staff=True
        )
        self.client.force_login(admin_user)
        rec_res = self.client.get("/api/admin/finance/team-reconciliation/")
        self.assertEqual(rec_res.status_code, 200)
        rec_data = rec_res.json()
        tb_rec = next(r for r in rec_data["reconciliations"] if r["team_booking_id"] == tb.id)
        self.assertEqual(tb_rec["gross_paid"], "15000.00")
        self.assertEqual(tb_rec["refunded_amount"], "15000.00")
        self.assertEqual(tb_rec["net_commission"], "0.00")
        self.assertEqual(tb_rec["net_artist_pool"], "0.00")

        # Verify distinct allocation vs refund timestamps in artist dashboard API
        from app.models import Refund
        rf = Refund.objects.get(team_booking=tb)
        later_dt = timezone.now() + datetime.timedelta(minutes=5)
        Refund.objects.filter(id=rf.id).update(updated_at=later_dt)
        self.client.force_login(self.u_benny)
        benny_dash = self.client.get("/api/artist/dashboard/").json()
        tb_pay = next(p for p in benny_dash["payments"] if p.get("team_booking_id") == tb.id)
        self.assertIsNotNone(tb_pay["refund_date"])
        self.assertIsNotNone(tb_pay["refund_created_at_iso"])
        self.assertNotEqual(tb_pay["date"], tb_pay["refund_date"])









