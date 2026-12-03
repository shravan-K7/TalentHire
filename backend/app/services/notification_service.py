"""
Centralized, transaction-safe, idempotent email notification service for TalentHire.

- Reuses `send_email()` and `_get_frontend_url()` from `app.services.email_service`.
- Persists delivery & idempotency state in `EmailNotificationLog`.
- Always dispatches via `transaction.on_commit()` so rolled-back transactions never send emails.
- Never raises on SMTP failures or template errors, keeping booking/payment flows resilient.
- Never includes unauthorized phone numbers or sensitive credentials.
"""

import logging
from decimal import Decimal
from typing import Optional
from zoneinfo import ZoneInfo

from django.db import IntegrityError, transaction
from django.template.loader import render_to_string
from django.utils import timezone

from app.models import EmailNotificationLog
from app.services.email_service import _get_frontend_url, send_email

logger = logging.getLogger(__name__)
KOLKATA_TZ = ZoneInfo("Asia/Kolkata")


def _user_display_name(user) -> str:
    if not user:
        return "there"
    full = (user.get_full_name() or "").strip()
    return full or user.username or "there"


def _format_dt_ist(dt) -> str:
    if not dt:
        return "TBD"
    try:
        local_dt = timezone.localtime(dt, timezone=KOLKATA_TZ)
        return local_dt.strftime("%b %d, %Y at %I:%M %p IST")
    except Exception:
        return str(dt)


def _format_inr(amount) -> str:
    if amount is None:
        return ""
    try:
        dec = Decimal(str(amount))
        return f"₹{dec:,.2f}" if dec % 1 else f"₹{int(dec):,}"
    except Exception:
        return f"₹{amount}"


def _send_tracked_email(
    *,
    event_type: str,
    idempotency_key: str,
    recipient_user,
    recipient_email: str,
    subject: str,
    template_name: str,
    context: dict,
    plain_body: str,
    booking=None,
    team_booking=None,
    payment=None,
    refund=None,
) -> tuple[bool, Optional[str]]:
    """
    Renders and sends an email once per `idempotency_key`, recording status in EmailNotificationLog.
    """
    email_addr = (recipient_email or "").strip()
    if not email_addr:
        return False, "Recipient has no email address."

    key = idempotency_key[:191]
    try:
        log, created = EmailNotificationLog.objects.get_or_create(
            idempotency_key=key,
            defaults={
                "event_type": event_type[:80],
                "recipient_user": recipient_user,
                "recipient_email": email_addr,
                "booking": booking,
                "team_booking": team_booking,
                "payment": payment,
                "refund": refund,
                "status": EmailNotificationLog.Status.PENDING,
            },
        )
    except IntegrityError:
        log = EmailNotificationLog.objects.filter(idempotency_key=key).first()
        created = False

    if not log:
        return False, "Could not acquire EmailNotificationLog record."

    if not created and log.status == EmailNotificationLog.Status.SENT:
        return True, "Already sent (idempotent skip)."

    frontend_url = _get_frontend_url()
    full_context = {
        "frontend_url": frontend_url,
        **context,
    }

    try:
        html_body = render_to_string(template_name, full_context)
    except Exception as exc:
        logger.exception("Failed to render email template %s: %s", template_name, type(exc).__name__)
        html_body = None

    ok, err = send_email(
        subject=subject,
        recipient_list=[email_addr],
        message=plain_body,
        html_message=html_body,
        fail_silently=True,
    )

    try:
        if ok:
            log.status = EmailNotificationLog.Status.SENT
            log.sent_at = timezone.now()
            log.error_message = ""
            log.save(update_fields=["status", "sent_at", "error_message"])
        else:
            log.status = EmailNotificationLog.Status.FAILED
            log.error_message = (err or "Email delivery failed")[:500]
            log.save(update_fields=["status", "error_message"])
    except Exception as exc:
        logger.warning("Failed updating EmailNotificationLog #%s: %s", log.id, type(exc).__name__)

    return ok, err


def _safe_run(fn, *args, **kwargs):
    try:
        fn(*args, **kwargs)
    except Exception as exc:
        logger.exception("Unhandled error in email notification callback %s: %s", fn.__name__, type(exc).__name__)


def schedule_notification(fn, *args, **kwargs):
    """Schedules a notification function to run only after DB transaction commit."""
    transaction.on_commit(lambda: _safe_run(fn, *args, **kwargs))


# ============================================================================
# INDIVIDUAL BOOKING NOTIFICATIONS
# ============================================================================

def notify_booking_created(booking) -> None:
    frontend_url = _get_frontend_url()
    customer = booking.customer
    artist = booking.artist
    artist_user = getattr(artist, "user", None)
    customer_name = _user_display_name(customer)
    artist_name = artist.stage_name
    event_dt = _format_dt_ist(booking.event_date)
    location = booking.event_location or booking.event_area or booking.venue_name or "TBD"
    budget_display = _format_inr(booking.customer_budget) if booking.customer_budget else ""

    if customer and customer.email:
        _send_tracked_email(
            event_type="booking_created_customer",
            idempotency_key=f"booking_created_customer:booking:{booking.id}:user:{customer.id}",
            recipient_user=customer,
            recipient_email=customer.email,
            subject=f"Booking Request Submitted — {artist_name} (#{booking.id})",
            template_name="emails/booking_created.html",
            context={
                "headline": "Booking Request Submitted",
                "recipient_name": customer_name,
                "intro_text": f"Your booking request for {artist_name} has been sent. We'll notify you as soon as the artist responds.",
                "booking_id": booking.id,
                "artist_name": artist_name,
                "customer_name": customer_name,
                "event_type": booking.event_type,
                "event_datetime": event_dt,
                "event_location": location,
                "performance_duration": booking.performance_duration,
                "budget_display": budget_display,
                "status_label": "Pending Artist Review",
                "cta_url": f"{frontend_url}/profile",
                "cta_label": "View My Bookings",
            },
            plain_body=(
                f"Hi {customer_name},\n\n"
                f"Your booking request #{booking.id} for {artist_name} ({booking.event_type}) on {event_dt} at {location} has been submitted.\n"
                f"Status: Pending Artist Review\n"
                f"View your bookings: {frontend_url}/profile\n"
            ),
            booking=booking,
        )

    if artist_user and artist_user.email:
        _send_tracked_email(
            event_type="booking_created_artist",
            idempotency_key=f"booking_created_artist:booking:{booking.id}:user:{artist_user.id}",
            recipient_user=artist_user,
            recipient_email=artist_user.email,
            subject=f"New Booking Request from {customer_name} (#{booking.id})",
            template_name="emails/booking_created.html",
            context={
                "headline": "New Booking Request Received",
                "recipient_name": artist_name,
                "intro_text": f"{customer_name} has requested to book you for {booking.event_type}. Please review and respond from your Artist Dashboard.",
                "booking_id": booking.id,
                "artist_name": artist_name,
                "customer_name": customer_name,
                "event_type": booking.event_type,
                "event_datetime": event_dt,
                "event_location": location,
                "performance_duration": booking.performance_duration,
                "budget_display": budget_display,
                "status_label": "Pending Your Review",
                "cta_url": f"{frontend_url}/profile",
                "cta_label": "Review Booking Request",
            },
            plain_body=(
                f"Hi {artist_name},\n\n"
                f"You have a new booking request #{booking.id} from {customer_name} for {booking.event_type} on {event_dt} at {location}.\n"
                f"Review it in your Artist Dashboard: {frontend_url}/profile\n"
            ),
            booking=booking,
        )


