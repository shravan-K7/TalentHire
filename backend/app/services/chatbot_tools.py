"""
Read-only public TalentHire tools for Gemini function calling (Phase 2).

Security & Scope Rules:
- All tools return ONLY public platform data (no customer PII, no artist phones/emails,
  no private booking details, no Razorpay IDs).
- Reuses existing Django ORM models, cancellation_policy.py, and is_artist_date_occupied().
- Never modifies database records.
"""

from datetime import date, timedelta
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
import inspect
import logging
import re
from typing import Any
from zoneinfo import ZoneInfo

from django.db.models import Avg, Count, Q
from django.utils import timezone

from app.services.cancellation_policy import PLATFORM_COMMISSION_PERCENT, calculate_cancellation_refund
from app.services.collaboration_service import (
    calculate_team_shared_service_districts,
    find_collaboration_recommendations,
    get_shared_service_districts,
    is_artist_eligible_for_collaboration,
    serialize_district_data,
    serialize_team_booking,
)
from app.services.offer_service import (
    build_public_offer_payload,
    calculate_discounted_price,
    get_active_offers_map,
    get_artist_active_or_scheduled_offer,
    get_artist_current_offer,
    serialize_offer,
)
from app.models import (
    AccountDeactivationRequest,
    ArtistAvailability,
    ArtistOffer,
    ArtistProfile,
    ArtistServiceDistrict,
    Booking,
    Category,
    CollaborationTeam,
    CollaborationTeamMember,
    ContactMessage,
    District,
    FavoriteArtist,
    Notification,
    Payment,
    Portfolio,
    ReschedulingRequest,
    Review,
    State,
    SupportMessage,
    SupportTicket,
    TeamBooking,
    TeamBookingArtistPayout,
    TeamBookingCancellation,
    TeamBookingMemberConfirmation,
)

logger = logging.getLogger(__name__)
KOLKATA_TZ = ZoneInfo("Asia/Kolkata")


def _parse_decimal(value: Any, field_name: str) -> Decimal | None:
    if value is None or value == "":
        return None
    try:
        dec = Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError) as exc:
        raise ValueError(f"Invalid {field_name}: must be a valid number.") from exc
    if dec < Decimal("0"):
        raise ValueError(f"Invalid {field_name}: cannot be negative.")
    return dec


def _resolve_active_artist(artist_id: Any = None, stage_name: str = "") -> tuple[ArtistProfile | None, list[ArtistProfile]]:
    """
    Resolve an active ArtistProfile by ID or stage_name.
    Returns (matched_artist, candidate_matches).
    """
    base_qs = ArtistProfile.objects.filter(
        is_active=True,
        user__is_active=True,
    ).select_related("category")

    if artist_id is not None and str(artist_id).strip() != "":
        try:
            aid = int(artist_id)
        except (TypeError, ValueError) as exc:
            raise ValueError("Invalid artist_id: must be an integer.") from exc
        if aid <= 0:
            raise ValueError("Invalid artist_id: must be a positive integer.")
        artist = base_qs.filter(id=aid).first()
        return artist, ([artist] if artist else [])

    cleaned_name = (stage_name or "").strip()
    if not cleaned_name:
        raise ValueError("Please provide either artist_id or stage_name.")

    exact = base_qs.filter(stage_name__iexact=cleaned_name).first()
    if exact:
        return exact, [exact]

    matches = list(base_qs.filter(stage_name__icontains=cleaned_name).order_by("-is_verified", "stage_name")[:5])
    if len(matches) == 1:
        return matches[0], matches
    return None, matches


def _get_artist_coverage_summary(artist: ArtistProfile) -> dict[str, Any]:
    """Build authoritative service-area coverage from ArtistServiceDistrict."""
    service_qs = (
        ArtistServiceDistrict.objects.filter(artist=artist)
        .select_related("district", "district__state")
        .order_by("district__state__name", "district__name")
    )
    states_map: dict[int, dict[str, Any]] = {}
    total_districts = 0
    for sd in service_qs:
        total_districts += 1
        d = sd.district
        s = d.state
        if s.id not in states_map:
            states_map[s.id] = {
                "state_id": s.id,
                "state_name": s.name,
                "districts": [],
            }
        states_map[s.id]["districts"].append(d.name)

    states_count = len(states_map)
    if total_districts == 0:
        coverage_label = "Coverage not specified"
    elif states_count == 1:
        only_state_id, only_state = next(iter(states_map.items()))
        total_in_state = District.objects.filter(state_id=only_state_id).count()
        if total_in_state > 0 and total_districts >= total_in_state:
            coverage_label = f"All {only_state['state_name']}"
        elif total_districts == 1:
            coverage_label = "1 District"
        else:
            coverage_label = f"{total_districts} Districts"
    else:
        coverage_label = f"{states_count} States · {total_districts} Districts"

    base_location = artist.location
    if artist.city_id and artist.state_id and artist.city and artist.state:
        base_location = f"{artist.city.name}, {artist.state.name}"
    elif artist.district_id and artist.state_id and artist.district and artist.state:
        base_location = f"{artist.district.name}, {artist.state.name}"

    return {
        "base_location": base_location,
        "service_coverage_label": coverage_label,
        "covered_states_count": states_count,
        "covered_districts_count": total_districts,
        "service_states": list(states_map.values()),
        "travel_preference": artist.get_travel_availability_display(),
    }


def search_artists(
    query: str = "",
    category: str = "",
    location: str = "",
    district: str = "",
    state: str = "",
    states: list[str] | None = None,
    min_price: float | None = None,
    max_price: float | None = None,
    verified_only: bool = False,
    on_offer_only: bool = False,
    limit: int = 5,
) -> dict[str, Any]:
    """
    Search public active performing artists on TalentHire by keyword, category,
    authoritative service district/state, effective discounted price range,
    active offer status, or verification status.
    """
    qs = (
        ArtistProfile.objects.filter(is_active=True, user__is_active=True)
        .select_related("category", "city", "district", "state")
        .prefetch_related("service_districts__district__state")
    )

    q_str = (query or "").strip()
    if q_str:
        qs = qs.filter(
            Q(stage_name__icontains=q_str)
            | Q(bio__icontains=q_str)
            | Q(location__icontains=q_str)
            | Q(category__name__icontains=q_str)
            | Q(additional_information__icontains=q_str)
            | Q(performance_types__icontains=q_str)
        )

    cat_str = (category or "").strip()
    if cat_str and cat_str.lower() != "all":
        if cat_str.isdigit():
            qs = qs.filter(category_id=int(cat_str))
        else:
            qs = qs.filter(
                Q(category__name__iexact=cat_str) | Q(category__name__icontains=cat_str)
            )

    dist_str = (district or "").strip()
    state_str = (state or "").strip()
    states_list = [str(s).strip() for s in (states or []) if str(s).strip()]

    if dist_str:
        if dist_str.isdigit():
            qs = qs.filter(service_districts__district_id=int(dist_str))
        else:
            qs = qs.filter(service_districts__district__name__icontains=dist_str)
    elif states_list:
        for st_name in states_list:
            qs = qs.filter(service_districts__district__state__name__icontains=st_name)
    elif state_str:
        if state_str.isdigit():
            qs = qs.filter(service_districts__district__state_id=int(state_str))
        else:
            qs = qs.filter(service_districts__district__state__name__icontains=state_str)
    else:
        loc_str = (location or "").strip()
        if loc_str and loc_str.lower() not in ("all", "anywhere"):
            # Use authoritative ArtistServiceDistrict when matching District/State records exist
            has_matching_geo = (
                District.objects.filter(name__icontains=loc_str).exists()
                or State.objects.filter(name__icontains=loc_str).exists()
            )
            if has_matching_geo:
                qs = qs.filter(
                    Q(service_districts__district__name__icontains=loc_str)
                    | Q(service_districts__district__state__name__icontains=loc_str)
                )
            else:
                qs = qs.filter(location__icontains=loc_str)

    qs = qs.distinct()

    min_dec = _parse_decimal(min_price, "min_price")
    max_dec = _parse_decimal(max_price, "max_price")

    if verified_only:
        qs = qs.filter(is_verified=True)

    try:
        safe_limit = max(1, min(10, int(limit or 5)))
    except (TypeError, ValueError):
        safe_limit = 5

    now = timezone.now()
    # When filtering by offer or effective price, evaluate active offers via offer_service
    # so budget filtering matches the real discounted price (without exposing non-active offers).
    ordered_qs = qs.order_by("-is_verified", "-years_of_experience", "starting_price")
    needs_offer_filter = bool(on_offer_only) or min_dec is not None or max_dec is not None

    if needs_offer_filter:
        candidates = list(ordered_qs)
        active_offers_map = get_active_offers_map([a.id for a in candidates], now=now)
        filtered: list[tuple[ArtistProfile, dict[str, Any] | None]] = []
        for a in candidates:
            public_offer = build_public_offer_payload(a, offer=active_offers_map.get(a.id), now=now)
            if on_offer_only and public_offer is None:
                continue
            effective_price = (
                Decimal(public_offer["discounted_price"])
                if public_offer is not None
                else Decimal(str(a.starting_price))
            )
            if min_dec is not None and effective_price < min_dec:
                continue
            if max_dec is not None and effective_price > max_dec:
                continue
            filtered.append((a, public_offer))

        total_matches = len(filtered)
        selected = filtered[:safe_limit]
    else:
        total_matches = ordered_qs.count()
        page_artists = list(ordered_qs[:safe_limit])
        active_offers_map = get_active_offers_map([a.id for a in page_artists], now=now)
        selected = [
            (a, build_public_offer_payload(a, offer=active_offers_map.get(a.id), now=now))
            for a in page_artists
        ]

    results = []
    for a, public_offer in selected:
        cov = _get_artist_coverage_summary(a)
        item = {
            "artist_id": a.id,
            "stage_name": a.stage_name,
            "category": a.category.name if a.category else "",
            "location": cov["base_location"],
            "base_location": cov["base_location"],
            "service_coverage_label": cov["service_coverage_label"],
            "covered_states_count": cov["covered_states_count"],
            "covered_districts_count": cov["covered_districts_count"],
            "starting_price_inr": str(a.starting_price),
            "has_active_offer": public_offer is not None,
            "discount_percentage": public_offer["discount_percentage"] if public_offer else None,
            "discount_amount_inr": public_offer["discount_amount"] if public_offer else None,
            "discounted_price_inr": public_offer["discounted_price"] if public_offer else None,
            "active_offer": public_offer,
            "years_of_experience": a.years_of_experience,
            "is_verified": a.is_verified,
            "travel_preference": cov["travel_preference"],
        }
        results.append(item)

    return {
        "total_matches": total_matches,
        "returned_count": len(results),
        "on_offer_only": bool(on_offer_only),
        "artists": results,
    }


