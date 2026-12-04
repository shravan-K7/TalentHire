import os
from django.apps import apps
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import models

PROTECTED_DIR_PREFIXES = ("static/", "system/", "defaults/", "config/")
PROTECTED_FILENAMES = {".gitkeep", ".DS_Store", "README.md"}


def _format_bytes(num_bytes: int) -> str:
    if num_bytes < 1024:
        return f"{num_bytes} B"
    if num_bytes < 1024 * 1024:
        return f"{num_bytes / 1024:.2f} KB"
    if num_bytes < 1024 * 1024 * 1024:
        return f"{num_bytes / (1024 * 1024):.2f} MB"
    return f"{num_bytes / (1024 * 1024 * 1024):.2f} GB"


def _is_within_media_root(media_root_real: str, target_real: str) -> bool:
    return target_real.startswith(media_root_real + os.sep)


class Command(BaseCommand):
    help = (
        "Safely identify and remove orphaned files in MEDIA_ROOT that are not "
        "referenced by any FileField/ImageField in the database. Never modifies DB records."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--dry-run",
            action="store_true",
            help="Scan MEDIA_ROOT and print orphaned files and disk space to free without deleting.",
        )
        parser.add_argument(
            "--confirm",
            action="store_true",
            help="Delete verified orphaned files inside MEDIA_ROOT.",
        )

    def _collect_referenced_paths(self, media_root_real: str):
        referenced_norm = set()
        inspected_fields = []

        for model in apps.get_models():
            file_fields = [
                f for f in model._meta.get_fields() if isinstance(f, models.FileField)
            ]
            for field in file_fields:
                inspected_fields.append(f"{model._meta.label}.{field.name}")
                values = (
                    model._default_manager.exclude(**{f"{field.name}__isnull": True})
                    .exclude(**{field.name: ""})
                    .values_list(field.name, flat=True)
                )
                for rel in values:
                    rel_clean = str(rel).strip().lstrip("/\\")
                    if not rel_clean:
                        continue
                    candidate_real = os.path.realpath(
                        os.path.join(media_root_real, rel_clean)
                    )
                    if _is_within_media_root(media_root_real, candidate_real):
                        referenced_norm.add(os.path.normcase(candidate_real))

        return referenced_norm, inspected_fields

    def _scan_media_root(self, media_root_real: str, referenced_norm: set):
        orphaned = []
        referenced_count = 0
        protected_count = 0

        if not os.path.isdir(media_root_real):
            return orphaned, referenced_count, protected_count

        for root, dirs, files in os.walk(media_root_real, followlinks=False):
            # Never descend into symlinks or protected top-level directories
            dirs[:] = [
                d
                for d in dirs
                if not os.path.islink(os.path.join(root, d))
            ]
            for filename in sorted(files):
                raw_path = os.path.join(root, filename)
                if os.path.islink(raw_path):
                    protected_count += 1
                    continue

                real_path = os.path.realpath(raw_path)
                if not _is_within_media_root(media_root_real, real_path):
                    protected_count += 1
                    continue

                rel_path = os.path.relpath(real_path, media_root_real)
                rel_posix = rel_path.replace("\\", "/")

                if filename in PROTECTED_FILENAMES or any(
                    rel_posix.lower().startswith(prefix) for prefix in PROTECTED_DIR_PREFIXES
                ):
                    protected_count += 1
                    continue

                if os.path.normcase(real_path) in referenced_norm:
                    referenced_count += 1
                    continue

                size_bytes = os.path.getsize(real_path)
                orphaned.append((rel_path, real_path, size_bytes))

        return orphaned, referenced_count, protected_count

    def handle(self, *args, **options):
        dry_run = options["dry_run"]
        confirm = options["confirm"]

        if not dry_run and not confirm:
            raise CommandError("Specify --dry-run to preview or --confirm to delete orphaned media.")
        if dry_run and confirm:
            raise CommandError("Use either --dry-run or --confirm, not both.")

        media_root_raw = getattr(settings, "MEDIA_ROOT", "")
        if not media_root_raw:
            raise CommandError("MEDIA_ROOT is not configured.")
        media_root_real = os.path.realpath(str(media_root_raw))

        referenced_norm, inspected_fields = self._collect_referenced_paths(media_root_real)
        orphaned, referenced_count, protected_count = self._scan_media_root(
            media_root_real, referenced_norm
        )

        total_bytes = sum(item[2] for item in orphaned)

        self.stdout.write(self.style.NOTICE(f"MEDIA_ROOT: {media_root_real}"))
        self.stdout.write(f"Inspected FileField/ImageField columns ({len(inspected_fields)}): {', '.join(inspected_fields)}")
        self.stdout.write(f"Referenced files preserved: {referenced_count}")
        self.stdout.write(f"Protected/skipped files: {protected_count}")
        self.stdout.write(f"Orphaned files found: {len(orphaned)} ({_format_bytes(total_bytes)} / {total_bytes} bytes)")

        if orphaned:
            self.stdout.write("\n=== Orphaned Files ===")
            for rel_path, _, size_bytes in orphaned:
                self.stdout.write(f"  - {rel_path} ({_format_bytes(size_bytes)})")

        if dry_run:
            self.stdout.write(
                self.style.WARNING(
                    f"\nDRY RUN COMPLETE: No files were deleted. Space to be freed: {_format_bytes(total_bytes)}."
                )
            )
            return

        deleted_count = 0
        freed_bytes = 0
        for rel_path, real_path, size_bytes in orphaned:
            # Re-verify path containment before deleting
            if not _is_within_media_root(media_root_real, os.path.realpath(real_path)):
                continue
            if os.path.isfile(real_path):
                try:
                    os.remove(real_path)
                    deleted_count += 1
                    freed_bytes += size_bytes
                except OSError as exc:
                    self.stderr.write(f"Failed to delete {rel_path}: {exc}")

        self.stdout.write(
            self.style.SUCCESS(
                f"\nCLEANUP COMPLETE: Deleted {deleted_count} orphaned file(s), freed {_format_bytes(freed_bytes)}."
            )
        )
