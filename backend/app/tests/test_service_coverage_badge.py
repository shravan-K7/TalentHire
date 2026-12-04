import os
from decimal import Decimal
from io import StringIO
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import Client, TestCase, override_settings

from app.management.commands.seed_demo_accounts import REQUIRED_CATEGORY_NAMES
from app.models import (
    ArtistProfile,
    ArtistServiceDistrict,
    Category,
    City,
    Country,
    District,
    State,
)

User = get_user_model()


class ServiceCoverageBadgeTests(TestCase):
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

    def _get_artist_label(self, artist_id):
        res = self.client.get("/api/artists/")
        self.assertEqual(res.status_code, 200)
        for item in res.json()["artists"]:
            if item["id"] == artist_id:
                return item["service_coverage_label"]
        self.fail(f"Artist {artist_id} not found in /api/artists/ response")

    def test_one_district_label(self):
        # Create a 2nd district in Kerala so 1 district != All Kerala
        a = self._create_artist("cov_1d")
        ArtistServiceDistrict.objects.create(artist=a, district=self.kl_d1)
        self.assertEqual(self._get_artist_label(a.id), "1 District")

    def test_multiple_districts_in_one_state_label(self):
        # Add 1 more district in Kerala so 2 of 4 is partial
        District.objects.get_or_create(state=self.kerala, name="Thrissur")
        a = self._create_artist("cov_md")
        ArtistServiceDistrict.objects.create(artist=a, district=self.kl_d1)
        ArtistServiceDistrict.objects.create(artist=a, district=self.kl_d2)
        self.assertEqual(self._get_artist_label(a.id), "2 Districts")

    def test_all_districts_in_one_state_label(self):
        a = self._create_artist("cov_all_kl")
        for d in District.objects.filter(state=self.kerala):
            ArtistServiceDistrict.objects.create(artist=a, district=d)
        self.assertEqual(self._get_artist_label(a.id), "All Kerala")

    def test_multiple_states_partial_districts_label(self):
        a = self._create_artist("cov_ms_part")
        ArtistServiceDistrict.objects.create(artist=a, district=self.kl_d1)
        ArtistServiceDistrict.objects.create(artist=a, district=self.kl_d2)
        ArtistServiceDistrict.objects.create(artist=a, district=self.ka_d1)
        self.assertEqual(self._get_artist_label(a.id), "2 States · 3 Districts")

    def test_all_districts_in_multiple_states_label(self):
        a = self._create_artist("cov_ms_all")
        for d in District.objects.filter(state__in=[self.kerala, self.karnataka]):
            ArtistServiceDistrict.objects.create(artist=a, district=d)
        self.assertEqual(self._get_artist_label(a.id), "2 States · All Districts")

    def test_no_service_districts_label(self):
        a = self._create_artist("cov_none")
        self.assertEqual(self._get_artist_label(a.id), "Coverage not specified")

    def test_travel_availability_does_not_affect_coverage_label(self):
        a = self._create_artist("cov_travel_ignored", travel="INDIA")
        ArtistServiceDistrict.objects.create(artist=a, district=self.kl_d1)
        self.assertEqual(self._get_artist_label(a.id), "1 District")

        a.travel_availability = "international"
        a.save(update_fields=["travel_availability"])
        self.assertEqual(self._get_artist_label(a.id), "1 District")

    @override_settings(DEBUG=True)
    def test_18_demo_artists_coverage_labels_and_no_n_plus_1_on_service_districts(self):
        for cname in REQUIRED_CATEGORY_NAMES:
            Category.objects.get_or_create(name=cname)

        state_data = {
            "Kerala": {
                "Ernakulam": ["Kochi", "Edappally"],
                "Thiruvananthapuram": ["Thiruvananthapuram"],
                "Kannur": ["Kannur"],
                "Kasaragod": ["Kanhangad"],
                "Kollam": [],
                "Alappuzha": [],
                "Kottayam": [],
                "Thrissur": [],
                "Palakkad": [],
                "Kozhikode": [],
                "Wayanad": [],
            },
            "Karnataka": {
                "Bengaluru Urban": ["Bengaluru"],
                "Bengaluru Rural": [],
                "Mysuru": ["Mysuru"],
                "Dakshina Kannada": [],
                "Udupi": [],
                "Kodagu": [],
                "Belagavi": [],
            },
            "Tamil Nadu": {
                "Chennai": ["Chennai"],
                "Coimbatore": ["Coimbatore"],
                "Kanniyakumari": [],
                "Madurai": [],
                "Erode": [],
            },
            "Maharashtra": {
                "Mumbai Suburban": ["Bandra"],
                "Mumbai City": [],
                "Navi Mumbai / Thane": [],
                "Pune": ["Lonavala"],
                "Nashik": [],
                "Satara": [],
            },
            "Madhya Pradesh": {
                "Indore": ["Indore"],
                "Bhopal": ["Bhopal"],
                "Jabalpur": [],
                "Gwalior": [],
                "Ujjain": [],
            },
            "Assam": {
                "Kamrup Metropolitan": ["Guwahati"],
                "Kamrup": [],
                "Dibrugarh": [],
            },
            "Meghalaya": {
                "East Khasi Hills": ["Shillong"],
                "Ri-Bhoi": [],
            },
            "Delhi": {
                "Central Delhi": ["Connaught Place"],
                "New Delhi": ["New Delhi"],
                "South Delhi": [],
                "South West Delhi": [],
                "West Delhi": [],
            },
            "Arunachal Pradesh": {
                "Itanagar Capital Complex": ["Itanagar"],
                "Papum Pare": [],
                "Tawang": [],
            },
        }
        for s_name, dist_map in state_data.items():
            st, _ = State.objects.get_or_create(country=self.india, name=s_name)
            for d_name, cities in dist_map.items():
                dist, _ = District.objects.get_or_create(state=st, name=d_name)
                for c_name in cities:
                    City.objects.get_or_create(district=dist, state=st, name=c_name)

        with patch.dict(os.environ, {"TALENTHIRE_DEMO_PASSWORD": "TestSeedV2!2026"}):
            call_command("seed_demo_accounts", "--confirm", stdout=StringIO())

        res = self.client.get("/api/artists/")
        self.assertEqual(res.status_code, 200)
        by_name = {a["stage_name"]: a["service_coverage_label"] for a in res.json()["artists"]}

        self.assertEqual(len(by_name), 18)
        self.assertEqual(by_name["Kochi Urban Crew"], "5 Districts")
        self.assertEqual(by_name["Malwa Harmony Orchestra"], "All Madhya Pradesh")
        self.assertEqual(by_name["Vikram The Illusionist"], "All Delhi")
        self.assertEqual(by_name["Kaayal Rock Collective"], "2 States · 15 Districts")
        self.assertEqual(by_name["Neha Lyngdoh"], "3 States · 7 Districts")