def get_artist_details(
    artist_id: int | None = None,
    stage_name: str = "",
) -> dict[str, Any]:
    """
    Retrieve public profile details for a specific active TalentHire artist
    by artist_id or stage_name. Never returns private contact or account details.
    """
    artist, candidates = _resolve_active_artist(artist_id=artist_id, stage_name=stage_name)

    if not artist and len(candidates) > 1:
        return {
            "found": False,
            "ambiguous": True,
            "message": "Multiple artists matched that name. Please clarify which artist you mean.",
            "candidates": [
                {
                    "artist_id": c.id,
                    "stage_name": c.stage_name,
                    "category": c.category.name if c.category else "",
                    "location": c.location,
                }
                for c in candidates
            ],
        }

    if not artist:
        return {
            "found": False,
            "message": "No active artist profile matched your request.",
        }

    review_agg = artist.reviews.aggregate(avg_rating=Avg("rating"), review_count=Count("id"))
    avg_rating = (
        round(float(review_agg["avg_rating"]), 1)
        if review_agg["avg_rating"] is not None
        else None
    )

    cov = _get_artist_coverage_summary(artist)
    now = timezone.now()
    active_offer = get_artist_current_offer(artist, now=now)
    public_offer = build_public_offer_payload(artist, offer=active_offer, now=now)
    portfolio_summary = _get_artist_portfolio_summary(artist, public_only=True)
    return {
        "found": True,
        "artist": {
            "artist_id": artist.id,
            "stage_name": artist.stage_name,
            "category": artist.category.name if artist.category else "",
            "bio": artist.bio,
            "years_of_experience": artist.years_of_experience,
            "location": cov["base_location"],
            "base_location": cov["base_location"],
            "service_coverage_label": cov["service_coverage_label"],
            "covered_states_count": cov["covered_states_count"],
            "covered_districts_count": cov["covered_districts_count"],
            "service_states": cov["service_states"],
            "starting_price_inr": str(artist.starting_price),
            "max_performing_hours": (
                float(artist.max_performing_hours)
                if artist.max_performing_hours is not None
                else None
            ),
            "has_active_offer": public_offer is not None,
            "discount_percentage": public_offer["discount_percentage"] if public_offer else None,
            "discount_amount_inr": public_offer["discount_amount"] if public_offer else None,
            "discounted_price_inr": public_offer["discounted_price"] if public_offer else None,
            "active_offer": public_offer,
            "travel_preference": cov["travel_preference"],
            "performance_types": artist.performance_types if isinstance(artist.performance_types, list) else [],
            "is_verified": artist.is_verified,
            "avg_rating": avg_rating,
            "review_count": review_agg["review_count"] or 0,
            "portfolio_url": artist.portfolio_url,
            "featured_portfolio_item": portfolio_summary["featured_portfolio_item"],
            "portfolio_counts": portfolio_summary["portfolio_counts"],
        },
    }


def check_artist_availability(
    date_str: str,
    artist_id: int | None = None,
    stage_name: str = "",
) -> dict[str, Any]:
    """
    Check whether a specific active artist is available on a given YYYY-MM-DD date.
    Reuses is_artist_date_occupied() without modifying any booking or availability records.
    """
    cleaned_date = (date_str or "").strip()
    if not cleaned_date:
        raise ValueError("Please provide a date in YYYY-MM-DD format.")

    try:
        target_date = date.fromisoformat(cleaned_date)
    except ValueError as exc:
        raise ValueError("Invalid date format. Expected YYYY-MM-DD (e.g. 2026-12-25).") from exc

    artist, candidates = _resolve_active_artist(artist_id=artist_id, stage_name=stage_name)

    if not artist and len(candidates) > 1:
        return {
            "found": False,
            "ambiguous": True,
            "message": "Multiple artists matched that name. Please clarify which artist to check.",
            "candidates": [
                {
                    "artist_id": c.id,
                    "stage_name": c.stage_name,
                    "category": c.category.name if c.category else "",
                    "location": c.location,
                }
                for c in candidates
            ],
        }

    if not artist:
        return {
            "found": False,
            "message": "No active artist profile matched your request.",
        }

    # Import lazily to avoid circular imports with views.py
    from app.views import is_artist_date_occupied

    is_occupied, _reason, _conflict = is_artist_date_occupied(artist, target_date)

    return {
        "found": True,
        "artist_id": artist.id,
        "stage_name": artist.stage_name,
        "date": target_date.isoformat(),
        "timezone": "Asia/Kolkata",
        "is_available": not is_occupied,
        "status": "unavailable" if is_occupied else "available",
        "summary": (
            f"{artist.stage_name} is unavailable on {target_date.isoformat()}."
            if is_occupied
            else f"{artist.stage_name} appears available on {target_date.isoformat()}."
        ),
    }


def get_categories() -> dict[str, Any]:
    """
    Retrieve all available TalentHire artist categories with active artist counts.
    """
    categories = (
        Category.objects.annotate(
            active_artists_count=Count(
                "artists",
                filter=Q(artists__is_active=True, artists__user__is_active=True),
            )
        )
        .order_by("name")
    )

    return {
        "total_categories": categories.count(),
        "categories": [
            {
                "id": c.id,
                "name": c.name,
                "description": c.description,
                "active_artists_count": c.active_artists_count,
            }
            for c in categories
        ],
    }


def get_platform_policies(topic: str = "all") -> dict[str, Any]:
    """
    Retrieve authoritative TalentHire booking, payment, commission, cancellation,
    refund, and rescheduling policies.
    """
    commission_pct = str(PLATFORM_COMMISSION_PERCENT)
    artist_share_pct = str(Decimal("100.00") - PLATFORM_COMMISSION_PERCENT)

    policies = {
        "booking": {
            "workflow": (
                "Customers browse active artist profiles, check availability on the artist's calendar, "
                "and submit a booking request. Pending requests do not lock an artist's date."
            ),
            "reservation_window_hours": 24,
            "reservation_rule": (
                "Once an artist accepts a booking request, a 24-hour payment reservation window begins "
                "and locks that date. Unpaid reservations expire automatically after 24 hours."
            ),
            "timezone": "Asia/Kolkata",
        },
        "payment_and_commission": {
            "payment_gateway": "Razorpay",
            "currency": "INR",
            "platform_commission_percentage": commission_pct,
            "artist_payout_percentage": artist_share_pct,
            "summary": (
                f"Payments are processed securely via Razorpay. TalentHire charges a {commission_pct}% "
                f"platform commission, and {artist_share_pct}% goes to the performing artist."
            ),
        },
        "cancellation_and_refund": {
            "customer_gt_7_days": "100% refund if cancelled more than 7 days before the event.",
            "customer_3_to_7_days": "50% refund if cancelled 3 to 7 days before the event.",
            "customer_lt_3_days": "0% refund if cancelled less than 3 days before the event.",
            "artist_or_admin_cancel": "100% refund if cancelled by the artist or platform admin.",
            "partial_refund_split": (
                f"For partial refunds, retained funds are split between TalentHire ({commission_pct}%) "
                f"and the artist ({artist_share_pct}%)."
            ),
        },
        "rescheduling": {
            "rule": (
                "Customers can submit a rescheduling request for an eligible booking from their dashboard. "
                "The artist can approve or reject the requested new date from their Artist Dashboard."
            ),
        },
        "service_coverage": {
            "base_location": "The artist's home/base city, district, and state.",
            "service_coverage": (
                "The exact list of districts selected by the artist (ArtistServiceDistrict). "
                "This is the authoritative source for where the artist accepts bookings."
            ),
            "travel_preference": (
                "A general travel preference indicator only; it does NOT expand service coverage "
                "or allow bookings outside selected service districts."
            ),
        },
        "collaboration_and_team_bookings": {
            "invitation_rule": (
                "An artist can invite another verified active artist to a collaboration team ONLY if "
                "their selected service districts share at least one exact district "
                "(Artist A service district IDs ∩ Artist B service district IDs != empty). "
                "Base location, state-only overlap, and travel preference do not qualify."
            ),
            "team_coverage_rule": (
                "A team's bookable service coverage is the strict intersection of all active members' "
                "selected service districts."
            ),
            "team_booking_workflow": (
                "1) Customer books a team package in a district covered by the team's shared coverage. "
                "2) Team owner reviews and approves/rejects first. "
                "3) Participating members must confirm within 48 hours (48-hour member confirmation expiry). "
                "4) Once all participating members confirm, customer has 24 hours to pay (24-hour unpaid expiry)."
            ),
            "contact_visibility_rules": (
                "Only after team owner approval and all participating members' acceptance: "
                "Customer sees ONLY the team owner's phone number; "
                "Team owner sees customer's phone + participating artists' phones; "
                "Participating artists see team owner + other participating artists' phones; "
                "Non-participating team members' phone numbers are never exposed."
            ),
        },
        "navigation_guide": {
            "home": "/ (Home page with quick artist search and featured categories)",
            "explore_artists": "/artists (Explore Artists, filter by category/state/district/price, and Collaboration Teams tab)",
            "artist_profile": "/artists/<artist_id> (View artist portfolio, ratings, service coverage, and booking form)",
            "team_profile": "/teams/<team_id> (View collaboration team members, packages, and shared coverage)",
            "customer_dashboard": "/customer-dashboard (Manage bookings, team bookings, favorites, notifications, and profile)",
            "artist_dashboard": "/artist-dashboard (Manage bookings, portfolio, availability, earnings, collaboration teams, and Help & Support)",
            "artist_registration": "/artist-register (Set up your artist profile and service districts)",
            "about_and_contact": "/about (About TalentHire and platform contact information)",
            "login": "/login (Sign in to your Customer, Artist, or Admin account)",
            "register": "/register (Create a new Customer or Performing Artist account)",
        },
        "offers_and_discounts": {
            "overview": (
                "Artists can configure percentage-based promotional offers (0.01% to 99.99%) "
                "from /artist-dashboard -> Offers & Discounts without changing their original starting fee."
            ),
            "validity_options": (
                "Three validity modes are supported: (1) No expiry (active immediately until deactivated), "
                "(2) Custom date range (scheduled until start date, auto-expired after end date), and "
                "(3) Immediate activation with an expiry date."
            ),
            "single_active_rule": (
                "Each artist may have at most one active or scheduled offer at a time. "
                "Only currently active offers are shown publicly; scheduled, expired, and inactive offers are hidden."
            ),
            "booking_snapshot_and_commission": (
                "When a customer creates an individual artist booking while an offer is active, the backend "
                "calculates and snapshots original_price, discount_percentage, discount_amount, and agreed_price. "
                f"Later offer edits or expiry do not alter existing bookings. TalentHire's {commission_pct}% commission "
                f"and {artist_share_pct}% artist share are calculated on the final discounted booking amount."
            ),
            "team_booking_scope": (
                "Individual artist offers apply only to individual artist bookings and are not automatically applied "
                "to collaboration team package prices."
            ),
        },
        "faq": {
            "registration_and_login": "Create a Customer or Artist account on /register, or sign in at /login using your username/email or Google.",
            "artist_discovery": "Use /artists to filter by category, state, exact service district, and budget. Only artists who selected your district in ArtistServiceDistrict can be booked there.",
            "bookings": "Submit a booking on an artist (/artists/<id>) or team (/teams/<id>) page. Track statuses and deadlines in /customer-dashboard or /artist-dashboard.",
            "payments_and_refunds": f"Payments run via Razorpay with an {commission_pct}% platform commission. Refunds follow the >7 days (100%), 3-7 days (50%), <3 days (0%) policy; estimated refunds are previews until processed.",
            "collaboration": "Artists can create teams in /artist-dashboard -> Collaboration and invite verified artists who share at least one exact service district.",
            "verification": "Admin reviews artist profiles and portfolios. Artists can check verification status and any notes in /artist-dashboard.",
            "account_support": "For unresolved issues, artists can submit a support ticket in /artist-dashboard (Help & Support tab) to message admins directly; customers can check /customer-dashboard or /about.",
        },
    }

    normalized_topic = (topic or "all").strip().lower()
    topic_map = {
        "booking": {"booking": policies["booking"]},
        "payment": {"payment_and_commission": policies["payment_and_commission"]},
        "commission": {"payment_and_commission": policies["payment_and_commission"]},
        "cancellation": {"cancellation_and_refund": policies["cancellation_and_refund"]},
        "refund": {"cancellation_and_refund": policies["cancellation_and_refund"]},
        "rescheduling": {"rescheduling": policies["rescheduling"]},
        "service_coverage": {"service_coverage": policies["service_coverage"]},
        "location": {"service_coverage": policies["service_coverage"]},
        "collaboration": {"collaboration_and_team_bookings": policies["collaboration_and_team_bookings"]},
        "team_booking": {"collaboration_and_team_bookings": policies["collaboration_and_team_bookings"]},
        "offers": {"offers_and_discounts": policies["offers_and_discounts"]},
        "discount": {"offers_and_discounts": policies["offers_and_discounts"]},
        "discounts": {"offers_and_discounts": policies["offers_and_discounts"]},
        "navigation": {"navigation_guide": policies["navigation_guide"]},
        "guide": {"navigation_guide": policies["navigation_guide"]},
        "offers_and_discounts": {
            "overview": (
                "Artists can configure percentage-based promotional offers (0.01% to 99.99%) "
                "from /artist-dashboard -> Offers & Discounts without changing their original starting fee."
            ),
            "validity_options": (
                "Three validity modes are supported: (1) No expiry (active immediately until deactivated), "
                "(2) Custom date range (scheduled until start date, auto-expired after end date), and "
                "(3) Immediate activation with an expiry date."
            ),
            "single_active_rule": (
                "Each artist may have at most one active or scheduled offer at a time. "
                "Only currently active offers are shown publicly; scheduled, expired, and inactive offers are hidden."
            ),
            "booking_snapshot_and_commission": (
                "When a customer creates an individual artist booking while an offer is active, the backend "
                "calculates and snapshots original_price, discount_percentage, discount_amount, and agreed_price. "
                f"Later offer edits or expiry do not alter existing bookings. TalentHire's {commission_pct}% commission "
                f"and {artist_share_pct}% artist share are calculated on the final discounted booking amount."
            ),
            "team_booking_scope": (
                "Individual artist offers apply only to individual artist bookings and are not automatically applied "
                "to collaboration team package prices."
            ),
        },
        "faq": {"faq": policies["faq"]},
        "support": {
            "offers_and_discounts": {
            "overview": (
                "Artists can configure percentage-based promotional offers (0.01% to 99.99%) "
                "from /artist-dashboard -> Offers & Discounts without changing their original starting fee."
            ),
            "validity_options": (
                "Three validity modes are supported: (1) No expiry (active immediately until deactivated), "
                "(2) Custom date range (scheduled until start date, auto-expired after end date), and "
                "(3) Immediate activation with an expiry date."
            ),
            "single_active_rule": (
                "Each artist may have at most one active or scheduled offer at a time. "
                "Only currently active offers are shown publicly; scheduled, expired, and inactive offers are hidden."
            ),
            "booking_snapshot_and_commission": (
                "When a customer creates an individual artist booking while an offer is active, the backend "
                "calculates and snapshots original_price, discount_percentage, discount_amount, and agreed_price. "
                f"Later offer edits or expiry do not alter existing bookings. TalentHire's {commission_pct}% commission "
                f"and {artist_share_pct}% artist share are calculated on the final discounted booking amount."
            ),
            "team_booking_scope": (
                "Individual artist offers apply only to individual artist bookings and are not automatically applied "
                "to collaboration team package prices."
            ),
        },
        "faq": {"account_support": policies["faq"]["account_support"]},
            "navigation_guide": policies["navigation_guide"],
        },
    }

    if normalized_topic in topic_map:
        return {"topic": normalized_topic, "policies": topic_map[normalized_topic]}

    return {"topic": "all", "policies": policies}


