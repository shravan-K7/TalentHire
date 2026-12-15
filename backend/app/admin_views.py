"""
Admin Views for TalentHire Administration Platform.
Provides secure, staff-only REST endpoints for complete platform management:
- Overview KPIs & Analytics
- User Management (Customers & Artists)
- Artist Verification Queue & Review
- Booking Management & Lifecycle
- Financial Management, Razorpay Transactions, Commission & Refunds
- Platform Categories
- Complaints & Customer Support Disputes
- Reviews & Ratings Moderation
- Platform Announcements & Notifications
- AI Chatbot Monitoring & Knowledge Base
- Reports & CSV Data Export
- System Settings & Platform Activity Logs
"""

import csv
import json
import logging
from datetime import datetime, timedelta
from decimal import Decimal
from functools import wraps
from typing import Any, Dict, List
from zoneinfo import ZoneInfo

from django.conf import settings
from django.contrib.auth import get_user_model
from django.db import transaction
from django.db.models import Avg, Count, Q, Sum
from django.db.models.functions import TruncDate, TruncMonth
from django.http import HttpResponse, JsonResponse
from django.utils import timezone
from django.views.decorators.csrf import csrf_protect
from django.views.decorators.http import require_GET, require_POST, require_http_methods

from app.models import (
    ArtistAvailability,
    ArtistProfile,
    Booking,
    BookingCancellation,
    Category,
    ChatMessage,
    ChatSession,
    ChatbotErrorLog,
    CollaborationPackage,
    CollaborationTeam,
    CollaborationTeamMember,
    ContactMessage,
    CustomerProfile,
    Notification,
    Payment,
    Portfolio,
    Refund,
    ReschedulingRequest,
    Review,
    SupportMessage,
    SupportTicket,
)
from app.services.support_service import (
    notify_artist_ticket_reply,
    notify_artist_ticket_status,
    serialize_support_ticket,
    validate_support_attachment,
)

User = get_user_model()
logger = logging.getLogger(__name__)
KOLKATA_TZ = ZoneInfo("Asia/Kolkata")


def admin_required(view_func):
    """Decorator ensuring request is made by an authenticated staff or superuser."""
    @wraps(view_func)
    def _wrapped(request, *args, **kwargs):
        if not request.user.is_authenticated:
            return JsonResponse({"error": "Authentication required."}, status=401)
        if not (request.user.is_staff or request.user.is_superuser):
            return JsonResponse({"error": "Administrator privileges required."}, status=403)
        return view_func(request, *args, **kwargs)
    return _wrapped


# ============================================================================
# 1. OVERVIEW & KPI METRICS
# ============================================================================

@require_GET
@admin_required
def admin_overview_view(request):
    """
    Returns real-time platform statistics matching the Admin Dashboard UI design:
    - KPI cards: Total users, Artists, Customers, Total bookings, Pending verifications, Successful payments, Total commission
    - Monthly booking trends (last 6 months)
    - Monthly commission trends (last 6 months)
    - Recent bookings table
    - Pending action items
    - Recent user registrations
    - Recent platform activity
    """
    now = timezone.now().astimezone(KOLKATA_TZ)

    # 1. User metrics
    total_users = User.objects.count()
    artists_count = ArtistProfile.objects.count()
    customers_count = User.objects.filter(is_staff=False).exclude(
        id__in=ArtistProfile.objects.values_list("user_id", flat=True)
    ).count()
    verified_artists = ArtistProfile.objects.filter(is_verified=True).count()
    pending_verifications = ArtistProfile.objects.filter(is_verified=False).count()

    # 2. Booking metrics
    total_bookings = Booking.objects.count()
    confirmed_bookings = Booking.objects.filter(
        status__in=[Booking.Status.ACCEPTED, Booking.Status.COMPLETED]
    ).count()

    # 3. Payment metrics
    successful_payments = Payment.objects.filter(status=Payment.Status.SUCCESS).count()
    commission_total = (
        Payment.objects.filter(status=Payment.Status.SUCCESS).aggregate(
            total=Sum("commission_amount")
        )["total"]
        or Decimal("0.00")
    )
    volume_total = (
        Payment.objects.filter(status=Payment.Status.SUCCESS).aggregate(
            total=Sum("amount")
        )["total"]
        or Decimal("0.00")
    )

    # 4. Generate 6-month historical monthly trends
    booking_trends = []
    commission_trends = []

    for i in range(5, -1, -1):
        # Calculate year and month for 6 months back
        m_year = now.year
        m_month = now.month - i
        while m_month <= 0:
            m_month += 12
            m_year -= 1

        month_start = datetime(m_year, m_month, 1, 0, 0, 0, tzinfo=KOLKATA_TZ)
        if m_month == 12:
            next_month_start = datetime(m_year + 1, 1, 1, 0, 0, 0, tzinfo=KOLKATA_TZ)
        else:
            next_month_start = datetime(m_year, m_month + 1, 1, 0, 0, 0, tzinfo=KOLKATA_TZ)

        month_label = month_start.strftime("%b")

        m_bookings_count = Booking.objects.filter(
            created_at__gte=month_start,
            created_at__lt=next_month_start,
        ).count()

        m_comm_sum = Payment.objects.filter(
            status=Payment.Status.SUCCESS,
            created_at__gte=month_start,
            created_at__lt=next_month_start,
        ).aggregate(total=Sum("commission_amount"))["total"] or Decimal("0.00")

        booking_trends.append({
            "month": month_label,
            "year": m_year,
            "count": m_bookings_count,
        })
        commission_trends.append({
            "month": month_label,
            "year": m_year,
            "amount": float(m_comm_sum),
            "amount_thousands": round(float(m_comm_sum) / 1000, 1),
        })

    # 5. Recent bookings (last 5)
    recent_bookings_qs = (
        Booking.objects.select_related("customer", "artist", "payment")
        .order_by("-created_at")[:5]
    )
    recent_bookings = []
    for b in recent_bookings_qs:
        recent_bookings.append({
            "id": f"#BK-{b.id:04d}",
            "raw_id": b.id,
            "customer": b.customer.get_full_name() or b.customer.username,
            "artist": b.artist.stage_name,
            "event_type": b.event_type,
            "event_date": b.event_date.astimezone(KOLKATA_TZ).strftime("%d %b %Y"),
            "amount": float(b.agreed_price) if b.agreed_price else 0.0,
            "status": b.status.capitalize(),
            "payment_status": b.payment.status.capitalize() if hasattr(b, "payment") and b.payment else "Unpaid",
        })

    # 6. Pending actions
    pending_refunds_count = Refund.objects.filter(
        status=Refund.Status.PENDING
    ).count()
    open_complaints_count = Notification.objects.filter(
        notification_type=Notification.NotificationType.GENERAL,
        title__istartswith="Support Request",
    ).exclude(title__icontains="[Resolved]").count()
    flagged_reviews_count = Review.objects.filter(rating__lte=2).count()

    open_support_tickets = SupportTicket.objects.filter(
        status__in=[
            SupportTicket.Status.OPEN,
            SupportTicket.Status.IN_PROGRESS,
            SupportTicket.Status.AWAITING_RESPONSE,
        ]
    ).count()

    from .models import AccountDeactivationRequest
    from .services.deactivation_service import process_due_deactivations
    process_due_deactivations()
    pending_deactivation_requests = AccountDeactivationRequest.objects.filter(
        status=AccountDeactivationRequest.Status.PENDING
    ).count()

    pending_actions = {
        "artist_verifications": pending_verifications,
        "refund_requests": pending_refunds_count,
        "open_complaints": open_complaints_count,
        "open_support_tickets": open_support_tickets,
        "flagged_reviews": flagged_reviews_count,
        "deactivation_requests": pending_deactivation_requests,
    }

    # 7. Recent registrations (last 4-5)
    recent_users_qs = User.objects.order_by("-date_joined")[:4]
    recent_registrations = []
    for u in recent_users_qs:
        artist_prof = getattr(u, "artist_profile", None)
        cust_prof = getattr(u, "customer_profile", None)

        if artist_prof:
            role = "Artist"
            subtitle = f"Artist · {artist_prof.category.name if artist_prof.category else 'Performer'} · {artist_prof.location or 'India'}"
            status_badge = "Verified" if artist_prof.is_verified else "Unverified"
        elif u.is_staff or u.is_superuser:
            role = "Admin"
            subtitle = "Platform Administrator"
            status_badge = "Active"
        else:
            role = "Customer"
            subtitle = f"Customer · {cust_prof.location if cust_prof and cust_prof.location else 'India'}"
            status_badge = "Active" if u.is_active else "Inactive"

        recent_registrations.append({
            "id": u.id,
            "name": u.get_full_name() or u.username,
            "username": u.username,
            "email": u.email,
            "role": role,
            "subtitle": subtitle,
            "status": status_badge,
            "date_joined": u.date_joined.astimezone(KOLKATA_TZ).strftime("%d %b %Y"),
        })

    # 8. Recent activity
    recent_activity = []
    # Collect recent events from bookings, payments, and notifications
    for b in Booking.objects.select_related("customer", "artist").order_by("-created_at")[:3]:
        recent_activity.append({
            "id": f"b_{b.id}",
            "text": f"New booking #{b.id} for {b.artist.stage_name} by {b.customer.username}",
            "time": _format_relative_time(b.created_at),
            "type": "booking",
            "timestamp": b.created_at,
        })

    for p in Payment.objects.select_related("booking__artist").filter(status=Payment.Status.SUCCESS).order_by("-created_at")[:3]:
        recent_activity.append({
            "id": f"p_{p.id}",
            "text": f"Payment of ₹{float(p.amount):,.0f} captured for booking #{p.booking_id}",
            "time": _format_relative_time(p.created_at),
            "type": "payment",
            "timestamp": p.created_at,
        })

    for a in ArtistProfile.objects.filter(is_verified=True).order_by("-id")[:2]:
        recent_activity.append({
            "id": f"a_{a.id}",
            "text": f"Artist verified: {a.stage_name}",
            "time": "Recently",
            "type": "verification",
            "timestamp": now,
        })

    for r in Refund.objects.order_by("-created_at")[:2]:
        recent_activity.append({
            "id": f"r_{r.id}",
            "text": f"Refund of ₹{float(r.amount):,.0f} for booking #{r.booking_id} ({r.status})",
            "time": _format_relative_time(r.created_at),
            "type": "refund",
            "timestamp": r.created_at,
        })

    # Sort combined activity by timestamp descending
    recent_activity.sort(key=lambda x: x["timestamp"], reverse=True)
    # Remove internal timestamp object for JSON serialization
    for item in recent_activity:
        item.pop("timestamp", None)
    recent_activity = recent_activity[:6]

    return JsonResponse({
        "success": True,
        "kpis": {
            "total_users": total_users,
            "total_artists": artists_count,
            "total_customers": customers_count,
            "total_bookings": total_bookings,
            "confirmed_bookings": confirmed_bookings,
            "pending_verifications": pending_verifications,
            "successful_payments": successful_payments,
            "total_commission": float(commission_total),
            "total_volume": float(volume_total),
        },
        "booking_trends": booking_trends,
        "monthly_commission": commission_trends,
        "recent_bookings": recent_bookings,
        "pending_actions": pending_actions,
        "recent_registrations": recent_registrations,
        "recent_activity": recent_activity,
    })


