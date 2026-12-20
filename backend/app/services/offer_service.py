"""
Reusable service helpers for Artist Offers & Discounts.

All pricing calculations use Decimal arithmetic with ROUND_HALF_UP and never
mutate ArtistProfile.starting_price.
"""

from datetime import date, datetime, time, timezone as dt_timezone
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

from django.db.models import Q
from django.utils import timezone
from django.utils.dateparse import parse_date, parse_datetime

from app.models import ArtistOffer

QUANT = Decimal("0.01")


class OfferValidationError(ValueError):
    """Raised when offer input fails server-side validation."""

    def __init__(self, message, status_code=400, field=None):
        super().__init__(message)
        self.message = message
        self.status_code = status_code
        self.field = field


def parse_discount_percentage(raw_value):
    """
    Parse and validate a discount percentage.
    Must be a finite decimal strictly between 0 and 100 (0.01 to 99.99).
    """
    if raw_value is None or raw_value == "" or isinstance(raw_value, bool):
        raise OfferValidationError(
            "Discount percentage is required.",
            status_code=400,
            field="discount_percentage",
        )
    try:
        value = Decimal(str(raw_value).strip())
    except (InvalidOperation, ValueError, TypeError):
        raise OfferValidationError(
            "Discount percentage must be a valid number.",
            status_code=400,
            field="discount_percentage",
        )
    if not value.is_finite():
        raise OfferValidationError(
            "Discount percentage must be a valid finite number.",
            status_code=400,
            field="discount_percentage",
        )
    value = value.quantize(QUANT, rounding=ROUND_HALF_UP)
    if value <= Decimal("0.00") or value >= Decimal("100.00"):
        raise OfferValidationError(
            "Discount percentage must be greater than 0 and less than 100.",
            status_code=400,
            field="discount_percentage",
        )
    return value


def parse_offer_datetime(raw_value, *, is_end=False, field_name="date"):
    """
    Parse an optional offer start/end date or datetime.
    - None / empty string -> None.
    - Date-only string 'YYYY-MM-DD' -> start of day (00:00:00 UTC) or end of day (23:59:59 UTC).
    - ISO datetime string -> timezone-aware datetime (naive values treated as UTC).
    """
    if raw_value is None or raw_value == "":
        return None

    if isinstance(raw_value, datetime):
        dt = raw_value
        if timezone.is_naive(dt):
            dt = timezone.make_aware(dt, dt_timezone.utc)
        return dt

    if isinstance(raw_value, date):
        t = time(23, 59, 59, 999999) if is_end else time(0, 0, 0)
        return datetime.combine(raw_value, t, tzinfo=dt_timezone.utc)

    if not isinstance(raw_value, str):
        raise OfferValidationError(
            f"Invalid {field_name} format. Use ISO datetime or YYYY-MM-DD.",
            status_code=400,
            field=field_name,
        )

    cleaned = raw_value.strip()
    if not cleaned:
        return None

    # Handle date-only first so 'YYYY-MM-DD' gets start/end-of-day semantics.
    if len(cleaned) == 10:
        parsed_d = parse_date(cleaned)
        if parsed_d is None:
            raise OfferValidationError(
                f"Invalid {field_name} format. Use ISO datetime or YYYY-MM-DD.",
                status_code=400,
                field=field_name,
            )
        t = time(23, 59, 59, 999999) if is_end else time(0, 0, 0)
        return datetime.combine(parsed_d, t, tzinfo=dt_timezone.utc)

    parsed_dt = parse_datetime(cleaned)
    if parsed_dt is None:
        raise OfferValidationError(
            f"Invalid {field_name} format. Use ISO datetime or YYYY-MM-DD.",
            status_code=400,
            field=field_name,
        )
    if timezone.is_naive(parsed_dt):
        parsed_dt = timezone.make_aware(parsed_dt, dt_timezone.utc)
    return parsed_dt


def validate_offer_window(start_date, end_date, *, is_active=True, now=None):
    """Validate date ordering and prevent activating an already-expired offer."""
    current = now or timezone.now()
    if start_date is not None and end_date is not None and end_date <= start_date:
        raise OfferValidationError(
            "End date must be after start date.",
            status_code=400,
            field="end_date",
        )
    if is_active and end_date is not None and end_date <= current:
        raise OfferValidationError(
            "End date must be in the future for an active offer.",
            status_code=400,
            field="end_date",
        )


def calculate_discounted_price(original_price, discount_percentage):
    """
    Reusable backend utility for calculating discounted prices.

    Does not mutate any database object.
    Returns a dict with Decimal values quantized to 2 decimal places:
      - original_price
      - discount_percentage
      - discount_amount
      - discounted_price
    """
    try:
        base = Decimal(str(original_price)).quantize(QUANT, rounding=ROUND_HALF_UP)
    except (InvalidOperation, ValueError, TypeError):
        raise OfferValidationError("Original price must be a valid number.", status_code=400)

    if not base.is_finite() or base < Decimal("0.00"):
        raise OfferValidationError("Original price cannot be negative.", status_code=400)

    try:
        pct = Decimal(str(discount_percentage)).quantize(QUANT, rounding=ROUND_HALF_UP)
    except (InvalidOperation, ValueError, TypeError):
        raise OfferValidationError("Discount percentage must be a valid number.", status_code=400)

    if not pct.is_finite() or pct < Decimal("0.00") or pct >= Decimal("100.00"):
        raise OfferValidationError(
            "Discount percentage must be between 0 and less than 100.",
            status_code=400,
        )

    if pct == Decimal("0.00") or base == Decimal("0.00"):
        return {
            "original_price": base,
            "discount_percentage": pct,
            "discount_amount": Decimal("0.00"),
            "discounted_price": base,
        }

    discount_amount = (base * pct / Decimal("100")).quantize(QUANT, rounding=ROUND_HALF_UP)
    discounted_price = (base - discount_amount).quantize(QUANT, rounding=ROUND_HALF_UP)
    return {
        "original_price": base,
        "discount_percentage": pct,
        "discount_amount": discount_amount,
        "discounted_price": discounted_price,
    }