def _require_customer_user(user: Any) -> Any:
    if not user or not getattr(user, "is_authenticated", False):
        raise ValueError("Authentication required to access customer account data.")
    if getattr(user, "artist_profile", None) is not None:
        raise ValueError("Customer account tools are only available to customer accounts.")
    return user


def _parse_positive_int(value: Any, field_name: str) -> int:
    try:
        parsed = int(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"Invalid {field_name}: must be an integer.") from exc
    if parsed <= 0:
        raise ValueError(f"Invalid {field_name}: must be a positive integer.")
    return parsed


def _format_kolkata_dt(dt: Any) -> str:
    if not dt:
        return ""
    return timezone.localtime(dt, timezone=KOLKATA_TZ).strftime("%b %d, %Y %I:%M %p IST")


def get_my_bookings(
    user: Any,
    status_filter: str = "all",
    limit: int = 10,
) -> dict[str, Any]:
    """
    Retrieve the authenticated customer's bookings with optional status filtering.
    """
    customer = _require_customer_user(user)
    qs = (
        Booking.objects.filter(customer=customer)
        .select_related("artist", "artist__category", "payment")
    )

    normalized = (status_filter or "all").strip().lower()
    if normalized == "upcoming":
        qs = qs.filter(
            status__in=[Booking.Status.PENDING, Booking.Status.ACCEPTED],
            event_date__gte=timezone.now(),
        ).order_by("event_date")
    elif normalized in (
        Booking.Status.PENDING,
        Booking.Status.ACCEPTED,
        Booking.Status.REJECTED,
        Booking.Status.CANCELLED,
        Booking.Status.COMPLETED,
        Booking.Status.EXPIRED,
        Booking.Status.UNAVAILABLE,
    ):
        qs = qs.filter(status=normalized).order_by("-created_at")
    elif normalized in ("all", ""):
        qs = qs.order_by("-created_at")
    else:
        raise ValueError(
            "Invalid status_filter. Use all, upcoming, pending, accepted, completed, cancelled, rejected, or expired."
        )

    try:
        safe_limit = max(1, min(20, int(limit or 10)))
    except (TypeError, ValueError):
        safe_limit = 10

    total_count = qs.count()
    bookings = []
    for b in qs[:safe_limit]:
        payment = getattr(b, "payment", None)
        bookings.append(
            {
                "booking_id": b.id,
                "artist_name": b.artist.stage_name,
                "category": b.artist.category.name if b.artist.category else "",
                "event_type": b.event_type,
                "event_date": _format_kolkata_dt(b.event_date),
                "event_location": b.event_location,
                "status": b.status,
                "original_price_inr": str(b.original_price) if b.original_price is not None else None,
                "discount_percentage": str(b.discount_percentage) if b.discount_percentage else "0.00",
                "discount_amount_inr": str(b.discount_amount) if b.discount_amount else "0.00",
                "has_discount": bool(b.discount_percentage and b.discount_percentage > Decimal("0.00")),
                "agreed_price_inr": str(b.agreed_price) if b.agreed_price is not None else None,
                "payment_status": payment.status if payment else "unpaid",
                "payment_deadline": (
                    _format_kolkata_dt(b.expires_at)
                    if b.status == Booking.Status.ACCEPTED and (not payment or payment.status != Payment.Status.SUCCESS) and b.expires_at
                    else None
                ),
            }
        )

    return {
        "status_filter": normalized or "all",
        "total_count": total_count,
        "returned_count": len(bookings),
        "bookings": bookings,
    }


def get_booking_details(
    user: Any,
    booking_id: int,
) -> dict[str, Any]:
    """
    Retrieve details of a specific booking owned by the authenticated customer.
    """
    customer = _require_customer_user(user)
    bid = _parse_positive_int(booking_id, "booking_id")

    booking = (
        Booking.objects.filter(id=bid, customer=customer)
        .select_related("artist", "artist__category", "payment", "cancellation")
        .first()
    )
    if not booking:
        return {
            "found": False,
            "message": "Booking not found for your account.",
        }

    payment = getattr(booking, "payment", None)
    cancellation = getattr(booking, "cancellation", None)

    details: dict[str, Any] = {
        "booking_id": booking.id,
        "artist_id": booking.artist_id,
        "artist_name": booking.artist.stage_name,
        "category": booking.artist.category.name if booking.artist.category else "",
        "event_type": booking.event_type,
        "event_date": _format_kolkata_dt(booking.event_date),
        "event_location": booking.event_location,
        "venue_name": booking.venue_name,
        "city": booking.city,
        "status": booking.status,
        "customer_budget_inr": str(booking.customer_budget) if booking.customer_budget is not None else None,
        "original_price_inr": str(booking.original_price) if booking.original_price is not None else None,
        "discount_percentage": str(booking.discount_percentage) if booking.discount_percentage else "0.00",
        "discount_amount_inr": str(booking.discount_amount) if booking.discount_amount else "0.00",
        "has_discount": bool(booking.discount_percentage and booking.discount_percentage > Decimal("0.00")),
        "agreed_price_inr": str(booking.agreed_price) if booking.agreed_price is not None else None,
        "payment_status": payment.status if payment else "unpaid",
        "paid_amount_inr": str(payment.amount) if (payment and payment.status == Payment.Status.SUCCESS) else None,
        "payment_deadline": (
            _format_kolkata_dt(booking.expires_at)
            if booking.status == Booking.Status.ACCEPTED and (not payment or payment.status != Payment.Status.SUCCESS) and booking.expires_at
            else None
        ),
    }

    if cancellation:
        details["cancellation"] = {
            "cancelled_by": cancellation.cancelled_by,
            "policy_applied": cancellation.policy_applied,
            "refund_percentage": str(cancellation.refund_percentage),
            "refund_amount_inr": str(cancellation.refund_amount),
        }

    return {
        "found": True,
        "booking": details,
    }


def get_my_payment_status(
    user: Any,
    booking_id: int | None = None,
    limit: int = 10,
) -> dict[str, Any]:
    """
    Retrieve payment status and amounts for the authenticated customer's bookings.
    Never exposes Razorpay order IDs, transaction IDs, or gateway secrets.
    """
    customer = _require_customer_user(user)
    qs = (
        Payment.objects.filter(booking__customer=customer)
        .select_related("booking", "booking__artist")
        .prefetch_related("refunds")
        .order_by("-created_at")
    )

    if booking_id is not None and str(booking_id).strip() != "":
        bid = _parse_positive_int(booking_id, "booking_id")
        qs = qs.filter(booking_id=bid)

    try:
        safe_limit = max(1, min(20, int(limit or 10)))
    except (TypeError, ValueError):
        safe_limit = 10

    total_count = qs.count()
    payments = []
    for p in qs[:safe_limit]:
        refunds = [
            {
                "amount_inr": str(r.amount),
                "status": r.status,
                "reason": r.reason,
            }
            for r in p.refunds.all()
        ]
        payments.append(
            {
                "booking_id": p.booking_id,
                "artist_name": p.booking.artist.stage_name,
                "event_type": p.booking.event_type,
                "booking_status": p.booking.status,
                "payment_status": p.status,
                "amount_inr": str(p.amount),
                "commission_percentage": str(p.commission_percentage),
                "created_at": _format_kolkata_dt(p.created_at),
                "refunds": refunds,
            }
        )

    return {
        "total_count": total_count,
        "returned_count": len(payments),
        "payments": payments,
    }


def get_cancellation_refund_details(
    user: Any,
    booking_id: int | None = None,
) -> dict[str, Any]:
    """
    Calculate read-only cancellation eligibility and estimated refund for a specific
    customer booking, or return general cancellation policy rules if no booking_id is given.
    Never cancels or modifies any booking.
    """
    customer = _require_customer_user(user)

    if booking_id is None or str(booking_id).strip() == "":
        return get_platform_policies(topic="cancellation")

    bid = _parse_positive_int(booking_id, "booking_id")
    booking = (
        Booking.objects.filter(id=bid, customer=customer)
        .select_related("artist", "payment")
        .first()
    )
    if not booking:
        return {
            "found": False,
            "message": "Booking not found for your account.",
        }

    if booking.status == Booking.Status.COMPLETED:
        return {
            "found": True,
            "booking_id": booking.id,
            "eligible_to_cancel": False,
            "message": "This booking is already completed and cannot be cancelled.",
        }

    if booking.status == Booking.Status.CANCELLED:
        return {
            "found": True,
            "booking_id": booking.id,
            "eligible_to_cancel": False,
            "message": "This booking is already cancelled.",
        }

    calc = calculate_cancellation_refund(booking, cancelled_by="customer")
    return {
        "found": True,
        "booking_id": booking.id,
        "artist_name": booking.artist.stage_name,
        "event_type": booking.event_type,
        "event_date": _format_kolkata_dt(booking.event_date),
        "status": booking.status,
        "eligible_to_cancel": True,
        "policy_applied": calc["policy_applied"],
        "days_until_event": calc["days_until_event"],
        "refund_percentage": str(calc["refund_percentage"]),
        "paid_amount_inr": str(calc["paid_amount"]),
        "estimated_refund_amount_inr": str(calc["refund_amount"]),
        "retained_amount_inr": str(calc["retained_amount"]),
        "is_eligible_for_refund": calc["is_eligible_for_refund"],
        "note": "Read-only estimate. To cancel this booking, please use your Customer Dashboard.",
    }


