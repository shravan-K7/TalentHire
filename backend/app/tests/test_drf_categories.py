from django.contrib.auth import get_user_model
from django.test import TestCase
from rest_framework.test import APIClient

from app.models import ArtistProfile, Category

User = get_user_model()


class DRFCategoriesAPITests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.drf_url = "/api/drf/categories/"
        self.legacy_url = "/api/artist/categories/"

        # Create categories out of alphabetical order
        self.cat_singer = Category.objects.create(
            name="Singer", description="Vocalists and singers"
        )
        self.cat_dj = Category.objects.create(
            name="DJ", description="Disc jockeys"
        )
        self.cat_magician = Category.objects.create(
            name="Magician", description="Stage magicians"
        )

        # Active artist with active user (Singer)
        self.user_active_1 = User.objects.create_user(
            username="singer_active_1", password="Password@123", is_active=True
        )
        ArtistProfile.objects.create(
            user=self.user_active_1,
            category=self.cat_singer,
            stage_name="Active Singer 1",
            location="Kochi",
            is_active=True,
        )

        # Second active artist with active user (Singer)
        self.user_active_2 = User.objects.create_user(
            username="singer_active_2", password="Password@123", is_active=True
        )
        ArtistProfile.objects.create(
            user=self.user_active_2,
            category=self.cat_singer,
            stage_name="Active Singer 2",
            location="Thrissur",
            is_active=True,
        )

        # Active artist with active user (DJ)
        self.user_active_3 = User.objects.create_user(
            username="dj_active_1", password="Password@123", is_active=True
        )
        ArtistProfile.objects.create(
            user=self.user_active_3,
            category=self.cat_dj,
            stage_name="Active DJ 1",
            location="Ernakulam",
            is_active=True,
        )

        # Inactive artist profile with active user (Singer) -> excluded
        self.user_inactive_profile = User.objects.create_user(
            username="singer_inactive_profile", password="Password@123", is_active=True
        )
        ArtistProfile.objects.create(
            user=self.user_inactive_profile,
            category=self.cat_singer,
            stage_name="Inactive Profile Singer",
            location="Kochi",
            is_active=False,
        )

        # Active artist profile with inactive user (DJ) -> excluded
        self.user_inactive_account = User.objects.create_user(
            username="dj_inactive_user", password="Password@123", is_active=False
        )
        ArtistProfile.objects.create(
            user=self.user_inactive_account,
            category=self.cat_dj,
            stage_name="Inactive User DJ",
            location="Calicut",
            is_active=True,
        )

    def test_get_categories_success_and_structure(self):
        response = self.client.get(self.drf_url)
        self.assertEqual(response.status_code, 200)
        data = response.json()

        self.assertEqual(set(data.keys()), {"categories", "total_artists"})
        self.assertIsInstance(data["categories"], list)
        self.assertEqual(len(data["categories"]), Category.objects.count())
        self.assertGreaterEqual(len(data["categories"]), 3)

        for item in data["categories"]:
            self.assertEqual(set(item.keys()), {"id", "name", "artist_count"})

    def test_active_artist_counts_and_inactive_excluded(self):
        response = self.client.get(self.drf_url)
        self.assertEqual(response.status_code, 200)
        data = response.json()

        counts_by_name = {
            item["name"]: item["artist_count"] for item in data["categories"]
        }
        self.assertEqual(counts_by_name["DJ"], 1)
        self.assertEqual(counts_by_name["Magician"], 0)
        self.assertEqual(counts_by_name["Singer"], 2)

    def test_categories_ordered_alphabetically(self):
        response = self.client.get(self.drf_url)
        self.assertEqual(response.status_code, 200)
        names = [item["name"] for item in response.json()["categories"]]
        expected_names = list(
            Category.objects.order_by("name").values_list("name", flat=True)
        )
        self.assertEqual(names, expected_names)
        self.assertLess(names.index("DJ"), names.index("Magician"))
        self.assertLess(names.index("Magician"), names.index("Singer"))

    def test_total_active_artist_count(self):
        response = self.client.get(self.drf_url)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["total_artists"], 3)

    def test_unsupported_http_methods_return_405(self):
        for method in ("post", "put", "patch", "delete"):
            response = getattr(self.client, method)(self.drf_url, {})
            self.assertEqual(
                response.status_code,
                405,
                f"Expected 405 for {method.upper()}, got {response.status_code}",
            )

    def test_legacy_category_endpoint_remains_functional_and_matches(self):
        legacy_response = self.client.get(self.legacy_url)
        drf_response = self.client.get(self.drf_url)

        self.assertEqual(legacy_response.status_code, 200)
        self.assertEqual(drf_response.status_code, 200)
        self.assertEqual(drf_response.json(), legacy_response.json())