def get_artist_current_offer(artist, now=None):
    """Return the artist's currently active (started, non-expired) offer, or None."""
    current = now or timezone.now()
    return (
        ArtistOffer.objects.filter(artist=artist, is_active=True)
        .filter(Q(start_date__isnull=True) | Q(start_date__lte=current))
        .filter(Q(end_date__isnull=True) | Q(end_date__gte=current))
        .order_by("-created_at", "-id")
        .first()
    )


def get_artist_active_or_scheduled_offer(artist, now=None, exclude_pk=None):
    """Return the artist's active or scheduled (non-expired, enabled) offer, or None."""
    current = now or timezone.now()
    qs = (
        ArtistOffer.objects.filter(artist=artist, is_active=True)
        .filter(Q(end_date__isnull=True) | Q(end_date__gte=current))
        .order_by("-created_at", "-id")
    )
    if exclude_pk is not None:
        qs = qs.exclude(pk=exclude_pk)
    return qs.first()


def get_artist_pricing_summary(artist, now=None):
    """
    Build a read-only pricing summary for an artist without modifying starting_price.
    """
    current = now or timezone.now()
    original_price = Decimal(str(artist.starting_price)).quantize(QUANT, rounding=ROUND_HALF_UP)
    offer = get_artist_current_offer(artist, now=current)
    if not offer:
        return {
            "original_price": original_price,
            "has_active_offer": False,
            "discount_percentage": Decimal("0.00"),
            "discount_amount": Decimal("0.00"),
            "discounted_price": original_price,
            "offer": None,
        }
    pricing = calculate_discounted_price(original_price, offer.discount_percentage)
    return {
        **pricing,
        "has_active_offer": True,
        "offer": offer,
    }


def get_active_offers_map(artist_ids, now=None):
    """
    Fetch currently active (started, non-expired) offers for a batch of artist IDs
    in a single query to avoid N+1 lookups on public listing endpoints.

    Returns dict mapping artist_id -> ArtistOffer.
    """
    ids = [aid for aid in artist_ids if aid is not None]
    if not ids:
        return {}
    current = now or timezone.now()
    qs = (
        ArtistOffer.objects.filter(artist_id__in=ids, is_active=True)
        .filter(Q(start_date__isnull=True) | Q(start_date__lte=current))
        .filter(Q(end_date__isnull=True) | Q(end_date__gte=current))
        .order_by("artist_id", "-created_at", "-id")
    )
    offers_by_artist = {}
    for offer in qs:
        if offer.artist_id not in offers_by_artist:
            offers_by_artist[offer.artist_id] = offer
    return offers_by_artist


def build_public_offer_payload(artist, offer=None, now=None):
    """
    Build the minimal public-facing offer payload for an artist.

    Returns None unless the offer is strictly active right now.
    Never exposes private management fields (is_active, created_at, updated_at, id).
    """
    if offer is None:
        return None
    current = now or timezone.now()
    if offer.get_status(current) != ArtistOffer.OfferStatus.ACTIVE:
        return None
    pricing = calculate_discounted_price(
        artist.starting_price,
        offer.discount_percentage,
    )
    return {
        "original_price": str(pricing["original_price"]),
        "discount_percentage": str(pricing["discount_percentage"]),
        "discount_amount": str(pricing["discount_amount"]),
        "discounted_price": str(pricing["discounted_price"]),
        "status": ArtistOffer.OfferStatus.ACTIVE,
    }


def serialize_offer(offer, now=None):
    """Serialize an ArtistOffer instance with computed lifecycle status and pricing preview."""
    current = now or timezone.now()
    computed_status = offer.get_status(current)
    pricing = calculate_discounted_price(
        offer.artist.starting_price,
        offer.discount_percentage,
    )
    return {
        "id": offer.id,
        "artist_id": offer.artist_id,
        "discount_percentage": str(offer.discount_percentage),
        "is_active": offer.is_active,
        "status": computed_status,
        "is_currently_active": computed_status == ArtistOffer.OfferStatus.ACTIVE,
        "is_scheduled": computed_status == ArtistOffer.OfferStatus.SCHEDULED,
        "is_expired": offer.is_expired(current),
        "start_date": offer.start_date.isoformat() if offer.start_date else None,
        "end_date": offer.end_date.isoformat() if offer.end_date else None,
        "has_expiry": offer.end_date is not None,
        "original_price": str(pricing["original_price"]),
        "discount_amount": str(pricing["discount_amount"]),
        "discounted_price": str(pricing["discounted_price"]),
        "created_at": offer.created_at.isoformat() if offer.created_at else None,
        "updated_at": offer.updated_at.isoformat() if offer.updated_at else None,
    }