def get_my_favorites(
    user: Any,
    limit: int = 10,
) -> dict[str, Any]:
    """
    Retrieve the authenticated customer's favorite active artists.
    """
    customer = _require_customer_user(user)
    try:
        safe_limit = max(1, min(20, int(limit or 10)))
    except (TypeError, ValueError):
        safe_limit = 10

    qs = (
        FavoriteArtist.objects.filter(
            customer=customer,
            artist__is_active=True,
            artist__user__is_active=True,
        )
        .select_related("artist", "artist__category")
        .order_by("-created_at")
    )

    total_count = qs.count()
    fav_items = list(qs[:safe_limit])
    now = timezone.now()
    active_offers_map = get_active_offers_map([fav.artist_id for fav in fav_items], now=now)
    favorites = []
    for fav in fav_items:
        public_offer = build_public_offer_payload(
            fav.artist,
            offer=active_offers_map.get(fav.artist_id),
            now=now,
        )
        favorites.append(
            {
                "artist_id": fav.artist.id,
                "stage_name": fav.artist.stage_name,
                "category": fav.artist.category.name if fav.artist.category else "",
                "location": fav.artist.location,
                "starting_price_inr": str(fav.artist.starting_price),
                "has_active_offer": public_offer is not None,
                "discount_percentage": public_offer["discount_percentage"] if public_offer else None,
                "discount_amount_inr": public_offer["discount_amount"] if public_offer else None,
                "discounted_price_inr": public_offer["discounted_price"] if public_offer else None,
                "active_offer": public_offer,
                "is_verified": fav.artist.is_verified,
            }
        )

    return {
        "total_count": total_count,
        "returned_count": len(favorites),
        "favorites": favorites,
    }


def get_my_notifications(
    user: Any,
    unread_only: bool = False,
    limit: int = 10,
) -> dict[str, Any]:
    """
    Retrieve notifications belonging to the authenticated customer.
    """
    customer = _require_customer_user(user)
    try:
        safe_limit = max(1, min(20, int(limit or 10)))
    except (TypeError, ValueError):
        safe_limit = 10

    base_qs = Notification.objects.filter(user=customer).order_by("-created_at")
    unread_count = base_qs.filter(is_read=False).count()

    qs = base_qs.filter(is_read=False) if unread_only else base_qs
    notifications = [
        {
            "id": n.id,
            "title": n.title,
            "message": n.message,
            "notification_type": n.notification_type,
            "is_read": n.is_read,
            "created_at": _format_kolkata_dt(n.created_at),
        }
        for n in qs[:safe_limit]
    ]

    return {
        "unread_count": unread_count,
        "returned_count": len(notifications),
        "notifications": notifications,
    }


def _require_artist_profile(user: Any) -> ArtistProfile:
    if not user or not getattr(user, "is_authenticated", False):
        raise ValueError("Authentication required to access artist account data.")
    artist = getattr(user, "artist_profile", None)
    if not artist:
        raise ValueError("Artist account tools are only available to performing artists.")
    return artist


def get_my_artist_profile(user: Any) -> dict[str, Any]:
    """
    Retrieve the authenticated artist's own profile including verification status,
    category, experience, location, and starting price.
    """
    artist = _require_artist_profile(user)
    review_agg = artist.reviews.aggregate(avg_rating=Avg("rating"), review_count=Count("id"))
    avg_rating = (
        round(float(review_agg["avg_rating"]), 1)
        if review_agg["avg_rating"] is not None
        else None
    )

    cov = _get_artist_coverage_summary(artist)
    now = timezone.now()
    current_offer = get_artist_current_offer(artist, now=now)
    public_offer = build_public_offer_payload(artist, offer=current_offer, now=now)
    active_or_scheduled = get_artist_active_or_scheduled_offer(artist, now=now)
    portfolio_summary = _get_artist_portfolio_summary(artist, public_only=False)
    profile: dict[str, Any] = {
        "artist_id": artist.id,
        "stage_name": artist.stage_name,
        "category": artist.category.name if artist.category else "",
        "is_verified": artist.is_verified,
        "is_active": artist.is_active,
        "years_of_experience": artist.years_of_experience,
        "location": cov["base_location"],
        "base_location": cov["base_location"],
        "service_coverage_label": cov["service_coverage_label"],
        "covered_states_count": cov["covered_states_count"],
        "covered_districts_count": cov["covered_districts_count"],
        "service_states": cov["service_states"],
        "starting_price_inr": str(artist.starting_price),
        "max_performing_hours": (
            float(artist.max_performing_hours)
            if artist.max_performing_hours is not None
            else None
        ),
        "has_active_offer": public_offer is not None,
        "discount_percentage": public_offer["discount_percentage"] if public_offer else None,
        "discount_amount_inr": public_offer["discount_amount"] if public_offer else None,
        "discounted_price_inr": public_offer["discounted_price"] if public_offer else None,
        "active_offer": public_offer,
        "active_or_scheduled_offer_status": (
            active_or_scheduled.get_status(now) if active_or_scheduled else None
        ),
        "travel_preference": cov["travel_preference"],
        "performance_types": artist.performance_types if isinstance(artist.performance_types, list) else [],
        "bio": artist.bio,
        "portfolio_count": portfolio_summary["portfolio_counts"]["total"],
        "featured_portfolio_item": portfolio_summary["featured_portfolio_item"],
        "portfolio_counts": portfolio_summary["portfolio_counts"],
        "avg_rating": avg_rating,
        "review_count": review_agg["review_count"] or 0,
    }
    if not artist.is_verified and artist.rejection_notes:
        profile["verification_notes"] = artist.rejection_notes

    return {"found": True, "profile": profile}


def get_my_incoming_bookings(
    user: Any,
    status_filter: str = "all",
    limit: int = 10,
) -> dict[str, Any]:
    """
    Retrieve booking requests belonging to the authenticated artist.
    Never exposes customer phone numbers, emails, or payment gateway IDs.
    """
    artist = _require_artist_profile(user)
    qs = Booking.objects.filter(artist=artist).select_related("customer", "payment")

    normalized = (status_filter or "all").strip().lower()
    if normalized == "upcoming":
        qs = qs.filter(
            status=Booking.Status.ACCEPTED,
            event_date__gte=timezone.now(),
        ).order_by("event_date")
    elif normalized in (
        Booking.Status.PENDING,
        Booking.Status.ACCEPTED,
        Booking.Status.REJECTED,
        Booking.Status.COMPLETED,
        Booking.Status.CANCELLED,
        Booking.Status.EXPIRED,
        Booking.Status.UNAVAILABLE,
    ):
        qs = qs.filter(status=normalized).order_by("-created_at")
    elif normalized in ("all", ""):
        qs = qs.order_by("-created_at")
    else:
        raise ValueError(
            "Invalid status_filter. Use all, upcoming, pending, accepted, rejected, completed, cancelled, or expired."
        )

    try:
        safe_limit = max(1, min(20, int(limit or 10)))
    except (TypeError, ValueError):
        safe_limit = 10

    total_count = qs.count()
    bookings = []
    for b in qs[:safe_limit]:
        payment = getattr(b, "payment", None)
        customer_name = (b.customer.get_full_name() or b.customer.username) if b.customer else "Customer"
        bookings.append(
            {
                "booking_id": b.id,
                "customer_name": customer_name,
                "event_type": b.event_type,
                "event_date": _format_kolkata_dt(b.event_date),
                "event_location": b.event_location,
                "status": b.status,
                "customer_budget_inr": str(b.customer_budget) if b.customer_budget is not None else None,
                "original_price_inr": str(b.original_price) if b.original_price is not None else None,
                "discount_percentage": str(b.discount_percentage) if b.discount_percentage else "0.00",
                "discount_amount_inr": str(b.discount_amount) if b.discount_amount else "0.00",
                "has_discount": bool(b.discount_percentage and b.discount_percentage > Decimal("0.00")),
                "agreed_price_inr": str(b.agreed_price) if b.agreed_price is not None else None,
                "payment_status": payment.status if payment else "unpaid",
                "payment_deadline": (
                    _format_kolkata_dt(b.expires_at)
                    if b.status == Booking.Status.ACCEPTED and (not payment or payment.status != Payment.Status.SUCCESS) and b.expires_at
                    else None
                ),
            }
        )

    return {
        "status_filter": normalized or "all",
        "total_count": total_count,
        "returned_count": len(bookings),
        "bookings": bookings,
    }


def get_my_artist_booking_details(
    user: Any,
    booking_id: int,
) -> dict[str, Any]:
    """
    Retrieve details of a specific booking belonging to the authenticated artist.
    Never exposes customer phone numbers, emails, or payment gateway identifiers.
    """
    artist = _require_artist_profile(user)
    bid = _parse_positive_int(booking_id, "booking_id")

    booking = (
        Booking.objects.filter(id=bid, artist=artist)
        .select_related("customer", "payment", "cancellation")
        .first()
    )
    if not booking:
        return {
            "found": False,
            "message": "Booking not found for your artist account.",
        }

    payment = getattr(booking, "payment", None)
    cancellation = getattr(booking, "cancellation", None)
    customer_name = (booking.customer.get_full_name() or booking.customer.username) if booking.customer else "Customer"

    artist_share = None
    commission_amount = None
    if payment and payment.artist_amount and payment.artist_amount > Decimal("0.00"):
        artist_share = str(payment.artist_amount)
        commission_amount = str(payment.commission_amount)
    elif booking.agreed_price is not None:
        price = Decimal(str(booking.agreed_price))
        share = (price * Decimal("0.92")).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        artist_share = str(share)
        commission_amount = str(price - share)

    details: dict[str, Any] = {
        "booking_id": booking.id,
        "customer_name": customer_name,
        "event_type": booking.event_type,
        "event_date": _format_kolkata_dt(booking.event_date),
        "event_location": booking.event_location,
        "venue_name": booking.venue_name,
        "city": booking.city,
        "performance_duration": booking.performance_duration,
        "expected_audience_size": booking.expected_audience_size,
        "status": booking.status,
        "customer_budget_inr": str(booking.customer_budget) if booking.customer_budget is not None else None,
        "original_price_inr": str(booking.original_price) if booking.original_price is not None else None,
        "discount_percentage": str(booking.discount_percentage) if booking.discount_percentage else "0.00",
        "discount_amount_inr": str(booking.discount_amount) if booking.discount_amount else "0.00",
        "has_discount": bool(booking.discount_percentage and booking.discount_percentage > Decimal("0.00")),
        "agreed_price_inr": str(booking.agreed_price) if booking.agreed_price is not None else None,
        "artist_share_inr": artist_share,
        "commission_amount_inr": commission_amount,
        "payment_status": payment.status if payment else "unpaid",
        "payment_deadline": (
            _format_kolkata_dt(booking.expires_at)
            if booking.status == Booking.Status.ACCEPTED and (not payment or payment.status != Payment.Status.SUCCESS) and booking.expires_at
            else None
        ),
    }

    if cancellation:
        details["cancellation"] = {
            "cancelled_by": cancellation.cancelled_by,
            "policy_applied": cancellation.policy_applied,
            "artist_payout_inr": str(cancellation.artist_payout),
        }

    return {"found": True, "booking": details}


