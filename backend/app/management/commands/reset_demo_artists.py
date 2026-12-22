import os
from datetime import datetime
from django.apps import apps
from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandError
from django.db import models, transaction
from django.db.models import Q

from app.models import (
    ArtistAvailability,
    ArtistProfile,
    ArtistServiceDistrict,
    Booking,
    BookingCancellation,
    Category,
    ChatMessage,
    ChatSession,
    City,
    CollaborationPackage,
    CollaborationTeam,
    CollaborationTeamMember,
    CollaborationTeamPortfolio,
    Country,
    CustomerProfile,
    District,
    EmailNotificationLog,
    FavoriteArtist,
    Notification,
    Payment,
    Portfolio,
    Refund,
    ReschedulingRequest,
    Review,
    State,
    SupportMessage,
    SupportTicket,
    TeamBooking,
    TeamBookingArtistPayout,
    TeamBookingCancellation,
    TeamBookingFinancialLedger,
    TeamBookingMemberConfirmation,
)

User = get_user_model()

TARGET_ARTIST_USERNAMES = [
    "demo_v2_dj_arjun",
    "demo_v2_singer_meera",
    "demo_v2_dance_pulse",
    "demo_v2_band_kaayal",
    "demo_v2_folk_raghavan",
    "demo_v2_dj_zara",
    "demo_v2_orch_mysuru",
    "demo_v2_singer_karthik",
    "demo_v2_anchor_aravind",
    "demo_v2_singer_rohan",
    "demo_v2_band_sahyadri",
    "demo_v2_orch_malwa",
    "demo_v2_piano_aditya",
    "demo_v2_dance_brahmaputra",
    "demo_v2_anchor_neha",
    "demo_v2_magic_vikram",
    "demo_v2_anchor_radhika",
    "demo_v2_piano_tashi",
]


def _is_within_media_root(media_root_real: str, target_real: str) -> bool:
    return target_real.startswith(media_root_real + os.sep)


