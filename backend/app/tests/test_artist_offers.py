import json
from datetime import timedelta
from decimal import Decimal

from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.test import Client, TestCase
from django.urls import reverse
from django.utils import timezone

from app.models import ArtistOffer, ArtistProfile, Booking, Category, Payment
from app.services.offer_service import (
    OfferValidationError,
    calculate_discounted_price,
    get_artist_active_or_scheduled_offer,
    get_artist_current_offer,
    get_artist_pricing_summary,
)
from app.views import calculate_commission


class ArtistOfferModelAndServiceTests(TestCase):
    def setUp(self):
        self.category = Category.objects.create(name="Singer")
        self.artist_user = User.objects.create_user(
            username="offer_artist",
            password="Password123!",
            email="offer_artist@example.com",
        )
        self.artist = ArtistProfile.objects.create(
            user=self.artist_user,
            category=self.category,
            stage_name="DJ Melody",
            location="Kochi",
            starting_price=Decimal("10000.00"),
            is_verified=True,
            is_active=True,
        )

    def test_discount_calculation_utility_precision(self):
        res = calculate_discounted_price(Decimal("10000.00"), Decimal("15.00"))
        self.assertEqual(res["original_price"], Decimal("10000.00"))
        self.assertEqual(res["discount_percentage"], Decimal("15.00"))
        self.assertEqual(res["discount_amount"], Decimal("1500.00"))
        self.assertEqual(res["discounted_price"], Decimal("8500.00"))

        # Fractional percentage with rounding
        res2 = calculate_discounted_price(Decimal("999.99"), Decimal("12.50"))
        self.assertEqual(res2["discount_amount"], Decimal("125.00"))
        self.assertEqual(res2["discounted_price"], Decimal("874.99"))

        # Zero discount leaves price unchanged
        res3 = calculate_discounted_price(Decimal("5000.00"), Decimal("0.00"))
        self.assertEqual(res3["discount_amount"], Decimal("0.00"))
        self.assertEqual(res3["discounted_price"], Decimal("5000.00"))

    def test_discount_calculation_rejects_invalid_inputs(self):
        with self.assertRaises(OfferValidationError):
            calculate_discounted_price(Decimal("-100.00"), Decimal("10.00"))
        with self.assertRaises(OfferValidationError):
            calculate_discounted_price(Decimal("1000.00"), Decimal("100.00"))
        with self.assertRaises(OfferValidationError):
            calculate_discounted_price(Decimal("1000.00"), Decimal("-5.00"))

    def test_validity_configurations_and_status_lifecycle(self):
        now = timezone.now()

        # 1. No expiry (active immediately, forever)
        no_expiry = ArtistOffer.objects.create(
            artist=self.artist,
            discount_percentage=Decimal("10.00"),
            is_active=True,
            start_date=None,
            end_date=None,
        )
        self.assertEqual(no_expiry.get_status(now), ArtistOffer.OfferStatus.ACTIVE)
        self.assertTrue(no_expiry.is_currently_active(now))
        self.assertFalse(no_expiry.is_expired(now))
        self.assertEqual(get_artist_current_offer(self.artist, now=now), no_expiry)

        # Deactivate
        no_expiry.is_active = False
        no_expiry.save(update_fields=["is_active"])
        self.assertEqual(no_expiry.get_status(now), ArtistOffer.OfferStatus.INACTIVE)
        self.assertIsNone(get_artist_current_offer(self.artist, now=now))

        # 2. Custom start and end dates (scheduled -> active -> expired)
        start = now + timedelta(days=2)
        end = now + timedelta(days=5)
        scheduled = ArtistOffer.objects.create(
            artist=self.artist,
            discount_percentage=Decimal("20.00"),
            is_active=True,
            start_date=start,
            end_date=end,
        )
        self.assertEqual(scheduled.get_status(now), ArtistOffer.OfferStatus.SCHEDULED)
        self.assertTrue(scheduled.is_scheduled(now))
        self.assertIsNone(get_artist_current_offer(self.artist, now=now))
        self.assertEqual(get_artist_active_or_scheduled_offer(self.artist, now=now), scheduled)

        # During window
        mid = now + timedelta(days=3)
        self.assertEqual(scheduled.get_status(mid), ArtistOffer.OfferStatus.ACTIVE)
        self.assertEqual(get_artist_current_offer(self.artist, now=mid), scheduled)

        # After end date (auto-expired without changing is_active)
        after = now + timedelta(days=6)
        self.assertTrue(scheduled.is_active)
        self.assertEqual(scheduled.get_status(after), ArtistOffer.OfferStatus.EXPIRED)
        self.assertTrue(scheduled.is_expired(after))
        self.assertIsNone(get_artist_current_offer(self.artist, now=after))
        self.assertIsNone(get_artist_active_or_scheduled_offer(self.artist, now=after))

        # 3. Immediate activation with expiry date
        immediate = ArtistOffer.objects.create(
            artist=self.artist,
            discount_percentage=Decimal("15.00"),
            is_active=True,
            start_date=None,
            end_date=now + timedelta(days=3),
        )
        self.assertEqual(immediate.get_status(now), ArtistOffer.OfferStatus.ACTIVE)
        self.assertEqual(immediate.get_status(now + timedelta(days=4)), ArtistOffer.OfferStatus.EXPIRED)

    def test_pricing_summary_never_mutates_starting_price(self):
        ArtistOffer.objects.create(
            artist=self.artist,
            discount_percentage=Decimal("25.00"),
            is_active=True,
        )
        summary = get_artist_pricing_summary(self.artist)
        self.assertTrue(summary["has_active_offer"])
        self.assertEqual(summary["original_price"], Decimal("10000.00"))
        self.assertEqual(summary["discount_amount"], Decimal("2500.00"))
        self.assertEqual(summary["discounted_price"], Decimal("7500.00"))

        self.artist.refresh_from_db()
        self.assertEqual(self.artist.starting_price, Decimal("10000.00"))

    def test_model_clean_prevents_multiple_active_or_scheduled_offers(self):
        ArtistOffer.objects.create(
            artist=self.artist,
            discount_percentage=Decimal("10.00"),
            is_active=True,
        )
        second = ArtistOffer(
            artist=self.artist,
            discount_percentage=Decimal("20.00"),
            is_active=True,
            start_date=timezone.now() + timedelta(days=1),
            end_date=timezone.now() + timedelta(days=5),
        )
        with self.assertRaises(ValidationError):
            second.full_clean()

    def test_db_constraints(self):
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                ArtistOffer.objects.create(
                    artist=self.artist,
                    discount_percentage=Decimal("100.00"),
                    is_active=False,
                )

        now = timezone.now()
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                ArtistOffer.objects.create(
                    artist=self.artist,
                    discount_percentage=Decimal("10.00"),
                    is_active=False,
                    start_date=now + timedelta(days=5),
                    end_date=now + timedelta(days=2),
                )