def get_my_earnings(
    user: Any,
    limit: int = 10,
) -> dict[str, Any]:
    """
    Retrieve the authenticated artist's earnings summary (completed vs pending)
    and recent payment breakdowns (92% artist share, 8% platform commission).
    """
    artist = _require_artist_profile(user)
    bookings_qs = (
        Booking.objects.filter(artist=artist)
        .select_related("payment")
        .order_by("-created_at")
    )

    completed_earnings = Decimal("0.00")
    pending_earnings = Decimal("0.00")
    total_commission = Decimal("0.00")
    payment_items = []

    for b in bookings_qs:
        payment = getattr(b, "payment", None)
        if b.agreed_price is not None:
            price = Decimal(str(b.agreed_price))
            expected_artist_share = (price * Decimal("0.92")).quantize(
                Decimal("0.01"), rounding=ROUND_HALF_UP
            )
            expected_commission = price - expected_artist_share
        else:
            price = Decimal("0.00")
            expected_artist_share = Decimal("0.00")
            expected_commission = Decimal("0.00")

        artist_share = (
            payment.artist_amount
            if payment and payment.artist_amount and payment.artist_amount > Decimal("0.00")
            else expected_artist_share
        )
        comm_amt = (
            payment.commission_amount
            if payment and payment.commission_amount and payment.commission_amount > Decimal("0.00")
            else expected_commission
        )

        if b.status == Booking.Status.COMPLETED:
            if payment and payment.status == Payment.Status.SUCCESS:
                completed_earnings += artist_share
                total_commission += comm_amt
            else:
                pending_earnings += artist_share
        elif b.status == Booking.Status.ACCEPTED:
            pending_earnings += artist_share
            if payment and payment.status == Payment.Status.SUCCESS:
                total_commission += comm_amt

        if payment:
            payment_items.append(
                {
                    "booking_id": b.id,
                    "event_type": b.event_type,
                    "booking_status": b.status,
                    "payment_status": payment.status,
                    "gross_amount_inr": str(payment.amount),
                    "commission_percentage": str(payment.commission_percentage),
                    "commission_amount_inr": str(comm_amt),
                    "artist_share_inr": str(artist_share),
                    "date": _format_kolkata_dt(payment.created_at),
                }
            )

    try:
        safe_limit = max(1, min(20, int(limit or 10)))
    except (TypeError, ValueError):
        safe_limit = 10

    # Team booking artist payouts (strictly scoped to this artist only)
    team_payouts_qs = (
        TeamBookingArtistPayout.objects.filter(artist=artist)
        .select_related("team_booking", "team_booking__team")
        .order_by("-created_at", "-id")
    )
    team_paid_total = Decimal("0.00")
    team_pending_total = Decimal("0.00")
    team_payout_items = []
    for p in team_payouts_qs:
        amt = p.allocated_amount or Decimal("0.00")
        if p.payout_status == TeamBookingArtistPayout.Status.PAID:
            team_paid_total += amt
        elif p.payout_status in (
            TeamBookingArtistPayout.Status.PENDING,
            TeamBookingArtistPayout.Status.PROCESSING,
        ):
            team_pending_total += amt

        if len(team_payout_items) < safe_limit:
            team_payout_items.append(
                {
                    "team_booking_id": p.team_booking_id,
                    "team_name": p.team_booking.team.name if p.team_booking and p.team_booking.team else "",
                    "event_type": p.team_booking.event_type if p.team_booking else "",
                    "allocated_amount_inr": str(amt),
                    "payout_status": p.payout_status,
                    "paid_at": _format_kolkata_dt(p.paid_at) if p.paid_at else None,
                }
            )

    return {
        "currency": "INR",
        "commission_percentage": str(PLATFORM_COMMISSION_PERCENT),
        "artist_share_percentage": str(Decimal("100.00") - PLATFORM_COMMISSION_PERCENT),
        "completed_earnings_inr": str(completed_earnings),
        "pending_earnings_inr": str(pending_earnings),
        "total_projected_earnings_inr": str(completed_earnings + pending_earnings),
        "total_commission_inr": str(total_commission),
        "payment_records_count": len(payment_items),
        "recent_payments": payment_items[:safe_limit],
        "team_payouts_summary": {
            "total_records": team_payouts_qs.count(),
            "paid_earnings_inr": str(team_paid_total),
            "pending_earnings_inr": str(team_pending_total),
            "total_allocated_inr": str(team_paid_total + team_pending_total),
        },
        "recent_team_payouts": team_payout_items,
    }


def get_my_availability(
    user: Any,
    month: str = "",
) -> dict[str, Any]:
    """
    Retrieve the authenticated artist's manually blocked dates, booked dates,
    and active 24-hour reservation dates.
    """
    artist = _require_artist_profile(user)
    month_str = (month or "").strip()

    year_filter = None
    month_filter = None
    if month_str:
        match = re.match(r"^(\d{4})-(0[1-9]|1[0-2])$", month_str)
        if not match:
            raise ValueError("Invalid month format. Expected YYYY-MM (e.g. 2026-12).")
        year_filter = int(match.group(1))
        month_filter = int(match.group(2))

    manual_qs = ArtistAvailability.objects.filter(artist=artist, is_available=False).order_by("date")
    if year_filter and month_filter:
        manual_qs = manual_qs.filter(date__year=year_filter, date__month=month_filter)

    manually_blocked = [
        {
            "date": av.date.isoformat(),
            "reason": av.reason or "Marked unavailable",
        }
        for av in manual_qs[:30]
    ]

    now_tz = timezone.now()
    bookings_qs = (
        Booking.objects.filter(
            artist=artist,
            status__in=[Booking.Status.ACCEPTED, Booking.Status.COMPLETED],
        )
        .select_related("payment")
        .order_by("event_date")
    )

    booked_dates = []
    active_reservations = []

    for b in bookings_qs:
        local_dt = timezone.localtime(b.event_date, timezone=KOLKATA_TZ)
        local_date = local_dt.date()
        if year_filter and month_filter:
            if local_date.year != year_filter or local_date.month != month_filter:
                continue

        payment = getattr(b, "payment", None)
        is_paid = bool(payment and payment.status == Payment.Status.SUCCESS)

        if b.status == Booking.Status.COMPLETED:
            booked_dates.append(
                {
                    "booking_id": b.id,
                    "date": local_date.isoformat(),
                    "event_type": b.event_type,
                    "status": "completed",
                }
            )
        elif b.status == Booking.Status.ACCEPTED and is_paid:
            booked_dates.append(
                {
                    "booking_id": b.id,
                    "date": local_date.isoformat(),
                    "event_type": b.event_type,
                    "status": "confirmed_paid",
                }
            )
        elif b.status == Booking.Status.ACCEPTED:
            deadline = b.expires_at
            is_active_res = bool(deadline and deadline > now_tz) or (b.accepted_at is None)
            if is_active_res:
                active_reservations.append(
                    {
                        "booking_id": b.id,
                        "date": local_date.isoformat(),
                        "event_type": b.event_type,
                        "status": "awaiting_payment_24h",
                        "payment_deadline": _format_kolkata_dt(deadline) if deadline else None,
                    }
                )

    return {
        "timezone": "Asia/Kolkata",
        "month_filter": month_str or "all",
        "manually_blocked_dates": manually_blocked,
        "booked_dates": booked_dates,
        "active_reservations": active_reservations,
    }


def get_my_rescheduling_requests(
    user: Any,
    status_filter: str = "all",
    limit: int = 10,
) -> dict[str, Any]:
    """
    Retrieve rescheduling requests associated with the authenticated artist.
    Never exposes customer email addresses or phone numbers.
    """
    artist = _require_artist_profile(user)
    qs = (
        ReschedulingRequest.objects.filter(artist=artist)
        .select_related("booking", "customer")
        .order_by("-requested_at")
    )

    normalized = (status_filter or "all").strip().lower()
    if normalized in (
        ReschedulingRequest.Status.PENDING,
        ReschedulingRequest.Status.APPROVED,
        ReschedulingRequest.Status.REJECTED,
        ReschedulingRequest.Status.CANCELLED,
    ):
        qs = qs.filter(status=normalized)
    elif normalized not in ("all", ""):
        raise ValueError("Invalid status_filter. Use all, pending, approved, rejected, or cancelled.")

    try:
        safe_limit = max(1, min(20, int(limit or 10)))
    except (TypeError, ValueError):
        safe_limit = 10

    total_count = qs.count()
    requests_list = []
    for r in qs[:safe_limit]:
        customer_name = (r.customer.get_full_name() or r.customer.username) if r.customer else "Customer"
        requests_list.append(
            {
                "request_id": r.id,
                "booking_id": r.booking_id,
                "customer_name": customer_name,
                "event_type": r.booking.event_type,
                "original_event_date": _format_kolkata_dt(r.original_event_date),
                "new_event_date": _format_kolkata_dt(r.new_event_date),
                "reason": r.reason,
                "artist_response": r.artist_response,
                "status": r.status,
                "requested_at": _format_kolkata_dt(r.requested_at),
            }
        )

    return {
        "status_filter": normalized or "all",
        "total_count": total_count,
        "returned_count": len(requests_list),
        "rescheduling_requests": requests_list,
    }


def search_collaboration_teams(
    query: str = "",
    district: str = "",
    state: str = "",
    limit: int = 5,
) -> dict[str, Any]:
    """
    Search public active collaboration teams on TalentHire, filtering strictly
    by the team's shared service-district intersection when district/state is given.
    """
    qs = (
        CollaborationTeam.objects.filter(is_active=True, is_publicly_visible=True)
        .select_related("owner", "owner__user", "category")
        .prefetch_related("memberships__artist", "packages")
        .order_by("-created_at")
    )
    q_str = (query or "").strip()
    if q_str:
        qs = qs.filter(
            Q(name__icontains=q_str)
            | Q(description__icontains=q_str)
            | Q(category__name__icontains=q_str)
            | Q(owner__stage_name__icontains=q_str)
        )

    dist_str = (district or "").strip().lower()
    state_str = (state or "").strip().lower()
    try:
        safe_limit = max(1, min(10, int(limit or 5)))
    except (TypeError, ValueError):
        safe_limit = 5

    matched = []
    for team in qs:
        districts_qs, is_eligible, _ = calculate_team_shared_service_districts(team)
        if not is_eligible:
            continue
        cov = serialize_district_data(districts_qs)
        if dist_str and not any(dist_str in d["name"].lower() for d in cov["districts"]):
            continue
        if state_str and not any(state_str in s["name"].lower() for s in cov["states"]):
            continue
        active_pkgs = [p for p in team.packages.all() if p.is_active]
        matched.append(
            {
                "team_id": team.id,
                "name": team.name,
                "category": team.category.name if team.category else "",
                "owner_stage_name": team.owner.stage_name,
                "active_members_count": team.get_active_members().count(),
                "shared_districts_count": cov["count"],
                "shared_states": [s["name"] for s in cov["states"]],
                "shared_districts_sample": [d["name"] for d in cov["districts"][:6]],
                "packages_count": len(active_pkgs),
                "starting_price_inr": str(min((p.starting_price for p in active_pkgs), default=Decimal("0.00"))) if active_pkgs else None,
            }
        )

    return {
        "total_matches": len(matched),
        "returned_count": min(safe_limit, len(matched)),
        "teams": matched[:safe_limit],
    }


