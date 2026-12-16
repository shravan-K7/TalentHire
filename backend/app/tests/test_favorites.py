from decimal import Decimal

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import Client, TestCase

from app.models import ArtistProfile, Category, FavoriteArtist

User = get_user_model()


class FavoriteArtistTests(TestCase):
    def setUp(self):
        cache.clear()
        self.client = Client()
        self.category, _ = Category.objects.get_or_create(
            name="Singers & Vocalists",
            defaults={"description": "Vocal performers"},
        )
        self.customer_a = User.objects.create_user(
            username="fav_cust_a",
            email="fav_a@example.com",
            password="Password123!",
        )
        self.customer_b = User.objects.create_user(
            username="fav_cust_b",
            email="fav_b@example.com",
            password="Password123!",
        )
        self.admin_user = User.objects.create_user(
            username="fav_admin",
            email="fav_admin@example.com",
            password="Password123!",
            is_staff=True,
        )
        self.artist_user_1 = User.objects.create_user(
            username="fav_artist_1",
            email="artist1@example.com",
            password="Password123!",
        )
        self.artist_user_2 = User.objects.create_user(
            username="fav_artist_2",
            email="artist2@example.com",
            password="Password123!",
        )
        self.inactive_artist_user = User.objects.create_user(
            username="fav_artist_inactive",
            email="artist_inactive@example.com",
            password="Password123!",
        )
        self.artist_1 = ArtistProfile.objects.create(
            user=self.artist_user_1,
            category=self.category,
            stage_name="Aarav Live",
            location="Kochi, Kerala",
            starting_price=Decimal("25000.00"),
            years_of_experience=5,
            is_active=True,
            is_verified=True,
        )
        self.artist_2 = ArtistProfile.objects.create(
            user=self.artist_user_2,
            category=self.category,
            stage_name="Meera Acoustic",
            location="Bengaluru, Karnataka",
            starting_price=Decimal("18000.00"),
            years_of_experience=3,
            is_active=True,
            is_verified=False,
        )
        self.inactive_artist = ArtistProfile.objects.create(
            user=self.inactive_artist_user,
            category=self.category,
            stage_name="Hidden Performer",
            location="Delhi",
            starting_price=Decimal("15000.00"),
            is_active=False,
        )

    def test_toggle_favorite_requires_authentication(self):
        res = self.client.post(f"/api/customer/favorites/{self.artist_1.id}/toggle/")
        self.assertEqual(res.status_code, 401)
        self.assertEqual(FavoriteArtist.objects.count(), 0)

    def test_artist_and_admin_accounts_cannot_add_favorites(self):
        # Artist cannot favorite another artist or themselves
        self.client.force_login(self.artist_user_1)
        res_other = self.client.post(f"/api/customer/favorites/{self.artist_2.id}/toggle/")
        self.assertEqual(res_other.status_code, 403)
        self.assertIn("Artist accounts cannot add favourites", res_other.json()["error"])

        res_self = self.client.post(f"/api/customer/favorites/{self.artist_1.id}/toggle/")
        self.assertEqual(res_self.status_code, 403)

        # Admin cannot favorite an artist
        self.client.force_login(self.admin_user)
        res_admin = self.client.post(f"/api/customer/favorites/{self.artist_1.id}/toggle/")
        self.assertEqual(res_admin.status_code, 403)
        self.assertIn("Admin accounts cannot add favourites", res_admin.json()["error"])

        self.assertEqual(FavoriteArtist.objects.count(), 0)

    def test_toggle_favorite_adds_and_removes_artist(self):
        self.client.force_login(self.customer_a)

        # Add favorite
        add_res = self.client.post(f"/api/customer/favorites/{self.artist_1.id}/toggle/")
        self.assertEqual(add_res.status_code, 200)
        add_data = add_res.json()
        self.assertTrue(add_data["is_favorite"])
        self.assertTrue(add_data["is_favorited"])
        self.assertEqual(add_data["artist_id"], self.artist_1.id)
        self.assertEqual(add_data["total_favorites"], 1)
        self.assertTrue(
            FavoriteArtist.objects.filter(
                customer=self.customer_a, artist=self.artist_1
            ).exists()
        )

        # Remove favorite
        rem_res = self.client.post(f"/api/customer/favorites/{self.artist_1.id}/toggle/")
        self.assertEqual(rem_res.status_code, 200)
        rem_data = rem_res.json()
        self.assertFalse(rem_data["is_favorite"])
        self.assertFalse(rem_data["is_favorited"])
        self.assertEqual(rem_data["total_favorites"], 0)
        self.assertFalse(
            FavoriteArtist.objects.filter(
                customer=self.customer_a, artist=self.artist_1
            ).exists()
        )

    def test_toggle_favorite_inactive_or_missing_returns_404(self):
        self.client.force_login(self.customer_a)
        res_inactive = self.client.post(
            f"/api/customer/favorites/{self.inactive_artist.id}/toggle/"
        )
        self.assertEqual(res_inactive.status_code, 404)

        res_missing = self.client.post("/api/customer/favorites/999999/toggle/")
        self.assertEqual(res_missing.status_code, 404)

    def test_artists_list_and_detail_reflect_user_favorite_state(self):
        FavoriteArtist.objects.create(customer=self.customer_a, artist=self.artist_1)

        # Guest user sees False
        guest_list = self.client.get("/api/artists/").json()["artists"]
        guest_by_id = {a["id"]: a for a in guest_list}
        self.assertFalse(guest_by_id[self.artist_1.id]["is_favorited"])
        self.assertFalse(guest_by_id[self.artist_2.id]["is_favorited"])

        # Customer A sees artist_1 favorited, artist_2 not favorited
        self.client.force_login(self.customer_a)
        cust_a_list = self.client.get("/api/artists/").json()["artists"]
        cust_a_by_id = {a["id"]: a for a in cust_a_list}
        self.assertTrue(cust_a_by_id[self.artist_1.id]["is_favorited"])
        self.assertFalse(cust_a_by_id[self.artist_2.id]["is_favorited"])

        detail_1 = self.client.get(f"/api/artists/{self.artist_1.id}/").json()["artist"]
        detail_2 = self.client.get(f"/api/artists/{self.artist_2.id}/").json()["artist"]
        self.assertTrue(detail_1["is_favorited"])
        self.assertFalse(detail_2["is_favorited"])

        # Customer B sees neither favorited
        self.client.force_login(self.customer_b)
        cust_b_list = self.client.get("/api/artists/").json()["artists"]
        cust_b_by_id = {a["id"]: a for a in cust_b_list}
        self.assertFalse(cust_b_by_id[self.artist_1.id]["is_favorited"])

    def test_customer_dashboard_returns_favorites_with_artist_id(self):
        FavoriteArtist.objects.create(customer=self.customer_a, artist=self.artist_1)
        FavoriteArtist.objects.create(customer=self.customer_a, artist=self.inactive_artist)

        self.client.force_login(self.customer_a)
        res = self.client.get("/api/customer/dashboard/")
        self.assertEqual(res.status_code, 200)
        payload = res.json()

        favorites = payload["favorites"]
        self.assertEqual(len(favorites), 1)
        self.assertEqual(payload["stats"]["favorite_artists_count"], 1)

        fav = favorites[0]
        self.assertEqual(fav["id"], self.artist_1.id)
        self.assertEqual(fav["artist_id"], self.artist_1.id)
        self.assertEqual(fav["stage_name"], "Aarav Live")
        self.assertEqual(fav["category_name"], "Singers & Vocalists")
        self.assertTrue(fav["is_favorited"])
        self.assertTrue(fav["is_verified"])
