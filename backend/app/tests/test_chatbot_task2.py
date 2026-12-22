from datetime import timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.utils import timezone

from app.models import (
    AccountDeactivationRequest,
    ArtistProfile,
    Booking,
    Category,
    CollaborationPackage,
    CollaborationTeam,
    CollaborationTeamMember,
    ContactMessage,
    Payment,
    Portfolio,
    Refund,
    TeamBooking,
    TeamBookingArtistPayout,
    TeamBookingCancellation,
    TeamBookingMemberConfirmation,
)
from app.services.chatbot_service import build_gemini_tools
from app.services.chatbot_tools import execute_tool

User = get_user_model()


class ChatbotTask2FullBatchTests(TestCase):
    def setUp(self):
        self.now = timezone.now()
        self.category = Category.objects.create(name="Live Band")

        self.customer = User.objects.create_user(
            username="t2_cust",
            first_name="Neha",
            email="neha@example.com",
            password="Password123!",
        )
        self.other_customer = User.objects.create_user(
            username="t2_other_cust",
            first_name="Rohan",
            email="rohan@example.com",
            password="Password123!",
        )
        self.admin_user = User.objects.create_superuser(
            username="t2_admin",
            email="t2_admin@example.com",
            password="Password123!",
        )

        self.owner_user = User.objects.create_user(
            username="t2_owner",
            email="owner@example.com",
            password="Password123!",
        )
        self.owner_artist = ArtistProfile.objects.create(
            user=self.owner_user,
            category=self.category,
            stage_name="Lead Star",
            location="Kochi",
            starting_price=Decimal("20000.00"),
            max_performing_hours=Decimal("4.5"),
            is_verified=True,
            is_active=True,
        )

        self.member_user = User.objects.create_user(
            username="t2_member",
            email="member@example.com",
            password="Password123!",
        )
        self.member_artist = ArtistProfile.objects.create(
            user=self.member_user,
            category=self.category,
            stage_name="Drums Pro",
            location="Kochi",
            starting_price=Decimal("10000.00"),
            is_verified=True,
            is_active=True,
        )

        self.inactive_user = User.objects.create_user(
            username="t2_inactive",
            email="inactive@example.com",
            password="Password123!",
        )
        self.inactive_artist = ArtistProfile.objects.create(
            user=self.inactive_user,
            category=self.category,
            stage_name="Hidden Artist",
            location="Kochi",
            starting_price=Decimal("8000.00"),
            is_verified=True,
            is_active=False,
        )

        # Portfolio items for owner_artist (public + private)
        Portfolio.objects.create(
            artist=self.owner_artist,
            title="Live Photo Featured",
            item_type=Portfolio.ItemType.PHOTO,
            is_featured=True,
            is_public=True,
        )
        Portfolio.objects.create(
            artist=self.owner_artist,
            title="Promo Video",
            item_type=Portfolio.ItemType.VIDEO,
            is_public=True,
        )
        Portfolio.objects.create(
            artist=self.owner_artist,
            title="YouTube Live Clip",
            item_type=Portfolio.ItemType.YOUTUBE,
            youtube_url="https://youtube.com/watch?v=abc123",
            is_public=True,
        )
        Portfolio.objects.create(
            artist=self.owner_artist,
            title="Private Draft Photo",
            item_type=Portfolio.ItemType.PHOTO,
            is_public=False,
        )

        # Team, package, team booking, payment, payouts, cancellation
        self.team = CollaborationTeam.objects.create(
            owner=self.owner_artist,
            name="Kochi Collective",
            category=self.category,
            is_active=True,
        )
        CollaborationTeamMember.objects.create(
            team=self.team,
            artist=self.owner_artist,
            status=CollaborationTeamMember.Status.ACTIVE,
            role=CollaborationTeamMember.Role.OWNER,
        )
        CollaborationTeamMember.objects.create(
            team=self.team,
            artist=self.member_artist,
            status=CollaborationTeamMember.Status.ACTIVE,
            role=CollaborationTeamMember.Role.MEMBER,
        )
        self.package = CollaborationPackage.objects.create(
            team=self.team,
            name="Full Band Show",
            description="Complete wedding package",
            starting_price=Decimal("50000.00"),
            duration_minutes=180,
            is_active=True,
        )
        self.tb = TeamBooking.objects.create(
            customer=self.customer,
            team=self.team,
            package=self.package,
            package_name=self.package.name,
            package_price=Decimal("50000.00"),
            event_type="Wedding",
            event_date=self.now + timedelta(days=15),
            event_day=(self.now + timedelta(days=15)).date(),
            event_location="Kochi",
            status=TeamBooking.Status.CONFIRMED,
        )
        TeamBookingMemberConfirmation.objects.create(
            team_booking=self.tb,
            artist=self.member_artist,
            status=TeamBookingMemberConfirmation.Status.ACCEPTED,
        )
        self.tb_payment = Payment.objects.create(
            team_booking=self.tb,
            amount=Decimal("50000.00"),
            commission_percentage=Decimal("8.00"),
            commission_amount=Decimal("4000.00"),
            artist_amount=Decimal("46000.00"),
            status=Payment.Status.SUCCESS,
        )
        self.payout_owner = TeamBookingArtistPayout.objects.create(
            team_booking=self.tb,
            payment=self.tb_payment,
            artist=self.owner_artist,
            artist_stage_name=self.owner_artist.stage_name,
            is_owner=True,
            original_allocated_amount=Decimal("26000.00"),
            allocated_amount=Decimal("26000.00"),
            payout_status=TeamBookingArtistPayout.Status.PAID,
            payout_reference="SECRET_OWNER_REF_999",
            paid_at=self.now,
        )
        self.payout_member = TeamBookingArtistPayout.objects.create(
            team_booking=self.tb,
            payment=self.tb_payment,
            artist=self.member_artist,
            artist_stage_name=self.member_artist.stage_name,
            is_owner=False,
            original_allocated_amount=Decimal("20000.00"),
            allocated_amount=Decimal("20000.00"),
            payout_status=TeamBookingArtistPayout.Status.PENDING,
            payout_reference="SECRET_MEMBER_REF_888",
        )
        self.refund = Refund.objects.create(
            payment=self.tb_payment,
            team_booking=self.tb,
            amount=Decimal("25000.00"),
            status=Refund.Status.PROCESSED,
            idempotency_key="idem_t2_test_1",
        )
        self.tb_cancel = TeamBookingCancellation.objects.create(
            team_booking=self.tb,
            cancelled_by=TeamBookingCancellation.CancelledBy.CUSTOMER,
            requested_by_user=self.customer,
            status=TeamBookingCancellation.RequestStatus.APPROVED,
            reason="Schedule change",
            policy_applied="50% refund",
            refund_percentage=Decimal("50.00"),
            paid_amount=Decimal("50000.00"),
            refund_amount=Decimal("25000.00"),
            retained_amount=Decimal("25000.00"),
            platform_fee=Decimal("2000.00"),
            artist_payout=Decimal("23000.00"),
            refund=self.refund,
            reviewed_by_user=self.admin_user,
            reviewed_at=self.now,
        )

    def test_contact_submissions_and_deactivation_status_security(self):
        ContactMessage.objects.create(
            user=self.customer,
            full_name="Neha",
            email="neha@example.com",
            category=ContactMessage.Category.GENERAL_ENQUIRY,
            message="My question about booking",
            admin_notes="INTERNAL_SECRET_NOTE_DO_NOT_LEAK",
            admin_response="We have replied.",
            status=ContactMessage.Status.RESOLVED,
            responded_at=self.now,
        )
        ContactMessage.objects.create(
            user=self.other_customer,
            full_name="Rohan",
            email="rohan@example.com",
            category=ContactMessage.Category.GENERAL_ENQUIRY,
            message="Other user's private message",
        )

        # Unauthenticated blocked
        self.assertIn("error", execute_tool("get_my_contact_submissions", {}, user=None, role="customer"))
        self.assertIn("error", execute_tool("get_my_deactivation_status", {}, user=None, role="customer"))

        # Customer sees only own contact submission, no admin_notes leaked
        c_res = execute_tool(
            "get_my_contact_submissions",
            {"user_id": self.other_customer.id},
            user=self.customer,
            role="customer",
        )
        self.assertEqual(c_res["total_count"], 1)
        self.assertEqual(c_res["submissions"][0]["status"], "resolved")
        self.assertNotIn("INTERNAL_SECRET_NOTE_DO_NOT_LEAK", str(c_res))
        self.assertNotIn("admin_notes", c_res["submissions"][0])

        # Empty results for artist with no submissions / no deactivation request
        a_empty = execute_tool("get_my_contact_submissions", {}, user=self.owner_user, role="artist")
        self.assertEqual(a_empty["total_count"], 0)
        d_empty = execute_tool("get_my_deactivation_status", {}, user=self.owner_user, role="artist")
        self.assertFalse(d_empty["has_request"])
        self.assertIsNone(d_empty["request"])

        # Deactivation status excludes admin_notes and reviewer
        AccountDeactivationRequest.objects.create(
            user=self.customer,
            reason="Taking a break",
            status=AccountDeactivationRequest.Status.PENDING,
            admin_notes="SECRET_DEACT_ADMIN_NOTE",
            reviewed_by=self.admin_user,
        )
        d_res = execute_tool("get_my_deactivation_status", {}, user=self.customer, role="customer")
        self.assertTrue(d_res["has_request"])
        self.assertEqual(d_res["request"]["status"], "pending")
        self.assertNotIn("SECRET_DEACT_ADMIN_NOTE", str(d_res))
        self.assertNotIn("admin_notes", d_res["request"])
        self.assertNotIn("reviewed_by", d_res["request"])

    def test_artist_profile_and_details_portfolio_enrichment(self):
        # Public endpoint sees ONLY public items (2 photos? No: 1 public photo, 1 video, 1 youtube = 3)
        pub = execute_tool("get_artist_details", {"artist_id": self.owner_artist.id}, role="customer")
        self.assertTrue(pub["found"])
        art = pub["artist"]
        self.assertEqual(art["max_performing_hours"], 4.5)
        self.assertEqual(art["featured_portfolio_item"]["title"], "Live Photo Featured")
        self.assertEqual(art["portfolio_counts"], {"photos": 1, "videos": 1, "youtube": 1, "total": 3})

        # Artist own profile includes private draft photo too (2 photos, total 4)
        own = execute_tool("get_my_artist_profile", {}, user=self.owner_user, role="artist")
        prof = own["profile"]
        self.assertEqual(prof["max_performing_hours"], 4.5)
        self.assertEqual(prof["featured_portfolio_item"]["title"], "Live Photo Featured")
        self.assertEqual(prof["portfolio_counts"], {"photos": 2, "videos": 1, "youtube": 1, "total": 4})

    def test_team_booking_payouts_and_cancellation_enrichment(self):
        # Owner earnings include ONLY owner's paid payout (₹26,000), not member's (₹20,000)
        owner_earn = execute_tool("get_my_earnings", {}, user=self.owner_user, role="artist")
        self.assertEqual(owner_earn["team_payouts_summary"]["paid_earnings_inr"], "26000.00")
        self.assertEqual(owner_earn["team_payouts_summary"]["pending_earnings_inr"], "0.00")
        self.assertNotIn("SECRET_OWNER_REF_999", str(owner_earn))
        self.assertNotIn("SECRET_MEMBER_REF_888", str(owner_earn))

        # Member earnings include ONLY member's pending payout (₹20,000)
        member_earn = execute_tool("get_my_earnings", {}, user=self.member_user, role="artist")
        self.assertEqual(member_earn["team_payouts_summary"]["paid_earnings_inr"], "0.00")
        self.assertEqual(member_earn["team_payouts_summary"]["pending_earnings_inr"], "20000.00")

        # Artist team booking details show only requesting artist's own payout
        member_det = execute_tool(
            "get_artist_team_booking_details",
            {"team_booking_id": self.tb.id},
            user=self.member_user,
            role="artist",
        )
        self.assertTrue(member_det["found"])
        self.assertEqual(member_det["team_booking"]["my_payout"]["allocated_amount_inr"], "20000.00")
        self.assertEqual(member_det["team_booking"]["my_payout"]["payout_status"], "pending")
        self.assertNotIn("26000.00", str(member_det))
        self.assertNotIn("SECRET_MEMBER_REF_888", str(member_det))

        # Customer team booking details include cancellation and refund status
        cust_det = execute_tool(
            "get_team_booking_details",
            {"team_booking_id": self.tb.id},
            user=self.customer,
            role="customer",
        )
        self.assertTrue(cust_det["found"])
        canc = cust_det["team_booking"]["cancellation"]
        self.assertIsNotNone(canc)
        self.assertEqual(canc["status"], "approved")
        self.assertEqual(canc["refund_amount_inr"], "25000.00")
        self.assertEqual(canc["refund_status"], "processed")

        # Other customer cannot view
        other_det = execute_tool(
            "get_team_booking_details",
            {"team_booking_id": self.tb.id},
            user=self.other_customer,
            role="customer",
        )
        self.assertFalse(other_det["found"])

    def test_upcoming_performances_visibility_and_no_pii_leak(self):
        # Visible: future accepted booking for active artist
        Booking.objects.create(
            customer=self.customer,
            artist=self.owner_artist,
            event_type="Public Gala Night",
            event_date=self.now + timedelta(days=5),
            event_location="Marine Drive, Kochi",
            agreed_price=Decimal("20000.00"),
            status=Booking.Status.ACCEPTED,
        )
        # Hidden: pending booking
        Booking.objects.create(
            customer=self.customer,
            artist=self.owner_artist,
            event_type="Hidden Pending Show",
            event_date=self.now + timedelta(days=6),
            event_location="Kochi",
            status=Booking.Status.PENDING,
        )
        # Hidden: past accepted booking
        Booking.objects.create(
            customer=self.customer,
            artist=self.owner_artist,
            event_type="Hidden Past Show",
            event_date=self.now - timedelta(days=2),
            event_location="Kochi",
            status=Booking.Status.ACCEPTED,
        )
        # Hidden: inactive artist booking
        Booking.objects.create(
            customer=self.customer,
            artist=self.inactive_artist,
            event_type="Hidden Inactive Artist Show",
            event_date=self.now + timedelta(days=7),
            event_location="Kochi",
            status=Booking.Status.ACCEPTED,
        )

        res = execute_tool("get_upcoming_performances", {}, role="customer")
        self.assertEqual(res["returned_count"], 1)
        show = res["upcoming_performances"][0]
        self.assertEqual(show["event_type"], "Public Gala Night")
        self.assertEqual(show["stage_name"], "Lead Star")
        # Never leak customer PII, prices, or booking IDs
        self.assertNotIn("neha@example.com", str(res))
        self.assertNotIn("Neha", str(res))
        self.assertNotIn("20000", str(res))
        self.assertNotIn("booking_id", show)

    def test_gemini_tool_declarations_include_task2_tools(self):
        cust_tools = {
            decl.name
            for tool in build_gemini_tools(role="customer")
            for decl in tool.function_declarations
        }
        art_tools = {
            decl.name
            for tool in build_gemini_tools(role="artist")
            for decl in tool.function_declarations
        }
        for name in ("get_upcoming_performances", "get_my_contact_submissions", "get_my_deactivation_status"):
            self.assertIn(name, cust_tools)
            self.assertIn(name, art_tools)