# ============================================================================
# 2. USER MANAGEMENT
# ============================================================================

@require_GET
@admin_required
def admin_users_list_view(request):
    """
    Search and filter platform users:
    Query params: search, role (all, customer, artist, admin), status (all, active, inactive), page, page_size
    """
    search = request.GET.get("search", "").strip()
    role_filter = request.GET.get("role", "all").strip().lower()
    status_filter = request.GET.get("status", "all").strip().lower()

    qs = User.objects.all().order_by("-date_joined")

    if search:
        qs = qs.filter(
            Q(username__icontains=search)
            | Q(email__icontains=search)
            | Q(first_name__icontains=search)
            | Q(last_name__icontains=search)
            | Q(artist_profile__stage_name__icontains=search)
            | Q(artist_profile__phone__icontains=search)
            | Q(customer_profile__phone__icontains=search)
        )

    if role_filter == "artist":
        qs = qs.filter(artist_profile__isnull=False)
    elif role_filter == "customer":
        qs = qs.filter(artist_profile__isnull=True, is_staff=False)
    elif role_filter == "admin":
        qs = qs.filter(Q(is_staff=True) | Q(is_superuser=True))

    if status_filter == "active":
        qs = qs.filter(is_active=True)
    elif status_filter == "inactive":
        qs = qs.filter(is_active=False)

    total_count = qs.count()

    try:
        page = max(1, int(request.GET.get("page", 1)))
        page_size = min(100, max(5, int(request.GET.get("page_size", 20))))
    except ValueError:
        page = 1
        page_size = 20

    start = (page - 1) * page_size
    users_slice = qs[start : start + page_size]

    results = []
    for u in users_slice:
        artist_prof = getattr(u, "artist_profile", None)
        cust_prof = getattr(u, "customer_profile", None)

        if artist_prof:
            role = "artist"
            display_name = artist_prof.stage_name
            phone = artist_prof.phone
            location = artist_prof.location
            is_verified = artist_prof.is_verified
            category = artist_prof.category.name if artist_prof.category else ""
            bookings_count = artist_prof.bookings.count()
        elif u.is_staff or u.is_superuser:
            role = "admin"
            display_name = u.get_full_name() or u.username
            phone = ""
            location = "System"
            is_verified = True
            category = ""
            bookings_count = 0
        else:
            role = "customer"
            display_name = u.get_full_name() or u.username
            phone = cust_prof.phone if cust_prof else ""
            location = cust_prof.location if cust_prof else ""
            is_verified = cust_prof.is_verified if cust_prof else True
            category = ""
            bookings_count = u.bookings.count()

        results.append({
            "id": u.id,
            "username": u.username,
            "email": u.email,
            "name": display_name,
            "role": role,
            "phone": phone,
            "location": location,
            "category": category,
            "is_active": u.is_active,
            "is_verified": is_verified,
            "bookings_count": bookings_count,
            "date_joined": u.date_joined.astimezone(KOLKATA_TZ).strftime("%d %b %Y, %I:%M %p"),
        })

    return JsonResponse({
        "success": True,
        "users": results,
        "total_count": total_count,
        "page": page,
        "page_size": page_size,
        "total_pages": (total_count + page_size - 1) // page_size if total_count > 0 else 1,
    })


@csrf_protect
@require_POST
@admin_required
def admin_toggle_user_status_view(request, user_id):
    """
    Activate, deactivate, or suspend a user account.
    """
    if request.user.id == user_id:
        return JsonResponse({"error": "Cannot deactivate your own administrator account."}, status=400)

    try:
        user_to_toggle = User.objects.get(id=user_id)
    except User.DoesNotExist:
        return JsonResponse({"error": "User not found."}, status=404)

    user_to_toggle.is_active = not user_to_toggle.is_active
    user_to_toggle.save()

    artist_prof = getattr(user_to_toggle, "artist_profile", None)
    if artist_prof:
        artist_prof.is_active = user_to_toggle.is_active
        artist_prof.save()

    status_str = "activated" if user_to_toggle.is_active else "deactivated"
    return JsonResponse({
        "success": True,
        "message": f"User {user_to_toggle.username} has been {status_str}.",
        "is_active": user_to_toggle.is_active,
    })


# ============================================================================
# 3. ARTIST MANAGEMENT & VERIFICATION QUEUE
# ============================================================================

@require_GET
@admin_required
def admin_artists_list_view(request):
    """
    Detailed performing artists listing with verification and performance metrics.
    """
    search = request.GET.get("search", "").strip()
    status_filter = request.GET.get("status", "all").strip().lower()
    category_id = request.GET.get("category_id")

    qs = ArtistProfile.objects.select_related("user", "category").order_by("-id")

    if search:
        qs = qs.filter(
            Q(stage_name__icontains=search)
            | Q(location__icontains=search)
            | Q(user__email__icontains=search)
            | Q(user__username__icontains=search)
        )

    if category_id:
        try:
            qs = qs.filter(category_id=int(category_id))
        except ValueError:
            pass

    if status_filter == "verified":
        qs = qs.filter(is_verified=True)
    elif status_filter == "pending":
        qs = qs.filter(is_verified=False)
    elif status_filter == "inactive":
        qs = qs.filter(is_active=False)

    total_count = qs.count()
    artists = []
    for a in qs[:100]:
        avg_rating = a.reviews.aggregate(avg=Avg("rating"))["avg"] or 0.0
        bookings_count = a.bookings.count()
        artists.append({
            "id": a.id,
            "user_id": a.user_id,
            "stage_name": a.stage_name,
            "username": a.user.username,
            "email": a.user.email,
            "phone": a.phone,
            "category": a.category.name if a.category else "Uncategorized",
            "category_id": a.category_id,
            "location": a.location,
            "starting_price": float(a.starting_price) if a.starting_price else 0.0,
            "is_verified": a.is_verified,
            "is_active": a.is_active,
            "rejection_notes": a.rejection_notes or "",
            "rating": round(float(avg_rating), 1),
            "reviews_count": a.reviews.count(),
            "bookings_count": bookings_count,
            "date_joined": a.user.date_joined.astimezone(KOLKATA_TZ).strftime("%d %b %Y"),
        })

    return JsonResponse({
        "success": True,
        "artists": artists,
        "total_count": total_count,
    })


@require_GET
@admin_required
def admin_verification_queue_view(request):
    """
    Returns unverified artist profiles awaiting administrator review.
    """
    pending = ArtistProfile.objects.filter(is_verified=False).select_related("user", "category").order_by("id")
    results = []
    for a in pending:
        portfolio_items = []
        for p in a.portfolio_items.all()[:5]:
            media_url = ""
            if p.media_file:
                media_url = p.media_file.url
            elif p.thumbnail:
                media_url = p.thumbnail.url
            elif p.thumbnail_url:
                media_url = p.thumbnail_url
            elif p.media_url:
                media_url = p.media_url

            portfolio_items.append({
                "id": p.id,
                "media_type": getattr(p, "item_type", "photo"),
                "caption": getattr(p, "title", "") or getattr(p, "description", ""),
                "is_featured": getattr(p, "is_featured", False),
                "url": media_url,
            })

        results.append({
            "id": a.id,
            "user_id": a.user_id,
            "stage_name": a.stage_name,
            "username": a.user.username,
            "email": a.user.email,
            "phone": a.phone,
            "category": a.category.name if a.category else "Uncategorized",
            "location": a.location,
            "starting_price": float(a.starting_price) if a.starting_price else 0.0,
            "bio": a.bio,
            "gender": a.gender,
            "portfolio": portfolio_items,
            "registered_at": a.user.date_joined.astimezone(KOLKATA_TZ).strftime("%d %b %Y, %I:%M %p"),
            "rejection_notes": a.rejection_notes or "",
        })

    return JsonResponse({
        "success": True,
        "pending_verifications": results,
        "count": len(results),
    })


@csrf_protect
@require_POST
@admin_required
def admin_artist_verify_action_view(request, artist_id):
    """
    Approve or reject an artist's verification application.
    POST body: {"action": "approve" | "reject", "reason": "optional reason for rejection"}
    """
    try:
        artist = ArtistProfile.objects.select_related("user").get(id=artist_id)
    except ArtistProfile.DoesNotExist:
        return JsonResponse({"error": "Artist profile not found."}, status=404)

    try:
        data = json.loads(request.body)
    except (json.JSONDecodeError, UnicodeDecodeError):
        return JsonResponse({"error": "Invalid JSON body."}, status=400)

    action = data.get("action", "").strip().lower()
    reason = data.get("reason", "").strip()

    if action == "approve":
        artist.is_verified = True
        artist.rejection_notes = ""
        artist.save(update_fields=["is_verified", "rejection_notes"])

        Notification.objects.create(
            user=artist.user,
            title="Profile Verified! 🎉",
            message="Congratulations! Your performing artist profile has been reviewed and verified by TalentHire. Your verified badge is now active.",
            notification_type=Notification.NotificationType.GENERAL,
        )
        return JsonResponse({
            "success": True,
            "message": f"{artist.stage_name} has been verified successfully.",
            "is_verified": True,
            "rejection_notes": "",
        })

    elif action == "reject":
        rejection_reason = reason if reason else "Your artist verification application could not be approved at this time. Please update your portfolio and contact support."
        artist.is_verified = False
        artist.rejection_notes = rejection_reason
        artist.save(update_fields=["is_verified", "rejection_notes"])

        rejection_msg = f"Profile verification update: {reason}" if reason else rejection_reason
        Notification.objects.create(
            user=artist.user,
            title="Verification Update",
            message=rejection_msg,
            notification_type=Notification.NotificationType.GENERAL,
        )
        return JsonResponse({
            "success": True,
            "message": f"Verification for {artist.stage_name} rejected.",
            "is_verified": False,
            "rejection_notes": rejection_reason,
        })
    else:
        return JsonResponse({"error": "Invalid action. Use 'approve' or 'reject'."}, status=400)


# ============================================================================
# 4. BOOKING MANAGEMENT
# ============================================================================