class Command(BaseCommand):
    help = (
        "Safely remove ONLY the 18 targeted demo artist accounts and their exclusively "
        "owned dependent records/media while preserving customers, admins, and master data."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--dry-run",
            action="store_true",
            help="Preview exact target accounts, dependent record counts, and media files without mutating data.",
        )
        parser.add_argument(
            "--confirm",
            action="store_true",
            help="Create a pre-cleanup DB backup and delete the targeted demo artists transactionally.",
        )
        parser.add_argument(
            "--backup-dir",
            type=str,
            default="",
            help="Optional directory for the pre-cleanup JSON backup.",
        )

    def _validate_environment(self):
        env_name = (os.getenv("DJANGO_ENV") or os.getenv("ENVIRONMENT") or "").strip().lower()
        if env_name in ("production", "prod"):
            raise CommandError("Refusing to run reset_demo_artists in a production environment.")
        if not getattr(settings, "DEBUG", False):
            raise CommandError("Refusing to run reset_demo_artists when DEBUG=False.")

        db = settings.DATABASES.get("default", {})
        engine = db.get("ENGINE", "")
        host = (db.get("HOST") or "").strip().lower()
        if "sqlite3" not in engine and host not in ("", "localhost", "127.0.0.1", "::1"):
            raise CommandError(
                f"Refusing to run reset_demo_artists against non-local database host '{host}'."
            )
        return engine, db.get("NAME", ""), host or "local"

    def _build_targets(self):
        target_users = User.objects.filter(
            username__in=TARGET_ARTIST_USERNAMES,
            is_staff=False,
            is_superuser=False,
        ).order_by("id")
        target_user_ids = list(target_users.values_list("id", flat=True))

        target_artists = ArtistProfile.objects.filter(user_id__in=target_user_ids).order_by("id")
        target_artist_ids = list(target_artists.values_list("id", flat=True))

        owned_teams = CollaborationTeam.objects.filter(owner_id__in=target_artist_ids)
        owned_team_ids = list(owned_teams.values_list("id", flat=True))

        bookings = Booking.objects.filter(artist_id__in=target_artist_ids)
        booking_ids = list(bookings.values_list("id", flat=True))

        team_bookings = TeamBooking.objects.filter(team_id__in=owned_team_ids)
        tb_ids = list(team_bookings.values_list("id", flat=True))

        payments = Payment.objects.filter(Q(booking_id__in=booking_ids) | Q(team_booking_id__in=tb_ids))
        payment_ids = list(payments.values_list("id", flat=True))

        refunds = Refund.objects.filter(
            Q(payment_id__in=payment_ids) | Q(booking_id__in=booking_ids) | Q(team_booking_id__in=tb_ids)
        )
        refund_ids = list(refunds.values_list("id", flat=True))

        ordered_targets = [
            (
                "EmailNotificationLog",
                EmailNotificationLog.objects.filter(
                    Q(recipient_user_id__in=target_user_ids)
                    | Q(booking_id__in=booking_ids)
                    | Q(team_booking_id__in=tb_ids)
                    | Q(payment_id__in=payment_ids)
                    | Q(refund_id__in=refund_ids)
                ),
            ),
            (
                "TeamBookingFinancialLedger",
                TeamBookingFinancialLedger.objects.filter(
                    Q(team_booking_id__in=tb_ids)
                    | Q(payment_id__in=payment_ids)
                    | Q(refund_id__in=refund_ids)
                    | Q(artist_id__in=target_artist_ids)
                ),
            ),
            (
                "TeamBookingCancellation",
                TeamBookingCancellation.objects.filter(
                    Q(team_booking_id__in=tb_ids) | Q(requested_by_user_id__in=target_user_ids)
                ),
            ),
            (
                "TeamBookingArtistPayout",
                TeamBookingArtistPayout.objects.filter(
                    Q(team_booking_id__in=tb_ids)
                    | Q(artist_id__in=target_artist_ids)
                    | Q(payment_id__in=payment_ids)
                ),
            ),
            (
                "TeamBookingMemberConfirmation",
                TeamBookingMemberConfirmation.objects.filter(
                    Q(team_booking_id__in=tb_ids) | Q(artist_id__in=target_artist_ids)
                ),
            ),
            (
                "BookingCancellation",
                BookingCancellation.objects.filter(
                    Q(booking_id__in=booking_ids) | Q(cancelled_by_user_id__in=target_user_ids)
                ),
            ),
            (
                "ReschedulingRequest",
                ReschedulingRequest.objects.filter(
                    Q(booking_id__in=booking_ids) | Q(artist_id__in=target_artist_ids)
                ),
            ),
            (
                "Review",
                Review.objects.filter(Q(booking_id__in=booking_ids) | Q(artist_id__in=target_artist_ids)),
            ),
            ("Refund", refunds),
            ("Payment", payments),
            ("Booking", bookings),
            ("TeamBooking", team_bookings),
            ("CollaborationPackage", CollaborationPackage.objects.filter(team_id__in=owned_team_ids)),
            ("CollaborationTeamPortfolio", CollaborationTeamPortfolio.objects.filter(team_id__in=owned_team_ids)),
            (
                "CollaborationTeamMember",
                CollaborationTeamMember.objects.filter(
                    Q(team_id__in=owned_team_ids) | Q(artist_id__in=target_artist_ids)
                ),
            ),
            ("CollaborationTeam", owned_teams),
            ("Portfolio", Portfolio.objects.filter(artist_id__in=target_artist_ids)),
            ("ArtistServiceDistrict", ArtistServiceDistrict.objects.filter(artist_id__in=target_artist_ids)),
            ("ArtistAvailability", ArtistAvailability.objects.filter(artist_id__in=target_artist_ids)),
            ("FavoriteArtist", FavoriteArtist.objects.filter(artist_id__in=target_artist_ids)),
            ("Notification", Notification.objects.filter(user_id__in=target_user_ids)),
            (
                "SupportMessage",
                SupportMessage.objects.filter(
                    Q(sender_id__in=target_user_ids) | Q(ticket__artist_id__in=target_user_ids)
                ),
            ),
            ("SupportTicket", SupportTicket.objects.filter(artist_id__in=target_user_ids)),
            ("ChatMessage", ChatMessage.objects.filter(session__user_id__in=target_user_ids)),
            ("ChatSession", ChatSession.objects.filter(user_id__in=target_user_ids)),
            ("ArtistProfile", target_artists),
            ("User (targeted demo artists)", target_users),
        ]

        return target_users, target_artists, ordered_targets, {
            "target_user_ids": set(target_user_ids),
            "target_artist_ids": set(target_artist_ids),
            "owned_team_ids": set(owned_team_ids),
        }

    def _analyze_media(self, id_sets):
        media_root_raw = getattr(settings, "MEDIA_ROOT", "")
        if not media_root_raw:
            return [], [], []
        media_root_real = os.path.realpath(str(media_root_raw))

        target_artist_ids = id_sets["target_artist_ids"]
        owned_team_ids = id_sets["owned_team_ids"]
        target_user_ids = id_sets["target_user_ids"]

        # Collect media paths referenced by the targeted artists
        target_paths = set()
        for ap in ArtistProfile.objects.filter(id__in=target_artist_ids):
            if ap.profile_image and ap.profile_image.name:
                target_paths.add(os.path.normcase(os.path.realpath(os.path.join(media_root_real, ap.profile_image.name))))
        for p in Portfolio.objects.filter(artist_id__in=target_artist_ids):
            if p.media_file and p.media_file.name:
                target_paths.add(os.path.normcase(os.path.realpath(os.path.join(media_root_real, p.media_file.name))))
            if p.thumbnail and p.thumbnail.name:
                target_paths.add(os.path.normcase(os.path.realpath(os.path.join(media_root_real, p.thumbnail.name))))
        for t in CollaborationTeam.objects.filter(id__in=owned_team_ids):
            for fld in (t.profile_image, t.cover_image):
                if fld and fld.name:
                    target_paths.add(os.path.normcase(os.path.realpath(os.path.join(media_root_real, fld.name))))
        for tp in CollaborationTeamPortfolio.objects.filter(team_id__in=owned_team_ids):
            for fld in (tp.media_file, tp.thumbnail):
                if fld and fld.name:
                    target_paths.add(os.path.normcase(os.path.realpath(os.path.join(media_root_real, fld.name))))
        for sm in SupportMessage.objects.filter(
            Q(sender_id__in=target_user_ids) | Q(ticket__artist_id__in=target_user_ids)
        ):
            if sm.attachment and sm.attachment.name:
                target_paths.add(os.path.normcase(os.path.realpath(os.path.join(media_root_real, sm.attachment.name))))

        # Collect media paths still referenced by ANY remaining (non-targeted) DB record
        kept_paths = set()
        for model in apps.get_models():
            file_fields = [f for f in model._meta.get_fields() if isinstance(f, models.FileField)]
            if not file_fields:
                continue
            qs = model._default_manager.all()
            if model is ArtistProfile:
                qs = qs.exclude(id__in=target_artist_ids)
            elif model is Portfolio:
                qs = qs.exclude(artist_id__in=target_artist_ids)
            elif model is CollaborationTeam:
                qs = qs.exclude(id__in=owned_team_ids)
            elif model is CollaborationTeamPortfolio:
                qs = qs.exclude(team_id__in=owned_team_ids)
            elif model is SupportMessage:
                qs = qs.exclude(Q(sender_id__in=target_user_ids) | Q(ticket__artist_id__in=target_user_ids))

            for field in file_fields:
                vals = qs.exclude(**{f"{field.name}__isnull": True}).exclude(**{field.name: ""}).values_list(field.name, flat=True)
                for rel in vals:
                    cand = os.path.realpath(os.path.join(media_root_real, str(rel).lstrip("/\\")))
                    if _is_within_media_root(media_root_real, cand):
                        kept_paths.add(os.path.normcase(cand))

        exclusive_delete = []
        shared_preserved = []
        for norm_p in sorted(target_paths):
            if not _is_within_media_root(media_root_real, norm_p):
                continue
            if norm_p in kept_paths:
                shared_preserved.append(norm_p)
            elif os.path.isfile(norm_p):
                exclusive_delete.append(norm_p)

        # Report any unreferenced files in MEDIA_ROOT separately (do not delete)
        all_referenced = target_paths | kept_paths
        unreferenced = []
        if os.path.isdir(media_root_real):
            for root, dirs, files in os.walk(media_root_real, followlinks=False):
                dirs[:] = [d for d in dirs if not os.path.islink(os.path.join(root, d))]
                for fn in sorted(files):
                    raw = os.path.join(root, fn)
                    if os.path.islink(raw):
                        continue
                    real_p = os.path.realpath(raw)
                    if _is_within_media_root(media_root_real, real_p) and os.path.normcase(real_p) not in all_referenced:
                        unreferenced.append(os.path.relpath(real_p, media_root_real))

        return exclusive_delete, shared_preserved, unreferenced

    def _create_backup(self, backup_dir_arg):
        backup_dir = backup_dir_arg.strip() or os.path.join(str(settings.BASE_DIR), "backups.local")
        os.makedirs(backup_dir, exist_ok=True)
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        backup_path = os.path.join(backup_dir, f"pre_reset_demo_artists_{ts}.json")
        call_command(
            "dumpdata",
            "--natural-foreign",
            "--natural-primary",
            exclude=["contenttypes", "auth.Permission", "sessions"],
            indent=2,
            output=backup_path,
        )
        return backup_path

    def handle(self, *args, **options):
        dry_run = options["dry_run"]
        confirm = options["confirm"]

        if not dry_run and not confirm:
            raise CommandError("Specify --dry-run to preview or --confirm to execute deletion.")
        if dry_run and confirm:
            raise CommandError("Use either --dry-run or --confirm, not both.")

        engine, db_name, db_host = self._validate_environment()
        self.stdout.write(
            self.style.NOTICE(
                f"Active DB: engine={engine}, name={db_name}, host={db_host}, DEBUG={settings.DEBUG}"
            )
        )

        target_users, target_artists, ordered_targets, id_sets = self._build_targets()
        found_usernames = list(target_users.values_list("username", flat=True))
        missing_usernames = [u for u in TARGET_ARTIST_USERNAMES if u not in found_usernames]

        self.stdout.write(f"\n=== Target Demo Artist Accounts ({len(found_usernames)}/{len(TARGET_ARTIST_USERNAMES)}) ===")
        for ap in target_artists.select_related("user", "category"):
            self.stdout.write(
                f"  - ID={ap.id} | @{ap.user.username} | {ap.stage_name} | Category={ap.category.name}"
            )
        if missing_usernames:
            self.stdout.write(f"  (Not present in DB: {', '.join(missing_usernames)})")

        self.stdout.write("\n=== Dependent Record Deletion Counts ===")
        total_records = 0
        for label, qs in ordered_targets:
            cnt = qs.count()
            total_records += cnt
            self.stdout.write(f"  - {label}: {cnt}")
        self.stdout.write(f"Total records targeted: {total_records}")

        exclusive_media, shared_media, unreferenced_media = self._analyze_media(id_sets)
        self.stdout.write("\n=== Media Safety Summary ===")
        self.stdout.write(f"  - Exclusive artist media to remove: {len(exclusive_media)}")
        self.stdout.write(f"  - Shared media preserved: {len(shared_media)}")
        self.stdout.write(f"  - Pre-existing unreferenced files in MEDIA_ROOT (reported only, untouched): {len(unreferenced_media)}")

        self.stdout.write("\n=== Preserved Records ===")
        self.stdout.write(f"  - CustomerProfiles: {CustomerProfile.objects.count()}")
        self.stdout.write(
            f"  - Non-target non-admin Users: {User.objects.filter(is_staff=False, is_superuser=False).exclude(username__in=TARGET_ARTIST_USERNAMES).count()}"
        )
        self.stdout.write(
            f"  - Admin/Staff Users: {User.objects.filter(Q(is_staff=True) | Q(is_superuser=True)).count()}"
        )
        self.stdout.write(f"  - Categories: {Category.objects.count()}")
        self.stdout.write(
            f"  - Location Master Data: Countries={Country.objects.count()}, States={State.objects.count()}, "
            f"Districts={District.objects.count()}, Cities={City.objects.count()}"
        )

        if dry_run:
            self.stdout.write(self.style.WARNING("\nDRY RUN COMPLETE: No database records or files were modified."))
            return

        backup_path = self._create_backup(options["backup_dir"])
        self.stdout.write(self.style.NOTICE(f"\nCreated pre-cleanup backup: {backup_path}"))

        deleted_counts = {}
        with transaction.atomic():
            for label, qs in ordered_targets:
                cnt = qs.count()
                if cnt > 0:
                    qs.delete()
                deleted_counts[label] = cnt

        media_root_real = os.path.realpath(str(settings.MEDIA_ROOT))
        removed_media = 0
        for abs_p in exclusive_media:
            real_p = os.path.realpath(abs_p)
            if _is_within_media_root(media_root_real, real_p) and os.path.isfile(real_p):
                os.remove(real_p)
                removed_media += 1

        self.stdout.write(self.style.SUCCESS("\n=== Cleanup Executed Successfully ==="))
        for label, cnt in deleted_counts.items():
            if cnt > 0:
                self.stdout.write(f"  Deleted {label}: {cnt}")
        self.stdout.write(f"  Deleted exclusive media files: {removed_media}")