def notify_booking_accepted(booking) -> None:
    frontend_url = _get_frontend_url()
    customer = booking.customer
    if not customer or not customer.email:
        return
    customer_name = _user_display_name(customer)
    artist_name = booking.artist.stage_name
    event_dt = _format_dt_ist(booking.event_date)
    location = booking.event_location or booking.event_area or booking.venue_name or "TBD"
    amount_display = _format_inr(booking.agreed_price)
    deadline_str = _format_dt_ist(booking.payment_deadline) if booking.payment_deadline else ""

    _send_tracked_email(
        event_type="booking_accepted_customer",
        idempotency_key=f"booking_accepted:booking:{booking.id}:user:{customer.id}",
        recipient_user=customer,
        recipient_email=customer.email,
        subject=f"Booking Accepted by {artist_name} — Complete Payment (#{booking.id})",
        template_name="emails/booking_accepted.html",
        context={
            "recipient_name": customer_name,
            "booking_id": booking.id,
            "artist_name": artist_name,
            "event_type": booking.event_type,
            "event_datetime": event_dt,
            "event_location": location,
            "amount_display": amount_display,
            "payment_deadline": deadline_str,
            "status_label": "Accepted (Awaiting Payment)",
            "cta_url": f"{frontend_url}/profile",
        },
        plain_body=(
            f"Hi {customer_name},\n\n"
            f"Great news! {artist_name} accepted your booking #{booking.id} ({booking.event_type}) on {event_dt}.\n"
            f"Confirmed Price: {amount_display}\n"
            f"Payment Deadline: {deadline_str}\n"
            f"Complete payment on your dashboard: {frontend_url}/profile\n"
        ),
        booking=booking,
    )


def notify_booking_rejected(booking) -> None:
    frontend_url = _get_frontend_url()
    customer = booking.customer
    if not customer or not customer.email:
        return
    customer_name = _user_display_name(customer)
    artist_name = booking.artist.stage_name
    event_dt = _format_dt_ist(booking.event_date)
    location = booking.event_location or booking.event_area or booking.venue_name or "TBD"

    _send_tracked_email(
        event_type="booking_rejected_customer",
        idempotency_key=f"booking_rejected:booking:{booking.id}:user:{customer.id}",
        recipient_user=customer,
        recipient_email=customer.email,
        subject=f"Booking Request Declined — {artist_name} (#{booking.id})",
        template_name="emails/booking_rejected.html",
        context={
            "headline": "Booking Request Declined",
            "recipient_name": customer_name,
            "intro_text": f"Unfortunately, {artist_name} was unable to accept your booking request.",
            "booking_id": booking.id,
            "artist_name": artist_name,
            "event_type": booking.event_type,
            "event_datetime": event_dt,
            "event_location": location,
            "status_label": "Declined",
            "reason": booking.response_message,
            "cta_url": f"{frontend_url}/artists",
        },
        plain_body=(
            f"Hi {customer_name},\n\n"
            f"{artist_name} was unable to accept your booking #{booking.id} ({booking.event_type}) on {event_dt}.\n"
            f"Reason: {booking.response_message or 'Not specified'}\n"
            f"Browse other artists: {frontend_url}/artists\n"
        ),
        booking=booking,
    )


def notify_booking_unavailable(booking) -> None:
    frontend_url = _get_frontend_url()
    customer = booking.customer
    if not customer or not customer.email:
        return
    customer_name = _user_display_name(customer)
    artist_name = booking.artist.stage_name
    event_dt = _format_dt_ist(booking.event_date)
    location = booking.event_location or booking.event_area or booking.venue_name or "TBD"

    _send_tracked_email(
        event_type="booking_unavailable_customer",
        idempotency_key=f"booking_unavailable:booking:{booking.id}:user:{customer.id}",
        recipient_user=customer,
        recipient_email=customer.email,
        subject=f"Artist Unavailable for Your Requested Date — {artist_name} (#{booking.id})",
        template_name="emails/booking_rejected.html",
        context={
            "headline": "Artist No Longer Available",
            "recipient_name": customer_name,
            "intro_text": f"{artist_name} is no longer available on your selected date because another booking was confirmed.",
            "booking_id": booking.id,
            "artist_name": artist_name,
            "event_type": booking.event_type,
            "event_datetime": event_dt,
            "event_location": location,
            "status_label": "Unavailable",
            "reason": booking.response_message,
            "cta_url": f"{frontend_url}/artists",
        },
        plain_body=(
            f"Hi {customer_name},\n\n"
            f"{artist_name} is no longer available on {event_dt} for booking #{booking.id} because another booking was confirmed.\n"
            f"Explore other artists: {frontend_url}/artists\n"
        ),
        booking=booking,
    )


def notify_booking_cancelled(
    booking,
    cancelled_by: str,
    refund_amount: Optional[Decimal] = None,
    artist_payout: Optional[Decimal] = None,
    reason: str = "",
) -> None:
    frontend_url = _get_frontend_url()
    customer = booking.customer
    artist = booking.artist
    artist_user = getattr(artist, "user", None)
    customer_name = _user_display_name(customer)
    artist_name = artist.stage_name
    event_dt = _format_dt_ist(booking.event_date)
    refund_display = _format_inr(refund_amount) if refund_amount and Decimal(refund_amount) > 0 else ""
    payout_display = _format_inr(artist_payout) if artist_payout and Decimal(artist_payout) > 0 else ""

    if customer and customer.email:
        intro = (
            f"Your booking #{booking.id} with {artist_name} has been cancelled."
            if cancelled_by == "customer"
            else f"{artist_name} has cancelled your booking #{booking.id}."
        )
        _send_tracked_email(
            event_type="booking_cancelled_customer",
            idempotency_key=f"booking_cancelled_customer:booking:{booking.id}:user:{customer.id}",
            recipient_user=customer,
            recipient_email=customer.email,
            subject=f"Booking Cancelled — #{booking.id} ({artist_name})",
            template_name="emails/booking_cancelled.html",
            context={
                "headline": "Booking Cancelled",
                "recipient_name": customer_name,
                "intro_text": intro,
                "booking_id": booking.id,
                "artist_name": artist_name,
                "customer_name": customer_name,
                "event_type": booking.event_type,
                "event_datetime": event_dt,
                "refund_display": refund_display,
                "reason": reason,
                "cta_url": f"{frontend_url}/profile",
            },
            plain_body=(
                f"Hi {customer_name},\n\n{intro}\n"
                + (f"Refund Amount: {refund_display}\n" if refund_display else "")
                + f"View details: {frontend_url}/profile\n"
            ),
            booking=booking,
        )

    if artist_user and artist_user.email:
        intro = (
            f"Booking #{booking.id} ({booking.event_type}) was cancelled by {customer_name}."
            if cancelled_by == "customer"
            else f"You have cancelled booking #{booking.id} ({booking.event_type}) with {customer_name}."
        )
        _send_tracked_email(
            event_type="booking_cancelled_artist",
            idempotency_key=f"booking_cancelled_artist:booking:{booking.id}:user:{artist_user.id}",
            recipient_user=artist_user,
            recipient_email=artist_user.email,
            subject=f"Booking Cancellation Alert — #{booking.id}",
            template_name="emails/booking_cancelled.html",
            context={
                "headline": "Booking Cancelled",
                "recipient_name": artist_name,
                "intro_text": intro,
                "booking_id": booking.id,
                "artist_name": artist_name,
                "customer_name": customer_name,
                "event_type": booking.event_type,
                "event_datetime": event_dt,
                "payout_display": payout_display,
                "reason": reason,
                "cta_url": f"{frontend_url}/profile",
            },
            plain_body=(
                f"Hi {artist_name},\n\n{intro}\n"
                + (f"Retained Artist Payout: {payout_display}\n" if payout_display else "")
                + f"View details: {frontend_url}/profile\n"
            ),
            booking=booking,
        )


