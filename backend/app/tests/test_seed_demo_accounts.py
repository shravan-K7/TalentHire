import os
from io import StringIO
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase, override_settings

from app.management.commands.seed_demo_accounts import REQUIRED_CATEGORY_NAMES
from app.models import (
    ArtistProfile,
    ArtistServiceDistrict,
    Booking,
    Category,
    City,
    Country,
    CustomerProfile,
    District,
    Payment,
    Portfolio,
    Refund,
    State,
)

User = get_user_model()


@override_settings(DEBUG=True)
class SeedDemoAccountsCommandTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_superuser(
            username="admin_preserve",
            email="admin@example.com",
            password="AdminPassword123!",
        )

        # Create 5 existing customers that must remain untouched
        self.customers = []
        for i in range(1, 6):
            cu = User.objects.create_user(
                username=f"demo_cust_{i}",
                email=f"cust{i}@demo.talenthire.in",
                password="CustPassword123!",
                first_name=f"Cust{i}",
                last_name="Demo",
            )
            cp = CustomerProfile.objects.create(
                user=cu,
                phone=f"+91 00000 0020{i}",
                location="Kochi, Kerala",
            )
            self.customers.append(cp)

        for cname in REQUIRED_CATEGORY_NAMES:
            Category.objects.get_or_create(name=cname)

        self.india, _ = Country.objects.get_or_create(name="India", code="IN")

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

    def test_dry_run_does_not_write_records(self):
        out = StringIO()
        call_command("seed_demo_accounts", "--dry-run", stdout=out)
        output = out.getvalue()
        self.assertIn("Proposed Demo Artists (18)", output)
        self.assertIn("DRY RUN COMPLETE", output)
        self.assertEqual(ArtistProfile.objects.count(), 0)
        self.assertEqual(ArtistServiceDistrict.objects.count(), 0)
        self.assertEqual(CustomerProfile.objects.count(), 5)

    def test_missing_master_location_causes_safe_failure(self):
        City.objects.filter(name="Itanagar").delete()
        with self.assertRaises(CommandError):
            call_command("seed_demo_accounts", "--dry-run")
        self.assertEqual(ArtistProfile.objects.count(), 0)

    def test_confirm_seeds_18_artists_distributions_coverage_and_preserves_customers(self):
        test_pw = "TestSeedV2!2026"
        out = StringIO()
        with patch.dict(os.environ, {"TALENTHIRE_DEMO_PASSWORD": test_pw}):
            call_command("seed_demo_accounts", "--confirm", stdout=out)

        self.assertIn("created=18, updated=0", out.getvalue())

        # 1. Exact counts & zero transactional records
        self.assertEqual(ArtistProfile.objects.count(), 18)
        self.assertEqual(CustomerProfile.objects.count(), 5)
        self.assertEqual(Booking.objects.count(), 0)
        self.assertEqual(Payment.objects.count(), 0)
        self.assertEqual(Refund.objects.count(), 0)
        self.assertEqual(Portfolio.objects.count(), 0)

        # 2. Base-state distribution
        expected_states = {
            "Kerala": 5,
            "Karnataka": 2,
            "Tamil Nadu": 2,
            "Maharashtra": 2,
            "Madhya Pradesh": 2,
            "Assam": 1,
            "Meghalaya": 1,
            "Delhi": 2,
            "Arunachal Pradesh": 1,
        }
        for s_name, cnt in expected_states.items():
            self.assertEqual(ArtistProfile.objects.filter(state__name=s_name).count(), cnt)

        # 3. Category & gender distribution
        expected_cats = {
            "Live DJs & Producers": (2, {"male": 1, "female": 1}),
            "Singers & Vocalists": (3, {"female": 1, "male": 2}),
            "Dance Groups": (2, {"other": 2}),
            "Orchestra Groups": (2, {"other": 2}),
            "Magician": (1, {"male": 1}),
            "Live Bands & Ensembles": (2, {"other": 2}),
            "Anchors & Emcees": (3, {"female": 2, "male": 1}),
            "Instrumentalist": (2, {"male": 1, "female": 1}),
            "Folk Singer": (1, {"male": 1}),
        }
        for cname, (total, genders) in expected_cats.items():
            qs = ArtistProfile.objects.filter(category__name=cname)
            self.assertEqual(qs.count(), total)
            for g, gcnt in genders.items():
                self.assertEqual(qs.filter(gender=g).count(), gcnt)

        # 4. Existing 5 customers untouched
        for i, cp in enumerate(self.customers, start=1):
            cp.refresh_from_db()
            self.assertEqual(cp.user.username, f"demo_cust_{i}")
            self.assertEqual(cp.location, "Kochi, Kerala")

        # 5 & 6. Multi-state full + partial coverage (Artist A & Artist B)
        kaayal = ArtistProfile.objects.get(user__username="demo_v2_band_kaayal")
        self.assertEqual(kaayal.district.name, "Kannur")
        self.assertEqual(
            ArtistServiceDistrict.objects.filter(artist=kaayal, district__state__name="Kerala").count(),
            District.objects.filter(state__name="Kerala").count(),
        )
        self.assertEqual(
            set(
                ArtistServiceDistrict.objects.filter(
                    artist=kaayal, district__state__name="Karnataka"
                ).values_list("district__name", flat=True)
            ),
            {"Dakshina Kannada", "Udupi", "Kodagu", "Mysuru"},
        )

        neha = ArtistProfile.objects.get(user__username="demo_v2_anchor_neha")
        self.assertEqual(neha.district.name, "East Khasi Hills")
        self.assertEqual(
            ArtistServiceDistrict.objects.filter(artist=neha, district__state__name="Meghalaya").count(),
            District.objects.filter(state__name="Meghalaya").count(),
        )
        self.assertEqual(
            ArtistServiceDistrict.objects.filter(artist=neha, district__state__name="Assam").count(),
            3,
        )
        self.assertEqual(
            ArtistServiceDistrict.objects.filter(
                artist=neha, district__state__name="Arunachal Pradesh"
            ).count(),
            2,
        )

        # 7. Every artist's base district included, travel_availability='city', password hashed
        for ap in ArtistProfile.objects.select_related("user", "district"):
            self.assertTrue(ArtistServiceDistrict.objects.filter(artist=ap, district=ap.district).exists())
            self.assertEqual(ap.travel_availability, "city")
            self.assertTrue(ap.user.check_password(test_pw))

        # 8. Idempotent rerun creates no duplicates
        out2 = StringIO()
        with patch.dict(os.environ, {"TALENTHIRE_DEMO_PASSWORD": test_pw}):
            call_command("seed_demo_accounts", "--confirm", stdout=out2)
        self.assertIn("created=0, updated=18", out2.getvalue())
        self.assertEqual(ArtistProfile.objects.count(), 18)
        self.assertEqual(User.objects.filter(is_superuser=True).count(), 1)