class ArtistOfferAPITests(TestCase):
    def setUp(self):
        self.client = Client()
        self.category = Category.objects.create(name="Musician")

        self.artist_user = User.objects.create_user(
            username="api_artist",
            password="Password123!",
            email="api_artist@example.com",
        )
        self.artist = ArtistProfile.objects.create(
            user=self.artist_user,
            category=self.category,
            stage_name="Acoustic Soul",
            location="Mumbai",
            starting_price=Decimal("20000.00"),
            is_verified=True,
            is_active=True,
        )

        self.other_artist_user = User.objects.create_user(
            username="other_artist",
            password="Password123!",
            email="other_artist@example.com",
        )
        self.other_artist = ArtistProfile.objects.create(
            user=self.other_artist_user,
            category=self.category,
            stage_name="Other Band",
            location="Delhi",
            starting_price=Decimal("15000.00"),
            is_verified=True,
            is_active=True,
        )

        self.customer_user = User.objects.create_user(
            username="offer_customer",
            password="Password123!",
            email="offer_customer@example.com",
        )

        self.list_create_url = reverse("artist_offers")

    def _detail_url(self, offer_id):
        return reverse("artist_offer_detail", kwargs={"offer_id": offer_id})

    def _toggle_url(self, offer_id):
        return reverse("artist_offer_toggle", kwargs={"offer_id": offer_id})

    def test_authorization_unauthenticated_and_customer_blocked(self):
        # Unauthenticated
        self.assertEqual(self.client.get(self.list_create_url).status_code, 401)
        self.assertEqual(
            self.client.post(
                self.list_create_url,
                data=json.dumps({"discount_percentage": 10}),
                content_type="application/json",
            ).status_code,
            401,
        )

        # Customer cannot access or create offers
        self.client.force_login(self.customer_user)
        self.assertEqual(self.client.get(self.list_create_url).status_code, 403)
        self.assertEqual(
            self.client.post(
                self.list_create_url,
                data=json.dumps({"discount_percentage": 10}),
                content_type="application/json",
            ).status_code,
            403,
        )

    def test_create_all_three_validity_configs_and_ignore_client_prices(self):
        self.client.force_login(self.artist_user)
        now = timezone.now()

        # 1. No expiry + spoofed discounted_price ignored
        resp1 = self.client.post(
            self.list_create_url,
            data=json.dumps({
                "discount_percentage": 15,
                "discounted_price": 1.00,
                "original_price": 5.00,
            }),
            content_type="application/json",
        )
        self.assertEqual(resp1.status_code, 201)
        offer1 = resp1.json()["offer"]
        self.assertEqual(offer1["status"], "active")
        self.assertIsNone(offer1["start_date"])
        self.assertIsNone(offer1["end_date"])
        self.assertEqual(offer1["original_price"], "20000.00")
        self.assertEqual(offer1["discount_amount"], "3000.00")
        self.assertEqual(offer1["discounted_price"], "17000.00")

        # Artist starting_price unchanged
        self.artist.refresh_from_db()
        self.assertEqual(self.artist.starting_price, Decimal("20000.00"))

        # Deactivate offer1 so we can create offer2
        t1 = self.client.post(
            self._toggle_url(offer1["id"]),
            data=json.dumps({"is_active": False}),
            content_type="application/json",
        )
        self.assertEqual(t1.status_code, 200)
        self.assertEqual(t1.json()["offer"]["status"], "inactive")

        # 2. Custom start and end dates (scheduled)
        resp2 = self.client.post(
            self.list_create_url,
            data=json.dumps({
                "discount_percentage": 20,
                "start_date": (now + timedelta(days=2)).isoformat(),
                "end_date": (now + timedelta(days=10)).isoformat(),
            }),
            content_type="application/json",
        )
        self.assertEqual(resp2.status_code, 201)
        offer2 = resp2.json()["offer"]
        self.assertEqual(offer2["status"], "scheduled")
        self.assertTrue(offer2["is_scheduled"])

        # Deactivate offer2
        self.client.post(
            self._toggle_url(offer2["id"]),
            data=json.dumps({"is_active": False}),
            content_type="application/json",
        )

        # 3. Immediate activation with expiry date
        resp3 = self.client.post(
            self.list_create_url,
            data=json.dumps({
                "discount_percentage": "12.5",
                "end_date": (now + timedelta(days=7)).date().isoformat(),
            }),
            content_type="application/json",
        )
        self.assertEqual(resp3.status_code, 201)
        offer3 = resp3.json()["offer"]
        self.assertEqual(offer3["status"], "active")
        self.assertIsNone(offer3["start_date"])
        self.assertIsNotNone(offer3["end_date"])
        self.assertEqual(offer3["discounted_price"], "17500.00")

    def test_validation_rejects_bad_percentages_and_dates(self):
        self.client.force_login(self.artist_user)
        now = timezone.now()

        for bad_pct in [None, "", 0, -10, 100, 150, "abc", True]:
            resp = self.client.post(
                self.list_create_url,
                data=json.dumps({"discount_percentage": bad_pct}),
                content_type="application/json",
            )
            self.assertEqual(resp.status_code, 400, f"Expected 400 for discount_percentage={bad_pct!r}")

        # End before start
        resp = self.client.post(
            self.list_create_url,
            data=json.dumps({
                "discount_percentage": 10,
                "start_date": (now + timedelta(days=5)).isoformat(),
                "end_date": (now + timedelta(days=2)).isoformat(),
            }),
            content_type="application/json",
        )
        self.assertEqual(resp.status_code, 400)

        # Past end date for active offer
        resp = self.client.post(
            self.list_create_url,
            data=json.dumps({
                "discount_percentage": 10,
                "end_date": (now - timedelta(days=1)).isoformat(),
            }),
            content_type="application/json",
        )
        self.assertEqual(resp.status_code, 400)

    def test_multiple_active_and_scheduled_offer_prevention(self):
        self.client.force_login(self.artist_user)
        now = timezone.now()

        # Create active offer
        r1 = self.client.post(
            self.list_create_url,
            data=json.dumps({"discount_percentage": 10}),
            content_type="application/json",
        )
        self.assertEqual(r1.status_code, 201)

        # Attempt to create second active offer -> 409
        r2 = self.client.post(
            self.list_create_url,
            data=json.dumps({"discount_percentage": 20}),
            content_type="application/json",
        )
        self.assertEqual(r2.status_code, 409)

        # Attempt to create scheduled offer while active exists -> 409
        r3 = self.client.post(
            self.list_create_url,
            data=json.dumps({
                "discount_percentage": 25,
                "start_date": (now + timedelta(days=2)).isoformat(),
                "end_date": (now + timedelta(days=5)).isoformat(),
            }),
            content_type="application/json",
        )
        self.assertEqual(r3.status_code, 409)

        # Creating an inactive draft offer is allowed
        r4 = self.client.post(
            self.list_create_url,
            data=json.dumps({"discount_percentage": 30, "is_active": False}),
            content_type="application/json",
        )
        self.assertEqual(r4.status_code, 201)
        draft_id = r4.json()["offer"]["id"]

        # Activating the draft while another active offer exists -> 409
        r5 = self.client.post(
            self._toggle_url(draft_id),
            data=json.dumps({"is_active": True}),
            content_type="application/json",
        )
        self.assertEqual(r5.status_code, 409)

    def test_expired_offer_does_not_block_new_offer(self):
        now = timezone.now()
        expired = ArtistOffer.objects.create(
            artist=self.artist,
            discount_percentage=Decimal("10.00"),
            is_active=True,
            start_date=now - timedelta(days=10),
            end_date=now - timedelta(days=1),
        )
        self.client.force_login(self.artist_user)
        list_resp = self.client.get(self.list_create_url)
        self.assertEqual(list_resp.status_code, 200)
        self.assertEqual(list_resp.json()["offers"][0]["status"], "expired")
        self.assertIsNone(list_resp.json()["active_or_scheduled_offer"])

        create_resp = self.client.post(
            self.list_create_url,
            data=json.dumps({"discount_percentage": 15}),
            content_type="application/json",
        )
        self.assertEqual(create_resp.status_code, 201)
        self.assertNotEqual(create_resp.json()["offer"]["id"], expired.id)

    def test_artist_ownership_isolation(self):
        other_offer = ArtistOffer.objects.create(
            artist=self.other_artist,
            discount_percentage=Decimal("15.00"),
            is_active=True,
        )

        self.client.force_login(self.artist_user)
        self.assertEqual(self.client.get(self._detail_url(other_offer.id)).status_code, 404)
        self.assertEqual(
            self.client.patch(
                self._detail_url(other_offer.id),
                data=json.dumps({"discount_percentage": 50}),
                content_type="application/json",
            ).status_code,
            404,
        )
        self.assertEqual(self.client.post(self._toggle_url(other_offer.id)).status_code, 404)

    def test_update_offer_and_existing_booking_pricing_compatibility(self):
        self.client.force_login(self.artist_user)
        create_resp = self.client.post(
            self.list_create_url,
            data=json.dumps({"discount_percentage": 10}),
            content_type="application/json",
        )
        offer_id = create_resp.json()["offer"]["id"]

        patch_resp = self.client.patch(
            self._detail_url(offer_id),
            data=json.dumps({"discount_percentage": 20}),
            content_type="application/json",
        )
        self.assertEqual(patch_resp.status_code, 200)
        self.assertEqual(patch_resp.json()["offer"]["discount_percentage"], "20.00")
        self.assertEqual(patch_resp.json()["offer"]["discounted_price"], "16000.00")

        # Artist starting_price and existing booking/commission workflow are unchanged
        self.artist.refresh_from_db()
        self.assertEqual(self.artist.starting_price, Decimal("20000.00"))

        booking = Booking.objects.create(
            customer=self.customer_user,
            artist=self.artist,
            event_type="Wedding",
            event_date=timezone.now() + timedelta(days=15),
            event_location="Mumbai",
            agreed_price=self.artist.starting_price,
            status=Booking.Status.ACCEPTED,
        )
        total, commission, artist_share = calculate_commission(booking.agreed_price)
        self.assertEqual(total, Decimal("20000.00"))
        self.assertEqual(commission, Decimal("1600.00"))
        self.assertEqual(artist_share, Decimal("18400.00"))

        payment = Payment.objects.create(
            booking=booking,
            amount=total,
            commission_amount=commission,
            artist_amount=artist_share,
        )
        self.assertEqual(payment.amount, Decimal("20000.00"))

        # Existing public artist detail API remains compatible and returns original starting_price
        detail_resp = self.client.get(reverse("artist_detail", kwargs={"artist_id": self.artist.id}))
        self.assertEqual(detail_resp.status_code, 200)
        self.assertEqual(detail_resp.json()["artist"]["starting_price"], "20000.00")