def notify_booking_expired(booking) -> None:
    frontend_url = _get_frontend_url()
    customer = booking.customer
    artist = booking.artist
    artist_user = getattr(artist, "user", None)
    customer_name = _user_display_name(customer)
    artist_name = artist.stage_name
    event_dt = _format_dt_ist(booking.event_date)

    if customer and customer.email:
        _send_tracked_email(
            event_type="booking_expired_customer",
            idempotency_key=f"booking_expired_customer:booking:{booking.id}:user:{customer.id}",
            recipient_user=customer,
            recipient_email=customer.email,
            subject=f"Reservation Expired — #{booking.id} ({artist_name})",
            template_name="emails/booking_expired.html",
            context={
                "headline": "Booking Reservation Expired",
                "recipient_name": customer_name,
                "intro_text": f"Your 24-hour payment window for {artist_name} expired before payment was completed, so the reservation has been released.",
                "booking_id": booking.id,
                "artist_name": artist_name,
                "event_type": booking.event_type,
                "event_datetime": event_dt,
                "cta_url": f"{frontend_url}/artists",
                "cta_label": "Browse Artists",
            },
            plain_body=(
                f"Hi {customer_name},\n\n"
                f"Your reservation #{booking.id} for {artist_name} on {event_dt} expired because payment was not completed within 24 hours.\n"
                f"Browse artists: {frontend_url}/artists\n"
            ),
            booking=booking,
        )

    if artist_user and artist_user.email:
        _send_tracked_email(
            event_type="booking_expired_artist",
            idempotency_key=f"booking_expired_artist:booking:{booking.id}:user:{artist_user.id}",
            recipient_user=artist_user,
            recipient_email=artist_user.email,
            subject=f"Booking Expired & Date Released — #{booking.id}",
            template_name="emails/booking_expired.html",
            context={
                "headline": "Reservation Expired — Date Released",
                "recipient_name": artist_name,
                "intro_text": f"The unpaid reservation from {customer_name} expired after 24 hours. Your calendar date is now available for new bookings.",
                "booking_id": booking.id,
                "artist_name": artist_name,
                "event_type": booking.event_type,
                "event_datetime": event_dt,
                "cta_url": f"{frontend_url}/profile",
                "cta_label": "Open Artist Dashboard",
            },
            plain_body=(
                f"Hi {artist_name},\n\n"
                f"The reservation #{booking.id} from {customer_name} on {event_dt} expired without payment. Your calendar date is now free.\n"
                f"Dashboard: {frontend_url}/profile\n"
            ),
            booking=booking,
        )


# ============================================================================
# PAYMENT & REFUND NOTIFICATIONS
# ============================================================================

