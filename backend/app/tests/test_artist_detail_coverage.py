from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import Client, TestCase

from app.models import (
    ArtistProfile,
    ArtistServiceDistrict,
    Category,
    Country,
    District,
    State,
)

User = get_user_model()


class ArtistDetailCoverageTests(TestCase):
    def setUp(self):
        self.client = Client()
        self.india, _ = Country.objects.get_or_create(name="India", code="IN")
        self.kerala, _ = State.objects.get_or_create(country=self.india, name="Kerala", code="KL")
        self.karnataka, _ = State.objects.get_or_create(country=self.india, name="Karnataka", code="KA")

        self.kl_d1, _ = District.objects.get_or_create(state=self.kerala, name="Kannur")
        self.kl_d2, _ = District.objects.get_or_create(state=self.kerala, name="Kozhikode")
        self.kl_d3, _ = District.objects.get_or_create(state=self.kerala, name="Ernakulam")

        self.ka_d1, _ = District.objects.get_or_create(state=self.karnataka, name="Mysuru")
        self.ka_d2, _ = District.objects.get_or_create(state=self.karnataka, name="Udupi")

        self.cat, _ = Category.objects.get_or_create(name="Singers & Vocalists")

    def _create_artist(self, username, travel="city"):
        u = User.objects.create_user(username=username, password="Password123!")
        return ArtistProfile.objects.create(
            user=u,
            stage_name=f"Stage {username}",
            category=self.cat,
            state=self.kerala,
            district=self.kl_d1,
            location="Kannur, Kerala",
            starting_price=Decimal("10000.00"),
            travel_availability=travel,
            is_active=True,
            is_verified=True,
        )

    def _get_detail(self, artist_id):
        res = self.client.get(f"/api/artists/{artist_id}/")
        self.assertEqual(res.status_code, 200)
        return res.json()["artist"]

    def test_single_state_partial_coverage(self):
        a = self._create_artist("detail_1s_part")
        ArtistServiceDistrict.objects.create(artist=a, district=self.kl_d1)
        ArtistServiceDistrict.objects.create(artist=a, district=self.kl_d2)

        data = self._get_detail(a.id)
        self.assertEqual(data["service_coverage_label"], "2 Districts")
        self.assertEqual(len(data["service_states"]), 1)
        st = data["service_states"][0]
        self.assertEqual(st["name"], "Kerala")
        self.assertEqual(st["selected_count"], 2)
        self.assertEqual(st["total_districts_in_state"], 3)
        self.assertFalse(st["is_all_districts"])

    def test_single_state_full_coverage(self):
        a = self._create_artist("detail_1s_full")
        for d in District.objects.filter(state=self.kerala):
            ArtistServiceDistrict.objects.create(artist=a, district=d)

        data = self._get_detail(a.id)
        self.assertEqual(data["service_coverage_label"], "All Kerala")
        self.assertEqual(len(data["service_states"]), 1)
        st = data["service_states"][0]
        self.assertEqual(st["selected_count"], 3)
        self.assertEqual(st["total_districts_in_state"], 3)
        self.assertTrue(st["is_all_districts"])

    def test_multi_state_partial_coverage(self):
        a = self._create_artist("detail_ms_part")
        ArtistServiceDistrict.objects.create(artist=a, district=self.kl_d1)
        ArtistServiceDistrict.objects.create(artist=a, district=self.kl_d2)
        ArtistServiceDistrict.objects.create(artist=a, district=self.ka_d1)

        data = self._get_detail(a.id)
        self.assertEqual(data["service_coverage_label"], "2 States · 3 Districts")
        self.assertEqual(len(data["service_states"]), 2)
        states_by_name = {s["name"]: s for s in data["service_states"]}
        self.assertEqual(states_by_name["Kerala"]["selected_count"], 2)
        self.assertEqual(states_by_name["Kerala"]["total_districts_in_state"], 3)
        self.assertFalse(states_by_name["Kerala"]["is_all_districts"])
        self.assertEqual(states_by_name["Karnataka"]["selected_count"], 1)
        self.assertEqual(states_by_name["Karnataka"]["total_districts_in_state"], 2)
        self.assertFalse(states_by_name["Karnataka"]["is_all_districts"])

    def test_multi_state_full_coverage(self):
        a = self._create_artist("detail_ms_full")
        for d in District.objects.filter(state__in=[self.kerala, self.karnataka]):
            ArtistServiceDistrict.objects.create(artist=a, district=d)

        data = self._get_detail(a.id)
        self.assertEqual(data["service_coverage_label"], "2 States · All Districts")
        self.assertEqual(len(data["service_states"]), 2)
        for st in data["service_states"]:
            self.assertTrue(st["is_all_districts"])
            self.assertEqual(st["selected_count"], st["total_districts_in_state"])

    def test_empty_coverage(self):
        a = self._create_artist("detail_empty")
        data = self._get_detail(a.id)
        self.assertEqual(data["service_coverage_label"], "Coverage not specified")
        self.assertEqual(data["service_states"], [])
        self.assertEqual(data["service_districts"], [])

    def test_travel_availability_independence(self):
        a_city = self._create_artist("detail_city", travel="city")
        a_india = self._create_artist("detail_india", travel="INDIA")
        for a in (a_city, a_india):
            ArtistServiceDistrict.objects.create(artist=a, district=self.kl_d1)
            ArtistServiceDistrict.objects.create(artist=a, district=self.ka_d1)

        d_city = self._get_detail(a_city.id)
        d_india = self._get_detail(a_india.id)
        self.assertEqual(d_city["service_coverage_label"], "2 States · 2 Districts")
        self.assertEqual(d_india["service_coverage_label"], "2 States · 2 Districts")
        self.assertEqual(d_city["service_states"], d_india["service_states"])
        self.assertEqual(d_city["travel_availability"], "city")
        self.assertEqual(d_india["travel_availability"], "INDIA")

    def test_service_states_counts_and_flags_consistency(self):
        a = self._create_artist("detail_mix")
        # Full Kerala (3/3) + partial Karnataka (1/2)
        for d in District.objects.filter(state=self.kerala):
            ArtistServiceDistrict.objects.create(artist=a, district=d)
        ArtistServiceDistrict.objects.create(artist=a, district=self.ka_d1)

        data = self._get_detail(a.id)
        self.assertEqual(data["service_coverage_label"], "2 States · 4 Districts")
        states_by_name = {s["name"]: s for s in data["service_states"]}
        self.assertTrue(states_by_name["Kerala"]["is_all_districts"])
        self.assertEqual(states_by_name["Kerala"]["selected_count"], 3)
        self.assertEqual(states_by_name["Kerala"]["total_districts_in_state"], 3)
        self.assertEqual(len(states_by_name["Kerala"]["districts"]), 3)

        self.assertFalse(states_by_name["Karnataka"]["is_all_districts"])
        self.assertEqual(states_by_name["Karnataka"]["selected_count"], 1)
        self.assertEqual(states_by_name["Karnataka"]["total_districts_in_state"], 2)
        self.assertEqual(len(states_by_name["Karnataka"]["districts"]), 1)