@require_GET
@admin_required
def admin_bookings_list_view(request):
    """
    List all bookings across the platform with filtering by status, search, and date.
    """
    search = request.GET.get("search", "").strip()
    status_filter = request.GET.get("status", "all").strip().lower()
    from_date_str = request.GET.get("from_date")
    to_date_str = request.GET.get("to_date")

    qs = Booking.objects.select_related("customer", "artist", "payment").order_by("-created_at")

    if search:
        qs = qs.filter(
            Q(id__icontains=search)
            | Q(customer__username__icontains=search)
            | Q(customer__first_name__icontains=search)
            | Q(customer__last_name__icontains=search)
            | Q(artist__stage_name__icontains=search)
            | Q(event_type__icontains=search)
            | Q(city__icontains=search)
        )

    if status_filter != "all" and status_filter in dict(Booking.Status.choices):
        qs = qs.filter(status=status_filter)

    if from_date_str:
        try:
            from_dt = datetime.strptime(from_date_str, "%Y-%m-%d").replace(tzinfo=KOLKATA_TZ)
            qs = qs.filter(event_date__gte=from_dt)
        except ValueError:
            pass

    if to_date_str:
        try:
            to_dt = datetime.strptime(to_date_str, "%Y-%m-%d").replace(hour=23, minute=59, second=59, tzinfo=KOLKATA_TZ)
            qs = qs.filter(event_date__lte=to_dt)
        except ValueError:
            pass

    total_count = qs.count()

    try:
        page = max(1, int(request.GET.get("page", 1)))
        page_size = min(100, max(5, int(request.GET.get("page_size", 20))))
    except ValueError:
        page = 1
        page_size = 20

    start = (page - 1) * page_size
    bookings_slice = qs[start : start + page_size]

    results = []
    for b in bookings_slice:
        payment = getattr(b, "payment", None)
        payment_status = payment.status.capitalize() if payment else "Unpaid"

        results.append({
            "id": f"#BK-{b.id:04d}",
            "raw_id": b.id,
            "customer_id": b.customer_id,
            "customer_name": b.customer.get_full_name() or b.customer.username,
            "customer_email": b.customer.email,
            "customer_phone": b.customer_phone,
            "artist_id": b.artist_id,
            "artist_name": b.artist.stage_name,
            "artist_category": b.artist.category.name if b.artist.category else "Performer",
            "event_type": b.event_type,
            "event_date": b.event_date.astimezone(KOLKATA_TZ).strftime("%d %b %Y, %I:%M %p"),
            "event_date_raw": b.event_date.isoformat(),
            "event_location": b.event_location or b.city or "Kerala, India",
            "venue_name": b.venue_name,
            "amount": float(b.agreed_price) if b.agreed_price else 0.0,
            "status": b.status,
            "payment_status": payment_status,
            "created_at": b.created_at.astimezone(KOLKATA_TZ).strftime("%d %b %Y"),
        })

    return JsonResponse({
        "success": True,
        "bookings": results,
        "total_count": total_count,
        "page": page,
        "page_size": page_size,
        "total_pages": (total_count + page_size - 1) // page_size if total_count > 0 else 1,
    })


@require_GET
@admin_required
def admin_booking_detail_view(request, booking_id):
    """
    Returns full lifecycle details for an individual booking.
    """
    booking = (
        Booking.objects.filter(id=booking_id)
        .select_related("customer", "artist__user", "artist__category", "payment")
        .first()
    )
    if not booking:
        return JsonResponse({"error": "Booking not found."}, status=404)

    payment = getattr(booking, "payment", None)
    cancellation = getattr(booking, "cancellation", None)

    return JsonResponse({
        "success": True,
        "booking": {
            "id": f"#BK-{booking.id:04d}",
            "raw_id": booking.id,
            "status": booking.status,
            "event_type": booking.event_type,
            "event_date": booking.event_date.astimezone(KOLKATA_TZ).strftime("%d %b %Y, %I:%M %p"),
            "event_location": booking.event_location,
            "venue_name": booking.venue_name,
            "event_area": booking.event_area,
            "city": booking.city,
            "state": booking.state,
            "country": booking.country,
            "latitude": str(booking.latitude) if booking.latitude else None,
            "longitude": str(booking.longitude) if booking.longitude else None,
            "google_maps_url": booking.google_maps_url,
            "location_instructions": booking.location_instructions,
            "customer_phone": booking.customer_phone,
            "performance_duration": booking.performance_duration,
            "expected_audience_size": booking.expected_audience_size,
            "customer_budget": float(booking.customer_budget) if booking.customer_budget else None,
            "agreed_price": float(booking.agreed_price) if booking.agreed_price else 0.0,
            "customer": {
                "id": booking.customer.id,
                "username": booking.customer.username,
                "name": booking.customer.get_full_name() or booking.customer.username,
                "email": booking.customer.email,
            },
            "artist": {
                "id": booking.artist.id,
                "stage_name": booking.artist.stage_name,
                "category": booking.artist.category.name if booking.artist.category else "",
                "phone": booking.artist.phone,
                "email": booking.artist.user.email,
            },
            "payment": {
                "id": payment.id if payment else None,
                "amount": float(payment.amount) if payment else None,
                "commission_amount": float(payment.commission_amount) if payment else None,
                "artist_amount": float(payment.artist_amount) if payment else None,
                "status": payment.status if payment else "Unpaid",
                "razorpay_order_id": payment.razorpay_order_id if payment else "",
                "transaction_id": payment.transaction_id if payment else "",
            } if payment else None,
            "cancellation": {
                "cancelled_by": cancellation.cancelled_by,
                "reason": cancellation.reason,
                "refund_amount": float(cancellation.refund_amount) if cancellation.refund_amount else 0.0,
                "created_at": cancellation.created_at.astimezone(KOLKATA_TZ).strftime("%d %b %Y"),
            } if cancellation else None,
            "created_at": booking.created_at.astimezone(KOLKATA_TZ).strftime("%d %b %Y, %I:%M %p"),
        }
    })


# ============================================================================
# 5. FINANCIAL MANAGEMENT (TRANSACTIONS, COMMISSIONS, REFUNDS)
# ============================================================================

@require_GET
@admin_required
def admin_transactions_list_view(request):
    """
    List transactions, Razorpay IDs, 8% platform commissions, and 92% artist earnings.
    """
    search = request.GET.get("search", "").strip()
    status_filter = request.GET.get("status", "all").strip().lower()

    qs = Payment.objects.select_related(
        "booking__customer", "booking__artist",
        "team_booking__customer", "team_booking__team"
    ).order_by("-created_at")

    if search:
        qs = qs.filter(
            Q(razorpay_order_id__icontains=search)
            | Q(transaction_id__icontains=search)
            | Q(booking__customer__username__icontains=search)
            | Q(booking__artist__stage_name__icontains=search)
            | Q(team_booking__customer__username__icontains=search)
            | Q(team_booking__team__name__icontains=search)
        )

    if status_filter != "all" and status_filter in dict(Payment.Status.choices):
        qs = qs.filter(status=status_filter)

    total_count = qs.count()
    successful_qs = Payment.objects.filter(status=Payment.Status.SUCCESS)

    total_volume = successful_qs.aggregate(t=Sum("amount"))["t"] or Decimal("0.00")
    total_commission = successful_qs.aggregate(t=Sum("commission_amount"))["t"] or Decimal("0.00")
    total_artist_payout = successful_qs.aggregate(t=Sum("artist_amount"))["t"] or Decimal("0.00")

    payments = []
    for p in qs[:100]:
        if p.team_booking_id:
            tb = p.team_booking
            booking_ref = f"#TB-{tb.id:04d}"
            raw_bid = tb.id
            cust_name = tb.customer.get_full_name() or tb.customer.username
            art_name = f"{tb.team.name} (Team)"
        elif p.booking_id:
            booking_ref = f"#BK-{p.booking_id:04d}"
            raw_bid = p.booking_id
            cust_name = p.booking.customer.get_full_name() or p.booking.customer.username
            art_name = p.booking.artist.stage_name
        else:
            booking_ref = f"#PAY-{p.id}"
            raw_bid = p.id
            cust_name = "Unknown"
            art_name = "Unknown"

        payments.append({
            "id": p.id,
            "booking_id": booking_ref,
            "raw_booking_id": raw_bid,
            "is_team_booking": bool(p.team_booking_id),
            "customer": cust_name,
            "artist": art_name,
            "total_amount": float(p.amount),
            "commission_amount": float(p.commission_amount),
            "artist_amount": float(p.artist_amount),
            "razorpay_order_id": p.razorpay_order_id,
            "transaction_id": p.transaction_id,
            "status": p.status,
            "created_at": p.created_at.astimezone(KOLKATA_TZ).strftime("%d %b %Y, %I:%M %p"),
        })

    return JsonResponse({
        "success": True,
        "transactions": payments,
        "total_count": total_count,
        "summary": {
            "total_volume": float(total_volume),
            "total_commission": float(total_commission),
            "total_artist_payout": float(total_artist_payout),
            "successful_count": successful_qs.count(),
        }
    })


@require_GET
@admin_required
def admin_refunds_list_view(request):
    """
    List refund records (individual & team bookings), amounts, statuses, and Razorpay refund IDs.
    """
    refunds = Refund.objects.select_related(
        "booking__customer", "booking__artist",
        "team_booking__customer", "team_booking__team"
    ).order_by("-created_at")[:100]
    results = []
    for r in refunds:
        if r.team_booking_id:
            tb = r.team_booking
            booking_ref = f"#TB-{tb.id:04d}"
            cust_name = tb.customer.get_full_name() or tb.customer.username
            art_name = f"{tb.team.name} (Team)"
        elif r.booking_id:
            booking_ref = f"#BK-{r.booking_id:04d}"
            cust_name = r.booking.customer.get_full_name() or r.booking.customer.username
            art_name = r.booking.artist.stage_name
        else:
            booking_ref = f"#RF-{r.id}"
            cust_name = "Unknown"
            art_name = "Unknown"

        results.append({
            "id": r.id,
            "booking_id": booking_ref,
            "raw_team_booking_id": r.team_booking_id,
            "is_team_booking": bool(r.team_booking_id),
            "customer": cust_name,
            "artist": art_name,
            "amount": float(r.amount),
            "status": r.status,
            "razorpay_refund_id": r.razorpay_refund_id or "N/A",
            "reason": r.reason,
            "failure_reason": r.failure_reason,
            "created_at": r.created_at.astimezone(KOLKATA_TZ).strftime("%d %b %Y, %I:%M %p"),
        })

    return JsonResponse({
        "success": True,
        "refunds": results,
        "total_count": len(results),
    })