def notify_payment_success(payment) -> None:
    frontend_url = _get_frontend_url()
    if payment.team_booking_id:
        tb = payment.team_booking
        customer = tb.customer
        customer_name = _user_display_name(customer)
        event_dt = _format_dt_ist(tb.event_date)
        location = tb.event_location or tb.venue_name or "TBD"
        amount_display = _format_inr(payment.amount)
        share_display = _format_inr(payment.artist_amount)

        if customer and customer.email:
            _send_tracked_email(
                event_type="team_payment_success_customer",
                idempotency_key=f"payment_success_customer:payment:{payment.id}:user:{customer.id}",
                recipient_user=customer,
                recipient_email=customer.email,
                subject=f"Payment Receipt & Team Booking Confirmed (#TB-{tb.id})",
                template_name="emails/payment_success.html",
                context={
                    "headline": "Payment Receipt & Team Booking Confirmed",
                    "recipient_name": customer_name,
                    "intro_text": f"Your payment for {tb.team.name} ({tb.package_name}) is confirmed. Your event date is now secured!",
                    "booking_ref": f"#TB-{tb.id}",
                    "team_name": tb.team.name,
                    "customer_name": customer_name,
                    "event_datetime": event_dt,
                    "event_location": location,
                    "amount_display": amount_display,
                    "transaction_id": payment.transaction_id or "",
                    "cta_url": f"{frontend_url}/profile",
                    "cta_label": "View Team Booking",
                },
                plain_body=(
                    f"Hi {customer_name},\n\n"
                    f"Payment of {amount_display} received for Team Booking #TB-{tb.id} ({tb.team.name} - {tb.package_name}) on {event_dt}.\n"
                    f"Transaction ID: {payment.transaction_id or 'N/A'}\n"
                    f"Dashboard: {frontend_url}/profile\n"
                ),
                team_booking=tb,
                payment=payment,
            )

        notified_user_ids = {customer.id} if customer else set()
        if tb.team.owner and tb.team.owner.user and tb.team.owner.user.email:
            owner_user = tb.team.owner.user
            notified_user_ids.add(owner_user.id)
            _send_tracked_email(
                event_type="team_payment_success_artist",
                idempotency_key=f"payment_success_artist:payment:{payment.id}:user:{owner_user.id}",
                recipient_user=owner_user,
                recipient_email=owner_user.email,
                subject=f"Team Booking Payment Confirmed (#TB-{tb.id})",
                template_name="emails/payment_success.html",
                context={
                    "headline": "Team Booking Confirmed & Paid",
                    "recipient_name": tb.team.owner.stage_name,
                    "intro_text": f"{customer_name} has completed payment for {tb.team.name} ({tb.package_name}).",
                    "booking_ref": f"#TB-{tb.id}",
                    "team_name": tb.team.name,
                    "customer_name": customer_name,
                    "event_datetime": event_dt,
                    "event_location": location,
                    "amount_display": amount_display,
                    "artist_share_display": share_display,
                    "transaction_id": payment.transaction_id or "",
                    "cta_url": f"{frontend_url}/profile",
                    "cta_label": "View Team Booking",
                },
                plain_body=(
                    f"Hi {tb.team.owner.stage_name},\n\n"
                    f"Payment of {amount_display} was received from {customer_name} for #TB-{tb.id} ({tb.package_name}) on {event_dt}.\n"
                    f"Team Payout (after 8% fee): {share_display}\n"
                    f"Dashboard: {frontend_url}/profile\n"
                ),
                team_booking=tb,
                payment=payment,
            )

        for member in tb.participating_members.select_related("user").all():
            if member.user and member.user.email and member.user_id not in notified_user_ids:
                notified_user_ids.add(member.user_id)
                _send_tracked_email(
                    event_type="team_payment_success_artist",
                    idempotency_key=f"payment_success_artist:payment:{payment.id}:user:{member.user_id}",
                    recipient_user=member.user,
                    recipient_email=member.user.email,
                    subject=f"Team Performance Confirmed & Paid (#TB-{tb.id})",
                    template_name="emails/payment_success.html",
                    context={
                        "headline": "Team Performance Confirmed",
                        "recipient_name": member.stage_name,
                        "intro_text": f"Payment has been completed for {tb.team.name} ({tb.package_name}). Your team performance is confirmed!",
                        "booking_ref": f"#TB-{tb.id}",
                        "team_name": tb.team.name,
                        "customer_name": customer_name,
                        "event_datetime": event_dt,
                        "event_location": location,
                        "amount_display": amount_display,
                        "transaction_id": payment.transaction_id or "",
                        "cta_url": f"{frontend_url}/profile",
                        "cta_label": "View Schedule",
                    },
                    plain_body=(
                        f"Hi {member.stage_name},\n\n"
                        f"Team booking #TB-{tb.id} ({tb.team.name} - {tb.package_name}) on {event_dt} is confirmed and paid.\n"
                        f"Dashboard: {frontend_url}/profile\n"
                    ),
                    team_booking=tb,
                    payment=payment,
                )
        return

    # Individual booking payment
    booking = payment.booking
    if not booking:
        return
    customer = booking.customer
    artist = booking.artist
    artist_user = getattr(artist, "user", None)
    customer_name = _user_display_name(customer)
    artist_name = artist.stage_name
    event_dt = _format_dt_ist(booking.event_date)
    location = booking.event_location or booking.event_area or booking.venue_name or "TBD"
    amount_display = _format_inr(payment.amount)
    share_display = _format_inr(payment.artist_amount)

    if customer and customer.email:
        _send_tracked_email(
            event_type="payment_success_customer",
            idempotency_key=f"payment_success_customer:payment:{payment.id}:user:{customer.id}",
            recipient_user=customer,
            recipient_email=customer.email,
            subject=f"Payment Receipt — Booking #{booking.id} Confirmed",
            template_name="emails/payment_success.html",
            context={
                "headline": "Payment Receipt",
                "recipient_name": customer_name,
                "intro_text": f"Thank you! Your payment for {artist_name} has been verified and your booking is confirmed.",
                "booking_ref": f"#{booking.id}",
                "artist_name": artist_name,
                "customer_name": customer_name,
                "event_datetime": event_dt,
                "event_location": location,
                "amount_display": amount_display,
                "transaction_id": payment.transaction_id or "",
                "cta_url": f"{frontend_url}/profile",
                "cta_label": "View Booking Receipt",
            },
            plain_body=(
                f"Hi {customer_name},\n\n"
                f"Payment of {amount_display} for booking #{booking.id} with {artist_name} on {event_dt} succeeded.\n"
                f"Transaction ID: {payment.transaction_id or 'N/A'}\n"
                f"Dashboard: {frontend_url}/profile\n"
            ),
            booking=booking,
            payment=payment,
        )

    if artist_user and artist_user.email:
        _send_tracked_email(
            event_type="payment_success_artist",
            idempotency_key=f"payment_success_artist:payment:{payment.id}:user:{artist_user.id}",
            recipient_user=artist_user,
            recipient_email=artist_user.email,
            subject=f"Payment Confirmed for Booking #{booking.id}",
            template_name="emails/payment_success.html",
            context={
                "headline": "Booking Payment Confirmed",
                "recipient_name": artist_name,
                "intro_text": f"{customer_name} has completed payment for booking #{booking.id}. The performance is confirmed!",
                "booking_ref": f"#{booking.id}",
                "artist_name": artist_name,
                "customer_name": customer_name,
                "event_datetime": event_dt,
                "event_location": location,
                "amount_display": amount_display,
                "artist_share_display": share_display,
                "transaction_id": payment.transaction_id or "",
                "cta_url": f"{frontend_url}/profile",
                "cta_label": "View Booking Details",
            },
            plain_body=(
                f"Hi {artist_name},\n\n"
                f"Payment of {amount_display} received from {customer_name} for booking #{booking.id} on {event_dt}.\n"
                f"Your Payout (after 8% fee): {share_display}\n"
                f"Dashboard: {frontend_url}/profile\n"
            ),
            booking=booking,
            payment=payment,
        )


def notify_refund_success(refund) -> None:
    frontend_url = _get_frontend_url()
    amount_display = _format_inr(refund.amount)
    refund_ref = refund.razorpay_refund_id or f"RFND-{refund.id}"

    if refund.team_booking_id:
        tb = refund.team_booking
        customer = tb.customer
        customer_name = _user_display_name(customer)
        if customer and customer.email:
            _send_tracked_email(
                event_type="team_refund_success_customer",
                idempotency_key=f"refund_success_customer:refund:{refund.id}:user:{customer.id}",
                recipient_user=customer,
                recipient_email=customer.email,
                subject=f"Refund Processed — Team Booking #TB-{tb.id}",
                template_name="emails/refund_success.html",
                context={
                    "headline": "Refund Processed",
                    "recipient_name": customer_name,
                    "intro_text": f"Your refund of {amount_display} for {tb.team.name} ({tb.package_name}) has been processed via Razorpay.",
                    "booking_ref": f"#TB-{tb.id}",
                    "team_name": tb.team.name,
                    "amount_display": amount_display,
                    "refund_ref": refund_ref,
                    "status_label": "Refund Processed",
                    "cta_url": f"{frontend_url}/profile",
                },
                plain_body=(
                    f"Hi {customer_name},\n\n"
                    f"Your refund of {amount_display} for Team Booking #TB-{tb.id} ({tb.team.name}) has been processed.\n"
                    f"Refund Reference: {refund_ref}\n"
                ),
                team_booking=tb,
                payment=refund.payment,
                refund=refund,
            )

        notified = {customer.id} if customer else set()
        if tb.team.owner and tb.team.owner.user and tb.team.owner.user.email:
            owner_user = tb.team.owner.user
            notified.add(owner_user.id)
            _send_tracked_email(
                event_type="team_refund_success_artist",
                idempotency_key=f"refund_success_artist:refund:{refund.id}:user:{owner_user.id}",
                recipient_user=owner_user,
                recipient_email=owner_user.email,
                subject=f"Refund Adjustment — Team Booking #TB-{tb.id}",
                template_name="emails/refund_success.html",
                context={
                    "headline": "Team Booking Refund Processed",
                    "recipient_name": tb.team.owner.stage_name,
                    "intro_text": f"A refund of {amount_display} for Team Booking #TB-{tb.id} ({tb.package_name}) has been processed.",
                    "booking_ref": f"#TB-{tb.id}",
                    "team_name": tb.team.name,
                    "amount_display": amount_display,
                    "refund_ref": refund_ref,
                    "status_label": "Refund Processed",
                    "cta_url": f"{frontend_url}/profile",
                },
                plain_body=(
                    f"Hi {tb.team.owner.stage_name},\n\n"
                    f"Refund of {amount_display} for Team Booking #TB-{tb.id} ({tb.package_name}) has been processed.\n"
                    f"Refund Reference: {refund_ref}\n"
                ),
                team_booking=tb,
                payment=refund.payment,
                refund=refund,
            )
        return

    booking = refund.booking
    if not booking:
        return
    customer = booking.customer
    artist = booking.artist
    artist_user = getattr(artist, "user", None)
    customer_name = _user_display_name(customer)
    artist_name = artist.stage_name

    if customer and customer.email:
        _send_tracked_email(
            event_type="refund_success_customer",
            idempotency_key=f"refund_success_customer:refund:{refund.id}:user:{customer.id}",
            recipient_user=customer,
            recipient_email=customer.email,
            subject=f"Refund Processed — Booking #{booking.id}",
            template_name="emails/refund_success.html",
            context={
                "headline": "Refund Confirmation",
                "recipient_name": customer_name,
                "intro_text": f"Your refund of {amount_display} for booking #{booking.id} ({artist_name}) has been processed via Razorpay.",
                "booking_ref": f"#{booking.id}",
                "artist_name": artist_name,
                "amount_display": amount_display,
                "refund_ref": refund_ref,
                "status_label": "Refund Processed",
                "cta_url": f"{frontend_url}/profile",
            },
            plain_body=(
                f"Hi {customer_name},\n\n"
                f"Your refund of {amount_display} for booking #{booking.id} ({artist_name}) has been processed.\n"
                f"Refund Reference: {refund_ref}\n"
            ),
            booking=booking,
            payment=refund.payment,
            refund=refund,
        )

    if artist_user and artist_user.email:
        _send_tracked_email(
            event_type="refund_success_artist",
            idempotency_key=f"refund_success_artist:refund:{refund.id}:user:{artist_user.id}",
            recipient_user=artist_user,
            recipient_email=artist_user.email,
            subject=f"Refund / Payment Adjustment — Booking #{booking.id}",
            template_name="emails/refund_success.html",
            context={
                "headline": "Booking Refund Processed",
                "recipient_name": artist_name,
                "intro_text": f"A refund of {amount_display} for booking #{booking.id} ({customer_name}) has been processed.",
                "booking_ref": f"#{booking.id}",
                "artist_name": artist_name,
                "amount_display": amount_display,
                "refund_ref": refund_ref,
                "status_label": "Refund Processed",
                "cta_url": f"{frontend_url}/profile",
            },
            plain_body=(
                f"Hi {artist_name},\n\n"
                f"Refund of {amount_display} for booking #{booking.id} ({customer_name}) has been processed.\n"
                f"Refund Reference: {refund_ref}\n"
            ),
            booking=booking,
            payment=refund.payment,
            refund=refund,
        )


