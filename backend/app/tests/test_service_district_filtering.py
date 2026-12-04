import json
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


class ServiceDistrictAuthoritativeSearchTests(TestCase):
    def setUp(self):
        self.client = Client()
        self.india, _ = Country.objects.get_or_create(name="India", code="IN")
        self.kerala, _ = State.objects.get_or_create(country=self.india, name="Kerala", code="KL")
        self.karnataka, _ = State.objects.get_or_create(country=self.india, name="Karnataka", code="KA")
        self.maharashtra, _ = State.objects.get_or_create(
            country=self.india, name="Maharashtra", code="MH"
        )

        self.kannur, _ = District.objects.get_or_create(state=self.kerala, name="Kannur")
        self.dakshina_kannada, _ = District.objects.get_or_create(
            state=self.karnataka, name="Dakshina Kannada"
        )
        self.mysuru, _ = District.objects.get_or_create(state=self.karnataka, name="Mysuru")
        self.mumbai, _ = District.objects.get_or_create(state=self.maharashtra, name="Mumbai")

        self.category, _ = Category.objects.get_or_create(name="Singers & Vocalists")

    def _create_artist(self, username, travel="city", district=None, state=None, location="Kannur, Kerala"):
        u = User.objects.create_user(username=username, password="Password123!")
        return ArtistProfile.objects.create(
            user=u,
            stage_name=f"Stage {username}",
            category=self.category,
            state=state or self.kerala,
            district=district,
            location=location,
            starting_price=Decimal("10000.00"),
            travel_availability=travel,
            is_active=True,
            is_verified=True,
        )

    def test_a_india_travel_preference_does_not_bypass_service_districts(self):
        artist = self._create_artist("art_india", travel="INDIA", district=self.kannur)
        ArtistServiceDistrict.objects.create(artist=artist, district=self.kannur)

        res = self.client.get(f"/api/artists/?district_id={self.mumbai.id}")
        self.assertEqual(res.status_code, 200)
        self.assertNotIn(artist.id, [a["id"] for a in res.json()["artists"]])

    def test_b_international_travel_preference_does_not_bypass_service_districts(self):
        artist = self._create_artist("art_intl", travel="international", district=self.kannur)
        ArtistServiceDistrict.objects.create(artist=artist, district=self.kannur)

        res = self.client.get(f"/api/artists/?district_id={self.mumbai.id}")
        self.assertEqual(res.status_code, 200)
        self.assertNotIn(artist.id, [a["id"] for a in res.json()["artists"]])

    def test_c_explicit_multi_state_coverage(self):
        artist = self._create_artist("art_multi_state", travel="INDIA", district=self.kannur)
        ArtistServiceDistrict.objects.create(artist=artist, district=self.kannur)
        ArtistServiceDistrict.objects.create(artist=artist, district=self.dakshina_kannada)

        res_kl = self.client.get(f"/api/artists/?district_id={self.kannur.id}")
        self.assertEqual(res_kl.status_code, 200)
        self.assertIn(artist.id, [a["id"] for a in res_kl.json()["artists"]])

        res_ka = self.client.get(f"/api/artists/?district_id={self.dakshina_kannada.id}")
        self.assertEqual(res_ka.status_code, 200)
        self.assertIn(artist.id, [a["id"] for a in res_ka.json()["artists"]])

        # Unselected district in Karnataka must NOT return artist
        res_mys = self.client.get(f"/api/artists/?district_id={self.mysuru.id}")
        self.assertEqual(res_mys.status_code, 200)
        self.assertNotIn(artist.id, [a["id"] for a in res_mys.json()["artists"]])

    def test_d_base_district_auto_included_on_profile_save_and_searchable(self):
        u = User.objects.create_user(username="art_base_auto", password="Password123!")
        self.client.force_login(u)
        res_save = self.client.post(
            "/api/auth/artist/profile/",
            data=json.dumps({
                "stage_name": "Base Auto Artist",
                "category": self.category.id,
                "gender": "male",
                "bio": "Multi-state performer.",
                "starting_price": "12000",
                "state": self.kerala.id,
                "district": self.kannur.id,
                "service_districts": [self.dakshina_kannada.id],
            }),
            content_type="application/json",
        )
        self.assertIn(res_save.status_code, (200, 201))
        artist = ArtistProfile.objects.get(user=u)
        self.assertTrue(
            ArtistServiceDistrict.objects.filter(artist=artist, district=self.kannur).exists()
        )

        res_search = self.client.get(f"/api/artists/?district_id={self.kannur.id}")
        self.assertEqual(res_search.status_code, 200)
        self.assertIn(artist.id, [a["id"] for a in res_search.json()["artists"]])

    def test_e_empty_service_coverage_not_returned_for_district_or_state_search(self):
        artist = self._create_artist(
            "art_empty_cov",
            travel="STATE",
            district=self.mumbai,
            state=self.maharashtra,
            location="Mumbai, Maharashtra",
        )
        self.assertEqual(ArtistServiceDistrict.objects.filter(artist=artist).count(), 0)

        res_dist = self.client.get(f"/api/artists/?district_id={self.mumbai.id}")
        self.assertEqual(res_dist.status_code, 200)
        self.assertNotIn(artist.id, [a["id"] for a in res_dist.json()["artists"]])

        res_state = self.client.get(f"/api/artists/?state_id={self.maharashtra.id}")
        self.assertEqual(res_state.status_code, 200)
        self.assertNotIn(artist.id, [a["id"] for a in res_state.json()["artists"]])

    def test_f_state_level_search_returns_once_and_excludes_unrelated_state(self):
        artist = self._create_artist("art_state_lvl", travel="INDIA", district=self.kannur)
        ArtistServiceDistrict.objects.create(artist=artist, district=self.kannur)
        ArtistServiceDistrict.objects.create(artist=artist, district=self.dakshina_kannada)
        ArtistServiceDistrict.objects.create(artist=artist, district=self.mysuru)

        res_kl = self.client.get(f"/api/artists/?state_id={self.kerala.id}")
        self.assertEqual(res_kl.status_code, 200)
        self.assertEqual([a["id"] for a in res_kl.json()["artists"]].count(artist.id), 1)

        res_ka = self.client.get(f"/api/artists/?state_id={self.karnataka.id}")
        self.assertEqual(res_ka.status_code, 200)
        self.assertEqual([a["id"] for a in res_ka.json()["artists"]].count(artist.id), 1)

        res_mh = self.client.get(f"/api/artists/?state_id={self.maharashtra.id}")
        self.assertEqual(res_mh.status_code, 200)
        self.assertNotIn(artist.id, [a["id"] for a in res_mh.json()["artists"]])