@require_GET
@admin_required
def admin_team_cancellations_list_view(request):
    """
    List TeamBookingCancellation audit & approval records for admin review.
    """
    from app.models import TeamBookingCancellation
    qs = TeamBookingCancellation.objects.select_related(
        "team_booking__team",
        "team_booking__customer",
        "requested_by_user",
        "reviewed_by_user",
        "refund",
    ).order_by("-created_at")[:100]

    results = []
    for c in qs:
        tb = c.team_booking
        results.append({
            "id": c.id,
            "team_booking_id": tb.id,
            "booking_ref": f"#TB-{tb.id:04d}",
            "team_name": tb.team.name if tb.team else "",
            "package_name": tb.package_name,
            "booking_status": tb.status,
            "customer": tb.customer.get_full_name() or tb.customer.username,
            "cancelled_by": c.cancelled_by,
            "status": c.status,
            "reason": c.reason,
            "decision_note": c.decision_note,
            "policy_applied": c.policy_applied,
            "refund_percentage": str(c.refund_percentage),
            "paid_amount": str(c.paid_amount),
            "refund_amount": str(c.refund_amount),
            "retained_amount": str(c.retained_amount),
            "platform_fee": str(c.platform_fee),
            "artist_payout": str(c.artist_payout),
            "refund_status": c.refund.status if c.refund else None,
            "razorpay_refund_id": c.refund.razorpay_refund_id if c.refund else None,
            "reviewed_by": (c.reviewed_by_user.get_full_name() or c.reviewed_by_user.username) if c.reviewed_by_user else None,
            "created_at": c.created_at.astimezone(KOLKATA_TZ).strftime("%d %b %Y, %I:%M %p"),
        })

    return JsonResponse({
        "success": True,
        "cancellations": results,
        "total_count": len(results),
    })


@require_GET
@admin_required
def admin_team_reconciliation_view(request):
    """
    Returns immutable TeamBookingFinancialLedger entries (commission credits & reversals)
    and booking-wise financial reconciliation for TeamBookings.
    """
    from app.models import TeamBookingFinancialLedger, TeamBooking
    ledger_qs = TeamBookingFinancialLedger.objects.select_related(
        "team_booking__team",
        "payment",
        "refund",
        "artist",
    ).order_by("-created_at", "-id")[:100]

    ledger_entries = [
        {
            "id": le.id,
            "entry_type": le.entry_type,
            "entry_type_display": le.get_entry_type_display(),
            "booking_ref": f"#TB-{le.team_booking_id:04d}",
            "team_name": le.team_booking.team.name if le.team_booking and le.team_booking.team else "",
            "artist_name": le.artist.stage_name if le.artist else "TalentHire Platform",
            "amount": str(le.amount),
            "description": le.description,
            "razorpay_refund_id": le.refund.razorpay_refund_id if le.refund else None,
            "created_at": le.created_at.astimezone(KOLKATA_TZ).strftime("%d %b %Y, %I:%M %p"),
        }
        for le in ledger_qs
    ]

    paid_tbs = TeamBooking.objects.filter(payment__isnull=False).select_related(
        "team", "customer", "payment"
    ).order_by("-created_at")[:50]
    reconciliations = []
    for tb in paid_tbs:
        p = tb.payment
        refunded = (
            Refund.objects.filter(payment=p, status=Refund.Status.PROCESSED)
            .aggregate(t=Sum("amount"))["t"]
            or Decimal("0.00")
        )
        reconciliations.append({
            "team_booking_id": tb.id,
            "booking_ref": f"#TB-{tb.id:04d}",
            "team_name": tb.team.name if tb.team else "",
            "customer": tb.customer.get_full_name() or tb.customer.username,
            "booking_status": tb.status,
            "payment_status": p.status,
            "gross_paid": str(p.amount),
            "refunded_amount": str(refunded),
            "net_commission": str(p.commission_amount),
            "net_artist_pool": str(p.artist_amount),
        })

    return JsonResponse({
        "success": True,
        "ledger_entries": ledger_entries,
        "reconciliations": reconciliations,
    })


@csrf_protect
@require_POST
@admin_required
def admin_team_cancellation_respond_view(request, booking_id):
    """
    Admin approves or rejects a pending TeamBooking cancellation request, or
    executes an admin-initiated cancellation (100% refund).
    """
    from app.models import TeamBooking, TeamBookingCancellation
    from app.views import _execute_approved_team_cancellation, send_notification_once
    from app.services.cancellation_policy import calculate_cancellation_refund
    from app.services.collaboration_service import serialize_team_booking

    tb = TeamBooking.objects.filter(id=booking_id).select_related("team", "team__owner", "customer").first()
    if not tb:
        return JsonResponse({"error": "Team booking not found."}, status=404)

    try:
        body = json.loads(request.body) if request.body else {}
    except (json.JSONDecodeError, UnicodeDecodeError):
        body = {}

    action = str(body.get("action") or "approve").strip().lower()
    decision_note = str(body.get("decision_note") or body.get("reason") or "").strip()

    if action not in ("approve", "reject", "cancel"):
        return JsonResponse({"error": "Action must be 'approve', 'reject', or 'cancel'."}, status=400)

    pending_cancel = TeamBookingCancellation.objects.filter(
        team_booking=tb,
        status=TeamBookingCancellation.RequestStatus.PENDING,
    ).first()

    if action == "reject":
        if not pending_cancel:
            return JsonResponse({"error": "No pending cancellation request found."}, status=404)
        with transaction.atomic():
            c_locked = TeamBookingCancellation.objects.select_for_update().get(id=pending_cancel.id)
            c_locked.status = TeamBookingCancellation.RequestStatus.REJECTED
            c_locked.reviewed_by_user = request.user
            c_locked.reviewed_at = timezone.now()
            c_locked.decision_note = decision_note[:500]
            c_locked.save(update_fields=["status", "reviewed_by_user", "reviewed_at", "decision_note", "updated_at"])

        send_notification_once(
            user=tb.customer,
            title="Cancellation Request Declined by Admin",
            message=f"Your cancellation request for Team Booking #TB-{tb.id} was declined by platform administration.",
            notification_type=Notification.NotificationType.BOOKING_UPDATE,
        )
        tb.refresh_from_db()
        return JsonResponse({
            "success": True,
            "message": "Cancellation request rejected.",
            "booking": serialize_team_booking(tb, current_user=request.user, request=request),
        })

    if action == "approve" and pending_cancel:
        refund_success, refund_obj, refund_err = _execute_approved_team_cancellation(
            tb, pending_cancel, request.user, decision_note=decision_note or "Approved by Admin"
        )
        tb.refresh_from_db()
        return JsonResponse({
            "success": True,
            "message": "Cancellation request approved by Admin.",
            "refund_success": refund_success,
            "refund_error": refund_err,
            "booking": serialize_team_booking(tb, current_user=request.user, request=request),
        })

    # Admin-initiated cancellation (100% refund)
    if tb.status in [TeamBooking.Status.COMPLETED, TeamBooking.Status.CANCELLED, TeamBooking.Status.REJECTED, TeamBooking.Status.EXPIRED]:
        return JsonResponse({"error": f"Cannot cancel booking with status {tb.get_status_display()}."}, status=400)

    calc = calculate_cancellation_refund(tb, cancelled_by="admin")
    with transaction.atomic():
        tb_locked = TeamBooking.objects.select_for_update().get(id=tb.id)
        if TeamBookingCancellation.objects.filter(
            team_booking=tb_locked,
            status=TeamBookingCancellation.RequestStatus.APPROVED,
        ).exists():
            return JsonResponse({"error": "Booking already has an approved cancellation."}, status=400)
        cancellation = TeamBookingCancellation.objects.create(
            team_booking=tb_locked,
            cancelled_by=TeamBookingCancellation.CancelledBy.ADMIN,
            requested_by_user=request.user,
            status=TeamBookingCancellation.RequestStatus.PENDING,
            reason=(decision_note or "Cancelled by Admin")[:500],
            policy_applied=calc["policy_applied"],
            refund_percentage=calc["refund_percentage"],
            paid_amount=calc["paid_amount"],
            refund_amount=calc["refund_amount"],
            retained_amount=Decimal("0.00"),
            platform_fee=Decimal("0.00"),
            artist_payout=Decimal("0.00"),
        )

    refund_success, refund_obj, refund_err = _execute_approved_team_cancellation(
        tb, cancellation, request.user, decision_note=decision_note or "Cancelled by Admin"
    )
    tb.refresh_from_db()
    return JsonResponse({
        "success": True,
        "message": "Team booking cancelled by Admin.",
        "refund_success": refund_success,
        "refund_error": refund_err,
        "booking": serialize_team_booking(tb, current_user=request.user, request=request),
    })


# ============================================================================
# 6. PLATFORM CATEGORIES MANAGEMENT
# ============================================================================

@require_GET
@admin_required
def admin_categories_list_view(request):
    """
    Returns categories with active artist counts.
    """
    categories = Category.objects.annotate(artists_count=Count("artists")).order_by("name")
    results = []
    for c in categories:
        results.append({
            "id": c.id,
            "name": c.name,
            "description": c.description,
            "artists_count": c.artists_count,
        })

    return JsonResponse({
        "success": True,
        "categories": results,
    })


@csrf_protect
@require_POST
@admin_required
def admin_category_create_view(request):
    """
    Add a new performing artist category.
    """
    try:
        data = json.loads(request.body)
    except (json.JSONDecodeError, UnicodeDecodeError):
        return JsonResponse({"error": "Invalid JSON body."}, status=400)

    name = data.get("name", "").strip()
    description = data.get("description", "").strip()

    if not name:
        return JsonResponse({"error": "Category name is required."}, status=400)

    if Category.objects.filter(name__iexact=name).exists():
        return JsonResponse({"error": f"Category '{name}' already exists."}, status=400)

    cat = Category.objects.create(name=name, description=description)
    return JsonResponse({
        "success": True,
        "message": f"Category '{cat.name}' created successfully.",
        "category": {
            "id": cat.id,
            "name": cat.name,
            "description": cat.description,
            "artists_count": 0,
        }
    })


@csrf_protect
@require_POST
@admin_required
def admin_category_edit_view(request, category_id):
    """
    Edit existing category details.
    """
    try:
        cat = Category.objects.get(id=category_id)
    except Category.DoesNotExist:
        return JsonResponse({"error": "Category not found."}, status=404)

    try:
        data = json.loads(request.body)
    except (json.JSONDecodeError, UnicodeDecodeError):
        return JsonResponse({"error": "Invalid JSON body."}, status=400)

    name = data.get("name", "").strip()
    description = data.get("description", "").strip()

    if not name:
        return JsonResponse({"error": "Category name cannot be empty."}, status=400)

    cat.name = name
    cat.description = description
    cat.save()

    return JsonResponse({
        "success": True,
        "message": f"Category '{cat.name}' updated successfully.",
        "category": {
            "id": cat.id,
            "name": cat.name,
            "description": cat.description,
            "artists_count": cat.artists.count(),
        }
    })