# ============================================================================
# TEAM BOOKING & MEMBER CONFIRMATION NOTIFICATIONS
# ============================================================================

def _participating_names(tb) -> str:
    names = [m.stage_name for m in tb.participating_members.all()]
    return ", ".join(names)


def notify_team_booking_created(tb) -> None:
    frontend_url = _get_frontend_url()
    customer = tb.customer
    customer_name = _user_display_name(customer)
    event_dt = _format_dt_ist(tb.event_date)
    location = tb.event_location or tb.venue_name or "TBD"
    amount_display = _format_inr(tb.package_price)
    artists_str = _participating_names(tb)

    if customer and customer.email:
        _send_tracked_email(
            event_type="team_booking_created_customer",
            idempotency_key=f"team_booking_created_customer:tb:{tb.id}:user:{customer.id}",
            recipient_user=customer,
            recipient_email=customer.email,
            subject=f"Team Booking Request Submitted — {tb.team.name} (#TB-{tb.id})",
            template_name="emails/team_booking_created.html",
            context={
                "headline": "Team Booking Request Submitted",
                "recipient_name": customer_name,
                "intro_text": f"Your team booking request for {tb.team.name} ({tb.package_name}) has been submitted to the team owner for review.",
                "booking_id": tb.id,
                "team_name": tb.team.name,
                "package_name": tb.package_name,
                "customer_name": customer_name,
                "event_datetime": event_dt,
                "event_location": location,
                "performance_duration": tb.performance_duration,
                "amount_display": amount_display,
                "participating_artists": artists_str,
                "status_label": "Pending Team Owner Review",
                "cta_url": f"{frontend_url}/profile",
                "cta_label": "View Team Bookings",
            },
            plain_body=(
                f"Hi {customer_name},\n\n"
                f"Your Team Booking #TB-{tb.id} for {tb.team.name} ({tb.package_name}) on {event_dt} at {location} has been submitted.\n"
                f"Package Price: {amount_display}\n"
                f"Dashboard: {frontend_url}/profile\n"
            ),
            team_booking=tb,
        )

    owner = getattr(tb.team, "owner", None)
    owner_user = getattr(owner, "user", None)
    if owner_user and owner_user.email:
        _send_tracked_email(
            event_type="team_booking_created_owner",
            idempotency_key=f"team_booking_created_owner:tb:{tb.id}:user:{owner_user.id}",
            recipient_user=owner_user,
            recipient_email=owner_user.email,
            subject=f"New Team Booking Request: {tb.package_name} (#TB-{tb.id})",
            template_name="emails/team_booking_created.html",
            context={
                "headline": "New Team Booking Request",
                "recipient_name": owner.stage_name,
                "intro_text": f"{customer_name} has requested to book {tb.team.name} ({tb.package_name}). Please review and approve or decline.",
                "booking_id": tb.id,
                "team_name": tb.team.name,
                "package_name": tb.package_name,
                "customer_name": customer_name,
                "event_datetime": event_dt,
                "event_location": location,
                "performance_duration": tb.performance_duration,
                "amount_display": amount_display,
                "participating_artists": artists_str,
                "status_label": "Pending Owner Review",
                "cta_url": f"{frontend_url}/profile",
                "cta_label": "Review Team Booking",
            },
            plain_body=(
                f"Hi {owner.stage_name},\n\n"
                f"New team booking request #TB-{tb.id} from {customer_name} for {tb.package_name} on {event_dt}.\n"
                f"Review in your Artist Dashboard: {frontend_url}/profile\n"
            ),
            team_booking=tb,
        )