class PublicArtistOfferDisplayTests(TestCase):
    def setUp(self):
        self.client = Client()
        self.category = Category.objects.create(name="Vocalist")
        self.list_url = reverse("artists_list")

        def make_artist(username, stage_name, price, location="Kochi"):
            u = User.objects.create_user(
                username=username,
                password="Password123!",
                email=f"{username}@example.com",
            )
            return ArtistProfile.objects.create(
                user=u,
                category=self.category,
                stage_name=stage_name,
                location=location,
                starting_price=Decimal(price),
                is_verified=True,
                is_active=True,
            )

        self.artist_none = make_artist("pub_none", "No Offer Artist", "10000.00", "Kochi")
        self.artist_15 = make_artist("pub_15", "Discount 15 Artist", "18000.00", "Mumbai")
        self.artist_25 = make_artist("pub_25", "Discount 25 Artist", "20000.00", "Delhi")
        self.artist_sched = make_artist("pub_sched", "Scheduled Offer Artist", "12000.00", "Pune")
        self.artist_exp = make_artist("pub_exp", "Expired Offer Artist", "14000.00", "Goa")
        self.artist_inact = make_artist("pub_inact", "Inactive Offer Artist", "16000.00", "Chennai")

        now = timezone.now()
        ArtistOffer.objects.create(
            artist=self.artist_15,
            discount_percentage=Decimal("15.00"),
            is_active=True,
        )
        ArtistOffer.objects.create(
            artist=self.artist_25,
            discount_percentage=Decimal("25.00"),
            is_active=True,
            end_date=now + timedelta(days=3),
        )
        ArtistOffer.objects.create(
            artist=self.artist_sched,
            discount_percentage=Decimal("30.00"),
            is_active=True,
            start_date=now + timedelta(days=2),
            end_date=now + timedelta(days=5),
        )
        ArtistOffer.objects.create(
            artist=self.artist_exp,
            discount_percentage=Decimal("20.00"),
            is_active=True,
            start_date=now - timedelta(days=10),
            end_date=now - timedelta(days=1),
        )
        ArtistOffer.objects.create(
            artist=self.artist_inact,
            discount_percentage=Decimal("40.00"),
            is_active=False,
        )

    def _detail_url(self, artist_id):
        return reverse("artist_detail", kwargs={"artist_id": artist_id})

    def test_public_listing_and_detail_offer_display_rules(self):
        resp = self.client.get(self.list_url)
        self.assertEqual(resp.status_code, 200)
        by_id = {a["id"]: a for a in resp.json()["artists"]}

        # 1. No offer
        a_none = by_id[self.artist_none.id]
        self.assertFalse(a_none["has_active_offer"])
        self.assertIsNone(a_none["active_offer"])
        self.assertIsNone(a_none["discounted_price"])
        self.assertEqual(a_none["starting_price"], "10000.00")

        # 2. Active 15% discount
        a_15 = by_id[self.artist_15.id]
        self.assertTrue(a_15["has_active_offer"])
        self.assertEqual(a_15["starting_price"], "18000.00")
        self.assertEqual(a_15["discounted_price"], "15300.00")
        offer_15 = a_15["active_offer"]
        self.assertEqual(offer_15["original_price"], "18000.00")
        self.assertEqual(offer_15["discount_percentage"], "15.00")
        self.assertEqual(offer_15["discount_amount"], "2700.00")
        self.assertEqual(offer_15["discounted_price"], "15300.00")
        self.assertEqual(offer_15["status"], "active")
        # Private management fields must not be exposed
        for private_key in ("id", "is_active", "created_at", "updated_at", "artist_id"):
            self.assertNotIn(private_key, offer_15)

        # 3. Active 25% discount
        a_25 = by_id[self.artist_25.id]
        self.assertTrue(a_25["has_active_offer"])
        self.assertEqual(a_25["discounted_price"], "15000.00")
        self.assertEqual(a_25["active_offer"]["discount_amount"], "5000.00")

        # 4, 5, 6. Scheduled, expired, inactive -> original price only
        for artist in (self.artist_sched, self.artist_exp, self.artist_inact):
            payload = by_id[artist.id]
            self.assertFalse(payload["has_active_offer"], f"{artist.stage_name} should not show active offer")
            self.assertIsNone(payload["active_offer"])
            self.assertIsNone(payload["discounted_price"])

        # Consistency between listing and detail pages
        detail_15 = self.client.get(self._detail_url(self.artist_15.id)).json()["artist"]
        self.assertEqual(detail_15["active_offer"], offer_15)
        self.assertEqual(detail_15["starting_price"], "18000.00")
        self.assertEqual(detail_15["discounted_price"], "15300.00")

        detail_sched = self.client.get(self._detail_url(self.artist_sched.id)).json()["artist"]
        self.assertFalse(detail_sched["has_active_offer"])
        self.assertIsNone(detail_sched["active_offer"])

    def test_offer_expiry_on_revisit_and_original_price_unchanged(self):
        # Initially active
        resp_before = self.client.get(self.list_url)
        before_map = {a["id"]: a for a in resp_before.json()["artists"]}
        self.assertTrue(before_map[self.artist_25.id]["has_active_offer"])

        # Move end_date into the past to simulate expiry between visits
        ArtistOffer.objects.filter(artist=self.artist_25).update(
            end_date=timezone.now() - timedelta(minutes=1)
        )
        resp_after = self.client.get(self.list_url)
        after_map = {a["id"]: a for a in resp_after.json()["artists"]}
        self.assertFalse(after_map[self.artist_25.id]["has_active_offer"])
        self.assertIsNone(after_map[self.artist_25.id]["active_offer"])
        self.assertEqual(after_map[self.artist_25.id]["starting_price"], "20000.00")

        # ArtistProfile.starting_price unchanged
        self.artist_25.refresh_from_db()
        self.assertEqual(self.artist_25.starting_price, Decimal("20000.00"))

    def test_search_filter_and_pagination_preserve_offers(self):
        # Search
        resp_search = self.client.get(self.list_url, {"search": "Discount 15"})
        self.assertEqual(resp_search.status_code, 200)
        results = resp_search.json()["artists"]
        self.assertEqual(len(results), 1)
        self.assertTrue(results[0]["has_active_offer"])
        self.assertEqual(results[0]["discounted_price"], "15300.00")

        # Pagination
        resp_page = self.client.get(self.list_url, {"page": 1, "page_size": 2})
        self.assertEqual(resp_page.status_code, 200)
        data = resp_page.json()
        self.assertEqual(len(data["artists"]), 2)
        self.assertTrue(data["has_more"])
        for artist_item in data["artists"]:
            self.assertIn("active_offer", artist_item)
            self.assertIn("has_active_offer", artist_item)
            self.assertIn("starting_price", artist_item)


