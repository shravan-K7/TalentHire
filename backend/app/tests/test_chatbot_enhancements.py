from datetime import timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.utils import timezone

from app.models import (
    ArtistOffer,
    ArtistProfile,
    Booking,
    Category,
    FavoriteArtist,
    ReschedulingRequest,
    Review,
    SupportMessage,
    SupportTicket,
)
from app.services.chatbot_service import build_gemini_tools
from app.services.chatbot_tools import execute_tool

User = get_user_model()


class ChatbotEnhancementsCoreBatchTests(TestCase):
    def setUp(self):
        self.category = Category.objects.create(name="Live Singer")

        self.customer = User.objects.create_user(
            username="cb_enh_cust",
            first_name="Asha",
            email="asha_private@example.com",
            password="Password123!",
        )
        self.other_customer = User.objects.create_user(
            username="cb_enh_other_cust",
            first_name="Vikram",
            email="vikram_private@example.com",
            password="Password123!",
        )
        self.admin_user = User.objects.create_superuser(
            username="cb_enh_admin",
            email="admin@example.com",
            password="Password123!",
        )

        # Artist 1: ₹20,000 with active 20% offer -> effective ₹16,000
        self.artist_user_1 = User.objects.create_user(
            username="cb_enh_art1",
            email="art1@example.com",
            password="Password123!",
        )
        self.artist_1 = ArtistProfile.objects.create(
            user=self.artist_user_1,
            category=self.category,
            stage_name="Riya Sings",
            location="Kochi",
            starting_price=Decimal("20000.00"),
            is_verified=True,
            is_active=True,
        )
        now = timezone.now()
        self.offer_active = ArtistOffer.objects.create(
            artist=self.artist_1,
            discount_percentage=Decimal("20.00"),
            is_active=True,
        )
        self.offer_expired = ArtistOffer.objects.create(
            artist=self.artist_1,
            discount_percentage=Decimal("10.00"),
            is_active=True,
            start_date=now - timedelta(days=10),
            end_date=now - timedelta(days=2),
        )

        # Artist 2: ₹18,000 with scheduled 25% offer (must NOT appear publicly as active)
        self.artist_user_2 = User.objects.create_user(
            username="cb_enh_art2",
            email="art2@example.com",
            password="Password123!",
        )
        self.artist_2 = ArtistProfile.objects.create(
            user=self.artist_user_2,
            category=self.category,
            stage_name="Arjun Acoustic",
            location="Mumbai",
            starting_price=Decimal("18000.00"),
            is_verified=True,
            is_active=True,
        )
        self.offer_scheduled = ArtistOffer.objects.create(
            artist=self.artist_2,
            discount_percentage=Decimal("25.00"),
            is_active=True,
            start_date=now + timedelta(days=3),
            end_date=now + timedelta(days=8),
        )

        # Artist 3: ₹15,000 with inactive 30% offer (must NOT appear publicly)
        self.artist_user_3 = User.objects.create_user(
            username="cb_enh_art3",
            email="art3@example.com",
            password="Password123!",
        )
        self.artist_3 = ArtistProfile.objects.create(
            user=self.artist_user_3,
            category=self.category,
            stage_name="Meera Beats",
            location="Delhi",
            starting_price=Decimal("15000.00"),
            is_verified=True,
            is_active=True,
        )
        self.offer_inactive = ArtistOffer.objects.create(
            artist=self.artist_3,
            discount_percentage=Decimal("30.00"),
            is_active=False,
        )

        # Favorites
        FavoriteArtist.objects.create(customer=self.customer, artist=self.artist_1)
        FavoriteArtist.objects.create(customer=self.customer, artist=self.artist_2)

        # Booking with discount snapshot for customer -> artist_1
        self.booking_disc = Booking.objects.create(
            customer=self.customer,
            artist=self.artist_1,
            event_type="Wedding",
            event_date=now + timedelta(days=12),
            event_location="Kochi",
            customer_budget=Decimal("16000.00"),
            original_price=Decimal("20000.00"),
            discount_percentage=Decimal("20.00"),
            discount_amount=Decimal("4000.00"),
            applied_offer=self.offer_active,
            agreed_price=Decimal("16000.00"),
            status=Booking.Status.ACCEPTED,
        )
        # Booking for other customer -> artist_2
        self.booking_other = Booking.objects.create(
            customer=self.other_customer,
            artist=self.artist_2,
            event_type="Corporate Gala",
            event_date=now + timedelta(days=20),
            event_location="Mumbai",
            agreed_price=Decimal("18000.00"),
            status=Booking.Status.COMPLETED,
        )

        # Reviews
        self.review_1 = Review.objects.create(
            customer=self.customer,
            artist=self.artist_1,
            booking=self.booking_disc,
            rating=5,
            comment="Amazing vocal performance!",
        )
        self.review_2 = Review.objects.create(
            customer=self.other_customer,
            artist=self.artist_2,
            booking=self.booking_other,
            rating=4,
            comment="Great acoustic set.",
        )

        # Rescheduling requests
        self.resched_1 = ReschedulingRequest.objects.create(
            booking=self.booking_disc,
            customer=self.customer,
            artist=self.artist_1,
            original_event_date=self.booking_disc.event_date,
            new_event_date=self.booking_disc.event_date + timedelta(days=2),
            reason="Venue shifted",
            status=ReschedulingRequest.Status.PENDING,
        )
        self.resched_other = ReschedulingRequest.objects.create(
            booking=self.booking_other,
            customer=self.other_customer,
            artist=self.artist_2,
            original_event_date=self.booking_other.event_date,
            new_event_date=self.booking_other.event_date + timedelta(days=3),
            reason="Other customer request",
            status=ReschedulingRequest.Status.APPROVED,
        )

        # Support tickets
        self.ticket_1 = SupportTicket.objects.create(
            artist=self.artist_user_1,
            category=SupportTicket.Category.BOOKING_ISSUE,
            subject="Need help with booking dates",
            status=SupportTicket.Status.AWAITING_RESPONSE,
        )
        SupportMessage.objects.create(
            ticket=self.ticket_1,
            sender=self.artist_user_1,
            message="My question",
            is_read=True,
        )
        SupportMessage.objects.create(
            ticket=self.ticket_1,
            sender=self.admin_user,
            message="Admin reply here",
            is_read=False,
        )
        self.ticket_other = SupportTicket.objects.create(
            artist=self.artist_user_2,
            category=SupportTicket.Category.TECHNICAL_ISSUE,
            subject="Private artist 2 ticket",
            status=SupportTicket.Status.OPEN,
        )

    def test_search_artists_offer_enrichment_on_offer_only_and_effective_budget(self):
        # on_offer_only returns ONLY artist_1 (not scheduled artist_2 or inactive artist_3)
        res = execute_tool("search_artists", {"on_offer_only": True}, role="customer")
        self.assertEqual(res["total_matches"], 1)
        a1 = res["artists"][0]
        self.assertEqual(a1["artist_id"], self.artist_1.id)
        self.assertTrue(a1["has_active_offer"])
        self.assertEqual(a1["starting_price_inr"], "20000.00")
        self.assertEqual(a1["discount_percentage"], "20.00")
        self.assertEqual(a1["discount_amount_inr"], "4000.00")
        self.assertEqual(a1["discounted_price_inr"], "16000.00")
        # Ensure private offer management fields are never leaked
        for secret_key in ("id", "is_active", "created_at", "updated_at", "artist_id"):
            self.assertNotIn(secret_key, a1["active_offer"])

        # Effective budget filter: max_price=16500 includes artist_1 (₹20k -> ₹16k discounted) and artist_3 (₹15k, no active offer)
        # and excludes artist_2 (₹18k, scheduled offer not active yet)
        budget_res = execute_tool("search_artists", {"max_price": 16500}, role="customer")
        ids = {a["artist_id"] for a in budget_res["artists"]}
        self.assertIn(self.artist_1.id, ids)
        self.assertIn(self.artist_3.id, ids)
        self.assertNotIn(self.artist_2.id, ids)

    def test_get_artist_details_and_favorites_offer_rules(self):
        # Active offer exposed
        d1 = execute_tool("get_artist_details", {"artist_id": self.artist_1.id}, role="customer")
        self.assertTrue(d1["found"])
        self.assertTrue(d1["artist"]["has_active_offer"])
        self.assertEqual(d1["artist"]["discounted_price_inr"], "16000.00")

        # Scheduled offer hidden publicly
        d2 = execute_tool("get_artist_details", {"artist_id": self.artist_2.id}, role="customer")
        self.assertTrue(d2["found"])
        self.assertFalse(d2["artist"]["has_active_offer"])
        self.assertIsNone(d2["artist"]["active_offer"])
        self.assertIsNone(d2["artist"]["discounted_price_inr"])

        # Favorites enrichment
        favs = execute_tool("get_my_favorites", {}, user=self.customer, role="customer")
        fav_map = {f["artist_id"]: f for f in favs["favorites"]}
        self.assertTrue(fav_map[self.artist_1.id]["has_active_offer"])
        self.assertEqual(fav_map[self.artist_1.id]["discounted_price_inr"], "16000.00")
        self.assertFalse(fav_map[self.artist_2.id]["has_active_offer"])
        self.assertIsNone(fav_map[self.artist_2.id]["active_offer"])

    def test_platform_policies_offers_topic(self):
        res = execute_tool("get_platform_policies", {"topic": "offers"}, role="customer")
        self.assertEqual(res["topic"], "offers")
        self.assertIn("offers_and_discounts", res["policies"])
        self.assertIn("8.00%", res["policies"]["offers_and_discounts"]["booking_snapshot_and_commission"])

    def test_booking_discount_snapshots_customer_and_artist(self):
        # Customer list & detail
        c_list = execute_tool("get_my_bookings", {}, user=self.customer, role="customer")
        b_cust = c_list["bookings"][0]
        self.assertEqual(b_cust["original_price_inr"], "20000.00")
        self.assertEqual(b_cust["discount_percentage"], "20.00")
        self.assertEqual(b_cust["discount_amount_inr"], "4000.00")
        self.assertTrue(b_cust["has_discount"])
        self.assertEqual(b_cust["agreed_price_inr"], "16000.00")

        c_det = execute_tool(
            "get_booking_details",
            {"booking_id": self.booking_disc.id},
            user=self.customer,
            role="customer",
        )
        self.assertEqual(c_det["booking"]["original_price_inr"], "20000.00")
        self.assertEqual(c_det["booking"]["discount_amount_inr"], "4000.00")

        # Artist list & detail
        a_list = execute_tool("get_my_incoming_bookings", {}, user=self.artist_user_1, role="artist")
        b_art = a_list["bookings"][0]
        self.assertEqual(b_art["original_price_inr"], "20000.00")
        self.assertEqual(b_art["discount_percentage"], "20.00")
        self.assertEqual(b_art["discount_amount_inr"], "4000.00")
        self.assertTrue(b_art["has_discount"])

        a_det = execute_tool(
            "get_my_artist_booking_details",
            {"booking_id": self.booking_disc.id},
            user=self.artist_user_1,
            role="artist",
        )
        self.assertEqual(a_det["booking"]["agreed_price_inr"], "16000.00")
        self.assertEqual(a_det["booking"]["artist_share_inr"], "14720.00")
        self.assertEqual(a_det["booking"]["commission_amount_inr"], "1280.00")

    def test_get_my_offers_artist_only_and_profile_enrichment(self):
        # Customer blocked
        blocked = execute_tool("get_my_offers", {}, user=self.customer, role="customer")
        self.assertIn("error", blocked)

        # Artist 1 sees both own active and expired offers (and never artist 2's)
        res = execute_tool(
            "get_my_offers",
            {"artist_id": self.artist_2.id},  # spoofed ID ignored
            user=self.artist_user_1,
            role="artist",
        )
        self.assertEqual(res["artist_id"], self.artist_1.id)
        self.assertEqual(res["total_count"], 2)
        self.assertEqual(res["current_offer"]["status"], "active")
        statuses = {o["status"] for o in res["offers"]}
        self.assertEqual(statuses, {"active", "expired"})

        # Artist 2 profile exposes active_or_scheduled_offer_status="scheduled" without marking active
        prof2 = execute_tool("get_my_artist_profile", {}, user=self.artist_user_2, role="artist")
        self.assertFalse(prof2["profile"]["has_active_offer"])
        self.assertEqual(prof2["profile"]["active_or_scheduled_offer_status"], "scheduled")

    def test_reviews_public_and_artist_only(self):
        # Public reviews omit email/username
        pub = execute_tool("get_artist_reviews", {"artist_id": self.artist_1.id}, role="customer")
        self.assertTrue(pub["found"])
        self.assertEqual(pub["avg_rating"], 5.0)
        self.assertEqual(pub["total_reviews"], 1)
        self.assertEqual(pub["ratings_breakdown"]["5"], 1)
        self.assertEqual(pub["reviews"][0]["reviewer_name"], "Asha")
        self.assertNotIn("email", pub["reviews"][0])
        self.assertNotIn("asha_private@example.com", str(pub))

        # Artist-only blocked for customer
        self.assertIn("error", execute_tool("get_my_reviews", {}, user=self.customer, role="customer"))

        # Artist 1 sees only own reviews
        mine = execute_tool("get_my_reviews", {}, user=self.artist_user_1, role="artist")
        self.assertEqual(mine["total_reviews"], 1)
        self.assertEqual(mine["reviews"][0]["comment"], "Amazing vocal performance!")

    def test_customer_rescheduling_requests_and_artist_support_tickets_rbac(self):
        # Customer reschedule requests: blocked for artist
        self.assertIn(
            "error",
            execute_tool("get_my_customer_rescheduling_requests", {}, user=self.artist_user_1, role="artist"),
        )
        # Customer only sees own request (spoofed customer_id ignored)
        c_res = execute_tool(
            "get_my_customer_rescheduling_requests",
            {"customer_id": self.other_customer.id},
            user=self.customer,
            role="customer",
        )
        self.assertEqual(c_res["total_count"], 1)
        self.assertEqual(c_res["requests"][0]["request_id"], self.resched_1.id)

        # Artist support tickets: blocked for customer
        self.assertIn(
            "error",
            execute_tool("get_my_support_tickets", {}, user=self.customer, role="customer"),
        )
        # Artist 1 sees only own ticket with unread admin reply count
        t_res = execute_tool(
            "get_my_support_tickets",
            {"artist_id": self.artist_2.id},
            user=self.artist_user_1,
            role="artist",
        )
        self.assertEqual(t_res["total_count"], 1)
        self.assertEqual(t_res["unread_replies_total"], 1)
        self.assertEqual(t_res["tickets"][0]["ticket_id"], self.ticket_1.id)
        self.assertEqual(t_res["tickets"][0]["unread_replies_count"], 1)

    def test_gemini_tool_declarations_scoped_by_role(self):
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

        # Public tools in both
        self.assertIn("get_artist_reviews", cust_tools)
        self.assertIn("get_artist_reviews", art_tools)

        # Customer-only
        self.assertIn("get_my_customer_rescheduling_requests", cust_tools)
        self.assertNotIn("get_my_customer_rescheduling_requests", art_tools)

        # Artist-only
        for name in ("get_my_offers", "get_my_reviews", "get_my_support_tickets"):
            self.assertIn(name, art_tools)
            self.assertNotIn(name, cust_tools)