def notify_team_booking_owner_approved(tb) -> None:
    frontend_url = _get_frontend_url()
    customer = tb.customer
    customer_name = _user_display_name(customer)
    event_dt = _format_dt_ist(tb.event_date)
    location = tb.event_location or tb.venue_name or "TBD"
    artists_str = _participating_names(tb)
    deadline_str = _format_dt_ist(tb.member_confirmation_deadline) if tb.member_confirmation_deadline else ""

    if customer and customer.email:
        _send_tracked_email(
            event_type="team_booking_owner_approved_customer",
            idempotency_key=f"tb_owner_approved_customer:tb:{tb.id}:user:{customer.id}",
            recipient_user=customer,
            recipient_email=customer.email,
            subject=f"Team Owner Approved Request — Awaiting Member Confirmations (#TB-{tb.id})",
            template_name="emails/team_booking_status.html",
            context={
                "headline": "Team Booking Approved by Owner",
                "recipient_name": customer_name,
                "intro_text": f"The owner of {tb.team.name} approved your request for {tb.package_name}. Participating artists have 48 hours to confirm availability.",
                "booking_id": tb.id,
                "team_name": tb.team.name,
                "package_name": tb.package_name,
                "event_datetime": event_dt,
                "event_location": location,
                "participating_artists": artists_str,
                "status_label": "Awaiting Member Confirmations",
                "cta_url": f"{frontend_url}/profile",
                "cta_label": "View Status",
            },
            plain_body=(
                f"Hi {customer_name},\n\n"
                f"The owner of {tb.team.name} approved Team Booking #TB-{tb.id} ({tb.package_name}). "
                f"Participating artists are now confirming availability.\n"
                f"Track status: {frontend_url}/profile\n"
            ),
            team_booking=tb,
        )

    # Notify each non-owner participating artist who has a pending confirmation
    pending_confs = tb.member_confirmations.filter(status="pending").select_related("artist", "artist__user")
    for conf in pending_confs:
        art = conf.artist
        if art.user and art.user.email:
            _send_tracked_email(
                event_type="member_confirmation_request",
                idempotency_key=f"member_confirm_req:conf:{conf.id}:user:{art.user_id}",
                recipient_user=art.user,
                recipient_email=art.user.email,
                subject=f"Action Required: Confirm Team Performance for {tb.team.name} (#TB-{tb.id})",
                template_name="emails/member_confirmation_request.html",
                context={
                    "recipient_name": art.stage_name,
                    "booking_id": tb.id,
                    "team_name": tb.team.name,
                    "package_name": tb.package_name,
                    "event_datetime": event_dt,
                    "event_location": location,
                    "confirmation_deadline": deadline_str,
                    "cta_url": f"{frontend_url}/profile",
                },
                plain_body=(
                    f"Hi {art.stage_name},\n\n"
                    f"Your team owner approved Team Booking #TB-{tb.id} ({tb.team.name} - {tb.package_name}) on {event_dt}.\n"
                    f"Please confirm your availability by {deadline_str}: {frontend_url}/profile\n"
                ),
                team_booking=tb,
            )


def notify_team_booking_owner_rejected(tb) -> None:
    frontend_url = _get_frontend_url()
    customer = tb.customer
    if not customer or not customer.email:
        return
    customer_name = _user_display_name(customer)
    event_dt = _format_dt_ist(tb.event_date)
    location = tb.event_location or tb.venue_name or "TBD"

    _send_tracked_email(
        event_type="team_booking_owner_rejected_customer",
        idempotency_key=f"tb_owner_rejected:tb:{tb.id}:user:{customer.id}",
        recipient_user=customer,
        recipient_email=customer.email,
        subject=f"Team Booking Declined — {tb.team.name} (#TB-{tb.id})",
        template_name="emails/team_booking_status.html",
        context={
            "headline": "Team Booking Declined",
            "recipient_name": customer_name,
            "intro_text": f"The team owner of {tb.team.name} was unable to accept your booking request for {tb.package_name}.",
            "booking_id": tb.id,
            "team_name": tb.team.name,
            "package_name": tb.package_name,
            "event_datetime": event_dt,
            "event_location": location,
            "status_label": "Declined",
            "reason": tb.rejection_reason,
            "cta_url": f"{frontend_url}/teams",
            "cta_label": "Explore Other Teams",
        },
        plain_body=(
            f"Hi {customer_name},\n\n"
            f"The team owner of {tb.team.name} declined Team Booking #TB-{tb.id} ({tb.package_name}).\n"
            f"Reason: {tb.rejection_reason or 'Not specified'}\n"
        ),
        team_booking=tb,
    )


def notify_team_member_rejected(tb, declining_artist) -> None:
    frontend_url = _get_frontend_url()
    customer = tb.customer
    customer_name = _user_display_name(customer)
    event_dt = _format_dt_ist(tb.event_date)
    location = tb.event_location or tb.venue_name or "TBD"
    decliner_name = declining_artist.stage_name if declining_artist else "A team member"

    if customer and customer.email:
        _send_tracked_email(
            event_type="team_member_rejected_customer",
            idempotency_key=f"tb_member_rejected_customer:tb:{tb.id}:user:{customer.id}",
            recipient_user=customer,
            recipient_email=customer.email,
            subject=f"Team Booking Update — Declined (#TB-{tb.id})",
            template_name="emails/team_booking_status.html",
            context={
                "headline": "Team Booking Declined by Member",
                "recipient_name": customer_name,
                "intro_text": f"Team booking #TB-{tb.id} with {tb.team.name} could not proceed because {decliner_name} is unavailable.",
                "booking_id": tb.id,
                "team_name": tb.team.name,
                "package_name": tb.package_name,
                "event_datetime": event_dt,
                "event_location": location,
                "status_label": "Declined",
                "reason": tb.rejection_reason,
                "cta_url": f"{frontend_url}/teams",
                "cta_label": "Explore Other Teams",
            },
            plain_body=(
                f"Hi {customer_name},\n\n"
                f"Team booking #TB-{tb.id} ({tb.team.name}) was declined because {decliner_name} is unavailable.\n"
            ),
            team_booking=tb,
        )

    owner = getattr(tb.team, "owner", None)
    if owner and owner.user and owner.user.email and owner.id != getattr(declining_artist, "id", None):
        _send_tracked_email(
            event_type="team_member_rejected_artist",
            idempotency_key=f"tb_member_rejected_artist:tb:{tb.id}:user:{owner.user_id}",
            recipient_user=owner.user,
            recipient_email=owner.user.email,
            subject=f"Team Member Declined Booking #TB-{tb.id}",
            template_name="emails/team_booking_status.html",
            context={
                "headline": "Team Member Declined Booking",
                "recipient_name": owner.stage_name,
                "intro_text": f"{decliner_name} declined Team Booking #TB-{tb.id} ({tb.package_name}). The booking has been marked as declined.",
                "booking_id": tb.id,
                "team_name": tb.team.name,
                "package_name": tb.package_name,
                "event_datetime": event_dt,
                "event_location": location,
                "status_label": "Declined",
                "reason": tb.rejection_reason,
                "cta_url": f"{frontend_url}/profile",
                "cta_label": "View Team Bookings",
            },
            plain_body=(
                f"Hi {owner.stage_name},\n\n"
                f"{decliner_name} declined Team Booking #TB-{tb.id} ({tb.package_name}) on {event_dt}.\n"
            ),
            team_booking=tb,
        )


