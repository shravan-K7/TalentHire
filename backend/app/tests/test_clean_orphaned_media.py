import os
import tempfile
from decimal import Decimal
from io import StringIO

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase, override_settings

from app.management.commands.clean_orphaned_media import _is_within_media_root
from app.models import ArtistProfile, Category, Portfolio

User = get_user_model()


class CleanOrphanedMediaCommandTests(TestCase):
    def setUp(self):
        self.temp_root = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp_root.cleanup)

        self.media_dir = os.path.join(self.temp_root.name, "media")
        os.makedirs(self.media_dir, exist_ok=True)

        self.outside_dir = os.path.join(self.temp_root.name, "outside")
        os.makedirs(self.outside_dir, exist_ok=True)
        self.outside_file = os.path.join(self.outside_dir, "secret.txt")
        with open(self.outside_file, "wb") as f:
            f.write(b"do-not-delete")

        self.user1 = User.objects.create_user(username="media_u1", password="Password123!")
        self.user2 = User.objects.create_user(username="media_u2", password="Password123!")
        self.category, _ = Category.objects.get_or_create(name="Singers & Vocalists")
        self.artist1 = ArtistProfile.objects.create(
            user=self.user1,
            stage_name="Artist One",
            category=self.category,
            location="Kochi",
            starting_price=Decimal("5000.00"),
        )
        self.artist2 = ArtistProfile.objects.create(
            user=self.user2,
            stage_name="Artist Two",
            category=self.category,
            location="Kochi",
            starting_price=Decimal("6000.00"),
        )

        # Referenced file (shared by two Portfolio rows)
        with override_settings(MEDIA_ROOT=self.media_dir):
            self.p1 = Portfolio.objects.create(
                artist=self.artist1,
                title="Shared Stage Photo 1",
                item_type=Portfolio.ItemType.PHOTO,
                media_file=SimpleUploadedFile("shared_stage.jpg", b"shared-image-bytes", content_type="image/jpeg"),
            )
        self.shared_rel = self.p1.media_file.name
        # Second record referencing the exact same relative path
        self.p2 = Portfolio.objects.create(
            artist=self.artist2,
            title="Shared Stage Photo 2",
            item_type=Portfolio.ItemType.PHOTO,
            media_file=self.shared_rel,
        )

        # Orphaned file inside MEDIA_ROOT
        self.orphan_rel = os.path.join("artists", "portfolio", "orphan_video.mp4")
        self.orphan_abs = os.path.join(self.media_dir, self.orphan_rel)
        os.makedirs(os.path.dirname(self.orphan_abs), exist_ok=True)
        with open(self.orphan_abs, "wb") as f:
            f.write(b"x" * 2048)

        # Protected folder & protected filename inside MEDIA_ROOT
        self.protected_static = os.path.join(self.media_dir, "static", "logo.png")
        os.makedirs(os.path.dirname(self.protected_static), exist_ok=True)
        with open(self.protected_static, "wb") as f:
            f.write(b"static-asset")

        self.gitkeep = os.path.join(self.media_dir, ".gitkeep")
        with open(self.gitkeep, "wb") as f:
            f.write(b"")

    def test_requires_dry_run_or_confirm(self):
        with override_settings(MEDIA_ROOT=self.media_dir):
            with self.assertRaises(CommandError):
                call_command("clean_orphaned_media")
            with self.assertRaises(CommandError):
                call_command("clean_orphaned_media", "--dry-run", "--confirm")

    def test_dry_run_does_not_mutate_files_or_db(self):
        out = StringIO()
        with override_settings(MEDIA_ROOT=self.media_dir):
            call_command("clean_orphaned_media", "--dry-run", stdout=out)
        output = out.getvalue()

        self.assertIn("DRY RUN COMPLETE", output)
        self.assertIn("orphan_video.mp4", output)
        self.assertTrue(os.path.exists(self.orphan_abs))
        self.assertTrue(os.path.exists(os.path.join(self.media_dir, self.shared_rel)))
        self.assertTrue(os.path.exists(self.protected_static))
        self.assertTrue(os.path.exists(self.gitkeep))
        self.assertTrue(os.path.exists(self.outside_file))
        self.assertEqual(Portfolio.objects.count(), 2)

    def test_confirm_deletes_only_orphaned_files_and_preserves_shared_and_protected(self):
        # Delete one of the two sharing records; file is STILL referenced by p2!
        self.p1.delete()

        out = StringIO()
        with override_settings(MEDIA_ROOT=self.media_dir):
            call_command("clean_orphaned_media", "--confirm", stdout=out)
        output = out.getvalue()

        self.assertIn("CLEANUP COMPLETE: Deleted 1 orphaned file(s)", output)
        self.assertFalse(os.path.exists(self.orphan_abs))
        # Shared file still preserved because p2 references it
        self.assertTrue(os.path.exists(os.path.join(self.media_dir, self.shared_rel)))
        # Protected and outside files preserved
        self.assertTrue(os.path.exists(self.protected_static))
        self.assertTrue(os.path.exists(self.gitkeep))
        self.assertTrue(os.path.exists(self.outside_file))
        # DB untouched
        self.assertEqual(Portfolio.objects.count(), 1)

    def test_path_traversal_protection(self):
        media_real = os.path.realpath(self.media_dir)
        traversal_target = os.path.realpath(os.path.join(media_real, "..", "outside", "secret.txt"))
        self.assertFalse(_is_within_media_root(media_real, traversal_target))
        self.assertFalse(_is_within_media_root(media_real, media_real))
        self.assertTrue(_is_within_media_root(media_real, os.path.realpath(self.orphan_abs)))
