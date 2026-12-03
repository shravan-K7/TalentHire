import logging
from django.core.management.base import BaseCommand
from app.views import check_and_expire_reservations, check_and_expire_team_reservations

logger = logging.getLogger(__name__)


class Command(BaseCommand):
    help = (
        "Reconciles payment status and expires unpaid accepted reservations and team bookings "
        "whose payment or member confirmation deadlines have passed."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--artist-id",
            type=int,
            dest="artist_id",
            default=None,
            help="Optionally check and expire reservations for a specific artist ID.",
        )
        parser.add_argument(
            "--booking-id",
            type=int,
            dest="booking_id",
            default=None,
            help="Optionally check and expire a specific individual booking ID.",
        )
        parser.add_argument(
            "--team-booking-id",
            type=int,
            dest="team_booking_id",
            default=None,
            help="Optionally check and expire a specific team booking ID.",
        )

    def handle(self, *args, **options):
        artist_id = options.get("artist_id")
        booking_id = options.get("booking_id")
        team_booking_id = options.get("team_booking_id")

        artist = None
        if artist_id:
            from app.models import ArtistProfile
            artist = ArtistProfile.objects.filter(id=artist_id).first()
            if not artist:
                self.stderr.write(self.style.ERROR(f"ArtistProfile with ID {artist_id} not found."))
                return

        booking = None
        if booking_id:
            from app.models import Booking
            booking = Booking.objects.filter(id=booking_id).first()
            if not booking:
                self.stderr.write(self.style.ERROR(f"Booking with ID {booking_id} not found."))
                return

        team_booking = None
        if team_booking_id:
            from app.models import TeamBooking
            team_booking = TeamBooking.objects.filter(id=team_booking_id).first()
            if not team_booking:
                self.stderr.write(self.style.ERROR(f"TeamBooking with ID {team_booking_id} not found."))
                return

        self.stdout.write(self.style.NOTICE("Running reservation expiry check..."))

        # 1. Expire individual booking reservations
        results = check_and_expire_reservations(artist=artist, booking=booking)

        # 2. Expire team booking reservations and member confirmations
        team_results = check_and_expire_team_reservations(team_booking=team_booking, artist=artist)

        # 3. Send reminders for pending member confirmations approaching deadline
        from app.services.notification_service import send_pending_member_confirmation_reminders
        reminders_sent = send_pending_member_confirmation_reminders(hours_before_deadline=24)

        msg = (
            f"Expiry check complete: individual_checked={results.get('checked', 0)}, "
            f"individual_expired={results.get('expired', 0)}, individual_retained={results.get('retained', 0)}, "
            f"team_awaiting_payment_expired={team_results.get('awaiting_expired', 0)}, "
            f"team_member_confirmations_expired={team_results.get('members_expired', 0)}, "
            f"member_reminders_processed={reminders_sent}"
        )
        logger.info(msg)
        self.stdout.write(self.style.SUCCESS(msg))
