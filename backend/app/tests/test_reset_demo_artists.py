import os
import tempfile
from decimal import Decimal
from io import StringIO
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase, override_settings

from app.management.commands.reset_demo_artists import TARGET_ARTIST_USERNAMES
from app.management.commands.seed_demo_accounts import DEMO_ARTISTS, EXPECTED_CATEGORIES
from app.models import (
    ArtistAvailability,
    ArtistProfile,
    ArtistServiceDistrict,
    Booking,
    Category,
    City,
    Country,
    CustomerProfile,
    District,
    Notification,
    Portfolio,
    State,
)

User = get_user_model()


@override_settings(DEBUG=True)
class ResetDemoArtistsCommandTests(TestCase):
    def setUp(self):
        self.temp_root = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp_root.cleanup)
        self.media_dir = os.path.join(self.temp_root.name, "media")
        self.backup_dir = os.path.join(self.temp_root.name, "backups")
        os.makedirs(self.media_dir, exist_ok=True)

        self.admin = User.objects.create_superuser(
            username="admin_keep",
            email="admin@example.com",
            password="AdminPassword123!",
        )

        for cat_id, cat_name in EXPECTED_CATEGORIES.items():
            Category.objects.update_or_create(id=cat_id, defaults={"name": cat_name})

        self.india, _ = Country.objects.get_or_create(name="India", code="IN")
        self.kerala, _ = State.objects.get_or_create(country=self.india, name="Kerala", code="KL")

        district_cities = {
            "Kasaragod": ["Kanhangad"],
            "Kannur": ["Kannur", "Thalassery"],
            "Kozhikode": ["Kozhikode"],
            "Wayanad": ["Kalpetta"],
            "Malappuram": ["Manjeri"],
            "Thrissur": ["Thrissur", "Guruvayur"],
            "Ernakulam": ["Kochi", "Edappally", "Kakkanad"],
            "Kottayam": ["Kottayam", "Pala"],
            "Thiruvananthapuram": ["Thiruvananthapuram", "Varkala"],
        }
        for d_name, c_list in district_cities.items():
            d_obj, _ = District.objects.get_or_create(state=self.kerala, name=d_name)
            for c_name in c_list:
                City.objects.get_or_create(district=d_obj, state=self.kerala, name=c_name)

        # Create 5 customers (seed_demo_accounts v2 preserves existing customers instead of creating them)
        for i in range(1, 6):
            cu = User.objects.create_user(
                username=f"demo_cust_{i}",
                email=f"cust{i}@demo.talenthire.in",
                password="CustPassword123!",
                first_name=f"Cust{i}",
                last_name="Demo",
            )
            CustomerProfile.objects.create(
                user=cu,
                phone=f"+91 00000 0020{i}",
                location="Kochi, Kerala",
            )

        # Load full India location master data required by seed_demo_accounts (isolated to test DB)
        call_command("seed_indian_locations", stdout=StringIO())

        with patch.dict(os.environ, {"TALENTHIRE_DEMO_PASSWORD": "TestSeedDemo!2026"}):
            call_command("seed_demo_accounts", "--confirm", stdout=StringIO())

        # Add dependent records & media to first target artist
        self.target_artist = ArtistProfile.objects.get(user__username=TARGET_ARTIST_USERNAMES[0])
        self.customer = CustomerProfile.objects.first().user
        with override_settings(MEDIA_ROOT=self.media_dir):
            self.target_artist.profile_image = SimpleUploadedFile(
                "target_avatar.jpg", b"avatar", content_type="image/jpeg"
            )
            self.target_artist.save()
            self.portfolio = Portfolio.objects.create(
                artist=self.target_artist,
                title="Target Photo",
                item_type=Portfolio.ItemType.PHOTO,
                media_file=SimpleUploadedFile("target_stage.jpg", b"stage", content_type="image/jpeg"),
            )

        ArtistAvailability.objects.create(
            artist=self.target_artist,
            date="2027-01-15",
            is_available=False,
            reason="Blocked",
        )
        Notification.objects.create(user=self.target_artist.user, title="Demo", message="Artist notif")
        Notification.objects.create(user=self.customer, title="Cust", message="Customer notif kept")

    def test_refuses_production_and_missing_flags(self):
        with self.assertRaises(CommandError):
            call_command("reset_demo_artists")
        with override_settings(DEBUG=False):
            with self.assertRaises(CommandError):
                call_command("reset_demo_artists", "--dry-run")

    def test_dry_run_identifies_all_18_artists_and_preserves_everything(self):
        out = StringIO()
        with override_settings(MEDIA_ROOT=self.media_dir):
            call_command("reset_demo_artists", "--dry-run", stdout=out)
        output = out.getvalue()

        self.assertIn("Target Demo Artist Accounts (18/18)", output)
        self.assertIn("CustomerProfiles: 5", output)
        self.assertIn("DRY RUN COMPLETE", output)
        self.assertEqual(ArtistProfile.objects.count(), 18)
        self.assertEqual(CustomerProfile.objects.count(), 5)

    def test_confirm_deletes_only_18_artists_and_preserves_customers_admin_and_masters(self):
        avatar_name = self.target_artist.profile_image.name
        storage = self.target_artist.profile_image.storage

        out = StringIO()
        with override_settings(MEDIA_ROOT=self.media_dir):
            call_command(
                "reset_demo_artists",
                "--confirm",
                f"--backup-dir={self.backup_dir}",
                stdout=out,
            )
        output = out.getvalue()

        self.assertIn("Cleanup Executed Successfully", output)
        self.assertEqual(ArtistProfile.objects.count(), 0)
        self.assertEqual(User.objects.filter(username__in=TARGET_ARTIST_USERNAMES).count(), 0)
        self.assertEqual(ArtistServiceDistrict.objects.count(), 0)
        self.assertEqual(Portfolio.objects.count(), 0)
        self.assertEqual(ArtistAvailability.objects.count(), 0)
        self.assertEqual(Booking.objects.count(), 0)

        # 5 customers + customer notification preserved
        self.assertEqual(CustomerProfile.objects.count(), 5)
        self.assertEqual(Notification.objects.filter(user=self.customer).count(), 1)

        # Admin & master data preserved
        self.assertEqual(User.objects.filter(is_superuser=True).count(), 1)
        self.assertTrue(Category.objects.filter(id=12, name="Folk Singer").exists())
        self.assertTrue(District.objects.filter(name="Ernakulam").exists())

        # Exclusive media removed, backup created
        self.assertFalse(storage.exists(avatar_name))
        self.assertTrue(any(fn.endswith(".json") for fn in os.listdir(self.backup_dir)))

    def test_target_usernames_match_v2_seeder_and_preserve_unrelated_artist(self):
        seeded_usernames = [a["username"] for a in DEMO_ARTISTS]
        self.assertEqual(len(TARGET_ARTIST_USERNAMES), 18)
        self.assertEqual(set(TARGET_ARTIST_USERNAMES), set(seeded_usernames))

        unrelated_user = User.objects.create_user(
            username="real_artist_keep",
            email="real_artist@example.com",
            password="RealPassword123!",
        )
        unrelated_artist = ArtistProfile.objects.create(
            user=unrelated_user,
            category=Category.objects.get(id=1),
            stage_name="Real Performer",
            location="Kochi",
            starting_price=Decimal("15000.00"),
            is_verified=True,
            is_active=True,
        )

        out = StringIO()
        with override_settings(MEDIA_ROOT=self.media_dir):
            call_command(
                "reset_demo_artists",
                "--confirm",
                f"--backup-dir={self.backup_dir}",
                stdout=out,
            )

        self.assertEqual(User.objects.filter(username__in=TARGET_ARTIST_USERNAMES).count(), 0)
        self.assertTrue(User.objects.filter(id=unrelated_user.id).exists())
        self.assertTrue(ArtistProfile.objects.filter(id=unrelated_artist.id).exists())
        self.assertEqual(ArtistProfile.objects.count(), 1)