# ============================================================================
# 7. COMPLAINTS & DISPUTES
# ============================================================================

@require_GET
@admin_required
def admin_complaints_list_view(request):
    """
    List user complaints, disputes, and support tickets submitted via support endpoints.
    """
    inquiries = (
        Notification.objects.filter(
            notification_type=Notification.NotificationType.GENERAL,
            title__istartswith="Support Request",
        )
        .select_related("user")
        .order_by("-created_at")[:50]
    )

    results = []
    for n in inquiries:
        is_resolved = "[Resolved]" in n.title
        results.append({
            "id": n.id,
            "user_id": n.user_id,
            "username": n.user.username,
            "user_email": n.user.email,
            "user_role": "Artist" if hasattr(n.user, "artist_profile") else "Customer",
            "subject": n.title.replace("Support Request: ", "").replace("[Resolved] ", ""),
            "message": n.message,
            "status": "Resolved" if is_resolved else "Pending",
            "created_at": n.created_at.astimezone(KOLKATA_TZ).strftime("%d %b %Y, %I:%M %p"),
        })

    return JsonResponse({
        "success": True,
        "complaints": results,
        "count": len(results),
    })


@csrf_protect
@require_POST
@admin_required
def admin_complaint_resolve_view(request, complaint_id):
    """
    Resolve a complaint and send notification feedback to user.
    """
    try:
        notif = Notification.objects.select_related("user").get(id=complaint_id)
    except Notification.DoesNotExist:
        return JsonResponse({"error": "Complaint not found."}, status=404)

    try:
        data = json.loads(request.body)
    except (json.JSONDecodeError, UnicodeDecodeError):
        return JsonResponse({"error": "Invalid JSON body."}, status=400)

    resolution_note = data.get("resolution", "").strip() or "Your inquiry has been investigated and resolved by the TalentHire Admin team."

    if "[Resolved]" not in notif.title:
        notif.title = f"[Resolved] {notif.title}"
        notif.save()

    Notification.objects.create(
        user=notif.user,
        title="Support Ticket Resolved",
        message=f"Regarding your ticket: {resolution_note}",
        notification_type=Notification.NotificationType.GENERAL,
    )

    return JsonResponse({
        "success": True,
        "message": "Complaint marked as resolved.",
    })


# ============================================================================
# 8. REVIEWS & RATINGS MODERATION
# ============================================================================

@require_GET
@admin_required
def admin_reviews_list_view(request):
    """
    Returns platform reviews with moderation options.
    """
    reviews = Review.objects.select_related("customer", "artist").order_by("-created_at")[:100]
    results = []
    for r in reviews:
        results.append({
            "id": r.id,
            "booking_id": f"#BK-{r.booking_id:04d}",
            "customer_name": r.customer.get_full_name() or r.customer.username,
            "artist_name": r.artist.stage_name,
            "rating": r.rating,
            "comment": r.comment,
            "created_at": r.created_at.astimezone(KOLKATA_TZ).strftime("%d %b %Y"),
        })

    return JsonResponse({
        "success": True,
        "reviews": results,
        "total_count": len(results),
    })


@csrf_protect
@require_POST
@admin_required
def admin_review_delete_view(request, review_id):
    """
    Moderation action: remove an inappropriate or abusive review.
    """
    try:
        review = Review.objects.get(id=review_id)
        artist_name = review.artist.stage_name
        review.delete()
        return JsonResponse({"success": True, "message": f"Review for {artist_name} deleted."})
    except Review.DoesNotExist:
        return JsonResponse({"error": "Review not found."}, status=404)


# ============================================================================
# 9. ANNOUNCEMENTS & SYSTEM NOTIFICATIONS
# ============================================================================

@require_GET
@admin_required
def admin_notifications_history_view(request):
    """
    View broadcast announcements previously sent.
    """
    announcements = (
        Notification.objects.filter(
            notification_type=Notification.NotificationType.GENERAL,
            title__istartswith="[Announcement]",
        )
        .order_by("-created_at")[:30]
    )

    results = []
    for a in announcements:
        results.append({
            "id": a.id,
            "title": a.title.replace("[Announcement] ", ""),
            "message": a.message,
            "recipient": a.user.username,
            "created_at": a.created_at.astimezone(KOLKATA_TZ).strftime("%d %b %Y, %I:%M %p"),
        })

    return JsonResponse({
        "success": True,
        "announcements": results,
    })


@csrf_protect
@require_POST
@admin_required
def admin_notification_send_view(request):
    """
    Send platform announcement to all users, all artists, or all customers.
    """
    try:
        data = json.loads(request.body)
    except (json.JSONDecodeError, UnicodeDecodeError):
        return JsonResponse({"error": "Invalid JSON body."}, status=400)

    title = data.get("title", "").strip()
    message = data.get("message", "").strip()
    recipient_type = data.get("recipient_type", "all").strip().lower()

    if not title or not message:
        return JsonResponse({"error": "Title and message are required."}, status=400)

    users_target = User.objects.filter(is_active=True)
    if recipient_type == "artists":
        users_target = users_target.filter(artist_profile__isnull=False)
    elif recipient_type == "customers":
        users_target = users_target.filter(artist_profile__isnull=True, is_staff=False)

    notifications_to_create = [
        Notification(
            user=u,
            title=f"[Announcement] {title}",
            message=message,
            notification_type=Notification.NotificationType.GENERAL,
        )
        for u in users_target
    ]
    Notification.objects.bulk_create(notifications_to_create)

    return JsonResponse({
        "success": True,
        "message": f"Announcement sent to {len(notifications_to_create)} users.",
        "recipient_count": len(notifications_to_create),
    })


# ============================================================================
# 10. AI CHATBOT MONITORING
# ============================================================================