def get_collaboration_team_details(
    team_id: int | None = None,
    team_name: str = "",
) -> dict[str, Any]:
    """Retrieve public details for an active, publicly visible collaboration team."""
    qs = CollaborationTeam.objects.filter(is_active=True, is_publicly_visible=True).select_related(
        "owner", "owner__user", "category"
    )
    team = None
    if team_id is not None:
        tid = _parse_positive_int(team_id, "team_id")
        team = qs.filter(id=tid).first()
    elif (team_name or "").strip():
        tname = team_name.strip()
        team = qs.filter(name__iexact=tname).first() or qs.filter(name__icontains=tname).first()
    else:
        raise ValueError("Provide team_id or team_name.")

    if not team:
        return {"found": False, "message": "No active public collaboration team matched that request."}

    districts_qs, is_eligible, elig_reason = calculate_team_shared_service_districts(team)
    if not is_eligible:
        return {"found": False, "message": elig_reason or "This collaboration team is currently unavailable."}

    cov = serialize_district_data(districts_qs)
    members = [
        {
            "artist_id": m.artist_id,
            "stage_name": m.artist.stage_name,
            "category": m.artist.category.name if m.artist.category else "",
            "role": m.role,
        }
        for m in team.get_active_members()
    ]
    packages = [
        {
            "package_id": p.id,
            "name": p.name,
            "starting_price_inr": str(p.starting_price),
            "duration_minutes": p.duration_minutes,
        }
        for p in team.packages.filter(is_active=True).order_by("starting_price")
    ]
    return {
        "found": True,
        "team": {
            "team_id": team.id,
            "name": team.name,
            "description": team.description,
            "category": team.category.name if team.category else "",
            "owner_stage_name": team.owner.stage_name,
            "members": members,
            "packages": packages,
            "shared_districts_count": cov["count"],
            "shared_states": [s["name"] for s in cov["states"]],
            "shared_districts": [d["name"] for d in cov["districts"]],
        },
    }


def get_my_team_bookings(
    user: Any,
    status_filter: str = "all",
    limit: int = 10,
) -> dict[str, Any]:
    """Retrieve collaboration team bookings belonging to the authenticated customer."""
    user = _require_customer_user(user)
    qs = TeamBooking.objects.filter(customer=user).select_related("team", "package").order_by("-created_at")

    normalized = (status_filter or "all").strip().lower()
    if normalized and normalized != "all":
        qs = qs.filter(status=normalized)

    try:
        safe_limit = max(1, min(20, int(limit or 10)))
    except (TypeError, ValueError):
        safe_limit = 10

    total_count = qs.count()
    items = []
    for tb in qs[:safe_limit]:
        items.append(
            {
                "team_booking_id": tb.id,
                "team_name": tb.team.name if tb.team else "",
                "package_name": tb.package_name,
                "status": tb.status,
                "status_display": tb.get_status_display(),
                "event_type": tb.event_type,
                "event_date": _format_kolkata_dt(tb.event_date),
                "event_location": tb.event_location,
                "package_price_inr": str(tb.package_price),
            }
        )
    return {
        "status_filter": normalized or "all",
        "total_count": total_count,
        "returned_count": len(items),
        "team_bookings": items,
    }


def get_team_booking_details(
    user: Any,
    team_booking_id: int,
) -> dict[str, Any]:
    """
    Retrieve detailed status and contact-safe info for a customer's own TeamBooking.
    Enforces ownership and strict contact visibility rules.
    """
    user = _require_customer_user(user)
    tbid = _parse_positive_int(team_booking_id, "team_booking_id")
    tb = (
        TeamBooking.objects.filter(id=tbid, customer=user)
        .select_related("team", "team__owner", "team__owner__user", "package", "payment")
        .prefetch_related("member_confirmations__artist")
        .first()
    )
    if not tb:
        return {"found": False, "message": "Team booking not found for your account."}

    serialized = serialize_team_booking(tb, current_user=user)
    owner_phone = ""
    if serialized.get("owner_contact") and serialized["owner_contact"].get("phone"):
        owner_phone = serialized["owner_contact"]["phone"]

    latest_cancellation = (
        TeamBookingCancellation.objects.filter(team_booking=tb)
        .select_related("refund")
        .order_by("-created_at", "-id")
        .first()
    )
    cancellation_info = None
    if latest_cancellation:
        cancellation_info = {
            "status": latest_cancellation.status,
            "cancelled_by": latest_cancellation.cancelled_by,
            "policy_applied": latest_cancellation.policy_applied,
            "refund_percentage": str(latest_cancellation.refund_percentage),
            "refund_amount_inr": str(latest_cancellation.refund_amount),
            "refund_status": (
                latest_cancellation.refund.status if latest_cancellation.refund else None
            ),
            "requested_at": _format_kolkata_dt(latest_cancellation.created_at),
            "reviewed_at": (
                _format_kolkata_dt(latest_cancellation.reviewed_at)
                if latest_cancellation.reviewed_at
                else None
            ),
        }

    return {
        "found": True,
        "team_booking": {
            "team_booking_id": tb.id,
            "team_name": serialized.get("team_name", ""),
            "package_name": serialized.get("package_name", ""),
            "status": serialized.get("status", ""),
            "status_display": serialized.get("status_display", ""),
            "event_type": serialized.get("event_type", ""),
            "event_date": _format_kolkata_dt(tb.event_date),
            "event_location": serialized.get("event_location", ""),
            "package_price_inr": serialized.get("package_price", ""),
            "payment_deadline": _format_kolkata_dt(tb.payment_deadline) if tb.payment_deadline else "",
            "member_confirmation_deadline": (
                _format_kolkata_dt(tb.member_confirmation_deadline)
                if getattr(tb, "member_confirmation_deadline", None)
                else ""
            ),
            "owner_phone": owner_phone or None,
            "participating_artists": [
                {
                    "stage_name": p.get("stage_name", ""),
                    "confirmation_status": p.get("status", ""),
                }
                for p in serialized.get("participating_artists", [])
            ],
            "cancellation": cancellation_info,
        },
    }


def find_eligible_collaboration_partners(
    user: Any,
    query: str = "",
    category: str = "",
    check_artist_name: str = "",
    limit: int = 10,
) -> dict[str, Any]:
    """
    Discover verified active artists who share at least one exact ArtistServiceDistrict
    with the authenticated artist, or explain why a specific artist is/isn't eligible.
    """
    artist = _require_artist_profile(user)
    my_cov = _get_artist_coverage_summary(artist)

    check_name = (check_artist_name or "").strip()
    if check_name:
        target, candidates = _resolve_active_artist(stage_name=check_name)
        if not target and candidates:
            target = candidates[0]
        if not target:
            inactive_target = ArtistProfile.objects.filter(stage_name__icontains=check_name).first()
            if inactive_target:
                return {
                    "checked_artist": inactive_target.stage_name,
                    "eligible": False,
                    "reason": "Target artist is inactive or unverified.",
                    "shared_districts": [],
                }
            return {
                "checked_artist": check_name,
                "eligible": False,
                "reason": "No artist matched that name.",
                "shared_districts": [],
            }
        if target.id == artist.id:
            return {
                "checked_artist": target.stage_name,
                "eligible": False,
                "reason": "You cannot invite yourself.",
                "shared_districts": [],
            }
        if not is_artist_eligible_for_collaboration(target):
            return {
                "checked_artist": target.stage_name,
                "eligible": False,
                "reason": "Target artist must be active and verified.",
                "shared_districts": [],
            }
        shared = get_shared_service_districts(artist, target)
        shared_names = [f"{d.name} ({d.state.name})" for d in shared]
        target_cov = _get_artist_coverage_summary(target)
        return {
            "checked_artist": target.stage_name,
            "target_artist_id": target.id,
            "target_category": target.category.name if target.category else "",
            "target_service_coverage": target_cov["service_coverage_label"],
            "eligible": len(shared) > 0,
            "shared_districts_count": len(shared),
            "shared_districts": shared_names,
            "reason": (
                f"Eligible: you share {len(shared)} exact service district(s)."
                if shared
                else "Ineligible: you do not share any exact service districts in ArtistServiceDistrict."
            ),
        }

    try:
        safe_limit = max(1, min(15, int(limit or 10)))
    except (TypeError, ValueError):
        safe_limit = 10

    rec_res = find_collaboration_recommendations(
        artist,
        category=category or None,
        search_query=query or None,
        page=1,
        page_size=safe_limit,
    )
    partners = [
        {
            "artist_id": c["id"],
            "stage_name": c["stage_name"],
            "category": c.get("category_name", ""),
            "base_location": c.get("location", ""),
            "starting_price_inr": str(c.get("starting_price", "")),
            "shared_districts_count": c.get("shared_districts_count", 0),
            "shared_districts": [f"{d['name']} ({d['state_name']})" for d in c.get("shared_districts", [])],
        }
        for c in rec_res.get("collaborators", [])
    ]
    return {
        "my_service_coverage": my_cov["service_coverage_label"],
        "total_eligible": rec_res.get("total_count", 0),
        "returned_count": len(partners),
        "eligible_partners": partners,
        "message": rec_res.get("message", ""),
    }


def get_my_collaboration_teams(user: Any) -> dict[str, Any]:
    """Retrieve collaboration teams owned by or including the authenticated artist."""
    artist = _require_artist_profile(user)
    member_team_ids = CollaborationTeamMember.objects.filter(
        artist=artist,
        status=CollaborationTeamMember.Status.ACTIVE,
    ).values_list("team_id", flat=True)
    teams_qs = (
        CollaborationTeam.objects.filter(
            Q(id__in=member_team_ids) | Q(owner=artist),
            is_active=True,
        )
        .select_related("owner", "category")
        .prefetch_related("memberships__artist")
        .distinct()
        .order_by("-created_at")
    )
    teams = []
    for t in teams_qs:
        districts_qs, is_eligible, elig_reason = calculate_team_shared_service_districts(t)
        cov = serialize_district_data(districts_qs)
        teams.append(
            {
                "team_id": t.id,
                "name": t.name,
                "is_owner": t.owner_id == artist.id,
                "owner_stage_name": t.owner.stage_name,
                "active_members_count": t.get_active_members().count(),
                "pending_invites_count": t.memberships.filter(status=CollaborationTeamMember.Status.PENDING).count(),
                "shared_districts_count": cov["count"],
                "shared_districts": [f"{d['name']} ({d['state_name']})" for d in cov["districts"][:10]],
                "is_eligible": is_eligible,
                "eligibility_reason": elig_reason,
            }
        )
    return {"total_count": len(teams), "teams": teams}


def get_my_team_invitations(user: Any) -> dict[str, Any]:
    """Retrieve pending collaboration team invitations received by the authenticated artist."""
    artist = _require_artist_profile(user)
    pending = (
        CollaborationTeamMember.objects.filter(
            artist=artist,
            status=CollaborationTeamMember.Status.PENDING,
            team__is_active=True,
        )
        .select_related("team", "team__owner", "invited_by")
        .order_by("-created_at")
    )
    invitations = []
    for m in pending:
        shared = get_shared_service_districts(m.team.owner, artist)
        invitations.append(
            {
                "invitation_id": m.id,
                "team_id": m.team_id,
                "team_name": m.team.name,
                "owner_stage_name": m.team.owner.stage_name,
                "invited_by": m.invited_by.stage_name if m.invited_by else m.team.owner.stage_name,
                "message": m.message,
                "shared_districts_with_owner": [f"{d.name} ({d.state.name})" for d in shared],
            }
        )
    return {"total_count": len(invitations), "invitations": invitations}


def get_artist_team_bookings(
    user: Any,
    status_filter: str = "all",
    limit: int = 10,
) -> dict[str, Any]:
    """Retrieve team bookings where the authenticated artist is team owner or participating member."""
    artist = _require_artist_profile(user)
    participating_ids = TeamBookingMemberConfirmation.objects.filter(
        artist=artist
    ).values_list("team_booking_id", flat=True)
    qs = (
        TeamBooking.objects.filter(Q(team__owner=artist) | Q(id__in=participating_ids))
        .select_related("team", "customer")
        .distinct()
        .order_by("-created_at")
    )
    normalized = (status_filter or "all").strip().lower()
    if normalized and normalized != "all":
        qs = qs.filter(status=normalized)

    try:
        safe_limit = max(1, min(20, int(limit or 10)))
    except (TypeError, ValueError):
        safe_limit = 10

    items = []
    for tb in qs[:safe_limit]:
        conf = TeamBookingMemberConfirmation.objects.filter(team_booking=tb, artist=artist).first()
        items.append(
            {
                "team_booking_id": tb.id,
                "team_name": tb.team.name if tb.team else "",
                "is_team_owner": tb.team.owner_id == artist.id if tb.team else False,
                "my_confirmation_status": conf.status if conf else None,
                "package_name": tb.package_name,
                "status": tb.status,
                "status_display": tb.get_status_display(),
                "event_type": tb.event_type,
                "event_date": _format_kolkata_dt(tb.event_date),
                "event_location": tb.event_location,
            }
        )
    return {
        "status_filter": normalized or "all",
        "total_count": qs.count(),
        "returned_count": len(items),
        "team_bookings": items,
    }


