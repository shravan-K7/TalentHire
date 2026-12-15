from django.db import transaction
from django.utils import timezone

from app.models import (
    AccountDeactivationRequest,
    Booking,
    Payment,
    Refund,
    TeamBooking,
)


def _user_has_protected_records(user) -> bool:
    """Return True if user has bookings, payments, refunds, or artist/team records that must stay intact."""
    if Booking.objects.filter(customer=user).exists():
        return True
    if TeamBooking.objects.filter(customer=user).exists():
        return True
    if Payment.objects.filter(booking__customer=user).exists() or Payment.objects.filter(team_booking__customer=user).exists():
        return True
    if Refund.objects.filter(booking__customer=user).exists() or Refund.objects.filter(team_booking__customer=user).exists():
        return True
    if hasattr(user, "artist_profile"):
        return True
    return False


def execute_account_deactivation(
    req_obj: AccountDeactivationRequest,
    final_status: str,
    reviewed_by=None,
    admin_notes: str = "",
) -> AccountDeactivationRequest:
    """
    Execute account deletion (or anonymization + permanent disable when financial/booking
    records exist) and update the AccountDeactivationRequest record.
    """
    now = timezone.now()
    with transaction.atomic():
        user = req_obj.user
        if user is not None:
            # Snapshot identity before modifying/deleting user
            if not req_obj.username_snapshot:
                req_obj.username_snapshot = user.username or ""
            if not req_obj.user_email_snapshot:
                req_obj.user_email_snapshot = user.email or ""

            if _user_has_protected_records(user):
                user.is_active = False
                user.first_name = ""
                user.last_name = ""
                user.email = f"deleted_{user.id}@deleted.talenthire.local"
                user.set_unusable_password()
                user.save(update_fields=["is_active", "first_name", "last_name", "email", "password"])
                cust_prof = getattr(user, "customer_profile", None)
                if cust_prof is not None:
                    if cust_prof.profile_image:
                        cust_prof.profile_image.delete(save=False)
                    cust_prof.phone = ""
                    cust_prof.location = ""
                    cust_prof.save(update_fields=["phone", "location"])
                art_prof = getattr(user, "artist_profile", None)
                if art_prof is not None:
                    art_prof.is_active = False
                    art_prof.save(update_fields=["is_active"])
            else:
                req_obj.user = None
                req_obj.save(update_fields=["user", "username_snapshot", "user_email_snapshot"])
                user.delete()

        req_obj.status = final_status
        req_obj.completed_at = now
        if reviewed_by is not None:
            req_obj.reviewed_by = reviewed_by
            req_obj.reviewed_at = now
        if admin_notes:
            req_obj.admin_notes = admin_notes
        req_obj.save()
    return req_obj


def process_due_deactivations(user=None) -> int:
    """
    Auto-delete any PENDING deactivation requests whose 7-day scheduled_deletion_at has passed.
    """
    now = timezone.now()
    qs = AccountDeactivationRequest.objects.filter(
        status=AccountDeactivationRequest.Status.PENDING,
        scheduled_deletion_at__lte=now,
    ).select_related("user")
    if user is not None:
        qs = qs.filter(user=user)

    processed = 0
    for req_obj in list(qs):
        execute_account_deactivation(
            req_obj,
            final_status=AccountDeactivationRequest.Status.AUTO_DELETED,
            admin_notes=req_obj.admin_notes or "Auto-deleted after 7-day review window elapsed.",
        )
        processed += 1
    return processed


def serialize_deactivation_request(req_obj: AccountDeactivationRequest) -> dict:
    now = timezone.now()
    days_remaining = 0
    if req_obj.status == AccountDeactivationRequest.Status.PENDING and req_obj.scheduled_deletion_at:
        delta_secs = (req_obj.scheduled_deletion_at - now).total_seconds()
        days_remaining = max(0, int((delta_secs + 86399) // 86400)) if delta_secs > 0 else 0

    return {
        "id": req_obj.id,
        "user_id": req_obj.user_id,
        "username": req_obj.username_snapshot or (req_obj.user.username if req_obj.user else ""),
        "email": req_obj.user_email_snapshot or (req_obj.user.email if req_obj.user else ""),
        "role": req_obj.user_role_snapshot,
        "reason": req_obj.reason,
        "status": req_obj.status,
        "status_display": req_obj.get_status_display(),
        "requested_at": req_obj.requested_at.isoformat() if req_obj.requested_at else None,
        "scheduled_deletion_at": req_obj.scheduled_deletion_at.isoformat() if req_obj.scheduled_deletion_at else None,
        "days_remaining": days_remaining,
        "reviewed_by": req_obj.reviewed_by.username if req_obj.reviewed_by else None,
        "reviewed_at": req_obj.reviewed_at.isoformat() if req_obj.reviewed_at else None,
        "admin_notes": req_obj.admin_notes,
        "completed_at": req_obj.completed_at.isoformat() if req_obj.completed_at else None,
    }