@require_GET
@admin_required
def admin_chatbot_monitoring_view(request):
    """
    Returns real database-aggregated AI Chatbot analytics:
    - Total, customer, and artist conversation counts
    - Total messages and failed AI request counts
    - Average response latency (ms)
    - Daily (14 days) and monthly (6 months) conversation trends
    - Top queried topics via DB aggregation
    - Paginated recent chatbot activity (no private message content exposed)
    """
    try:
        page = max(1, int(request.GET.get("page", 1)))
    except (TypeError, ValueError):
        page = 1
    try:
        page_size = max(1, min(50, int(request.GET.get("page_size", 10))))
    except (TypeError, ValueError):
        page_size = 10

    total_conversations = ChatSession.objects.count()
    total_messages = ChatMessage.objects.count()
    customer_conversations = ChatSession.objects.filter(
        role_context=ChatSession.RoleContext.CUSTOMER
    ).count()
    artist_conversations = ChatSession.objects.filter(
        role_context=ChatSession.RoleContext.ARTIST
    ).count()
    failed_requests = ChatbotErrorLog.objects.count()

    avg_latency_raw = ChatMessage.objects.filter(
        sender=ChatMessage.Sender.ASSISTANT,
        latency_ms__isnull=False,
    ).aggregate(avg=Avg("latency_ms"))["avg"]
    avg_response_time_ms = round(float(avg_latency_raw)) if avg_latency_raw is not None else None

    now = timezone.now()
    daily_cutoff = now - timedelta(days=14)
    daily_rows = (
        ChatSession.objects.filter(created_at__gte=daily_cutoff)
        .annotate(day=TruncDate("created_at", tzinfo=KOLKATA_TZ))
        .values("day")
        .annotate(count=Count("id"))
        .order_by("day")
    )
    daily_trends = [
        {"date": row["day"].isoformat(), "count": row["count"]}
        for row in daily_rows
        if row["day"] is not None
    ]

    monthly_cutoff = now - timedelta(days=180)
    monthly_rows = (
        ChatSession.objects.filter(created_at__gte=monthly_cutoff)
        .annotate(month=TruncMonth("created_at", tzinfo=KOLKATA_TZ))
        .values("month")
        .annotate(count=Count("id"))
        .order_by("month")
    )
    monthly_trends = [
        {"month": row["month"].strftime("%Y-%m"), "count": row["count"]}
        for row in monthly_rows
        if row["month"] is not None
    ]

    topic_rows = (
        ChatMessage.objects.filter(sender=ChatMessage.Sender.USER)
        .exclude(topic="")
        .values("topic")
        .annotate(count=Count("id"))
        .order_by("-count")[:8]
    )
    top_topics = [
        {"topic": row["topic"], "count": row["count"]}
        for row in topic_rows
    ]

    # Paginated recent activity (non-sensitive summary only)
    start = (page - 1) * page_size
    end = start + page_size
    sessions_qs = ChatSession.objects.annotate(message_count=Count("messages")).order_by("-updated_at")
    recent_activity = [
        {
            "session_id": s.id,
            "role_context": s.role_context,
            "message_count": s.message_count,
            "is_active": s.is_active,
            "updated_at": timezone.localtime(s.updated_at, KOLKATA_TZ).strftime("%b %d, %Y %I:%M %p"),
        }
        for s in sessions_qs[start:end]
    ]
    total_pages = max(1, (total_conversations + page_size - 1) // page_size)

    return JsonResponse({
        "success": True,
        "total_conversations": total_conversations,
        "total_messages": total_messages,
        "customer_conversations": customer_conversations,
        "artist_conversations": artist_conversations,
        "failed_requests": failed_requests,
        "avg_response_time_ms": avg_response_time_ms,
        "daily_trends": daily_trends,
        "monthly_trends": monthly_trends,
        "top_topics": top_topics,
        "recent_activity": recent_activity,
        "pagination": {
            "page": page,
            "page_size": page_size,
            "total_items": total_conversations,
            "total_pages": total_pages,
        },
    })


# ============================================================================
# 11. REPORTS & CSV EXPORT
# ============================================================================

@require_GET
@admin_required
def admin_reports_analytics_view(request):
    """
    Returns aggregated metrics for administrative reports:
    - Bookings breakdown by status
    - Artist category breakdown
    - Financial breakdown (volume, commission, payouts)
    """
    # 1. Status distribution
    status_counts = (
        Booking.objects.values("status")
        .annotate(count=Count("id"))
        .order_by("-count")
    )

    # 2. Category distribution
    cat_distribution = (
        Category.objects.annotate(artists_count=Count("artists"))
        .values("name", "artists_count")
        .order_by("-artists_count")
    )

    return JsonResponse({
        "success": True,
        "status_distribution": list(status_counts),
        "category_distribution": list(cat_distribution),
        "total_bookings": Booking.objects.count(),
        "total_revenue": float(Payment.objects.filter(status=Payment.Status.SUCCESS).aggregate(t=Sum("amount"))["t"] or 0),
        "total_commission": float(Payment.objects.filter(status=Payment.Status.SUCCESS).aggregate(t=Sum("commission_amount"))["t"] or 0),
    })


@require_GET
@admin_required
def admin_export_csv_view(request):
    """
    Streams a downloadable CSV for reporting.
    Query param: type=bookings | type=financials | type=users
    """
    export_type = request.GET.get("type", "bookings").strip().lower()
    now_str = timezone.now().astimezone(KOLKATA_TZ).strftime("%Y%m%d_%H%M")

    response = HttpResponse(content_type="text/csv")

    if export_type == "bookings":
        response["Content-Disposition"] = f'attachment; filename="talenthire_bookings_{now_str}.csv"'
        writer = csv.writer(response)
        writer.writerow(["Booking ID", "Customer", "Artist", "Event Type", "Event Date", "City", "Agreed Price", "Status", "Payment Status"])
        for b in Booking.objects.select_related("customer", "artist", "payment").order_by("-id"):
            payment_status = b.payment.status if hasattr(b, "payment") and b.payment else "Unpaid"
            writer.writerow([
                b.id,
                b.customer.get_full_name() or b.customer.username,
                b.artist.stage_name,
                b.event_type,
                b.event_date.astimezone(KOLKATA_TZ).strftime("%Y-%m-%d %H:%M"),
                b.city or b.event_location,
                b.agreed_price,
                b.status,
                payment_status,
            ])

    elif export_type == "financials":
        response["Content-Disposition"] = f'attachment; filename="talenthire_financials_{now_str}.csv"'
        writer = csv.writer(response)
        writer.writerow(["Payment ID", "Booking ID", "Customer", "Artist", "Total Amount (INR)", "Commission (8%)", "Artist Payout (92%)", "Transaction ID", "Status", "Date"])
        for p in Payment.objects.select_related("booking__customer", "booking__artist").order_by("-id"):
            writer.writerow([
                p.id,
                p.booking_id,
                p.booking.customer.username,
                p.booking.artist.stage_name,
                p.amount,
                p.commission_amount,
                p.artist_amount,
                p.transaction_id,
                p.status,
                p.created_at.astimezone(KOLKATA_TZ).strftime("%Y-%m-%d %H:%M"),
            ])

    elif export_type == "users":
        response["Content-Disposition"] = f'attachment; filename="talenthire_users_{now_str}.csv"'
        writer = csv.writer(response)
        writer.writerow(["User ID", "Username", "Email", "Full Name", "Role", "Is Active", "Date Joined"])
        for u in User.objects.all().order_by("-id"):
            role = "Artist" if hasattr(u, "artist_profile") else ("Admin" if u.is_staff else "Customer")
            writer.writerow([
                u.id,
                u.username,
                u.email,
                u.get_full_name(),
                role,
                u.is_active,
                u.date_joined.astimezone(KOLKATA_TZ).strftime("%Y-%m-%d %H:%M"),
            ])

    else:
        return JsonResponse({"error": "Invalid export type. Supported: bookings, financials, users."}, status=400)

    return response


# ============================================================================
# 12. SYSTEM SETTINGS & AUDIT LOGS
# ============================================================================

@require_GET
@admin_required
def admin_settings_view(request):
    """
    Returns platform settings, commission configurations, and admin roles.
    """
    staff_users = User.objects.filter(Q(is_staff=True) | Q(is_superuser=True)).order_by("username")
    staff_list = []
    for s in staff_users:
        staff_list.append({
            "id": s.id,
            "username": s.username,
            "email": s.email,
            "is_superuser": s.is_superuser,
            "is_active": s.is_active,
            "last_login": s.last_login.astimezone(KOLKATA_TZ).strftime("%d %b %Y, %I:%M %p") if s.last_login else "Never",
        })

    return JsonResponse({
        "success": True,
        "platform": {
            "name": "TalentHire",
            "tagline": "India's Premier Performing Artists Marketplace",
            "commission_rate": "8%",
            "artist_share": "92%",
            "currency": "INR (₹)",
            "timezone": "Asia/Kolkata (IST)",
            "support_email": "mydevspace2@gmail.com",
            "cancellation_window_hours": 48,
            "environment": "Production" if not settings.DEBUG else "Development",
        },
        "admin_users": staff_list,
    })


@require_GET
@admin_required
def admin_activity_logs_view(request):
    """
    Returns chronological platform activity logs synthesized from real database events.
    """
    logs = []
    now = timezone.now().astimezone(KOLKATA_TZ)

    for b in Booking.objects.select_related("customer", "artist").order_by("-created_at")[:15]:
        logs.append({
            "id": f"act_b_{b.id}",
            "actor": b.customer.username,
            "action": f"Created booking #{b.id} for {b.artist.stage_name} ({b.event_type})",
            "category": "Booking",
            "time": _format_relative_time(b.created_at),
            "timestamp": b.created_at,
        })

    for p in Payment.objects.select_related("booking__customer").order_by("-created_at")[:15]:
        logs.append({
            "id": f"act_p_{p.id}",
            "actor": p.booking.customer.username,
            "action": f"Payment of ₹{float(p.amount):,.0f} processed for booking #{p.booking_id} ({p.status})",
            "category": "Financial",
            "time": _format_relative_time(p.created_at),
            "timestamp": p.created_at,
        })

    for u in User.objects.order_by("-date_joined")[:10]:
        logs.append({
            "id": f"act_u_{u.id}",
            "actor": u.username,
            "action": f"New user registration ({'Artist' if hasattr(u, 'artist_profile') else 'Customer'})",
            "category": "User",
            "time": _format_relative_time(u.date_joined),
            "timestamp": u.date_joined,
        })

    for r in Refund.objects.order_by("-created_at")[:5]:
        logs.append({
            "id": f"act_r_{r.id}",
            "actor": "System / Admin",
            "action": f"Refund of ₹{float(r.amount):,.0f} logged for booking #{r.booking_id} ({r.status})",
            "category": "Refund",
            "time": _format_relative_time(r.created_at),
            "timestamp": r.created_at,
        })

    logs.sort(key=lambda x: x["timestamp"], reverse=True)
    for l in logs:
        l.pop("timestamp", None)

    return JsonResponse({
        "success": True,
        "logs": logs[:30],
    })


# ============================================================================
# HELPER FUNCTIONS
# ============================================================================

def _format_relative_time(dt):
    """Formats a datetime into clean human readable relative time."""
    if not dt:
        return "Unknown"
    now = timezone.now()
    diff = now - dt

    if diff.total_seconds() < 60:
        return "Just now"
    elif diff.total_seconds() < 3600:
        mins = int(diff.total_seconds() // 60)
        return f"{mins}m ago"
    elif diff.total_seconds() < 86400:
        hours = int(diff.total_seconds() // 3600)
        return f"{hours}h ago"
    elif diff.days == 1:
        return "Yesterday"
    elif diff.days < 7:
        return f"{diff.days}d ago"
    else:
        return dt.astimezone(KOLKATA_TZ).strftime("%d %b %Y")


# ============================================================================
# 13. SUPPORT MANAGEMENT (ARTIST TICKETS & CONVERSATIONS)
# ============================================================================

@require_GET
@admin_required
def admin_support_tickets_list_view(request):
    """
    List all artist support tickets with search, category/status filters, and pagination.
    """
    from django.core.paginator import Paginator

    qs = (
        SupportTicket.objects.all()
        .select_related("artist", "artist__artist_profile", "artist__artist_profile__category")
        .prefetch_related("messages", "messages__sender", "messages__sender__artist_profile")
        .order_by("-updated_at", "-created_at")
    )

    search_q = (request.GET.get("search") or "").strip()
    status_filter = (request.GET.get("status") or "").strip().lower()
    category_filter = (request.GET.get("category") or "").strip().lower()

    if search_q:
        qs = qs.filter(
            Q(ticket_number__icontains=search_q)
            | Q(subject__icontains=search_q)
            | Q(artist__username__icontains=search_q)
            | Q(artist__email__icontains=search_q)
            | Q(artist__artist_profile__stage_name__icontains=search_q)
        )
    if status_filter and status_filter != "all":
        qs = qs.filter(status=status_filter)
    if category_filter and category_filter != "all":
        qs = qs.filter(category=category_filter)

    try:
        page_num = max(1, int(request.GET.get("page", 1)))
    except (TypeError, ValueError):
        page_num = 1
    try:
        page_size = min(50, max(1, int(request.GET.get("page_size", 15))))
    except (TypeError, ValueError):
        page_size = 15

    paginator = Paginator(qs, page_size)
    page_obj = paginator.get_page(page_num)

    tickets = [
        serialize_support_ticket(t, viewer_user=request.user, include_messages=False, request=request)
        for t in page_obj.object_list
    ]

    open_count = SupportTicket.objects.filter(
        status__in=[
            SupportTicket.Status.OPEN,
            SupportTicket.Status.IN_PROGRESS,
            SupportTicket.Status.AWAITING_RESPONSE,
        ]
    ).count()

    return JsonResponse({
        "success": True,
        "tickets": tickets,
        "total_count": paginator.count,
        "open_count": open_count,
        "page": page_obj.number,
        "total_pages": paginator.num_pages,
        "categories": [{"value": c[0], "label": c[1]} for c in SupportTicket.Category.choices],
        "statuses": [{"value": s[0], "label": s[1]} for s in SupportTicket.Status.choices],
    })


@require_GET
@admin_required
def admin_support_ticket_detail_view(request, ticket_id):
    """
    Retrieve full ticket conversation and artist info, marking artist messages as read.
    """
    ticket = (
        SupportTicket.objects.filter(id=ticket_id)
        .select_related("artist", "artist__artist_profile", "artist__artist_profile__category")
        .first()
    )
    if not ticket:
        return JsonResponse({"error": "Support ticket not found."}, status=404)

    # Mark unread artist messages as read by admin
    ticket.messages.filter(sender_id=ticket.artist_id, is_read=False).update(is_read=True)

    return JsonResponse({
        "success": True,
        "ticket": serialize_support_ticket(
            ticket, viewer_user=request.user, include_messages=True, request=request
        ),
    })


@csrf_protect
@require_POST
@admin_required
def admin_support_ticket_reply_view(request, ticket_id):
    """
    Admin replies to an artist support ticket (supports optional attachment and status update).
    """
    ticket = SupportTicket.objects.filter(id=ticket_id).select_related("artist").first()
    if not ticket:
        return JsonResponse({"error": "Support ticket not found."}, status=404)

    if request.content_type and "multipart/form-data" in request.content_type:
        data = request.POST
        attachment = request.FILES.get("attachment")
    else:
        try:
            data = json.loads(request.body) if request.body else {}
        except (json.JSONDecodeError, UnicodeDecodeError):
            return JsonResponse({"error": "Invalid JSON body."}, status=400)
        attachment = None

    message_text = (data.get("message") or "").strip()
    new_status = (data.get("status") or "").strip()

    if not message_text and not attachment:
        return JsonResponse({"error": "Reply message or attachment is required."}, status=400)
    if not message_text:
        message_text = "(Attachment uploaded)"

    if new_status and new_status not in SupportTicket.Status.values:
        return JsonResponse({"error": "Invalid ticket status."}, status=400)

    valid_file, file_err = validate_support_attachment(attachment)
    if not valid_file:
        return JsonResponse({"error": file_err}, status=400)

    old_status = ticket.status
    target_status = new_status or (
        SupportTicket.Status.AWAITING_RESPONSE
        if old_status in (SupportTicket.Status.OPEN, SupportTicket.Status.IN_PROGRESS)
        else old_status
    )

    with transaction.atomic():
        SupportMessage.objects.create(
            ticket=ticket,
            sender=request.user,
            message=message_text,
            attachment=attachment,
            is_read=False,
        )
        ticket.status = target_status
        ticket.save(update_fields=["status", "updated_at"])

    notify_artist_ticket_reply(ticket)
    if old_status != target_status:
        notify_artist_ticket_status(ticket, old_status, target_status)

    return JsonResponse(
        {
            "success": True,
            "message": "Reply sent to artist.",
            "ticket": serialize_support_ticket(
                ticket, viewer_user=request.user, include_messages=True, request=request
            ),
        },
        status=201,
    )


@csrf_protect
@require_POST
@admin_required
def admin_support_ticket_status_view(request, ticket_id):
    """
    Update a support ticket's status (Open, In Progress, Awaiting Response, Resolved, Closed).
    """
    ticket = SupportTicket.objects.filter(id=ticket_id).select_related("artist").first()
    if not ticket:
        return JsonResponse({"error": "Support ticket not found."}, status=404)

    try:
        data = json.loads(request.body) if request.body else {}
    except (json.JSONDecodeError, UnicodeDecodeError):
        return JsonResponse({"error": "Invalid JSON body."}, status=400)

    new_status = (data.get("status") or "").strip()
    if new_status not in SupportTicket.Status.values:
        return JsonResponse({"error": "Invalid ticket status."}, status=400)

    old_status = ticket.status
    if old_status != new_status:
        ticket.status = new_status
        ticket.save(update_fields=["status", "updated_at"])
        notify_artist_ticket_status(ticket, old_status, new_status)

    return JsonResponse({
        "success": True,
        "message": f"Ticket status updated to {ticket.get_status_display()}.",
        "ticket": serialize_support_ticket(
            ticket, viewer_user=request.user, include_messages=True, request=request
        ),
    })


# ============================================================================
# COLLABORATION TEAMS MANAGEMENT
# ============================================================================

@require_GET
@admin_required
def admin_teams_list_view(request):
    """
    List all collaboration teams for admin inspection and moderation.
    Supports ?search=, ?status=all|active|inactive|public|hidden, ?page=, ?page_size=.
    """
    from app.services.collaboration_service import (
        calculate_team_shared_service_districts,
        serialize_district_data,
    )

    search = (request.GET.get("search") or "").strip()
    status_filter = (request.GET.get("status") or "all").strip().lower()
    try:
        page = max(1, int(request.GET.get("page") or 1))
    except ValueError:
        page = 1
    try:
        page_size = max(1, min(100, int(request.GET.get("page_size") or 20)))
    except ValueError:
        page_size = 20

    qs = (
        CollaborationTeam.objects.select_related(
            "owner", "owner__user", "owner__category", "category"
        )
        .prefetch_related(
            "memberships__artist__category",
            "memberships__artist__user",
            "packages",
        )
        .order_by("-created_at")
    )

    if search:
        qs = qs.filter(
            Q(name__icontains=search)
            | Q(description__icontains=search)
            | Q(owner__stage_name__icontains=search)
            | Q(owner__user__username__icontains=search)
        )

    if status_filter == "active":
        qs = qs.filter(is_active=True)
    elif status_filter == "inactive":
        qs = qs.filter(is_active=False)
    elif status_filter == "public":
        qs = qs.filter(is_active=True, is_publicly_visible=True)
    elif status_filter == "hidden":
        qs = qs.filter(is_publicly_visible=False)

    total_count = qs.count()
    start = (page - 1) * page_size
    paged_teams = list(qs[start : start + page_size])

    all_teams_qs = CollaborationTeam.objects.all()
    summary = {
        "total": all_teams_qs.count(),
        "active": all_teams_qs.filter(is_active=True).count(),
        "inactive": all_teams_qs.filter(is_active=False).count(),
        "publicly_visible": all_teams_qs.filter(is_active=True, is_publicly_visible=True).count(),
    }

    teams_data = []
    for team in paged_teams:
        memberships = list(team.memberships.all())
        active_count = sum(1 for m in memberships if m.status == CollaborationTeamMember.Status.ACTIVE)
        pending_count = sum(1 for m in memberships if m.status == CollaborationTeamMember.Status.PENDING)
        districts_qs, is_eligible, elig_reason = calculate_team_shared_service_districts(team)
        shared_cov = serialize_district_data(districts_qs)
        shared_label = (
            f"{shared_cov['count']} district{'s' if shared_cov['count'] != 1 else ''}"
            if shared_cov["count"] > 0
            else "No common service coverage"
        )

        teams_data.append(
            {
                "id": team.id,
                "name": team.name,
                "description": team.description,
                "category_name": team.category.name if team.category else (
                    team.owner.category.name if team.owner and team.owner.category else "Collaboration Team"
                ),
                "is_active": team.is_active,
                "is_publicly_visible": team.is_publicly_visible,
                "is_eligible": is_eligible,
                "eligibility_reason": elig_reason,
                "created_at": team.created_at.strftime("%b %d, %Y") if team.created_at else "",
                "owner": {
                    "id": team.owner.id,
                    "stage_name": team.owner.stage_name,
                    "username": team.owner.user.username if team.owner.user else "",
                    "category_name": team.owner.category.name if team.owner.category else "",
                },
                "active_members_count": active_count,
                "pending_invites_count": pending_count,
                "packages_count": team.packages.filter(is_active=True).count(),
                "bookings_count": team.bookings.count(),
                "shared_coverage": {
                    "count": shared_cov["count"],
                    "label": shared_label,
                    "states": [s["name"] for s in shared_cov.get("states", [])],
                },
            }
        )

    return JsonResponse(
        {
            "teams": teams_data,
            "total_count": total_count,
            "page": page,
            "page_size": page_size,
            "summary": summary,
        }
    )


@require_GET
@admin_required
def admin_team_detail_view(request, team_id):
    """Return detailed team info, all memberships/invitations, shared coverage, and packages for admin."""
    from app.services.collaboration_service import (
        calculate_team_shared_service_districts,
        serialize_district_data,
    )

    team = (
        CollaborationTeam.objects.filter(id=team_id)
        .select_related("owner", "owner__user", "owner__category", "category")
        .prefetch_related(
            "memberships__artist__category",
            "memberships__artist__user",
            "memberships__invited_by",
            "packages",
        )
        .first()
    )
    if not team:
        return JsonResponse({"error": "Collaboration team not found."}, status=404)

    districts_qs, is_eligible, elig_reason = calculate_team_shared_service_districts(team)
    shared_cov = serialize_district_data(districts_qs)
    shared_cov["message"] = (
        f"{shared_cov['count']} district{'s' if shared_cov['count'] != 1 else ''} across {len(shared_cov.get('states', []))} state{'s' if len(shared_cov.get('states', [])) != 1 else ''}"
        if shared_cov["count"] > 0
        else "No common service coverage"
    )

    members_data = []
    for m in team.memberships.all().order_by("role", "created_at"):
        members_data.append(
            {
                "id": m.id,
                "artist_id": m.artist_id,
                "stage_name": m.artist.stage_name,
                "username": m.artist.user.username if m.artist.user else "",
                "category_name": m.artist.category.name if m.artist.category else "",
                "role": m.role,
                "status": m.status,
                "invited_by": m.invited_by.stage_name if m.invited_by else None,
                "message": m.message,
                "created_at": m.created_at.strftime("%b %d, %Y") if m.created_at else "",
                "joined_at": m.joined_at.strftime("%b %d, %Y") if m.joined_at else None,
            }
        )

    packages_data = [
        {
            "id": p.id,
            "name": p.name,
            "starting_price": str(p.starting_price),
            "duration_minutes": p.duration_minutes,
            "is_active": p.is_active,
        }
        for p in team.packages.all().order_by("-created_at")
    ]

    return JsonResponse(
        {
            "team": {
                "id": team.id,
                "name": team.name,
                "description": team.description,
                "category_name": team.category.name if team.category else (
                    team.owner.category.name if team.owner and team.owner.category else "Collaboration Team"
                ),
                "is_active": team.is_active,
                "is_publicly_visible": team.is_publicly_visible,
                "is_eligible": is_eligible,
                "eligibility_reason": elig_reason,
                "created_at": team.created_at.strftime("%b %d, %Y") if team.created_at else "",
                "owner": {
                    "id": team.owner.id,
                    "stage_name": team.owner.stage_name,
                    "username": team.owner.user.username if team.owner.user else "",
                },
                "members": members_data,
                "packages": packages_data,
                "bookings_count": team.bookings.count(),
                "shared_coverage": shared_cov,
            }
        }
    )


@csrf_protect
@require_POST
@admin_required
def admin_team_toggle_status_view(request, team_id):
    """Toggle a collaboration team's active status or public visibility."""
    team = CollaborationTeam.objects.filter(id=team_id).first()
    if not team:
        return JsonResponse({"error": "Collaboration team not found."}, status=404)

    try:
        data = json.loads(request.body) if request.body else {}
    except (json.JSONDecodeError, UnicodeDecodeError):
        return JsonResponse({"error": "Invalid JSON body."}, status=400)

    action = (data.get("action") or "toggle_active").strip().lower()
    if action == "toggle_active":
        team.is_active = not team.is_active
        team.save(update_fields=["is_active", "updated_at"])
        msg = f"Team '{team.name}' has been {'activated' if team.is_active else 'suspended'}."
    elif action == "toggle_visibility":
        team.is_publicly_visible = not team.is_publicly_visible
        team.save(update_fields=["is_publicly_visible", "updated_at"])
        msg = f"Team '{team.name}' is now {'publicly visible' if team.is_publicly_visible else 'hidden from public discovery'}."
    else:
        return JsonResponse({"error": "Invalid action. Expected 'toggle_active' or 'toggle_visibility'."}, status=400)

    return JsonResponse(
        {
            "success": True,
            "message": msg,
            "is_active": team.is_active,
            "is_publicly_visible": team.is_publicly_visible,
        }
    )


# ============================================================================
# CONTACT MESSAGES MANAGEMENT
# ============================================================================

@require_GET
@admin_required
def admin_contact_messages_list_view(request):
    """List ContactMessage submissions with search, status, category, and pagination."""
    search = (request.GET.get("search") or "").strip()
    status_filter = (request.GET.get("status") or "all").strip().lower()
    category_filter = (request.GET.get("category") or "all").strip().lower()
    try:
        page = max(1, int(request.GET.get("page") or 1))
    except ValueError:
        page = 1
    try:
        page_size = max(1, min(100, int(request.GET.get("page_size") or 20)))
    except ValueError:
        page_size = 20

    qs = ContactMessage.objects.select_related("user", "responded_by").order_by("-created_at")

    if search:
        qs = qs.filter(
            Q(reference_number__icontains=search)
            | Q(full_name__icontains=search)
            | Q(email__icontains=search)
            | Q(message__icontains=search)
        )

    if status_filter and status_filter != "all":
        qs = qs.filter(status=status_filter)

    if category_filter and category_filter != "all":
        qs = qs.filter(category=category_filter)

    total_count = qs.count()
    start = (page - 1) * page_size
    paged = list(qs[start : start + page_size])

    all_qs = ContactMessage.objects.all()
    summary = {
        "total": all_qs.count(),
        "new": all_qs.filter(status=ContactMessage.Status.NEW).count(),
        "in_progress": all_qs.filter(status=ContactMessage.Status.IN_PROGRESS).count(),
        "resolved": all_qs.filter(status=ContactMessage.Status.RESOLVED).count(),
        "closed": all_qs.filter(status=ContactMessage.Status.CLOSED).count(),
    }

    items = [
        {
            "id": m.id,
            "reference_number": m.reference_number,
            "full_name": m.full_name,
            "email": m.email,
            "is_authenticated_user": bool(m.user_id),
            "username": m.user.username if m.user else None,
            "category": m.category,
            "category_display": m.get_category_display(),
            "message": m.message,
            "status": m.status,
            "status_display": m.get_status_display(),
            "admin_notes": m.admin_notes,
            "admin_response": m.admin_response,
            "responded_by": m.responded_by.username if m.responded_by else None,
            "responded_at": m.responded_at.strftime("%b %d, %Y %I:%M %p") if m.responded_at else None,
            "created_at": m.created_at.strftime("%b %d, %Y %I:%M %p") if m.created_at else "",
        }
        for m in paged
    ]

    return JsonResponse(
        {
            "messages": items,
            "total_count": total_count,
            "page": page,
            "page_size": page_size,
            "summary": summary,
        }
    )


@require_GET
@admin_required
def admin_contact_message_detail_view(request, msg_id):
    """Return full detail of a single ContactMessage for admin inspection."""
    m = ContactMessage.objects.filter(id=msg_id).select_related("user", "responded_by").first()
    if not m:
        return JsonResponse({"error": "Contact message not found."}, status=404)

    return JsonResponse(
        {
            "contact_message": {
                "id": m.id,
                "reference_number": m.reference_number,
                "full_name": m.full_name,
                "email": m.email,
                "is_authenticated_user": bool(m.user_id),
                "username": m.user.username if m.user else None,
                "category": m.category,
                "category_display": m.get_category_display(),
                "message": m.message,
                "status": m.status,
                "status_display": m.get_status_display(),
                "admin_notes": m.admin_notes,
                "admin_response": m.admin_response,
                "responded_by": m.responded_by.username if m.responded_by else None,
                "responded_at": m.responded_at.strftime("%b %d, %Y %I:%M %p") if m.responded_at else None,
                "created_at": m.created_at.strftime("%b %d, %Y %I:%M %p") if m.created_at else "",
                "updated_at": m.updated_at.strftime("%b %d, %Y %I:%M %p") if m.updated_at else "",
            }
        }
    )


@csrf_protect
@require_POST
@admin_required
def admin_contact_message_update_view(request, msg_id):
    """Update status, internal admin_notes, and/or send an email response to the submitter."""
    from app.services.email_service import send_contact_admin_response_email

    m = ContactMessage.objects.filter(id=msg_id).first()
    if not m:
        return JsonResponse({"error": "Contact message not found."}, status=404)

    try:
        data = json.loads(request.body) if request.body else {}
    except (json.JSONDecodeError, UnicodeDecodeError):
        return JsonResponse({"error": "Invalid JSON body."}, status=400)

    update_fields = ["updated_at"]

    if "status" in data and data["status"] is not None:
        new_status = str(data["status"]).strip().lower()
        if new_status not in ContactMessage.Status.values:
            return JsonResponse({"error": "Invalid status value."}, status=400)
        m.status = new_status
        update_fields.append("status")

    if "admin_notes" in data and data["admin_notes"] is not None:
        m.admin_notes = str(data["admin_notes"]).strip()
        update_fields.append("admin_notes")

    response_text = str(data.get("admin_response") or "").strip()
    send_email_flag = bool(data.get("send_response") or response_text)
    email_sent = False

    if response_text:
        m.admin_response = response_text
        m.responded_by = request.user
        m.responded_at = timezone.now()
        update_fields.extend(["admin_response", "responded_by", "responded_at"])
        if m.status == ContactMessage.Status.NEW:
            m.status = ContactMessage.Status.IN_PROGRESS
            if "status" not in update_fields:
                update_fields.append("status")

    m.save(update_fields=list(dict.fromkeys(update_fields)))

    if send_email_flag and m.admin_response:
        try:
            ok, _ = send_contact_admin_response_email(m)
            email_sent = bool(ok)
        except Exception:
            logger.exception("Admin contact response email failed for %s", m.reference_number)

    return JsonResponse(
        {
            "success": True,
            "message": "Contact message updated successfully.",
            "email_sent": email_sent,
            "contact_message": {
                "id": m.id,
                "reference_number": m.reference_number,
                "status": m.status,
                "status_display": m.get_status_display(),
                "admin_notes": m.admin_notes,
                "admin_response": m.admin_response,
                "responded_by": m.responded_by.username if m.responded_by else None,
                "responded_at": m.responded_at.strftime("%b %d, %Y %I:%M %p") if m.responded_at else None,
            },
        }
    )


# ==============================================================================
# ACCOUNT DEACTIVATION REQUESTS MANAGEMENT
# ==============================================================================


@require_GET
@admin_required
def admin_deactivation_requests_list_view(request):
    """List account deactivation requests and auto-process any overdue 7-day requests."""
    from .models import AccountDeactivationRequest
    from .services.deactivation_service import (
        process_due_deactivations,
        serialize_deactivation_request,
    )

    process_due_deactivations()

    status_filter = str(request.GET.get("status") or "").strip()
    search = str(request.GET.get("search") or "").strip()

    qs = AccountDeactivationRequest.objects.select_related("user", "reviewed_by").all()
    if status_filter and status_filter != "all":
        qs = qs.filter(status=status_filter)
    if search:
        qs = qs.filter(
            Q(username_snapshot__icontains=search)
            | Q(user_email_snapshot__icontains=search)
            | Q(reason__icontains=search)
        )

    items = []
    for req_obj in qs[:100]:
        row = serialize_deactivation_request(req_obj)
        active_bookings = 0
        if req_obj.user_id:
            active_bookings = Booking.objects.filter(
                customer_id=req_obj.user_id,
                status__in=[
                    Booking.Status.PENDING,
                    Booking.Status.ACCEPTED,
                    Booking.Status.CONFIRMED,
                ],
            ).count()
        row["active_bookings_count"] = active_bookings
        items.append(row)

    all_qs = AccountDeactivationRequest.objects
    counts = {
        "total": all_qs.count(),
        "pending": all_qs.filter(status=AccountDeactivationRequest.Status.PENDING).count(),
        "approved": all_qs.filter(status=AccountDeactivationRequest.Status.APPROVED).count(),
        "rejected": all_qs.filter(status=AccountDeactivationRequest.Status.REJECTED).count(),
        "cancelled": all_qs.filter(status=AccountDeactivationRequest.Status.CANCELLED).count(),
        "auto_deleted": all_qs.filter(status=AccountDeactivationRequest.Status.AUTO_DELETED).count(),
    }

    return JsonResponse({"requests": items, "counts": counts})


@require_POST
@csrf_protect
@admin_required
def admin_deactivation_request_respond_view(request, req_id):
    """Approve or reject a pending account deactivation request."""
    from .models import AccountDeactivationRequest
    from .services.deactivation_service import (
        execute_account_deactivation,
        serialize_deactivation_request,
    )

    req_obj = AccountDeactivationRequest.objects.filter(id=req_id).select_related("user").first()
    if not req_obj:
        return JsonResponse({"error": "Deactivation request not found."}, status=404)

    if req_obj.status != AccountDeactivationRequest.Status.PENDING:
        return JsonResponse(
            {"error": f"Request is already {req_obj.get_status_display()}."},
            status=400,
        )

    try:
        data = json.loads(request.body)
    except Exception:
        data = {}

    action = str(data.get("action") or "").strip().lower()
    admin_notes = str(data.get("admin_notes") or "").strip()[:500]

    if action == "approve":
        execute_account_deactivation(
            req_obj,
            final_status=AccountDeactivationRequest.Status.APPROVED,
            reviewed_by=request.user,
            admin_notes=admin_notes,
        )
        return JsonResponse(
            {
                "success": True,
                "message": "Deactivation approved and account removed/disabled.",
                "request": serialize_deactivation_request(req_obj),
            }
        )
    elif action == "reject":
        now = timezone.now()
        req_obj.status = AccountDeactivationRequest.Status.REJECTED
        req_obj.reviewed_by = request.user
        req_obj.reviewed_at = now
        req_obj.completed_at = now
        req_obj.admin_notes = admin_notes
        req_obj.save()

        if req_obj.user:
            Notification.objects.create(
                user=req_obj.user,
                title="Deactivation Request Rejected",
                message=(
                    "An administrator rejected your account deactivation request. Your account remains active."
                    + (f" Note: {admin_notes}" if admin_notes else "")
                ),
                notification_type="system",
            )

        return JsonResponse(
            {
                "success": True,
                "message": "Deactivation request rejected. Account remains active.",
                "request": serialize_deactivation_request(req_obj),
            }
        )

    return JsonResponse({"error": "Invalid action. Expected 'approve' or 'reject'."}, status=400)


