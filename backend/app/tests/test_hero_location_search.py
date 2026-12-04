import datetime
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import Client, TestCase
from django.utils import timezone

from app.models import (
    ArtistAvailability,
    ArtistProfile,
    ArtistServiceDistrict,
    Category,
    City,
    Country,
    District,
    State,
)

User = get_user_model()


class HeroLocationSearchAndFilteringTests(TestCase):
    def setUp(self):
        self.client = Client()
        self.india = Country.objects.create(name="India", code="IN")
        self.kerala = State.objects.create(country=self.india, name="Kerala", code="KL")
        self.karnataka = State.objects.create(country=self.india, name="Karnataka", code="KA")

        self.kasaragod = District.objects.create(state=self.kerala, name="Kasaragod")
        self.kannur = District.objects.create(state=self.kerala, name="Kannur")
        self.ernakulam = District.objects.create(state=self.kerala, name="Ernakulam")
        self.bengaluru = District.objects.create(state=self.karnataka, name="Bengaluru Urban")

        self.city_kanhangad = City.objects.create(
            district=self.kasaragod, state=self.kerala, name="Kanhangad"
        )
        self.city_kochi = City.objects.create(
            district=self.ernakulam, state=self.kerala, name="Kochi"
        )

        self.cat_singer, _ = Category.objects.get_or_create(name="Singers & Vocalists")
        self.cat_dj, _ = Category.objects.get_or_create(name="Live DJs & Producers")

        # 1. Exact Kasaragod match
        self.u_exact = User.objects.create_user(username="u_exact", password="Password123!")
        self.a_exact = ArtistProfile.objects.create(
            user=self.u_exact,
            stage_name="Kasaragod Vocalist",
            category=self.cat_singer,
            state=self.kerala,
            district=self.kasaragod,
            starting_price=Decimal("8000.00"),
            travel_availability="city",
            is_active=True,
            is_verified=True,
        )
        ArtistServiceDistrict.objects.create(artist=self.a_exact, district=self.kasaragod)

        # 2. Multi-district artist (Kasaragod + Kannur)
        self.u_multi = User.objects.create_user(username="u_multi", password="Password123!")
        self.a_multi = ArtistProfile.objects.create(
            user=self.u_multi,
            stage_name="North Kerala Band",
            category=self.cat_singer,
            state=self.kerala,
            district=self.kannur,
            starting_price=Decimal("12000.00"),
            travel_availability="DISTRICT",
            is_active=True,
            is_verified=True,
        )
        ArtistServiceDistrict.objects.create(artist=self.a_multi, district=self.kannur)
        ArtistServiceDistrict.objects.create(artist=self.a_multi, district=self.kasaragod)

        # 3. Eligible pan-India travelling artist (based in Bengaluru, travel_availability='india')
        self.u_travel_india = User.objects.create_user(username="u_india", password="Password123!")
        self.a_travel_india = ArtistProfile.objects.create(
            user=self.u_travel_india,
            stage_name="Pan India DJ",
            category=self.cat_dj,
            state=self.karnataka,
            district=self.bengaluru,
            starting_price=Decimal("25000.00"),
            travel_availability="india",
            is_active=True,
            is_verified=True,
        )
        ArtistServiceDistrict.objects.create(artist=self.a_travel_india, district=self.bengaluru)

        # 4. Legacy Kerala state-travel artist with NO service_districts rows
        self.u_legacy_state = User.objects.create_user(username="u_leg_state", password="Password123!")
        self.a_legacy_state = ArtistProfile.objects.create(
            user=self.u_legacy_state,
            stage_name="Legacy Kerala State Singer",
            category=self.cat_singer,
            state=self.kerala,
            district=self.ernakulam,
            starting_price=Decimal("9000.00"),
            travel_availability="state",
            is_active=True,
            is_verified=True,
        )

        # 5. Artist with explicit coverage ONLY in Ernakulam & travel_availability='state'
        # Must NOT be assumed available in Kasaragod just because travel='state'
        self.u_ernakulam_only = User.objects.create_user(username="u_ekm", password="Password123!")
        self.a_ernakulam_only = ArtistProfile.objects.create(
            user=self.u_ernakulam_only,
            stage_name="Kochi Exclusive Singer",
            category=self.cat_singer,
            state=self.kerala,
            district=self.ernakulam,
            starting_price=Decimal("10000.00"),
            travel_availability="STATE",
            is_active=True,
            is_verified=True,
        )
        ArtistServiceDistrict.objects.create(artist=self.a_ernakulam_only, district=self.ernakulam)

        # 6. Inactive artist in Kasaragod (must never be exposed)
        self.u_inactive = User.objects.create_user(username="u_inactive", password="Password123!")
        self.a_inactive = ArtistProfile.objects.create(
            user=self.u_inactive,
            stage_name="Inactive Artist",
            category=self.cat_singer,
            state=self.kerala,
            district=self.kasaragod,
            starting_price=Decimal("5000.00"),
            is_active=False,
            is_verified=True,
        )
        ArtistServiceDistrict.objects.create(artist=self.a_inactive, district=self.kasaragod)

    def test_location_autocomplete_endpoints_search_districts_and_cities(self):
        res_d = self.client.get("/api/locations/districts/?q=Kasar")
        self.assertEqual(res_d.status_code, 200)
        districts = res_d.json()["districts"]
        self.assertEqual(len(districts), 1)
        self.assertEqual(districts[0]["name"], "Kasaragod")
        self.assertEqual(districts[0]["state_name"], "Kerala")
        self.assertEqual(districts[0]["state_id"], self.kerala.id)

        res_c = self.client.get("/api/locations/cities/?q=Kanhan")
        self.assertEqual(res_c.status_code, 200)
        cities = res_c.json()["cities"]
        self.assertEqual(len(cities), 1)
        self.assertEqual(cities[0]["name"], "Kanhangad")
        self.assertEqual(cities[0]["district_id"], self.kasaragod.id)
        self.assertEqual(cities[0]["state_name"], "Kerala")

        # Missing query & state_id still returns 400
        self.assertEqual(self.client.get("/api/locations/districts/").status_code, 400)
        self.assertEqual(self.client.get("/api/locations/cities/").status_code, 400)

    def test_exact_multi_district_travel_and_exclusion_rules(self):
        res = self.client.get(f"/api/artists/?state_id={self.kerala.id}&district_id={self.kasaragod.id}")
        self.assertEqual(res.status_code, 200)
        ids = [a["id"] for a in res.json()["artists"]]

        # Exact and multi-district matches appear
        self.assertIn(self.a_exact.id, ids)
        self.assertIn(self.a_multi.id, ids)

        # Pan-India travel without Kasaragod coverage & legacy empty coverage must NOT match
        self.assertNotIn(self.a_travel_india.id, ids)
        self.assertNotIn(self.a_legacy_state.id, ids)

        # Artist with explicit Ernakulam-only coverage must NOT match Kasaragod
        self.assertNotIn(self.a_ernakulam_only.id, ids)
        # Inactive artist must NOT appear
        self.assertNotIn(self.a_inactive.id, ids)
        # No duplicates
        self.assertEqual(len(ids), len(set(ids)))

    def test_state_filter_no_duplicates_for_multi_district_artist(self):
        res = self.client.get(f"/api/artists/?state_id={self.kerala.id}")
        self.assertEqual(res.status_code, 200)
        ids = [a["id"] for a in res.json()["artists"]]
        self.assertEqual(ids.count(self.a_multi.id), 1)

    def test_invalid_location_ids_rejected(self):
        self.assertEqual(self.client.get("/api/artists/?state_id=abc").status_code, 400)
        self.assertEqual(self.client.get("/api/artists/?district_id=99999").status_code, 400)
        self.assertEqual(
            self.client.get(f"/api/artists/?state_id={self.kerala.id}&district_id={self.bengaluru.id}").status_code,
            400,
        )

    def test_category_and_date_combined_with_location(self):
        target_day = (timezone.now() + datetime.timedelta(days=20)).date()
        # Block a_exact on target_day
        ArtistAvailability.objects.create(
            artist=self.a_exact,
            date=target_day,
            is_available=False,
            reason="Already booked",
        )

        # Filter by DJ category + Bengaluru (a_travel_india's selected service district) -> matches
        res_cat = self.client.get(
            f"/api/artists/?district_id={self.bengaluru.id}&category={self.cat_dj.id}"
        )
        self.assertEqual(res_cat.status_code, 200)
        self.assertEqual([a["id"] for a in res_cat.json()["artists"]], [self.a_travel_india.id])

        # Filter by Singer + Kasaragod + target_day -> a_exact excluded, a_multi included
        res_date = self.client.get(
            f"/api/artists/?district_id={self.kasaragod.id}&category={self.cat_singer.id}&event_date={target_day.isoformat()}"
        )
        self.assertEqual(res_date.status_code, 200)
        date_ids = [a["id"] for a in res_date.json()["artists"]]
        self.assertNotIn(self.a_exact.id, date_ids)
        self.assertIn(self.a_multi.id, date_ids)

    def test_empty_search_results(self):
        empty_dist = District.objects.create(state=self.karnataka, name="Udupi")
        res = self.client.get(
            f"/api/artists/?state_id={self.karnataka.id}&district_id={empty_dist.id}&category={self.cat_singer.id}"
        )
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.json()["artists"], [])
