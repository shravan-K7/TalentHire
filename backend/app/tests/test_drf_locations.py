from django.test import TestCase
from rest_framework.test import APIClient

from app.models import City, Country, District, State


class DRFLocationLookupAPITests(TestCase):
    def setUp(self):
        self.client = APIClient()

        self.drf_states_url = "/api/drf/locations/states/"
        self.drf_districts_url = "/api/drf/locations/districts/"
        self.drf_cities_url = "/api/drf/locations/cities/"

        self.legacy_states_url = "/api/locations/states/"
        self.legacy_districts_url = "/api/locations/districts/"
        self.legacy_cities_url = "/api/locations/cities/"

        self.country_in, _ = Country.objects.get_or_create(
            code="IN", defaults={"name": "India"}
        )
        self.country_us, _ = Country.objects.get_or_create(
            code="US", defaults={"name": "United States"}
        )

        self.state_kerala, _ = State.objects.get_or_create(
            country=self.country_in,
            name="Kerala",
            defaults={"code": "KL", "is_union_territory": False},
        )
        self.state_tn, _ = State.objects.get_or_create(
            country=self.country_in,
            name="Tamil Nadu",
            defaults={"code": "TN", "is_union_territory": False},
        )
        self.state_us, _ = State.objects.get_or_create(
            country=self.country_us,
            name="California",
            defaults={"code": "CA", "is_union_territory": False},
        )

        self.dist_ernakulam, _ = District.objects.get_or_create(
            state=self.state_kerala, name="Ernakulam"
        )
        self.dist_thrissur, _ = District.objects.get_or_create(
            state=self.state_kerala, name="Thrissur"
        )
        self.dist_chennai, _ = District.objects.get_or_create(
            state=self.state_tn, name="Chennai"
        )
        self.dist_us, _ = District.objects.get_or_create(
            state=self.state_us, name="TestSearchCounty"
        )

        self.city_kochi, _ = City.objects.get_or_create(
            district=self.dist_ernakulam, state=self.state_kerala, name="Kochi"
        )
        self.city_aluva, _ = City.objects.get_or_create(
            district=self.dist_ernakulam, state=self.state_kerala, name="Aluva"
        )
        self.city_guruvayur, _ = City.objects.get_or_create(
            district=self.dist_thrissur, state=self.state_kerala, name="Guruvayur"
        )
        self.city_adyar, _ = City.objects.get_or_create(
            district=self.dist_chennai, state=self.state_tn, name="Adyar"
        )
        self.city_us, _ = City.objects.get_or_create(
            district=self.dist_us, state=self.state_us, name="TestSearchCity"
        )

        # Seed 20 Indian districts and 20 Indian cities matching unique tokens for limit tests
        for i in range(20):
            District.objects.get_or_create(
                state=self.state_kerala, name=f"DRFLimitDist {i:02d}"
            )
            City.objects.get_or_create(
                district=self.dist_ernakulam,
                state=self.state_kerala,
                name=f"DRFLimitCity {i:02d}",
            )

    def test_states_listing_and_default_country(self):
        response = self.client.get(self.drf_states_url)
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(set(data.keys()), {"states"})

        expected_names = list(
            State.objects.filter(country__code__iexact="IN")
            .order_by("name")
            .values_list("name", flat=True)
        )
        actual_names = [s["name"] for s in data["states"]]
        self.assertEqual(actual_names, expected_names)
        self.assertIn("Kerala", actual_names)
        self.assertNotIn("California", actual_names)

        for state in data["states"]:
            self.assertEqual(
                set(state.keys()), {"id", "name", "code", "is_union_territory"}
            )

    def test_states_country_filtering(self):
        response = self.client.get(self.drf_states_url, {"country": "us"})
        self.assertEqual(response.status_code, 200)
        names = [s["name"] for s in response.json()["states"]]
        self.assertEqual(names, ["California"])

    def test_districts_filter_by_state_and_alias(self):
        r1 = self.client.get(self.drf_districts_url, {"state_id": self.state_tn.id})
        r2 = self.client.get(self.drf_districts_url, {"state": self.state_tn.id})
        self.assertEqual(r1.status_code, 200)
        self.assertEqual(r1.json(), r2.json())

        districts = r1.json()["districts"]
        self.assertTrue(any(d["name"] == "Chennai" for d in districts))
        for d in districts:
            self.assertEqual(set(d.keys()), {"id", "name", "state_id", "state_name"})
            self.assertEqual(d["state_id"], self.state_tn.id)
            self.assertEqual(d["state_name"], "Tamil Nadu")

    def test_districts_search_and_india_only(self):
        r_search = self.client.get(self.drf_districts_url, {"q": "Ernakulam"})
        self.assertEqual(r_search.status_code, 200)
        names = [d["name"] for d in r_search.json()["districts"]]
        self.assertIn("Ernakulam", names)

        # US district must be excluded from search and state_id filtering
        r_us_search = self.client.get(self.drf_districts_url, {"q": "TestSearchCounty"})
        self.assertEqual(r_us_search.status_code, 200)
        self.assertEqual(r_us_search.json()["districts"], [])

        r_us_state = self.client.get(
            self.drf_districts_url, {"state_id": self.state_us.id}
        )
        self.assertEqual(r_us_state.status_code, 200)
        self.assertEqual(r_us_state.json()["districts"], [])

    def test_districts_search_limit_15(self):
        response = self.client.get(self.drf_districts_url, {"q": "DRFLimitDist"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.json()["districts"]), 15)

    def test_districts_missing_and_invalid_params(self):
        r_missing = self.client.get(self.drf_districts_url)
        self.assertEqual(r_missing.status_code, 400)
        self.assertEqual(
            r_missing.json(),
            {"error": "Valid state_id query parameter is required.", "districts": []},
        )

        r_invalid = self.client.get(self.drf_districts_url, {"state_id": "abc"})
        self.assertEqual(r_invalid.status_code, 400)
        self.assertEqual(
            r_invalid.json(),
            {"error": "Valid state_id query parameter is required.", "districts": []},
        )

    def test_cities_filter_by_district_and_alias(self):
        r1 = self.client.get(
            self.drf_cities_url, {"district_id": self.dist_ernakulam.id}
        )
        r2 = self.client.get(self.drf_cities_url, {"district": self.dist_ernakulam.id})
        self.assertEqual(r1.status_code, 200)
        self.assertEqual(r1.json(), r2.json())

        cities = r1.json()["cities"]
        names = [c["name"] for c in cities]
        self.assertIn("Kochi", names)
        self.assertIn("Aluva", names)
        self.assertNotIn("Guruvayur", names)

        for c in cities:
            self.assertEqual(
                set(c.keys()),
                {"id", "name", "district_id", "district_name", "state_id", "state_name"},
            )
            self.assertEqual(c["district_id"], self.dist_ernakulam.id)
            self.assertEqual(c["district_name"], "Ernakulam")
            self.assertEqual(c["state_id"], self.state_kerala.id)
            self.assertEqual(c["state_name"], "Kerala")

    def test_cities_filter_by_state_and_alias(self):
        r1 = self.client.get(self.drf_cities_url, {"state_id": self.state_kerala.id})
        r2 = self.client.get(self.drf_cities_url, {"state": self.state_kerala.id})
        self.assertEqual(r1.status_code, 200)
        self.assertEqual(r1.json(), r2.json())

        names = [c["name"] for c in r1.json()["cities"]]
        self.assertIn("Kochi", names)
        self.assertIn("Guruvayur", names)
        self.assertNotIn("Adyar", names)

    def test_cities_search_and_limit_15(self):
        r_search = self.client.get(self.drf_cities_url, {"q": "Kochi"})
        self.assertEqual(r_search.status_code, 200)
        names = [c["name"] for c in r_search.json()["cities"]]
        self.assertIn("Kochi", names)

        # US city excluded when searching globally by q
        r_us = self.client.get(self.drf_cities_url, {"q": "TestSearchCity"})
        self.assertEqual(r_us.status_code, 200)
        self.assertEqual(r_us.json()["cities"], [])

        # Limit 15 when searching globally by q
        r_limit = self.client.get(self.drf_cities_url, {"q": "DRFLimitCity"})
        self.assertEqual(r_limit.status_code, 200)
        self.assertEqual(len(r_limit.json()["cities"]), 15)

        # Not limited to 15 when scoped by district_id
        r_scoped = self.client.get(
            self.drf_cities_url,
            {"district_id": self.dist_ernakulam.id, "q": "DRFLimitCity"},
        )
        self.assertEqual(r_scoped.status_code, 200)
        self.assertEqual(len(r_scoped.json()["cities"]), 20)

    def test_cities_missing_and_invalid_params(self):
        r_missing = self.client.get(self.drf_cities_url)
        self.assertEqual(r_missing.status_code, 400)
        self.assertEqual(
            r_missing.json(),
            {
                "error": "district_id or state_id query parameter is required.",
                "cities": [],
            },
        )

        r_bad_dist = self.client.get(self.drf_cities_url, {"district_id": "xyz"})
        self.assertEqual(r_bad_dist.status_code, 400)
        self.assertEqual(
            r_bad_dist.json(),
            {"error": "Valid district_id query parameter is required.", "cities": []},
        )

        r_bad_state = self.client.get(self.drf_cities_url, {"state_id": "xyz"})
        self.assertEqual(r_bad_state.status_code, 400)
        self.assertEqual(
            r_bad_state.json(),
            {"error": "Valid state_id query parameter is required.", "cities": []},
        )

    def test_unsupported_http_methods_return_405(self):
        for url in (self.drf_states_url, self.drf_districts_url, self.drf_cities_url):
            for method in ("post", "put", "patch", "delete"):
                response = getattr(self.client, method)(url, {})
                self.assertEqual(
                    response.status_code,
                    405,
                    f"Expected 405 for {method.upper()} {url}, got {response.status_code}",
                )

    def test_legacy_location_endpoints_remain_functional_and_match(self):
        self.assertEqual(
            self.client.get(self.drf_states_url).json(),
            self.client.get(self.legacy_states_url).json(),
        )
        self.assertEqual(
            self.client.get(
                self.drf_districts_url, {"state_id": self.state_kerala.id}
            ).json(),
            self.client.get(
                self.legacy_districts_url, {"state_id": self.state_kerala.id}
            ).json(),
        )
        self.assertEqual(
            self.client.get(
                self.drf_cities_url, {"district_id": self.dist_ernakulam.id}
            ).json(),
            self.client.get(
                self.legacy_cities_url, {"district_id": self.dist_ernakulam.id}
            ).json(),
        )