def notify_team_booking_all_confirmed(tb) -> None:
    frontend_url = _get_frontend_url()
    customer = tb.customer
    customer_name = _user_display_name(customer)
    event_dt = _format_dt_ist(tb.event_date)
    location = tb.event_location or tb.venue_name or "TBD"
    artists_str = _participating_names(tb)
    amount_display = _format_inr(tb.package_price)
    deadline_str = _format_dt_ist(tb.payment_deadline) if tb.payment_deadline else ""

    if customer and customer.email:
        _send_tracked_email(
            event_type="team_booking_all_confirmed_customer",
            idempotency_key=f"tb_all_confirmed_customer:tb:{tb.id}:user:{customer.id}",
            recipient_user=customer,
            recipient_email=customer.email,
            subject=f"All Members Confirmed! Complete Payment (#TB-{tb.id})",
            template_name="emails/team_booking_status.html",
            context={
                "headline": "All Team Members Confirmed!",
                "recipient_name": customer_name,
                "intro_text": f"All participating members of {tb.team.name} have confirmed availability! Please complete payment within 24 hours to lock in your date.",
                "booking_id": tb.id,
                "team_name": tb.team.name,
                "package_name": tb.package_name,
                "event_datetime": event_dt,
                "event_location": location,
                "participating_artists": artists_str,
                "amount_display": amount_display,
                "payment_deadline": deadline_str,
                "status_label": "Awaiting Payment",
                "cta_url": f"{frontend_url}/profile",
                "cta_label": "Pay Now",
            },
            plain_body=(
                f"Hi {customer_name},\n\n"
                f"All participating members of {tb.team.name} confirmed Team Booking #TB-{tb.id} ({tb.package_name}).\n"
                f"Amount: {amount_display} | Payment Deadline: {deadline_str}\n"
                f"Complete payment: {frontend_url}/profile\n"
            ),
            team_booking=tb,
        )

    notified = {customer.id} if customer else set()
    for member in tb.participating_members.select_related("user").all():
        if member.user and member.user.email and member.user_id not in notified:
            notified.add(member.user_id)
            _send_tracked_email(
                event_type="team_booking_all_confirmed_artist",
                idempotency_key=f"tb_all_confirmed_artist:tb:{tb.id}:user:{member.user_id}",
                recipient_user=member.user,
                recipient_email=member.user.email,
                subject=f"All Members Confirmed — Awaiting Customer Payment (#TB-{tb.id})",
                template_name="emails/team_booking_status.html",
                context={
                    "headline": "All Team Members Confirmed",
                    "recipient_name": member.stage_name,
                    "intro_text": f"All participating artists for {tb.team.name} ({tb.package_name}) have confirmed! The booking is now awaiting customer payment.",
                    "booking_id": tb.id,
                    "team_name": tb.team.name,
                    "package_name": tb.package_name,
                    "event_datetime": event_dt,
                    "event_location": location,
                    "participating_artists": artists_str,
                    "status_label": "Awaiting Customer Payment",
                    "cta_url": f"{frontend_url}/profile",
                    "cta_label": "View Team Booking",
                },
                plain_body=(
                    f"Hi {member.stage_name},\n\n"
                    f"All team members confirmed Team Booking #TB-{tb.id} ({tb.package_name}) on {event_dt}. Awaiting customer payment.\n"
                ),
                team_booking=tb,
            )


def notify_team_booking_expired(tb, reason_type: str = "payment") -> None:
    frontend_url = _get_frontend_url()
    customer = tb.customer
    customer_name = _user_display_name(customer)
    event_dt = _format_dt_ist(tb.event_date)
    location = tb.event_location or tb.venue_name or "TBD"

    cust_intro = (
        f"The 24-hour payment deadline for Team Booking #TB-{tb.id} ({tb.team.name}) expired, so the date has been released."
        if reason_type == "payment"
        else f"Team Booking #TB-{tb.id} ({tb.team.name}) expired because not all participating members confirmed within 48 hours."
    )
    if customer and customer.email:
        _send_tracked_email(
            event_type="team_booking_expired_customer",
            idempotency_key=f"tb_expired_customer:tb:{tb.id}:user:{customer.id}",
            recipient_user=customer,
            recipient_email=customer.email,
            subject=f"Team Booking Expired — {tb.team.name} (#TB-{tb.id})",
            template_name="emails/team_booking_status.html",
            context={
                "headline": "Team Booking Expired",
                "recipient_name": customer_name,
                "intro_text": cust_intro,
                "booking_id": tb.id,
                "team_name": tb.team.name,
                "package_name": tb.package_name,
                "event_datetime": event_dt,
                "event_location": location,
                "status_label": "Expired",
                "cta_url": f"{frontend_url}/teams",
                "cta_label": "Browse Teams",
            },
            plain_body=f"Hi {customer_name},\n\n{cust_intro}\nBrowse teams: {frontend_url}/teams\n",
            team_booking=tb,
        )

    owner = getattr(tb.team, "owner", None)
    if owner and owner.user and owner.user.email:
        _send_tracked_email(
            event_type="team_booking_expired_artist",
            idempotency_key=f"tb_expired_artist:tb:{tb.id}:user:{owner.user_id}",
            recipient_user=owner.user,
            recipient_email=owner.user.email,
            subject=f"Team Booking Expired (#TB-{tb.id})",
            template_name="emails/team_booking_status.html",
            context={
                "headline": "Team Booking Expired",
                "recipient_name": owner.stage_name,
                "intro_text": f"Team Booking #TB-{tb.id} ({tb.package_name}) on {event_dt} has expired and the reservation was released.",
                "booking_id": tb.id,
                "team_name": tb.team.name,
                "package_name": tb.package_name,
                "event_datetime": event_dt,
                "event_location": location,
                "status_label": "Expired",
                "cta_url": f"{frontend_url}/profile",
                "cta_label": "View Team Dashboard",
            },
            plain_body=f"Hi {owner.stage_name},\n\nTeam Booking #TB-{tb.id} ({tb.package_name}) on {event_dt} has expired.\n",
            team_booking=tb,
        )


def notify_team_booking_cancelled(tb, reason: str = "", refund_amount: Optional[Decimal] = None) -> None:
    frontend_url = _get_frontend_url()
    customer = tb.customer
    customer_name = _user_display_name(customer)
    event_dt = _format_dt_ist(tb.event_date)
    location = tb.event_location or tb.venue_name or "TBD"
    refund_str = _format_inr(refund_amount) if refund_amount and Decimal(refund_amount) > 0 else ""

    if customer and customer.email:
        _send_tracked_email(
            event_type="team_booking_cancelled_customer",
            idempotency_key=f"tb_cancelled_customer:tb:{tb.id}:user:{customer.id}",
            recipient_user=customer,
            recipient_email=customer.email,
            subject=f"Team Booking Cancelled — {tb.team.name} (#TB-{tb.id})",
            template_name="emails/team_booking_status.html",
            context={
                "headline": "Team Booking Cancelled",
                "recipient_name": customer_name,
                "intro_text": f"Your Team Booking #TB-{tb.id} with {tb.team.name} ({tb.package_name}) has been cancelled."
                + (f" Refund amount: {refund_str}." if refund_str else ""),
                "booking_id": tb.id,
                "team_name": tb.team.name,
                "package_name": tb.package_name,
                "event_datetime": event_dt,
                "event_location": location,
                "status_label": "Cancelled",
                "reason": reason,
                "cta_url": f"{frontend_url}/profile",
                "cta_label": "View Bookings",
            },
            plain_body=(
                f"Hi {customer_name},\n\n"
                f"Team Booking #TB-{tb.id} ({tb.team.name} - {tb.package_name}) has been cancelled.\n"
                + (f"Refund Amount: {refund_str}\n" if refund_str else "")
            ),
            team_booking=tb,
        )

    notified = {customer.id} if customer else set()
    if tb.team.owner and tb.team.owner.user and tb.team.owner.user.email:
        owner_user = tb.team.owner.user
        notified.add(owner_user.id)
        _send_tracked_email(
            event_type="team_booking_cancelled_artist",
            idempotency_key=f"tb_cancelled_artist:tb:{tb.id}:user:{owner_user.id}",
            recipient_user=owner_user,
            recipient_email=owner_user.email,
            subject=f"Team Booking Cancelled (#TB-{tb.id})",
            template_name="emails/team_booking_status.html",
            context={
                "headline": "Team Booking Cancelled",
                "recipient_name": tb.team.owner.stage_name,
                "intro_text": f"Team Booking #TB-{tb.id} ({tb.package_name}) for {customer_name} has been cancelled.",
                "booking_id": tb.id,
                "team_name": tb.team.name,
                "package_name": tb.package_name,
                "event_datetime": event_dt,
                "event_location": location,
                "status_label": "Cancelled",
                "reason": reason,
                "cta_url": f"{frontend_url}/profile",
                "cta_label": "View Team Dashboard",
            },
            plain_body=f"Hi {tb.team.owner.stage_name},\n\nTeam Booking #TB-{tb.id} ({tb.package_name}) has been cancelled.\n",
            team_booking=tb,
        )

    for member in tb.participating_members.select_related("user").all():
        if member.user and member.user.email and member.user_id not in notified:
            notified.add(member.user_id)
            _send_tracked_email(
                event_type="team_booking_cancelled_artist",
                idempotency_key=f"tb_cancelled_artist:tb:{tb.id}:user:{member.user_id}",
                recipient_user=member.user,
                recipient_email=member.user.email,
                subject=f"Team Booking Cancelled (#TB-{tb.id})",
                template_name="emails/team_booking_status.html",
                context={
                    "headline": "Team Booking Cancelled",
                    "recipient_name": member.stage_name,
                    "intro_text": f"Team Booking #TB-{tb.id} ({tb.team.name} - {tb.package_name}) on {event_dt} has been cancelled.",
                    "booking_id": tb.id,
                    "team_name": tb.team.name,
                    "package_name": tb.package_name,
                    "event_datetime": event_dt,
                    "event_location": location,
                    "status_label": "Cancelled",
                    "reason": reason,
                    "cta_url": f"{frontend_url}/profile",
                    "cta_label": "View Schedule",
                },
                plain_body=f"Hi {member.stage_name},\n\nTeam Booking #TB-{tb.id} ({tb.team.name}) on {event_dt} has been cancelled.\n",
                team_booking=tb,
            )


