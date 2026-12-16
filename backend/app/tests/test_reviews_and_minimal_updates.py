import json
from datetime import timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import Client, TestCase
from django.utils import timezone

from app.models import (
    ArtistProfile,
    Booking,
    Category,
    FavoriteArtist,
    Notification,
    Review,
)

User = get_user_model()


class ReviewsAndMinimalUpdatesTests(TestCase):
    def setUp(self):
        cache.clear()
        self.client = Client()
        self.category, _ = Category.objects.get_or_create(
            name="Singers & Vocalists",
            defaults={"description": "Vocal performers"},
        )
        self.customer = User.objects.create_user(
            username="rev_customer",
            email="rev_cust@example.com",
            password="Password123!",
            first_name="Riya",
            last_name="Nair",
        )
        self.other_customer = User.objects.create_user(
            username="rev_other",
            email="rev_other@example.com",
            password="Password123!",
        )
        self.artist_user = User.objects.create_user(
            username="rev_artist",
            email="rev_artist@example.com",
            password="Password123!",
        )
        self.artist = ArtistProfile.objects.create(
            user=self.artist_user,
            category=self.category,
            stage_name="Rohan Vocals",
            location="Kochi, Kerala",
            starting_price=Decimal("20000.00"),
            is_active=True,
            is_verified=True,
        )
        self.completed_booking = Booking.objects.create(
            customer=self.customer,
            artist=self.artist,
            event_type="Wedding Reception",
            event_date=timezone.now() - timedelta(days=2),
            event_location="Kochi",
            status=Booking.Status.COMPLETED,
            agreed_price=Decimal("20000.00"),
        )
        self.pending_booking = Booking.objects.create(
            customer=self.customer,
            artist=self.artist,
            event_type="Corporate Gala",
            event_date=timezone.now() + timedelta(days=10),
            event_location="Kochi",
            status=Booking.Status.PENDING,
            agreed_price=Decimal("20000.00"),
        )

    def test_submit_booking_review_success_and_duplicate_blocked(self):
        self.client.force_login(self.customer)

        res = self.client.post(
            f"/api/customer/bookings/{self.completed_booking.id}/review/",
            data=json.dumps({"rating": 5, "comment": "Fantastic live show!"}),
            content_type="application/json",
        )
        self.assertEqual(res.status_code, 201)
        payload = res.json()
        self.assertEqual(payload["review"]["rating"], 5)
        self.assertEqual(payload["review"]["comment"], "Fantastic live show!")
        self.assertEqual(payload["artist_rating"], 5.0)
        self.assertEqual(payload["artist_reviews_count"], 1)
        self.assertTrue(Review.objects.filter(booking=self.completed_booking).exists())
        self.assertTrue(
            Notification.objects.filter(
                user=self.artist_user,
                title="New Rating & Review Received",
            ).exists()
        )

        # Duplicate review blocked
        dup = self.client.post(
            f"/api/customer/bookings/{self.completed_booking.id}/review/",
            data=json.dumps({"rating": 4, "comment": "Second attempt"}),
            content_type="application/json",
        )
        self.assertEqual(dup.status_code, 400)

        # Customer dashboard reflects has_reviewed=True
        dash = self.client.get("/api/customer/dashboard/").json()
        by_id = {b["id"]: b for b in dash["bookings"]}
        self.assertTrue(by_id[self.completed_booking.id]["has_reviewed"])
        self.assertEqual(by_id[self.completed_booking.id]["review"]["rating"], 5)
        self.assertFalse(by_id[self.pending_booking.id]["has_reviewed"])

    def test_submit_booking_review_enforces_ownership_completion_and_validation(self):
        # Other customer cannot review
        self.client.force_login(self.other_customer)
        res_other = self.client.post(
            f"/api/customer/bookings/{self.completed_booking.id}/review/",
            data=json.dumps({"rating": 5}),
            content_type="application/json",
        )
        self.assertEqual(res_other.status_code, 403)

        # Artist cannot submit review
        self.client.force_login(self.artist_user)
        res_artist = self.client.post(
            f"/api/customer/bookings/{self.completed_booking.id}/review/",
            data=json.dumps({"rating": 5}),
            content_type="application/json",
        )
        self.assertEqual(res_artist.status_code, 403)

        # Owning customer cannot review non-completed booking or use invalid rating
        self.client.force_login(self.customer)
        res_pending = self.client.post(
            f"/api/customer/bookings/{self.pending_booking.id}/review/",
            data=json.dumps({"rating": 5}),
            content_type="application/json",
        )
        self.assertEqual(res_pending.status_code, 400)

        res_bad_rating = self.client.post(
            f"/api/customer/bookings/{self.completed_booking.id}/review/",
            data=json.dumps({"rating": 6}),
            content_type="application/json",
        )
        self.assertEqual(res_bad_rating.status_code, 400)

    def test_unread_notifications_count_and_artist_favorite_count(self):
        Notification.objects.create(
            user=self.customer,
            title="Test Alert",
            message="Unread notification",
            is_read=False,
        )
        FavoriteArtist.objects.create(customer=self.customer, artist=self.artist)

        self.client.force_login(self.customer)
        me_data = self.client.get("/api/auth/me/").json()
        self.assertEqual(me_data["unread_notifications_count"], 1)

        self.client.force_login(self.artist_user)
        artist_dash = self.client.get("/api/artist/dashboard/").json()
        self.assertEqual(artist_dash["stats"]["favorite_count"], 1)
