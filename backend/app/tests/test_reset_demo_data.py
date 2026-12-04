import datetime
import os
import tempfile
from decimal import Decimal
from io import StringIO

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase, override_settings
from django.utils import timezone

from app.models import (
    ArtistProfile,
    ArtistServiceDistrict,
    Booking,
    Category,
    ChatMessage,
    ChatSession,
    City,
    CollaborationTeam,
    Country,
    CustomerProfile,
    District,
    Notification,
    Payment,
    Portfolio,
    Refund,
    Review,
    State,
)

User = get_user_model()


class ResetDemoDataCommandTests(TestCase):
    def setUp(self):
        self.temp_media = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp_media.cleanup)

        self.admin = User.objects.create_superuser(
            username="admin_keep",
            email="admin@example.com",
            password="AdminPassword123!",
        )
        self.customer = User.objects.create_user(
            username="cust_demo",
            email="cust@example.com",
            password="Password123!",
        )
        self.artist_user = User.objects.create_user(
            username="art_demo",
            email="art@example.com",
            password="Password123!",
        )

        self.india, _ = Country.objects.get_or_create(name="India", code="IN")
        self.kerala, _ = State.objects.get_or_create(country=self.india, name="Kerala", code="KL")
        self.ernakulam, _ = District.objects.get_or_create(state=self.kerala, name="Ernakulam")
        self.kochi, _ = City.objects.get_or_create(
            district=self.ernakulam, state=self.kerala, name="Kochi"
        )
        self.category, _ = Category.objects.get_or_create(name="Singers & Vocalists")

        with override_settings(MEDIA_ROOT=self.temp_media.name):
            self.customer_profile = CustomerProfile.objects.create(
                user=self.customer,
                phone="9999988888",
                location="Kochi, Kerala",
            )
            self.artist = ArtistProfile.objects.create(
                user=self.artist_user,
                stage_name="Demo Singer",
                category=self.category,
                country=self.india,
                state=self.kerala,
                district=self.ernakulam,
                city=self.kochi,
                location="Kochi, Ernakulam, Kerala",
                starting_price=Decimal("10000.00"),
                profile_image=SimpleUploadedFile("avatar.jpg", b"avatar-bytes", content_type="image/jpeg"),
                is_verified=True,
                is_active=True,
            )
            ArtistServiceDistrict.objects.create(artist=self.artist, district=self.ernakulam)
            self.portfolio = Portfolio.objects.create(
                artist=self.artist,
                title="Live Photo",
                item_type=Portfolio.ItemType.PHOTO,
                media_file=SimpleUploadedFile("stage.jpg", b"stage-bytes", content_type="image/jpeg"),
            )
            self.booking = Booking.objects.create(
                customer=self.customer,
                artist=self.artist,
                event_type="Wedding",
                event_date=timezone.now() + datetime.timedelta(days=10),
                event_day=(timezone.now() + datetime.timedelta(days=10)).date(),
                event_location="Kochi",
                performance_duration="2 hours",
                agreed_price=Decimal("10000.00"),
                status=Booking.Status.COMPLETED,
            )
            self.payment = Payment.objects.create(
                booking=self.booking,
                amount=Decimal("10000.00"),
                commission_percentage=Decimal("8.00"),
                commission_amount=Decimal("800.00"),
                artist_amount=Decimal("9200.00"),
                status=Payment.Status.SUCCESS,
                transaction_id="pay_demo_1",
            )
            self.refund = Refund.objects.create(
                payment=self.payment,
                booking=self.booking,
                amount=Decimal("1000.00"),
                status=Refund.Status.PROCESSED,
            )
            Review.objects.create(
                booking=self.booking,
                customer=self.customer,
                artist=self.artist,
                rating=5,
                comment="Great!",
            )
            Notification.objects.create(user=self.customer, title="Hello", message="Demo msg")
            sess = ChatSession.objects.create(user=self.customer, role_context="customer", title="Help")
            ChatMessage.objects.create(session=sess, sender="user", content="Hi")
            CollaborationTeam.objects.create(name="Demo Team", owner=self.artist)

        # Shared/unrelated file inside MEDIA_ROOT that must NOT be deleted
        self.shared_file = os.path.join(self.temp_media.name, "shared_keep.txt")
        with open(self.shared_file, "wb") as f:
            f.write(b"shared")

    @override_settings(DEBUG=False)
    def test_refuses_when_debug_false(self):
        with self.assertRaises(CommandError):
            call_command("reset_demo_data", "--dry-run")

    @override_settings(DEBUG=True)
    def test_refuses_when_production_env_set(self):
        old_env = os.environ.get("DJANGO_ENV")
        os.environ["DJANGO_ENV"] = "production"
        try:
            with self.assertRaises(CommandError):
                call_command("reset_demo_data", "--dry-run")
        finally:
            if old_env is None:
                os.environ.pop("DJANGO_ENV", None)
            else:
                os.environ["DJANGO_ENV"] = old_env

    @override_settings(DEBUG=True)
    def test_requires_flag(self):
        with self.assertRaises(CommandError):
            call_command("reset_demo_data")

    @override_settings(DEBUG=True)
    def test_dry_run_does_not_delete_data(self):
        out = StringIO()
        with override_settings(MEDIA_ROOT=self.temp_media.name):
            call_command("reset_demo_data", "--dry-run", stdout=out)
            self.assertTrue(self.artist.profile_image.storage.exists(self.artist.profile_image.name))
            self.assertTrue(os.path.exists(self.shared_file))
        output = out.getvalue()
        self.assertIn("DRY RUN COMPLETE", output)
        self.assertEqual(ArtistProfile.objects.count(), 1)
        self.assertEqual(CustomerProfile.objects.count(), 1)
        self.assertEqual(Booking.objects.count(), 1)

    @override_settings(DEBUG=True)
    def test_confirm_deletes_demo_data_and_preserves_admin_and_master_data(self):
        out = StringIO()
        avatar_name = self.artist.profile_image.name
        portfolio_name = self.portfolio.media_file.name
        storage = self.artist.profile_image.storage

        with override_settings(MEDIA_ROOT=self.temp_media.name):
            call_command("reset_demo_data", "--confirm", stdout=out)

        self.assertIn("Cleanup Executed Successfully", out.getvalue())
        self.assertEqual(ArtistProfile.objects.count(), 0)
        self.assertEqual(CustomerProfile.objects.count(), 0)
        self.assertEqual(User.objects.filter(is_staff=False, is_superuser=False).count(), 0)
        self.assertEqual(Booking.objects.count(), 0)
        self.assertEqual(Payment.objects.count(), 0)
        self.assertEqual(Refund.objects.count(), 0)
        self.assertEqual(Portfolio.objects.count(), 0)
        self.assertEqual(CollaborationTeam.objects.count(), 0)
        self.assertEqual(ChatSession.objects.count(), 0)

        # Admin & master data preserved
        self.assertEqual(User.objects.filter(is_superuser=True).count(), 1)
        self.assertTrue(Category.objects.filter(name="Singers & Vocalists").exists())
        self.assertTrue(District.objects.filter(name="Ernakulam").exists())

        # Owned media deleted, shared media preserved
        self.assertFalse(storage.exists(avatar_name))
        self.assertFalse(storage.exists(portfolio_name))
        self.assertTrue(os.path.exists(self.shared_file))

        # Admin login still works
        self.client.force_login(self.admin)
        self.assertEqual(self.client.get("/admin/").status_code, 200)