def get_artist_team_booking_details(
    user: Any,
    team_booking_id: int,
) -> dict[str, Any]:
    """
    Retrieve detailed info for a TeamBooking where the artist is owner or participating member.
    Enforces strict contact visibility rules via serialize_team_booking.
    """
    artist = _require_artist_profile(user)
    tbid = _parse_positive_int(team_booking_id, "team_booking_id")
    tb = (
        TeamBooking.objects.filter(id=tbid)
        .select_related("team", "team__owner", "team__owner__user", "customer", "package", "payment")
        .prefetch_related("member_confirmations__artist")
        .first()
    )
    if not tb:
        return {"found": False, "message": "Team booking not found."}

    is_owner = tb.team.owner_id == artist.id
    is_participating = tb.member_confirmations.filter(artist=artist).exists()
    if not is_owner and not is_participating:
        return {"found": False, "message": "You do not have permission to view this team booking."}

    serialized = serialize_team_booking(tb, current_user=user)
    # Only expose the authenticated artist's own payout allocation (never other artists' payout details)
    own_payout = (
        TeamBookingArtistPayout.objects.filter(team_booking=tb, artist=artist)
        .first()
    )
    my_payout_info = None
    if own_payout:
        my_payout_info = {
            "allocated_amount_inr": str(own_payout.allocated_amount),
            "original_allocated_amount_inr": (
                str(own_payout.original_allocated_amount)
                if own_payout.original_allocated_amount is not None
                else None
            ),
            "refunded_adjustment_amount_inr": str(own_payout.refunded_adjustment_amount),
            "payout_status": own_payout.payout_status,
            "paid_at": _format_kolkata_dt(own_payout.paid_at) if own_payout.paid_at else None,
        }

    return {
        "found": True,
        "team_booking": {
            "team_booking_id": tb.id,
            "team_name": serialized.get("team_name", ""),
            "package_name": serialized.get("package_name", ""),
            "status": serialized.get("status", ""),
            "status_display": serialized.get("status_display", ""),
            "event_type": serialized.get("event_type", ""),
            "event_date": _format_kolkata_dt(tb.event_date),
            "event_location": serialized.get("event_location", ""),
            "package_price_inr": serialized.get("package_price", ""),
            "is_team_owner": is_owner,
            "is_participating": is_participating,
            "customer_name": serialized.get("customer", {}).get("name", ""),
            "customer_phone": serialized.get("customer", {}).get("phone") or None,
            "owner_phone": (serialized.get("owner_contact") or {}).get("phone") or None,
            "participating_artists": [
                {
                    "stage_name": p.get("stage_name", ""),
                    "confirmation_status": p.get("status", ""),
                    "phone": p.get("phone") or None,
                }
                for p in serialized.get("participating_artists", [])
            ],
            "my_payout": my_payout_info,
        },
    }


# ============================================================================
# CORE ENHANCEMENT TOOLS (Offers, Reviews, Customer Rescheduling, Support)
# ============================================================================


def get_artist_reviews(
    artist_id: int | None = None,
    stage_name: str = "",
    limit: int = 5,
) -> dict[str, Any]:
    """
    Public read-only tool to fetch recent reviews and rating breakdown for an active artist.
    Never exposes reviewer emails, usernames, or phone numbers.
    """
    artist, candidates = _resolve_active_artist(artist_id=artist_id, stage_name=stage_name)
    if not artist and len(candidates) > 1:
        return {
            "found": False,
            "ambiguous": True,
            "message": "Multiple artists matched that name. Please clarify which artist you mean.",
            "candidates": [
                {
                    "artist_id": c.id,
                    "stage_name": c.stage_name,
                    "category": c.category.name if c.category else "",
                    "location": c.location,
                }
                for c in candidates
            ],
        }
    if not artist:
        return {"found": False, "message": "No active artist profile matched your request."}

    try:
        safe_limit = max(1, min(15, int(limit or 5)))
    except (TypeError, ValueError):
        safe_limit = 5

    qs = (
        Review.objects.filter(artist=artist)
        .select_related("customer", "booking")
        .order_by("-created_at", "-id")
    )
    agg = qs.aggregate(avg_rating=Avg("rating"), total_reviews=Count("id"))
    avg_rating = round(float(agg["avg_rating"]), 1) if agg["avg_rating"] is not None else None
    total_reviews = agg["total_reviews"] or 0

    breakdown_raw = qs.values("rating").annotate(count=Count("id"))
    breakdown_map = {row["rating"]: row["count"] for row in breakdown_raw}
    ratings_breakdown = {str(star): breakdown_map.get(star, 0) for star in range(5, 0, -1)}

    reviews = []
    for r in qs[:safe_limit]:
        # Only display first name or generic label publicly (no email/phone/username leak).
        reviewer_name = (r.customer.first_name or "Verified Customer") if r.customer else "Verified Customer"
        reviews.append(
            {
                "rating": r.rating,
                "comment": r.comment,
                "reviewer_name": reviewer_name,
                "event_type": r.booking.event_type if r.booking else "",
                "created_at": _format_kolkata_dt(r.created_at),
            }
        )

    return {
        "found": True,
        "artist_id": artist.id,
        "stage_name": artist.stage_name,
        "avg_rating": avg_rating,
        "total_reviews": total_reviews,
        "ratings_breakdown": ratings_breakdown,
        "returned_count": len(reviews),
        "reviews": reviews,
    }


def get_my_customer_rescheduling_requests(
    user: Any,
    status_filter: str = "all",
    limit: int = 10,
) -> dict[str, Any]:
    """
    Customer-only read-only tool to inspect the authenticated customer's rescheduling requests.
    """
    customer = _require_customer_user(user)
    qs = (
        ReschedulingRequest.objects.filter(customer=customer)
        .select_related("booking", "artist")
        .order_by("-requested_at", "-id")
    )

    normalized = (status_filter or "all").strip().lower()
    if normalized in (
        ReschedulingRequest.Status.PENDING,
        ReschedulingRequest.Status.APPROVED,
        ReschedulingRequest.Status.REJECTED,
        ReschedulingRequest.Status.CANCELLED,
    ):
        qs = qs.filter(status=normalized)
    elif normalized not in ("all", ""):
        raise ValueError("Invalid status_filter. Use all, pending, approved, rejected, or cancelled.")

    try:
        safe_limit = max(1, min(20, int(limit or 10)))
    except (TypeError, ValueError):
        safe_limit = 10

    total_count = qs.count()
    requests_list = []
    for req in qs[:safe_limit]:
        requests_list.append(
            {
                "request_id": req.id,
                "booking_id": req.booking_id,
                "artist_name": req.artist.stage_name if req.artist else "",
                "original_event_date": _format_kolkata_dt(req.original_event_date),
                "new_event_date": _format_kolkata_dt(req.new_event_date),
                "status": req.status,
                "reason": req.reason,
                "artist_response": req.artist_response,
                "requested_at": _format_kolkata_dt(req.requested_at),
                "responded_at": _format_kolkata_dt(req.responded_at) if req.responded_at else None,
            }
        )

    return {
        "status_filter": normalized or "all",
        "total_count": total_count,
        "returned_count": len(requests_list),
        "requests": requests_list,
    }


def get_my_offers(
    user: Any,
    limit: int = 10,
) -> dict[str, Any]:
    """
    Artist-only read-only tool to inspect the authenticated artist's own offers
    (active, scheduled, expired, inactive) and pricing summary via offer_service.
    """
    artist = _require_artist_profile(user)
    try:
        safe_limit = max(1, min(20, int(limit or 10)))
    except (TypeError, ValueError):
        safe_limit = 10

    now = timezone.now()
    qs = ArtistOffer.objects.filter(artist=artist).select_related("artist").order_by("-created_at", "-id")
    total_count = qs.count()
    offers = [serialize_offer(offer, now=now) for offer in qs[:safe_limit]]
    current_offer = get_artist_current_offer(artist, now=now)
    active_or_scheduled = get_artist_active_or_scheduled_offer(artist, now=now)

    return {
        "artist_id": artist.id,
        "starting_price_inr": str(artist.starting_price),
        "total_count": total_count,
        "returned_count": len(offers),
        "current_offer": serialize_offer(current_offer, now=now) if current_offer else None,
        "active_or_scheduled_offer": (
            serialize_offer(active_or_scheduled, now=now) if active_or_scheduled else None
        ),
        "offers": offers,
    }


def get_my_reviews(
    user: Any,
    limit: int = 10,
) -> dict[str, Any]:
    """
    Artist-only read-only tool to inspect reviews received by the authenticated artist.
    Never exposes customer emails or phone numbers.
    """
    artist = _require_artist_profile(user)
    try:
        safe_limit = max(1, min(20, int(limit or 10)))
    except (TypeError, ValueError):
        safe_limit = 10

    qs = (
        Review.objects.filter(artist=artist)
        .select_related("customer", "booking")
        .order_by("-created_at", "-id")
    )
    agg = qs.aggregate(avg_rating=Avg("rating"), total_reviews=Count("id"))
    avg_rating = round(float(agg["avg_rating"]), 1) if agg["avg_rating"] is not None else None
    total_reviews = agg["total_reviews"] or 0

    breakdown_raw = qs.values("rating").annotate(count=Count("id"))
    breakdown_map = {row["rating"]: row["count"] for row in breakdown_raw}
    ratings_breakdown = {str(star): breakdown_map.get(star, 0) for star in range(5, 0, -1)}

    reviews = []
    for r in qs[:safe_limit]:
        reviewer_name = (r.customer.get_full_name() or r.customer.first_name or "Customer") if r.customer else "Customer"
        reviews.append(
            {
                "review_id": r.id,
                "booking_id": r.booking_id,
                "rating": r.rating,
                "comment": r.comment,
                "reviewer_name": reviewer_name,
                "event_type": r.booking.event_type if r.booking else "",
                "created_at": _format_kolkata_dt(r.created_at),
            }
        )

    return {
        "artist_id": artist.id,
        "avg_rating": avg_rating,
        "total_reviews": total_reviews,
        "ratings_breakdown": ratings_breakdown,
        "returned_count": len(reviews),
        "reviews": reviews,
    }