class BookingOfferPaymentIntegrationTests(TestCase):
    def setUp(self):
        self.client = Client()
        self.category = Category.objects.create(name="DJ")

        self.artist_user = User.objects.create_user(
            username="bp_artist",
            password="Password123!",
            email="bp_artist@example.com",
        )
        self.artist = ArtistProfile.objects.create(
            user=self.artist_user,
            category=self.category,
            stage_name="DJ Pulse",
            location="Kochi",
            starting_price=Decimal("24000.00"),
            is_verified=True,
            is_active=True,
        )

        self.customer_user = User.objects.create_user(
            username="bp_customer",
            password="Password123!",
            email="bp_customer@example.com",
        )

        self.create_booking_url = reverse("create_booking")

    def _booking_payload(self, days_ahead=10, **overrides):
        event_date = (timezone.now() + timedelta(days=days_ahead)).date().isoformat()
        payload = {
            "artist_id": self.artist.id,
            "event_type": "Wedding Reception",
            "event_date": event_date,
            "event_time": "19:00",
            "event_area": "Kochi",
            "venue_name": "Grand Hall",
            "event_location": "Grand Hall, Kochi",
            "customer_phone": "9876543210",
            "performance_duration": "3 hours",
            "expected_audience_size": 200,
        }
        payload.update(overrides)
        return payload

    def test_booking_without_offer_uses_original_price(self):
        self.client.force_login(self.customer_user)
        resp = self.client.post(
            self.create_booking_url,
            data=json.dumps(self._booking_payload(customer_budget=24000)),
            content_type="application/json",
        )
        self.assertEqual(resp.status_code, 201)
        data = resp.json()
        self.assertEqual(data["original_price"], "24000.00")
        self.assertEqual(data["discount_percentage"], "0.00")
        self.assertEqual(data["discount_amount"], "0.00")
        self.assertEqual(data["agreed_price"], "24000.00")
        self.assertFalse(data["has_active_offer"])

        booking = Booking.objects.get(id=data["booking_id"])
        self.assertIsNone(booking.applied_offer)
        self.assertEqual(booking.agreed_price, Decimal("24000.00"))

    def test_booking_with_active_15_percent_offer_and_spoofed_client_values(self):
        offer = ArtistOffer.objects.create(
            artist=self.artist,
            discount_percentage=Decimal("15.00"),
            is_active=True,
        )
        self.client.force_login(self.customer_user)
        # Attempt to spoof price/discount in request body
        resp = self.client.post(
            self.create_booking_url,
            data=json.dumps(
                self._booking_payload(
                    customer_budget=20400,
                    agreed_price=100,
                    discounted_price=1,
                    discount_percentage=99,
                    discount_amount=23999,
                )
            ),
            content_type="application/json",
        )
        self.assertEqual(resp.status_code, 201)
        data = resp.json()
        self.assertEqual(data["original_price"], "24000.00")
        self.assertEqual(data["discount_percentage"], "15.00")
        self.assertEqual(data["discount_amount"], "3600.00")
        self.assertEqual(data["agreed_price"], "20400.00")
        self.assertTrue(data["has_active_offer"])

        booking = Booking.objects.get(id=data["booking_id"])
        self.assertEqual(booking.applied_offer_id, offer.id)
        self.assertEqual(booking.original_price, Decimal("24000.00"))
        self.assertEqual(booking.discount_percentage, Decimal("15.00"))
        self.assertEqual(booking.discount_amount, Decimal("3600.00"))
        self.assertEqual(booking.agreed_price, Decimal("20400.00"))

        # Artist modifies/deactivates offer AFTER booking creation -> snapshot must stay intact!
        offer.discount_percentage = Decimal("30.00")
        offer.is_active = False
        offer.save()
        booking.refresh_from_db()
        self.assertEqual(booking.original_price, Decimal("24000.00"))
        self.assertEqual(booking.discount_percentage, Decimal("15.00"))
        self.assertEqual(booking.discount_amount, Decimal("3600.00"))
        self.assertEqual(booking.agreed_price, Decimal("20400.00"))

        # Artist starting_price never overwritten
        self.artist.refresh_from_db()
        self.assertEqual(self.artist.starting_price, Decimal("24000.00"))

    def test_booking_with_active_25_percent_offer(self):
        ArtistOffer.objects.create(
            artist=self.artist,
            discount_percentage=Decimal("25.00"),
            is_active=True,
        )
        self.client.force_login(self.customer_user)
        resp = self.client.post(
            self.create_booking_url,
            data=json.dumps(self._booking_payload(customer_budget=18000)),
            content_type="application/json",
        )
        self.assertEqual(resp.status_code, 201)
        data = resp.json()
        self.assertEqual(data["original_price"], "24000.00")
        self.assertEqual(data["discount_amount"], "6000.00")
        self.assertEqual(data["agreed_price"], "18000.00")

    def test_scheduled_expired_and_deactivated_offers_use_original_price(self):
        now = timezone.now()
        self.client.force_login(self.customer_user)

        # Scheduled offer
        sched = ArtistOffer.objects.create(
            artist=self.artist,
            discount_percentage=Decimal("20.00"),
            is_active=True,
            start_date=now + timedelta(days=3),
            end_date=now + timedelta(days=10),
        )
        r_sched = self.client.post(
            self.create_booking_url,
            data=json.dumps(self._booking_payload(days_ahead=11, customer_budget=24000)),
            content_type="application/json",
        )
        self.assertEqual(r_sched.status_code, 201)
        self.assertEqual(r_sched.json()["agreed_price"], "24000.00")
        self.assertEqual(r_sched.json()["discount_percentage"], "0.00")

        # Deactivated offer
        sched.is_active = False
        sched.save()
        r_inact = self.client.post(
            self.create_booking_url,
            data=json.dumps(self._booking_payload(days_ahead=12, customer_budget=24000)),
            content_type="application/json",
        )
        self.assertEqual(r_inact.status_code, 201)
        self.assertEqual(r_inact.json()["agreed_price"], "24000.00")

        # Expired offer
        ArtistOffer.objects.create(
            artist=self.artist,
            discount_percentage=Decimal("20.00"),
            is_active=True,
            start_date=now - timedelta(days=10),
            end_date=now - timedelta(days=1),
        )
        r_exp = self.client.post(
            self.create_booking_url,
            data=json.dumps(self._booking_payload(days_ahead=13, customer_budget=24000)),
            content_type="application/json",
        )
        self.assertEqual(r_exp.status_code, 201)
        self.assertEqual(r_exp.json()["agreed_price"], "24000.00")

    def test_accept_uses_discounted_snapshot_and_razorpay_order_and_commission_match(self):
        from unittest.mock import patch, MagicMock

        ArtistOffer.objects.create(
            artist=self.artist,
            discount_percentage=Decimal("15.00"),
            is_active=True,
        )
        # 1. Customer submits booking request
        self.client.force_login(self.customer_user)
        create_resp = self.client.post(
            self.create_booking_url,
            data=json.dumps(self._booking_payload(customer_budget=20400)),
            content_type="application/json",
        )
        self.assertEqual(create_resp.status_code, 201)
        booking_id = create_resp.json()["booking_id"]

        # 2. Artist accepts booking WITHOUT sending final_price -> confirms snapshot (no double discount!)
        self.client.force_login(self.artist_user)
        accept_resp = self.client.post(
            reverse("artist_respond_booking", kwargs={"booking_id": booking_id}),
            data=json.dumps({"action": "accept"}),
            content_type="application/json",
        )
        self.assertEqual(accept_resp.status_code, 200)
        acc_data = accept_resp.json()
        self.assertEqual(acc_data["agreed_price"], "20400.00")
        self.assertEqual(acc_data["commission_amount"], "1632.00")
        self.assertEqual(acc_data["artist_amount"], "18768.00")

        payment = Payment.objects.get(booking_id=booking_id)
        self.assertEqual(payment.amount, Decimal("20400.00"))
        self.assertEqual(payment.commission_amount, Decimal("1632.00"))
        self.assertEqual(payment.artist_amount, Decimal("18768.00"))

        # 3. Customer initiates Razorpay order -> receives exact paise for ₹20,400 (2040000 paise)
        self.client.force_login(self.customer_user)
        mock_client = MagicMock()
        mock_client.order.create.return_value = {
            "id": "order_test_disc_123",
            "amount": 2040000,
            "currency": "INR",
            "status": "created",
        }
        with patch("app.views.razorpay.Client", return_value=mock_client):
            order_resp = self.client.post(
                reverse("create_razorpay_order", kwargs={"booking_id": booking_id}),
                data=json.dumps({"amount": 100}),  # spoofed amount ignored
                content_type="application/json",
            )
        self.assertEqual(order_resp.status_code, 200)
        order_call_args = mock_client.order.create.call_args[0][0]
        self.assertEqual(order_call_args["amount"], 2040000)

        # 4. Duplicate payment prevention after payment succeeds
        payment.status = Payment.Status.SUCCESS
        payment.save(update_fields=["status"])
        dup_resp = self.client.post(
            reverse("create_razorpay_order", kwargs={"booking_id": booking_id}),
            content_type="application/json",
        )
        self.assertEqual(dup_resp.status_code, 400)

    def test_unauthenticated_booking_rejected(self):
        resp = self.client.post(
            self.create_booking_url,
            data=json.dumps(self._booking_payload()),
            content_type="application/json",
        )
        self.assertEqual(resp.status_code, 401)