def notify_member_confirmation_reminder(confirmation) -> None:
    frontend_url = _get_frontend_url()
    tb = confirmation.team_booking
    art = confirmation.artist
    if not art.user or not art.user.email:
        return
    event_dt = _format_dt_ist(tb.event_date)
    deadline_str = _format_dt_ist(tb.member_confirmation_deadline) if tb.member_confirmation_deadline else ""
    today_key = timezone.localdate().isoformat()

    _send_tracked_email(
        event_type="member_confirmation_reminder",
        idempotency_key=f"member_confirm_rem:conf:{confirmation.id}:user:{art.user_id}:{today_key}",
        recipient_user=art.user,
        recipient_email=art.user.email,
        subject=f"Reminder: Confirm Your Availability for {tb.team.name} (#TB-{tb.id})",
        template_name="emails/member_confirmation_reminder.html",
        context={
            "recipient_name": art.stage_name,
            "booking_id": tb.id,
            "team_name": tb.team.name,
            "package_name": tb.package_name,
            "event_datetime": event_dt,
            "confirmation_deadline": deadline_str,
            "cta_url": f"{frontend_url}/profile",
        },
        plain_body=(
            f"Hi {art.stage_name},\n\n"
            f"Reminder: Please confirm your availability for Team Booking #TB-{tb.id} ({tb.team.name} - {tb.package_name}) on {event_dt}.\n"
            f"Deadline: {deadline_str}\n"
            f"Respond here: {frontend_url}/profile\n"
        ),
        team_booking=tb,
    )


# ============================================================================
# COLLABORATION INVITATION NOTIFICATIONS
# ============================================================================

def notify_collaboration_invitation(invitation, inviter_artist) -> None:
    frontend_url = _get_frontend_url()
    target_artist = invitation.artist
    if not target_artist.user or not target_artist.user.email:
        return

    inviter_name = inviter_artist.stage_name if inviter_artist else invitation.team.owner.stage_name
    # Include updated_at or created_at timestamp so renewed invitations send a fresh email
    ts_token = int((invitation.updated_at or invitation.created_at or timezone.now()).timestamp())

    _send_tracked_email(
        event_type="collaboration_invitation",
        idempotency_key=f"collab_invite:inv:{invitation.id}:user:{target_artist.user_id}:{ts_token}",
        recipient_user=target_artist.user,
        recipient_email=target_artist.user.email,
        subject=f"Collaboration Invitation: Join {invitation.team.name}",
        template_name="emails/collaboration_invitation.html",
        context={
            "recipient_name": target_artist.stage_name,
            "inviter_name": inviter_name,
            "team_name": invitation.team.name,
            "message": invitation.message,
            "cta_url": f"{frontend_url}/profile",
        },
        plain_body=(
            f"Hi {target_artist.stage_name},\n\n"
            f"{inviter_name} invited you to join the collaboration team '{invitation.team.name}' on TalentHire.\n"
            f"Review your invitation: {frontend_url}/profile\n"
        ),
    )


def notify_collaboration_invitation_responded(invitation, accepted: bool) -> None:
    frontend_url = _get_frontend_url()
    owner = getattr(invitation.team, "owner", None)
    if not owner or not owner.user or not owner.user.email:
        return

    member_name = invitation.artist.stage_name
    ts_token = int((invitation.responded_at or timezone.now()).timestamp())
    status_label = "Accepted" if accepted else "Declined"
    headline = f"Collaboration Invitation {status_label}"
    intro = (
        f"{member_name} has accepted your invitation and joined '{invitation.team.name}'."
        if accepted
        else f"{member_name} has declined the invitation to join '{invitation.team.name}'."
    )

    _send_tracked_email(
        event_type="collaboration_status",
        idempotency_key=f"collab_status:inv:{invitation.id}:{status_label.lower()}:{ts_token}",
        recipient_user=owner.user,
        recipient_email=owner.user.email,
        subject=f"{headline}: {invitation.team.name}",
        template_name="emails/collaboration_status.html",
        context={
            "headline": headline,
            "recipient_name": owner.stage_name,
            "intro_text": intro,
            "team_name": invitation.team.name,
            "member_name": member_name,
            "status_label": status_label,
            "cta_url": f"{frontend_url}/profile",
        },
        plain_body=f"Hi {owner.stage_name},\n\n{intro}\nManage your team: {frontend_url}/profile\n",
    )


def send_pending_member_confirmation_reminders(hours_before_deadline: int = 24) -> int:
    """
    Sends reminder emails to participating artists whose TeamBookingMemberConfirmation
    is still 'pending' and whose 48-hour deadline is within `hours_before_deadline`.
    Returns count of reminders processed.
    """
    import datetime
    from app.models import TeamBooking, TeamBookingMemberConfirmation

    now = timezone.now()
    cutoff = now + datetime.timedelta(hours=hours_before_deadline)
    pending = (
        TeamBookingMemberConfirmation.objects.filter(
            status="pending",
            team_booking__status=TeamBooking.Status.PENDING_MEMBER_CONFIRMATIONS,
            team_booking__member_confirmation_deadline__gt=now,
            team_booking__member_confirmation_deadline__lte=cutoff,
        )
        .select_related("team_booking", "team_booking__team", "artist", "artist__user")
    )
    count = 0
    for conf in pending:
        _safe_run(notify_member_confirmation_reminder, conf)
        count += 1
    return count