def get_my_support_tickets(
    user: Any,
    status_filter: str = "all",
    limit: int = 10,
) -> dict[str, Any]:
    """
    Artist-only read-only tool to inspect the authenticated artist's own support tickets
    and unread admin reply counts.
    """
    artist = _require_artist_profile(user)
    qs = SupportTicket.objects.filter(artist=artist.user).order_by("-updated_at", "-id")

    normalized = (status_filter or "all").strip().lower()
    if normalized in (
        SupportTicket.Status.OPEN,
        SupportTicket.Status.IN_PROGRESS,
        SupportTicket.Status.AWAITING_RESPONSE,
        SupportTicket.Status.RESOLVED,
        SupportTicket.Status.CLOSED,
    ):
        qs = qs.filter(status=normalized)
    elif normalized not in ("all", ""):
        raise ValueError(
            "Invalid status_filter. Use all, open, in_progress, awaiting_response, resolved, or closed."
        )

    try:
        safe_limit = max(1, min(20, int(limit or 10)))
    except (TypeError, ValueError):
        safe_limit = 10

    total_count = qs.count()
    ticket_list = list(qs[:safe_limit])
    tickets = []
    total_unread = 0
    for ticket in ticket_list:
        unread_count = (
            SupportMessage.objects.filter(ticket=ticket, is_read=False)
            .exclude(sender=artist.user)
            .count()
        )
        total_unread += unread_count
        last_msg = ticket.messages.order_by("-created_at", "-id").first()
        tickets.append(
            {
                "ticket_id": ticket.id,
                "ticket_number": ticket.ticket_number,
                "category": ticket.category,
                "subject": ticket.subject,
                "status": ticket.status,
                "unread_replies_count": unread_count,
                "last_message_preview": (last_msg.message[:160] if last_msg and last_msg.message else ""),
                "last_message_at": _format_kolkata_dt(last_msg.created_at) if last_msg else None,
                "updated_at": _format_kolkata_dt(ticket.updated_at),
            }
        )

    return {
        "status_filter": normalized or "all",
        "total_count": total_count,
        "unread_replies_total": total_unread,
        "returned_count": len(tickets),
        "tickets": tickets,
    }


# ============================================================================
# TASK 2 FULL BATCH TOOLS (Portfolio Summary, Contact/Deactivation, Upcoming)
# ============================================================================


def _get_artist_portfolio_summary(artist: ArtistProfile, public_only: bool = True) -> dict[str, Any]:
    """Build portfolio item counts and featured item metadata for an artist."""
    qs = artist.portfolio_items.all()
    if public_only:
        qs = qs.filter(is_public=True)
    items = list(qs)
    photos = sum(1 for i in items if i.item_type == Portfolio.ItemType.PHOTO)
    videos = sum(1 for i in items if i.item_type == Portfolio.ItemType.VIDEO)
    youtube = sum(1 for i in items if i.item_type == Portfolio.ItemType.YOUTUBE)
    featured = next((i for i in items if i.is_featured), None)
    featured_payload = None
    if featured is not None:
        featured_payload = {
            "title": featured.title,
            "item_type": featured.item_type,
        }
    return {
        "featured_portfolio_item": featured_payload,
        "portfolio_counts": {
            "photos": photos,
            "videos": videos,
            "youtube": youtube,
            "total": len(items),
        },
    }


def get_upcoming_performances(limit: int = 6) -> dict[str, Any]:
    """
    Public read-only tool mirroring public_upcoming_performances_view visibility rules.
    Returns minimal public details for upcoming accepted bookings of active artists.
    Never exposes customer PII, prices, or booking IDs.
    """
    try:
        safe_limit = max(1, min(10, int(limit or 6)))
    except (TypeError, ValueError):
        safe_limit = 6

    now = timezone.now()
    qs = (
        Booking.objects.filter(
            status=Booking.Status.ACCEPTED,
            event_date__gte=now,
            artist__is_active=True,
            artist__user__is_active=True,
        )
        .select_related("artist", "artist__category")
        .order_by("event_date")[:safe_limit]
    )

    shows = []
    for b in qs:
        local_dt = timezone.localtime(b.event_date, timezone=KOLKATA_TZ)
        location_parts = [p for p in [b.venue_name, b.city] if p]
        location = (
            b.event_location.strip()
            if b.event_location and b.event_location.strip()
            else ", ".join(location_parts) or b.artist.location
        )
        shows.append(
            {
                "event_type": b.event_type,
                "date_display": local_dt.strftime("%b %d, %Y"),
                "time_display": local_dt.strftime("%I:%M %p").lstrip("0"),
                "location": location,
                "artist_id": b.artist_id,
                "stage_name": b.artist.stage_name,
                "category": b.artist.category.name if b.artist.category else "",
                "is_verified": b.artist.is_verified,
            }
        )

    return {
        "returned_count": len(shows),
        "upcoming_performances": shows,
    }


def get_my_contact_submissions(
    user: Any,
    limit: int = 10,
) -> dict[str, Any]:
    """
    Authenticated user read-only tool returning only the caller's own ContactMessage
    submissions. Never exposes admin_notes or other users' submissions.
    """
    if not user or not getattr(user, "is_authenticated", False):
        raise ValueError("Authentication required to view contact submissions.")

    try:
        safe_limit = max(1, min(20, int(limit or 10)))
    except (TypeError, ValueError):
        safe_limit = 10

    qs = ContactMessage.objects.filter(user=user).order_by("-created_at", "-id")
    total_count = qs.count()
    submissions = [
        {
            "reference_number": m.reference_number,
            "category": m.category,
            "category_display": m.get_category_display(),
            "status": m.status,
            "status_display": m.get_status_display(),
            "message_preview": (m.message[:160] if m.message else ""),
            "admin_response": m.admin_response or "",
            "responded_at": _format_kolkata_dt(m.responded_at) if m.responded_at else None,
            "created_at": _format_kolkata_dt(m.created_at),
        }
        for m in qs[:safe_limit]
    ]
    return {
        "total_count": total_count,
        "returned_count": len(submissions),
        "submissions": submissions,
    }


def get_my_deactivation_status(user: Any) -> dict[str, Any]:
    """
    Authenticated user read-only tool returning only the caller's latest
    AccountDeactivationRequest status. Never exposes admin_notes or reviewer info.
    """
    if not user or not getattr(user, "is_authenticated", False):
        raise ValueError("Authentication required to view account deactivation status.")

    req = (
        AccountDeactivationRequest.objects.filter(user=user)
        .order_by("-requested_at", "-id")
        .first()
    )
    if not req:
        return {
            "has_request": False,
            "request": None,
        }

    return {
        "has_request": True,
        "request": {
            "request_id": req.id,
            "status": req.status,
            "status_display": req.get_status_display(),
            "reason": req.reason or "",
            "requested_at": _format_kolkata_dt(req.requested_at),
            "scheduled_deletion_at": (
                _format_kolkata_dt(req.scheduled_deletion_at)
                if req.scheduled_deletion_at
                else None
            ),
            "reviewed_at": _format_kolkata_dt(req.reviewed_at) if req.reviewed_at else None,
            "completed_at": _format_kolkata_dt(req.completed_at) if req.completed_at else None,
        },
    }


PUBLIC_TOOL_REGISTRY = {
    "search_artists": search_artists,
    "get_artist_details": get_artist_details,
    "get_artist_reviews": get_artist_reviews,
    "get_upcoming_performances": get_upcoming_performances,
    "check_artist_availability": check_artist_availability,
    "get_categories": get_categories,
    "get_platform_policies": get_platform_policies,
    "search_collaboration_teams": search_collaboration_teams,
    "get_collaboration_team_details": get_collaboration_team_details,
}

SHARED_AUTH_TOOL_REGISTRY = {
    "get_my_contact_submissions": get_my_contact_submissions,
    "get_my_deactivation_status": get_my_deactivation_status,
}

CUSTOMER_TOOL_REGISTRY = {
    "get_my_bookings": get_my_bookings,
    "get_booking_details": get_booking_details,
    "get_my_team_bookings": get_my_team_bookings,
    "get_team_booking_details": get_team_booking_details,
    "get_my_payment_status": get_my_payment_status,
    "get_cancellation_refund_details": get_cancellation_refund_details,
    "get_my_customer_rescheduling_requests": get_my_customer_rescheduling_requests,
    "get_my_favorites": get_my_favorites,
    "get_my_notifications": get_my_notifications,
}

ARTIST_TOOL_REGISTRY = {
    "get_my_artist_profile": get_my_artist_profile,
    "get_my_offers": get_my_offers,
    "get_my_reviews": get_my_reviews,
    "get_my_incoming_bookings": get_my_incoming_bookings,
    "get_my_artist_booking_details": get_my_artist_booking_details,
    "get_my_earnings": get_my_earnings,
    "get_my_availability": get_my_availability,
    "get_my_rescheduling_requests": get_my_rescheduling_requests,
    "get_my_support_tickets": get_my_support_tickets,
    "find_eligible_collaboration_partners": find_eligible_collaboration_partners,
    "get_my_collaboration_teams": get_my_collaboration_teams,
    "get_my_team_invitations": get_my_team_invitations,
    "get_artist_team_bookings": get_artist_team_bookings,
    "get_artist_team_booking_details": get_artist_team_booking_details,
}

TOOL_REGISTRY = {
    **PUBLIC_TOOL_REGISTRY,
    **SHARED_AUTH_TOOL_REGISTRY,
    **CUSTOMER_TOOL_REGISTRY,
    **ARTIST_TOOL_REGISTRY,
}


def _filter_allowed_kwargs(func: Any, raw_kwargs: dict[str, Any]) -> dict[str, Any]:
    """Whitelist only parameters explicitly declared on `func` (excluding `user`)."""
    sig = inspect.signature(func)
    allowed = {name for name in sig.parameters if name != "user"}
    return {k: v for k, v in raw_kwargs.items() if k in allowed}


def execute_tool(
    tool_name: str,
    arguments: dict[str, Any] | None = None,
    user: Any = None,
    role: str = "customer",
) -> dict[str, Any]:
    """
    Safely validate and execute a registered chatbot tool in Django.
    Customer-private tools require an authenticated customer; artist-private tools
    require an authenticated artist. `user` is always injected server-side.
    """
    kwargs = dict(arguments) if isinstance(arguments, dict) else {}
    # Never trust user/customer/artist IDs supplied by the model
    for forbidden_key in ("user", "user_id", "customer", "customer_id", "artist", "artist_id"):
        if tool_name not in PUBLIC_TOOL_REGISTRY:
            kwargs.pop(forbidden_key, None)

    if tool_name in PUBLIC_TOOL_REGISTRY:
        func = PUBLIC_TOOL_REGISTRY[tool_name]
        try:
            return func(**_filter_allowed_kwargs(func, kwargs))
        except (ValueError, TypeError) as exc:
            return {"error": str(exc)}
        except Exception:
            logger.exception("Unexpected error executing public chatbot tool %s", tool_name)
            return {"error": "Unable to complete that lookup right now."}

    if tool_name in SHARED_AUTH_TOOL_REGISTRY:
        if not user or not getattr(user, "is_authenticated", False):
            return {"error": "Authentication required to access this tool."}
        func = SHARED_AUTH_TOOL_REGISTRY[tool_name]
        try:
            return func(user=user, **_filter_allowed_kwargs(func, kwargs))
        except (ValueError, TypeError) as exc:
            return {"error": str(exc)}
        except Exception:
            logger.exception("Unexpected error executing shared chatbot tool %s", tool_name)
            return {"error": "Unable to complete that lookup right now."}

    if tool_name in CUSTOMER_TOOL_REGISTRY:
        if role != "customer" or not user or not getattr(user, "is_authenticated", False):
            return {"error": "This tool is only available to authenticated customers."}
        func = CUSTOMER_TOOL_REGISTRY[tool_name]
        try:
            return func(user=user, **_filter_allowed_kwargs(func, kwargs))
        except (ValueError, TypeError) as exc:
            return {"error": str(exc)}
        except Exception:
            logger.exception("Unexpected error executing customer chatbot tool %s", tool_name)
            return {"error": "Unable to complete that customer lookup right now."}

    if tool_name in ARTIST_TOOL_REGISTRY:
        if role != "artist" or not user or not getattr(user, "is_authenticated", False):
            return {"error": "This tool is only available to authenticated performing artists."}
        func = ARTIST_TOOL_REGISTRY[tool_name]
        try:
            return func(user=user, **_filter_allowed_kwargs(func, kwargs))
        except (ValueError, TypeError) as exc:
            return {"error": str(exc)}
        except Exception:
            logger.exception("Unexpected error executing artist chatbot tool %s", tool_name)
            return {"error": "Unable to complete that artist lookup right now."}

    return {"error": f"Unknown or unsupported tool: {tool_name}"}
