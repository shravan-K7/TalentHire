import os
from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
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
    ChatbotErrorLog,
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
    ProcessedWebhookEvent,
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


class Command(BaseCommand):
    help = (
        "Safely remove all non-admin (artist & customer) demo accounts and dependent "
        "transactional/portfolio/media data while preserving admins and master data."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--dry-run",
            action="store_true",
            help="Show exact counts of records and media files that would be deleted without modifying the DB.",
        )
        parser.add_argument(
            "--confirm",
            action="store_true",
            help="Execute the deletion inside a database transaction (development environments only).",
        )

    def _validate_development_environment(self):
        env_name = (os.getenv("DJANGO_ENV") or os.getenv("ENVIRONMENT") or "").strip().lower()
        if env_name in ("production", "prod"):
            raise CommandError("Refusing to run reset_demo_data in a production environment.")

        if not getattr(settings, "DEBUG", False):
            raise CommandError("Refusing to run reset_demo_data when DEBUG=False.")

        db = settings.DATABASES.get("default", {})
        engine = db.get("ENGINE", "")
        host = (db.get("HOST") or "").strip().lower()
        if "sqlite3" not in engine and host not in ("", "localhost", "127.0.0.1", "::1"):
            raise CommandError(
                f"Refusing to run reset_demo_data against non-local database host '{host}'."
            )
        return engine, db.get("NAME", ""), host or "local"

    def _build_querysets(self):
        demo_users = User.objects.filter(is_staff=False, is_superuser=False)
        demo_user_ids = list(demo_users.values_list("id", flat=True))

        artists = ArtistProfile.objects.filter(
            Q(user_id__in=demo_user_ids) | Q(user__is_staff=False, user__is_superuser=False)
        )
        artist_ids = list(artists.values_list("id", flat=True))
        customers = CustomerProfile.objects.filter(user_id__in=demo_user_ids)

        teams = CollaborationTeam.objects.filter(owner_id__in=artist_ids)
        team_ids = list(teams.values_list("id", flat=True))

        bookings = Booking.objects.filter(Q(customer_id__in=demo_user_ids) | Q(artist_id__in=artist_ids))
        booking_ids = list(bookings.values_list("id", flat=True))

        team_bookings = TeamBooking.objects.filter(
            Q(customer_id__in=demo_user_ids) | Q(team_id__in=team_ids)
        )
        tb_ids = list(team_bookings.values_list("id", flat=True))

        payments = Payment.objects.filter(Q(booking_id__in=booking_ids) | Q(team_booking_id__in=tb_ids))
        payment_ids = list(payments.values_list("id", flat=True))

        refunds = Refund.objects.filter(
            Q(payment_id__in=payment_ids) | Q(booking_id__in=booking_ids) | Q(team_booking_id__in=tb_ids)
        )
        refund_ids = list(refunds.values_list("id", flat=True))

        # Ordered strictly child -> parent to satisfy all PROTECT constraints
        ordered_targets = [
            (
                "EmailNotificationLog",
                EmailNotificationLog.objects.filter(
                    Q(recipient_user_id__in=demo_user_ids)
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
                    | Q(artist_id__in=artist_ids)
                ),
            ),
            (
                "TeamBookingCancellation",
                TeamBookingCancellation.objects.filter(
                    Q(team_booking_id__in=tb_ids) | Q(requested_by_user_id__in=demo_user_ids)
                ),
            ),
            (
                "TeamBookingArtistPayout",
                TeamBookingArtistPayout.objects.filter(
                    Q(team_booking_id__in=tb_ids) | Q(artist_id__in=artist_ids) | Q(payment_id__in=payment_ids)
                ),
            ),
            (
                "TeamBookingMemberConfirmation",
                TeamBookingMemberConfirmation.objects.filter(
                    Q(team_booking_id__in=tb_ids) | Q(artist_id__in=artist_ids)
                ),
            ),
            (
                "BookingCancellation",
                BookingCancellation.objects.filter(
                    Q(booking_id__in=booking_ids) | Q(cancelled_by_user_id__in=demo_user_ids)
                ),
            ),
            (
                "ReschedulingRequest",
                ReschedulingRequest.objects.filter(
                    Q(booking_id__in=booking_ids)
                    | Q(customer_id__in=demo_user_ids)
                    | Q(artist_id__in=artist_ids)
                ),
            ),
            (
                "Review",
                Review.objects.filter(
                    Q(booking_id__in=booking_ids)
                    | Q(customer_id__in=demo_user_ids)
                    | Q(artist_id__in=artist_ids)
                ),
            ),
            ("Refund", refunds),
            ("Payment", payments),
            ("ProcessedWebhookEvent", ProcessedWebhookEvent.objects.all()),
            ("Booking", bookings),
            ("TeamBooking", team_bookings),
            ("CollaborationPackage", CollaborationPackage.objects.filter(team_id__in=team_ids)),
            ("CollaborationTeamPortfolio", CollaborationTeamPortfolio.objects.filter(team_id__in=team_ids)),
            (
                "CollaborationTeamMember",
                CollaborationTeamMember.objects.filter(Q(team_id__in=team_ids) | Q(artist_id__in=artist_ids)),
            ),
            ("CollaborationTeam", teams),
            ("Portfolio", Portfolio.objects.filter(artist_id__in=artist_ids)),
            ("ArtistServiceDistrict", ArtistServiceDistrict.objects.filter(artist_id__in=artist_ids)),
            ("ArtistAvailability", ArtistAvailability.objects.filter(artist_id__in=artist_ids)),
            (
                "FavoriteArtist",
                FavoriteArtist.objects.filter(Q(customer_id__in=demo_user_ids) | Q(artist_id__in=artist_ids)),
            ),
            ("Notification", Notification.objects.filter(user_id__in=demo_user_ids)),
            (
                "SupportMessage",
                SupportMessage.objects.filter(
                    Q(sender_id__in=demo_user_ids) | Q(ticket__artist_id__in=demo_user_ids)
                ),
            ),
            ("SupportTicket", SupportTicket.objects.filter(artist_id__in=demo_user_ids)),
            ("ChatMessage", ChatMessage.objects.filter(session__user__in=demo_user_ids)),
            ("ChatSession", ChatSession.objects.filter(user_id__in=demo_user_ids)),
            ("ChatbotErrorLog", ChatbotErrorLog.objects.all()),
            ("ArtistProfile", artists),
            ("CustomerProfile", customers),
            ("User (non-admin)", demo_users),
        ]

        media_paths = set()
        for ap in artists:
            if ap.profile_image and ap.profile_image.name:
                media_paths.add(ap.profile_image.name)
        for cp in customers:
            if cp.profile_image and cp.profile_image.name:
                media_paths.add(cp.profile_image.name)
        for p in Portfolio.objects.filter(artist_id__in=artist_ids):
            if p.media_file and p.media_file.name:
                media_paths.add(p.media_file.name)
            if p.thumbnail and p.thumbnail.name:
                media_paths.add(p.thumbnail.name)
        for t in teams:
            if getattr(t, "cover_image", None) and t.cover_image.name:
                media_paths.add(t.cover_image.name)
        for tp in CollaborationTeamPortfolio.objects.filter(team_id__in=team_ids):
            if tp.media_file and tp.media_file.name:
                media_paths.add(tp.media_file.name)
            if tp.thumbnail and tp.thumbnail.name:
                media_paths.add(tp.thumbnail.name)
        for sm in SupportMessage.objects.filter(
            Q(sender_id__in=demo_user_ids) | Q(ticket__artist_id__in=demo_user_ids)
        ):
            if sm.attachment and sm.attachment.name:
                media_paths.add(sm.attachment.name)

        return ordered_targets, sorted(media_paths)

    def _delete_media_files(self, media_rel_paths):
        media_root = os.path.realpath(str(settings.MEDIA_ROOT))
        removed = 0
        for rel_path in media_rel_paths:
            full_path = os.path.realpath(os.path.join(media_root, rel_path))
            if not full_path.startswith(media_root + os.sep):
                continue
            if os.path.isfile(full_path):
                try:
                    os.remove(full_path)
                    removed += 1
                except OSError as exc:
                    self.stderr.write(f"Warning: could not remove media file {rel_path}: {exc}")
        return removed

    def handle(self, *args, **options):
        dry_run = options["dry_run"]
        confirm = options["confirm"]

        if not dry_run and not confirm:
            raise CommandError("Specify --dry-run to preview or --confirm to execute cleanup.")
        if dry_run and confirm:
            raise CommandError("Use either --dry-run or --confirm, not both.")

        engine, db_name, db_host = self._validate_development_environment()
        self.stdout.write(
            self.style.NOTICE(
                f"Active DB: engine={engine}, name={db_name}, host={db_host}, DEBUG={settings.DEBUG}"
            )
        )

        ordered_targets, media_paths = self._build_querysets()

        self.stdout.write("\n=== Deletion Dependency Report ===")
        total_records = 0
        for label, qs in ordered_targets:
            cnt = qs.count()
            total_records += cnt
            self.stdout.write(f"  - {label}: {cnt}")
        self.stdout.write(f"  - Uploaded media files to remove: {len(media_paths)}")
        self.stdout.write(f"Total records targeted: {total_records}\n")

        self.stdout.write("=== Preserved Records ===")
        self.stdout.write(f"  - Admin/Staff Users: {User.objects.filter(Q(is_staff=True) | Q(is_superuser=True)).count()}")
        self.stdout.write(f"  - Categories: {Category.objects.count()}")
        self.stdout.write(
            f"  - Location Master Data: Countries={Country.objects.count()}, "
            f"States={State.objects.count()}, Districts={District.objects.count()}, Cities={City.objects.count()}"
        )

        if dry_run:
            self.stdout.write(self.style.WARNING("\nDRY RUN COMPLETE: No records or files were deleted."))
            return

        deleted_counts = {}
        with transaction.atomic():
            for label, qs in ordered_targets:
                count = qs.count()
                if count > 0:
                    qs.delete()
                deleted_counts[label] = count

        removed_files = self._delete_media_files(media_paths)

        self.stdout.write(self.style.SUCCESS("\n=== Cleanup Executed Successfully ==="))
        for label, count in deleted_counts.items():
            if count > 0:
                self.stdout.write(f"  Deleted {label}: {count}")
        self.stdout.write(f"  Deleted uploaded media files: {removed_files}")
