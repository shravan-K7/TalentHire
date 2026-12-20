from decimal import Decimal
from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.utils import timezone


class Category(models.Model):
    name = models.CharField(max_length=100, unique=True)
    description = models.TextField(blank=True)

    def __str__(self):
        return self.name


class Country(models.Model):
    name = models.CharField(max_length=100, unique=True)
    code = models.CharField(max_length=10, unique=True)

    class Meta:
        ordering = ["name"]
        verbose_name_plural = "Countries"

    def __str__(self):
        return self.name


class State(models.Model):
    country = models.ForeignKey(
        Country,
        on_delete=models.PROTECT,
        related_name="states",
    )
    name = models.CharField(max_length=120, db_index=True)
    code = models.CharField(max_length=10, blank=True, default="")
    is_union_territory = models.BooleanField(default=False)

    class Meta:
        ordering = ["name"]
        constraints = [
            models.UniqueConstraint(
                fields=["country", "name"],
                name="unique_state_per_country",
            ),
        ]

    def __str__(self):
        return self.name


class District(models.Model):
    state = models.ForeignKey(
        State,
        on_delete=models.PROTECT,
        related_name="districts",
    )
    name = models.CharField(max_length=120, db_index=True)

    class Meta:
        ordering = ["name"]
        constraints = [
            models.UniqueConstraint(
                fields=["state", "name"],
                name="unique_district_per_state",
            ),
        ]

    def __str__(self):
        return f"{self.name}, {self.state.name}"


class City(models.Model):
    district = models.ForeignKey(
        District,
        on_delete=models.PROTECT,
        related_name="cities",
    )
    state = models.ForeignKey(
        State,
        on_delete=models.PROTECT,
        related_name="cities",
    )
    name = models.CharField(max_length=120, db_index=True)

    class Meta:
        ordering = ["name"]
        verbose_name_plural = "Cities"
        constraints = [
            models.UniqueConstraint(
                fields=["district", "name"],
                name="unique_city_per_district",
            ),
        ]
        indexes = [
            models.Index(fields=["state", "name"]),
        ]

    def __str__(self):
        return f"{self.name}, {self.district.name}, {self.state.name}"


class ArtistProfile(models.Model):
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="artist_profile",
    )
    category = models.ForeignKey(
        Category,
        on_delete=models.PROTECT,
        related_name="artists",
    )
    stage_name = models.CharField(max_length=150)
    GENDER_CHOICES = [
        ("male", "Male"),
        ("female", "Female"),
        ("other", "Other"),
    ]
    gender = models.CharField(
        max_length=20,
        choices=GENDER_CHOICES,
        default="male",
        blank=True,
    )
    bio = models.TextField(blank=True)
    location = models.CharField(max_length=150)
    country = models.ForeignKey(
        Country,
        on_delete=models.PROTECT,
        related_name="artists",
        null=True,
        blank=True,
    )
    state = models.ForeignKey(
        State,
        on_delete=models.PROTECT,
        related_name="artists",
        null=True,
        blank=True,
    )
    district = models.ForeignKey(
        District,
        on_delete=models.PROTECT,
        related_name="artists",
        null=True,
        blank=True,
    )
    city = models.ForeignKey(
        City,
        on_delete=models.PROTECT,
        related_name="artists",
        null=True,
        blank=True,
    )
    phone = models.CharField(max_length=20, blank=True)
    profile_image = models.ImageField(
        upload_to="artists/profiles/",
        blank=True,
        null=True,
    )
    years_of_experience = models.PositiveSmallIntegerField(default=0)
    performance_types = models.JSONField(default=list, blank=True)
    TRAVEL_AVAILABILITY_CHOICES = [
        ("CITY", "Within my city"),
        ("DISTRICT", "Within my district"),
        ("STATE", "Across my state"),
        ("INDIA", "Across India"),
        ("city", "Within my city"),
        ("state", "Across my state"),
        ("india", "Across India"),
        ("international", "International"),
    ]
    travel_availability = models.CharField(
        max_length=50,
        choices=TRAVEL_AVAILABILITY_CHOICES,
        default="city",
    )
    portfolio_url = models.URLField(blank=True)
    additional_information = models.TextField(blank=True)
    starting_price = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        default=0,
    )
    max_performing_hours = models.DecimalField(
        max_digits=4,
        decimal_places=1,
        null=True,
        blank=True,
        default=None,
    )
    is_verified = models.BooleanField(default=False)
    rejection_notes = models.TextField(blank=True, default="")
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.stage_name


class ArtistServiceDistrict(models.Model):
    """
    Normalized booking coverage: maps an ArtistProfile to each Indian District
    where they accept bookings. Supports multi-state, multi-district coverage
    and future Smart Collaboration Discovery / team intersection queries.
    """

    artist = models.ForeignKey(
        ArtistProfile,
        on_delete=models.CASCADE,
        related_name="service_districts",
    )
    district = models.ForeignKey(
        District,
        on_delete=models.PROTECT,
        related_name="serviced_by_artists",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["district__state__name", "district__name"]
        constraints = [
            models.UniqueConstraint(
                fields=["artist", "district"],
                name="unique_artist_service_district",
            ),
        ]
        indexes = [
            models.Index(fields=["district", "artist"]),
        ]

    def clean(self):
        super().clean()
        if self.district_id:
            country = getattr(getattr(self.district, "state", None), "country", None)
            if not country or country.code.upper() != "IN":
                raise ValidationError(
                    {"district": "Service districts must belong to an Indian state or union territory."}
                )

    def save(self, *args, **kwargs):
        self.full_clean()
        return super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.artist.stage_name} -> {self.district}"


class Portfolio(models.Model):
    class ItemType(models.TextChoices):
        PHOTO = "photo", "Photo"
        VIDEO = "video", "Video"
        YOUTUBE = "youtube", "YouTube Link"

    artist = models.ForeignKey(
        ArtistProfile,
        on_delete=models.CASCADE,
        related_name="portfolio_items",
    )
    title = models.CharField(max_length=150)
    description = models.TextField(blank=True)
    item_type = models.CharField(
        max_length=20,
        choices=ItemType.choices,
        default=ItemType.PHOTO,
    )
    media_url = models.URLField(blank=True, max_length=500)
    media_file = models.FileField(
        upload_to="artists/portfolio/",
        blank=True,
        null=True,
    )
    thumbnail = models.ImageField(
        upload_to="artists/portfolio/thumbnails/",
        blank=True,
        null=True,
    )
    thumbnail_url = models.CharField(max_length=500, blank=True)
    youtube_url = models.URLField(blank=True, max_length=500)
    duration = models.CharField(max_length=30, blank=True)
    dimensions = models.CharField(max_length=50, blank=True)
    file_size = models.CharField(max_length=50, blank=True)
    format_ext = models.CharField(max_length=20, blank=True)
    is_featured = models.BooleanField(default=False)
    is_public = models.BooleanField(default=True)
    display_order = models.PositiveIntegerField(default=0)
    uploaded_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["display_order", "-uploaded_at"]

    def __str__(self):
        return f"{self.artist.stage_name} - {self.title} ({self.item_type})"


class Booking(models.Model):
    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        ACCEPTED = "accepted", "Accepted"
        REJECTED = "rejected", "Rejected"
        CANCELLED = "cancelled", "Cancelled"
        COMPLETED = "completed", "Completed"
        EXPIRED = "expired", "Expired"
        UNAVAILABLE = "unavailable", "Unavailable"

    class LocationSource(models.TextChoices):
        AUTOCOMPLETE = "autocomplete", "Autocomplete"
        MAPS_LINK = "maps_link", "Google Maps Link"
        MAP_PIN = "map_pin", "Map Pin"
        MANUAL = "manual", "Manual"

    customer = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="bookings",
    )
    artist = models.ForeignKey(
        ArtistProfile,
        on_delete=models.PROTECT,
        related_name="bookings",
    )
    event_type = models.CharField(max_length=100)
    event_date = models.DateTimeField()
    event_day = models.DateField(
        null=True,
        blank=True,
        db_index=True,
        help_text="Calendar date of the event in Asia/Kolkata timezone for date-level uniqueness.",
    )
    event_location = models.CharField(max_length=200)

    # Detailed Location Fields
    event_area = models.CharField(max_length=255, blank=True, default="")
    event_area_place_id = models.CharField(max_length=255, blank=True, default="")
    event_address = models.TextField(blank=True, default="")
    city = models.CharField(max_length=100, blank=True, default="")
    state = models.CharField(max_length=100, blank=True, default="")
    country = models.CharField(max_length=100, blank=True, default="India")
    venue_name = models.CharField(max_length=255, blank=True, default="")
    latitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    longitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    area_latitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    area_longitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    google_maps_url = models.URLField(max_length=1000, blank=True, default="")
    location_source = models.CharField(
        max_length=30,
        choices=LocationSource.choices,
        default=LocationSource.MANUAL,
    )
    location_instructions = models.TextField(blank=True, default="")
    customer_phone = models.CharField(max_length=20, blank=True, default="")
    message = models.TextField(blank=True)
    response_message = models.TextField(blank=True, default="")
    performance_duration = models.CharField(max_length=50, blank=True, default="")
    expected_audience_size = models.PositiveIntegerField(null=True, blank=True)
    customer_budget = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        null=True,
        blank=True,
        help_text="Indicative budget submitted by the customer",
    )
    original_price = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        null=True,
        blank=True,
        help_text="Snapshot of artist starting_price at booking creation.",
    )
    discount_percentage = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        default=Decimal("0.00"),
        help_text="Snapshot of applied offer discount percentage at booking creation.",
    )
    discount_amount = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        default=Decimal("0.00"),
        help_text="Snapshot of calculated discount amount at booking creation.",
    )
    applied_offer = models.ForeignKey(
        "ArtistOffer",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="bookings",
        help_text="Reference to the ArtistOffer applied at booking creation (historical values live in snapshot fields).",
    )
    agreed_price = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        null=True,
        blank=True,
    )
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.PENDING,
    )
    accepted_at = models.DateTimeField(
        null=True,
        blank=True,
        help_text="Timestamp when the artist accepted the booking request (starts 24-hour payment reservation)",
    )
    payment_deadline = models.DateTimeField(
        null=True,
        blank=True,
        help_text="24-hour payment deadline timestamp after acceptance",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    @property
    def expires_at(self):
        """Returns the 24-hour payment reservation deadline after acceptance."""
        if self.payment_deadline:
            return self.payment_deadline
        if self.accepted_at:
            from datetime import timedelta
            return self.accepted_at + timedelta(hours=24)
        return None

    def save(self, *args, **kwargs):
        if self.event_date:
            from zoneinfo import ZoneInfo
            from django.utils import timezone
            kolkata_tz = ZoneInfo("Asia/Kolkata")
            local_dt = timezone.localtime(self.event_date, timezone=kolkata_tz)
            self.event_day = local_dt.date()
            if kwargs.get("update_fields") is not None:
                fields = set(kwargs["update_fields"])
                fields.add("event_day")
                kwargs["update_fields"] = list(fields)

        if self.accepted_at and not self.payment_deadline:
            from datetime import timedelta
            self.payment_deadline = self.accepted_at + timedelta(hours=24)
            if kwargs.get("update_fields") is not None:
                fields = set(kwargs["update_fields"])
                fields.add("payment_deadline")
                kwargs["update_fields"] = list(fields)

        super().save(*args, **kwargs)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["customer", "artist", "event_day"],
                condition=models.Q(status__in=["pending", "accepted"]),
                name="unique_active_customer_artist_booking_per_day",
            ),
            models.UniqueConstraint(
                fields=["artist", "event_day"],
                condition=models.Q(status__in=["accepted", "completed"]),
                name="unique_accepted_artist_booking_per_day",
            ),
        ]

    def __str__(self):
        return f"{self.customer} - {self.artist} ({self.status})"


class Payment(models.Model):
    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        SUCCESS = "success", "Success"
        FAILED = "failed", "Failed"
        REFUNDED = "refunded", "Refunded"
        PARTIALLY_REFUNDED = "partially_refunded", "Partially Refunded"

    booking = models.OneToOneField(
        Booking,
        on_delete=models.PROTECT,
        related_name="payment",
        null=True,
        blank=True,
    )
    team_booking = models.OneToOneField(
        "TeamBooking",
        on_delete=models.PROTECT,
        related_name="payment",
        null=True,
        blank=True,
    )

    # Full amount charged to the customer
    amount = models.DecimalField(
        max_digits=10,
        decimal_places=2,
    )

    # TalentHire commission (8%)
    commission_percentage = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        default=8.00,
    )

    commission_amount = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        default=0,
    )

    # Artist's share (92%)
    artist_amount = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        default=0,
    )

    # Razorpay order ID
    razorpay_order_id = models.CharField(
        max_length=100,
        unique=True,
        null=True,
        blank=True,
    )

    # Actual Razorpay payment ID
    transaction_id = models.CharField(
        max_length=255,
        unique=True,
        null=True,
        blank=True,
    )

    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.PENDING,
    )

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"Payment #{self.id} - {self.status}"


class Review(models.Model):
    customer = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="artists_reviews",
    )
    artist = models.ForeignKey(
        ArtistProfile,
        on_delete=models.CASCADE,
        related_name="reviews",
    )
    booking = models.OneToOneField(
        Booking,
        on_delete=models.CASCADE,
        related_name="review",
    )
    rating = models.PositiveSmallIntegerField()
    comment = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=models.Q(rating__gte=1, rating__lte=5),
                name="review_rating_1_to_5",
            )
        ]

    def __str__(self):
        return f"{self.artist} - {self.rating}/5"


class CustomerProfile(models.Model):
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="customer_profile",
    )
    phone = models.CharField(max_length=20, blank=True)
    location = models.CharField(max_length=150, blank=True)
    profile_image = models.ImageField(
        upload_to="customers/profiles/",
        blank=True,
        null=True,
    )
    is_verified = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"CustomerProfile({self.user.username})"


class FavoriteArtist(models.Model):
    customer = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="favorite_artists",
    )
    artist = models.ForeignKey(
        ArtistProfile,
        on_delete=models.CASCADE,
        related_name="favorited_by",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ("customer", "artist")
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.customer.username} -> {self.artist.stage_name}"


class Notification(models.Model):
    class NotificationType(models.TextChoices):
        BOOKING_UPDATE = "booking_update", "Booking Update"
        PAYMENT = "payment", "Payment"
        SECURITY = "security", "Security"
        GENERAL = "general", "General"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="notifications",
    )
    title = models.CharField(max_length=200)
    message = models.TextField()
    notification_type = models.CharField(
        max_length=50,
        choices=NotificationType.choices,
        default=NotificationType.GENERAL,
    )
    is_read = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"Notification({self.user.username}: {self.title})"


class ArtistAvailability(models.Model):
    artist = models.ForeignKey(
        ArtistProfile,
        on_delete=models.CASCADE,
        related_name="availabilities",
    )
    date = models.DateField()
    is_available = models.BooleanField(default=True)
    reason = models.CharField(max_length=200, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ("artist", "date")
        ordering = ["date"]

    def __str__(self):
        status_text = "Available" if self.is_available else "Unavailable"
        return f"{self.artist.stage_name} - {self.date} ({status_text})"


class Refund(models.Model):
    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        PROCESSED = "processed", "Processed"
        FAILED = "failed", "Failed"

    payment = models.ForeignKey(
        Payment,
        on_delete=models.PROTECT,
        related_name="refunds",
    )
    booking = models.ForeignKey(
        Booking,
        on_delete=models.PROTECT,
        related_name="refunds",
        null=True,
        blank=True,
    )
    team_booking = models.ForeignKey(
        "TeamBooking",
        on_delete=models.PROTECT,
        related_name="refunds",
        null=True,
        blank=True,
    )
    razorpay_refund_id = models.CharField(
        max_length=100,
        unique=True,
        null=True,
        blank=True,
        help_text="Authoritative Razorpay refund ID (e.g. rfnd_...)",
    )
    amount = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        help_text="Refund amount in INR",
    )
    currency = models.CharField(
        max_length=10,
        default="INR",
    )
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.PENDING,
    )
    reason = models.CharField(
        max_length=255,
        blank=True,
        default="",
        help_text="Reason for refund (e.g. date reallocated, late capture, cancellation)",
    )
    failure_reason = models.TextField(
        blank=True,
        default="",
        help_text="Error message or exception details if refund API call failed",
    )
    idempotency_key = models.CharField(
        max_length=150,
        unique=True,
        help_text="Unique key ensuring a payment is never refunded twice accidentally.",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"Refund #{self.id} for Payment #{self.payment_id} ({self.status})"


class ProcessedWebhookEvent(models.Model):
    event_id = models.CharField(
        max_length=120,
        unique=True,
        help_text="Authoritative Razorpay event ID from webhook payload or header",
    )
    event_type = models.CharField(max_length=100)
    payload_hash = models.CharField(max_length=64, blank=True, default="")
    processed_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-processed_at"]

    def __str__(self):
        return f"{self.event_type} - {self.event_id}"


class BookingCancellation(models.Model):
    class CancelledBy(models.TextChoices):
        CUSTOMER = "customer", "Customer"
        ARTIST = "artist", "Artist"
        ADMIN = "admin", "Admin / Platform"

    booking = models.OneToOneField(
        Booking,
        on_delete=models.PROTECT,
        related_name="cancellation",
    )
    cancelled_by = models.CharField(
        max_length=20,
        choices=CancelledBy.choices,
    )
    cancelled_by_user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="cancellations_made",
    )
    reason = models.TextField(blank=True, default="")
    policy_applied = models.CharField(max_length=255)
    refund_percentage = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        default=Decimal("0.00"),
    )
    paid_amount = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        default=Decimal("0.00"),
    )
    refund_amount = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        default=Decimal("0.00"),
    )
    retained_amount = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        default=Decimal("0.00"),
    )
    platform_fee = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        default=Decimal("0.00"),
    )
    artist_payout = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        default=Decimal("0.00"),
    )
    refund = models.ForeignKey(
        "Refund",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="cancellations",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"Cancellation for Booking #{self.booking_id} by {self.cancelled_by}"


class ReschedulingRequest(models.Model):
    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        APPROVED = "approved", "Approved"
        REJECTED = "rejected", "Rejected"
        CANCELLED = "cancelled", "Cancelled"

    booking = models.ForeignKey(
        Booking,
        on_delete=models.CASCADE,
        related_name="rescheduling_requests",
    )
    customer = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="customer_rescheduling_requests",
    )
    artist = models.ForeignKey(
        ArtistProfile,
        on_delete=models.PROTECT,
        related_name="artist_rescheduling_requests",
    )
    original_event_date = models.DateTimeField()
    new_event_date = models.DateTimeField()
    reason = models.TextField(blank=True, default="")
    artist_response = models.TextField(blank=True, default="")
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.PENDING,
    )
    requested_at = models.DateTimeField(auto_now_add=True)
    responded_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-requested_at"]

    def __str__(self):
        return f"Reschedule #{self.id} for Booking #{self.booking_id} ({self.status})"


class ChatSession(models.Model):
    class RoleContext(models.TextChoices):
        CUSTOMER = "customer", "Customer"
        ARTIST = "artist", "Artist"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="chat_sessions",
    )
    role_context = models.CharField(
        max_length=20,
        choices=RoleContext.choices,
        default=RoleContext.CUSTOMER,
    )
    title = models.CharField(max_length=150, blank=True, default="New Conversation")
    is_active = models.BooleanField(default=True, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-updated_at"]

    def __str__(self):
        return f"ChatSession #{self.id} ({self.user.username} - {self.role_context})"


class ChatMessage(models.Model):
    class Sender(models.TextChoices):
        USER = "user", "User"
        ASSISTANT = "assistant", "Assistant"

    session = models.ForeignKey(
        ChatSession,
        on_delete=models.CASCADE,
        related_name="messages",
    )
    sender = models.CharField(
        max_length=20,
        choices=Sender.choices,
    )
    content = models.TextField()
    topic = models.CharField(max_length=60, blank=True, default="", db_index=True)
    latency_ms = models.PositiveIntegerField(null=True, blank=True)
    metadata = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at", "id"]

    def __str__(self):
        return f"ChatMessage #{self.id} ({self.sender} in Session #{self.session_id})"


class ChatbotErrorLog(models.Model):
    role_context = models.CharField(max_length=20, default="customer")
    error_type = models.CharField(max_length=60)
    latency_ms = models.PositiveIntegerField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"ChatbotErrorLog #{self.id} ({self.error_type} - {self.role_context})"


class SupportTicket(models.Model):
    class Category(models.TextChoices):
        GENERAL_QUERY = "general_query", "General Query"
        SUGGESTION = "suggestion", "Suggestion & Feedback"
        TECHNICAL_ISSUE = "technical_issue", "Technical Issue"
        PAYMENT_ISSUE = "payment_issue", "Payment Issue"
        BOOKING_ISSUE = "booking_issue", "Booking Issue"
        PROFILE_ISSUE = "profile_issue", "Profile Issue"
        OTHER = "other", "Other"

    class Status(models.TextChoices):
        OPEN = "open", "Open"
        IN_PROGRESS = "in_progress", "In Progress"
        AWAITING_RESPONSE = "awaiting_response", "Awaiting Response"
        RESOLVED = "resolved", "Resolved"
        CLOSED = "closed", "Closed"

    ticket_number = models.CharField(
        max_length=32,
        unique=True,
        db_index=True,
        editable=False,
    )
    artist = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="support_tickets",
        db_index=True,
    )
    category = models.CharField(
        max_length=40,
        choices=Category.choices,
        default=Category.GENERAL_QUERY,
        db_index=True,
    )
    subject = models.CharField(max_length=200)
    status = models.CharField(
        max_length=30,
        choices=Status.choices,
        default=Status.OPEN,
        db_index=True,
    )
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True, db_index=True)

    class Meta:
        ordering = ["-updated_at", "-created_at"]
        indexes = [
            models.Index(fields=["artist", "status"]),
            models.Index(fields=["status", "category"]),
        ]

    def save(self, *args, **kwargs):
        if not self.ticket_number:
            import secrets
            from django.utils import timezone
            date_part = timezone.localtime(timezone.now()).strftime("%y%m%d")
            while True:
                candidate = f"SUP-{date_part}-{secrets.token_hex(2).upper()}"
                if not SupportTicket.objects.filter(ticket_number=candidate).exists():
                    self.ticket_number = candidate
                    break
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.ticket_number} - {self.subject} ({self.status})"


class SupportMessage(models.Model):
    ticket = models.ForeignKey(
        SupportTicket,
        on_delete=models.CASCADE,
        related_name="messages",
        db_index=True,
    )
    sender = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="support_messages",
    )
    message = models.TextField()
    attachment = models.FileField(
        upload_to="support/attachments/",
        blank=True,
        null=True,
    )
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    is_read = models.BooleanField(default=False, db_index=True)

    class Meta:
        ordering = ["created_at", "id"]

    def __str__(self):
        return f"SupportMessage #{self.id} on {self.ticket.ticket_number}"


class CollaborationTeam(models.Model):
    """
    Collaboration team created and owned by an artist.
    Shared booking coverage is calculated dynamically as the strict
    intersection of all active members' ArtistServiceDistrict records.
    """
    name = models.CharField(max_length=150)
    description = models.TextField(blank=True, default="")
    owner = models.ForeignKey(
        ArtistProfile,
        on_delete=models.PROTECT,
        related_name="owned_collaboration_teams",
    )
    category = models.ForeignKey(
        Category,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="collaboration_teams",
    )
    profile_image = models.ImageField(
        upload_to="teams/logos/",
        null=True,
        blank=True,
    )
    cover_image = models.ImageField(
        upload_to="teams/covers/",
        null=True,
        blank=True,
    )
    is_publicly_visible = models.BooleanField(default=True, db_index=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"CollaborationTeam #{self.id}: {self.name} (Owner: {self.owner.stage_name})"

    def get_active_members(self):
        return self.memberships.filter(
            status=CollaborationTeamMember.Status.ACTIVE
        ).select_related("artist", "artist__category", "artist__user", "artist__state", "artist__district")

    def check_eligibility(self):
        """
        Determines if the team is eligible for public discovery.
        Rule: Every active member (including owner) must be eligible
        (is_active=True, is_verified=True, user.is_active=True).
        If any active member fails, returns (False, reason).
        """
        if not self.is_active:
            return False, "This collaboration team is closed or inactive."

        # Check owner eligibility
        from .services.collaboration_service import is_artist_eligible_for_collaboration
        if not is_artist_eligible_for_collaboration(self.owner):
            return False, f"Team owner '{self.owner.stage_name}' is currently inactive or pending verification."

        # Check all active members
        active_memberships = self.get_active_members()
        for m in active_memberships:
            if not is_artist_eligible_for_collaboration(m.artist):
                return False, f"Active member '{m.artist.stage_name}' is currently inactive or pending verification."

        return True, "Eligible"


class CollaborationTeamMember(models.Model):
    class Status(models.TextChoices):
        ACTIVE = "active", "Active"
        PENDING = "pending", "Pending"
        DECLINED = "declined", "Declined"
        REMOVED = "removed", "Removed"
        LEFT = "left", "Left"

    class Role(models.TextChoices):
        OWNER = "owner", "Owner"
        MEMBER = "member", "Member"

    team = models.ForeignKey(
        CollaborationTeam,
        on_delete=models.CASCADE,
        related_name="memberships",
    )
    artist = models.ForeignKey(
        ArtistProfile,
        on_delete=models.CASCADE,
        related_name="team_memberships",
    )
    role = models.CharField(
        max_length=20,
        choices=Role.choices,
        default=Role.MEMBER,
    )
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.PENDING,
        db_index=True,
    )
    invited_by = models.ForeignKey(
        ArtistProfile,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="sent_team_invitations",
    )
    message = models.TextField(blank=True, default="")
    joined_at = models.DateTimeField(null=True, blank=True)
    responded_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["team", "artist"],
                name="unique_team_artist_membership",
            ),
        ]
        indexes = [
            models.Index(fields=["team", "status"]),
            models.Index(fields=["artist", "status"]),
        ]

    def __str__(self):
        return f"{self.artist.stage_name} ({self.role}) in {self.team.name} [{self.status}]"


class CollaborationTeamPortfolio(models.Model):
    class ItemType(models.TextChoices):
        PHOTO = "photo", "Photo"
        VIDEO = "video", "Video"
        YOUTUBE = "youtube", "YouTube Link"

    team = models.ForeignKey(
        CollaborationTeam,
        on_delete=models.CASCADE,
        related_name="portfolio_items",
    )
    title = models.CharField(max_length=150)
    description = models.TextField(blank=True, default="")
    item_type = models.CharField(
        max_length=20,
        choices=ItemType.choices,
        default=ItemType.PHOTO,
    )
    media_file = models.FileField(
        upload_to="teams/portfolio/",
        blank=True,
        null=True,
    )
    media_url = models.URLField(blank=True, max_length=500, default="")
    thumbnail = models.ImageField(
        upload_to="teams/portfolio/thumbnails/",
        blank=True,
        null=True,
    )
    thumbnail_url = models.CharField(max_length=500, blank=True, default="")
    youtube_url = models.URLField(blank=True, max_length=500, default="")
    duration = models.CharField(max_length=30, blank=True, default="")
    dimensions = models.CharField(max_length=50, blank=True, default="")
    file_size = models.CharField(max_length=50, blank=True, default="")
    format_ext = models.CharField(max_length=20, blank=True, default="")
    is_featured = models.BooleanField(default=False)
    is_public = models.BooleanField(default=True, db_index=True)
    display_order = models.PositiveIntegerField(default=0)
    uploaded_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["display_order", "-uploaded_at"]
        indexes = [
            models.Index(fields=["team", "is_public", "display_order"]),
        ]

    def __str__(self):
        return f"Team #{self.team_id} ({self.team.name}) - {self.title} ({self.item_type})"


class CollaborationPackage(models.Model):
    """
    Combined performance package offered by a CollaborationTeam (Phase 5B).
    Specifies a structured performance offering with starting price, duration in minutes,
    included features, requirements, and participating active team members.
    """
    team = models.ForeignKey(
        CollaborationTeam,
        on_delete=models.CASCADE,
        related_name="packages",
    )
    name = models.CharField(max_length=150)
    description = models.TextField(blank=True, default="")
    starting_price = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        default=Decimal("0.00"),
    )
    duration_minutes = models.PositiveIntegerField(
        default=60,
        help_text="Performance duration in minutes",
    )
    category = models.ForeignKey(
        Category,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="collaboration_packages",
    )
    included_services = models.JSONField(
        default=list,
        blank=True,
        help_text="List of included services or deliverables",
    )
    requirements = models.TextField(
        blank=True,
        default="",
        help_text="Stage, sound, lighting, or technical requirements",
    )
    participating_members = models.ManyToManyField(
        ArtistProfile,
        related_name="collaboration_packages",
        blank=True,
    )
    is_active = models.BooleanField(default=True, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["team", "is_active", "-created_at"]),
        ]

    def __str__(self):
        return f"Package #{self.id}: {self.name} (Team: {self.team.name})"

    @property
    def duration_display(self):
        minutes = self.duration_minutes
        if not minutes:
            return "Flexible"
        if minutes < 60:
            return f"{minutes} mins"
        hours = minutes // 60
        rem = minutes % 60
        if rem == 0:
            return f"{hours} hr" if hours == 1 else f"{hours} hrs"
        return f"{hours} hr {rem} mins"


class TeamBooking(models.Model):
    """
    Phase 6: Customer Team Booking (Owner + Member Confirmation).
    Represents a customer's booking request for a collaboration team's package.
    """
    class Status(models.TextChoices):
        PENDING_OWNER_REVIEW = "pending_owner_review", "Pending Owner Review"
        PENDING_MEMBER_CONFIRMATIONS = "pending_member_confirmations", "Pending Member Confirmations"
        AWAITING_PAYMENT = "awaiting_payment", "Awaiting Payment"
        CONFIRMED = "confirmed", "Confirmed"
        REJECTED = "rejected", "Rejected"
        EXPIRED = "expired", "Expired"
        CANCELLED = "cancelled", "Cancelled"
        COMPLETED = "completed", "Completed"

    customer = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="team_bookings",
    )
    team = models.ForeignKey(
        CollaborationTeam,
        on_delete=models.PROTECT,
        related_name="bookings",
    )
    package = models.ForeignKey(
        CollaborationPackage,
        on_delete=models.PROTECT,
        related_name="bookings",
    )

    # Immutable Snapshot of Package at booking time
    package_name = models.CharField(max_length=150)
    package_category = models.CharField(max_length=100, blank=True, default="")
    package_price = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        help_text="Agreed total price for the complete package at booking time (INR)",
    )
    package_duration_minutes = models.PositiveIntegerField(default=60)
    package_duration_display = models.CharField(max_length=50, blank=True, default="")
    package_inclusions = models.JSONField(default=list, blank=True)
    package_requirements = models.TextField(blank=True, default="")
    participating_members = models.ManyToManyField(
        ArtistProfile,
        related_name="team_bookings",
    )
    participating_members_snapshot = models.JSONField(
        default=list,
        blank=True,
        help_text="Snapshot of artist details (id, stage_name, category) participating in this booking",
    )

    # Event Details
    event_type = models.CharField(max_length=100)
    event_date = models.DateTimeField()
    event_day = models.DateField(
        null=True,
        blank=True,
        db_index=True,
        help_text="Calendar date of the event in Asia/Kolkata timezone for date-level availability check",
    )
    event_location = models.CharField(max_length=200)
    event_address = models.TextField(blank=True, default="")
    venue_name = models.CharField(max_length=255, blank=True, default="")
    city = models.CharField(max_length=100, blank=True, default="")
    state = models.CharField(max_length=100, blank=True, default="")
    district = models.ForeignKey(
        "District",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="team_bookings",
    )
    customer_phone = models.CharField(max_length=20, blank=True, default="")
    expected_audience_size = models.PositiveIntegerField(null=True, blank=True)
    performance_duration = models.CharField(max_length=50, blank=True, default="")
    additional_requirements = models.TextField(blank=True, default="")
    customer_message = models.TextField(blank=True, default="")

    # Lifecycle & Audit
    status = models.CharField(
        max_length=40,
        choices=Status.choices,
        default=Status.PENDING_OWNER_REVIEW,
        db_index=True,
    )
    owner_reviewed_at = models.DateTimeField(null=True, blank=True)
    owner_response_message = models.TextField(blank=True, default="")
    all_members_confirmed_at = models.DateTimeField(null=True, blank=True)
    payment_deadline = models.DateTimeField(
        null=True,
        blank=True,
        help_text="24-hour payment deadline after all members confirm",
    )
    member_confirmation_deadline = models.DateTimeField(
        null=True,
        blank=True,
        help_text="Response deadline for participating members to confirm",
    )
    rejection_reason = models.TextField(blank=True, default="")
    declined_by_artist = models.ForeignKey(
        ArtistProfile,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="declined_team_bookings",
    )

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    @property
    def expires_at(self):
        """Returns the 24-hour payment deadline when awaiting payment."""
        return self.payment_deadline

    def save(self, *args, **kwargs):
        if self.event_date:
            from zoneinfo import ZoneInfo
            from django.utils import timezone
            kolkata_tz = ZoneInfo("Asia/Kolkata")
            local_dt = timezone.localtime(self.event_date, timezone=kolkata_tz)
            self.event_day = local_dt.date()
            if kwargs.get("update_fields") is not None:
                fields = set(kwargs["update_fields"])
                fields.add("event_day")
                kwargs["update_fields"] = list(fields)

        super().save(*args, **kwargs)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["customer", "package", "event_day"],
                condition=models.Q(status__in=[
                    "pending_owner_review",
                    "pending_member_confirmations",
                    "awaiting_payment",
                    "confirmed",
                ]),
                name="unique_active_customer_package_booking_per_day",
            ),
        ]

    def __str__(self):
        return f"TeamBooking #{self.id}: {self.customer.username} -> {self.team.name} ({self.status})"


class TeamBookingMemberConfirmation(models.Model):
    """
    Phase 6: Confirmation record for each participating artist in a team booking.
    """
    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        ACCEPTED = "accepted", "Accepted"
        DECLINED = "declined", "Declined"
        EXPIRED = "expired", "Expired"

    team_booking = models.ForeignKey(
        TeamBooking,
        on_delete=models.CASCADE,
        related_name="member_confirmations",
    )
    artist = models.ForeignKey(
        ArtistProfile,
        on_delete=models.PROTECT,
        related_name="team_booking_confirmations",
    )
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.PENDING,
        db_index=True,
    )
    responded_at = models.DateTimeField(null=True, blank=True)
    response_message = models.TextField(blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["team_booking", "artist"],
                name="unique_team_booking_artist_confirmation",
            ),
        ]

    def __str__(self):
        return f"Confirmation #{self.id}: TeamBooking #{self.team_booking_id} - {self.artist.stage_name} ({self.status})"


class TeamBookingArtistPayout(models.Model):
    """
    Booking-specific payout allocation record for each participating artist in a paid TeamBooking.
    Created only after successful customer payment verification.
    Snapshot fields preserve artist identity and allocated share even if team membership changes later.
    """
    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        PROCESSING = "processing", "Processing"
        PAID = "paid", "Paid"
        FAILED = "failed", "Failed"
        CANCELLED = "cancelled", "Cancelled"

    team_booking = models.ForeignKey(
        TeamBooking,
        on_delete=models.CASCADE,
        related_name="artist_payouts",
    )
    payment = models.ForeignKey(
        Payment,
        on_delete=models.PROTECT,
        related_name="team_artist_payouts",
    )
    artist = models.ForeignKey(
        ArtistProfile,
        on_delete=models.PROTECT,
        related_name="team_booking_payouts",
    )
    # Immutable snapshot of artist details at allocation time
    artist_stage_name = models.CharField(max_length=150)
    artist_category = models.CharField(max_length=100, blank=True, default="")
    is_owner = models.BooleanField(default=False)

    # Financial snapshot (Decimal only)
    original_allocated_amount = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        null=True,
        blank=True,
        help_text="Immutable original artist share from the 92% artist pool before any refund adjustments (INR)",
    )
    refunded_adjustment_amount = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        default=Decimal("0.00"),
        help_text="Amount reversed/adjusted from original_allocated_amount due to customer refund (INR)",
    )
    allocated_amount = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        help_text="Final net artist share after any refund adjustments (INR)",
    )
    payout_status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.PENDING,
        db_index=True,
    )
    payout_reference = models.CharField(max_length=150, blank=True, default="")
    paid_at = models.DateTimeField(null=True, blank=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["artist_id"]
        constraints = [
            models.UniqueConstraint(
                fields=["team_booking", "artist"],
                name="unique_team_booking_artist_payout",
            ),
        ]

    def __str__(self):
        return (
            f"TeamPayout #{self.id}: TB#{self.team_booking_id} -> "
            f"{self.artist_stage_name} (INR {self.allocated_amount}, {self.payout_status})"
        )


class TeamBookingCancellation(models.Model):
    """
    Audit log and approval workflow record for TeamBooking cancellation requests
    and refund decisions.
    - Preserves request reason, reviewer decision, policy applied, financial breakdown,
      and linked Refund record.
    - Partial UniqueConstraint ensures at most one active (pending or approved)
      cancellation record exists per TeamBooking, preventing duplicate refund requests.
    """
    class CancelledBy(models.TextChoices):
        CUSTOMER = "customer", "Customer"
        OWNER = "owner", "Team Owner"
        ADMIN = "admin", "Admin / Platform"

    class RequestStatus(models.TextChoices):
        PENDING = "pending", "Pending Review"
        APPROVED = "approved", "Approved"
        REJECTED = "rejected", "Rejected"

    team_booking = models.ForeignKey(
        TeamBooking,
        on_delete=models.PROTECT,
        related_name="cancellations",
    )
    cancelled_by = models.CharField(
        max_length=20,
        choices=CancelledBy.choices,
    )
    requested_by_user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="team_cancellations_requested",
    )
    status = models.CharField(
        max_length=20,
        choices=RequestStatus.choices,
        default=RequestStatus.PENDING,
        db_index=True,
    )
    reason = models.TextField(blank=True, default="")
    reviewed_by_user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="team_cancellations_reviewed",
    )
    reviewed_at = models.DateTimeField(null=True, blank=True)
    decision_note = models.TextField(blank=True, default="")
    policy_applied = models.CharField(max_length=255)
    refund_percentage = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        default=Decimal("0.00"),
    )
    paid_amount = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        default=Decimal("0.00"),
    )
    refund_amount = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        default=Decimal("0.00"),
    )
    retained_amount = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        default=Decimal("0.00"),
    )
    platform_fee = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        default=Decimal("0.00"),
    )
    artist_payout = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        default=Decimal("0.00"),
    )
    refund = models.ForeignKey(
        "Refund",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="team_cancellations",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["team_booking"],
                condition=models.Q(status__in=["pending", "approved"]),
                name="unique_active_team_booking_cancellation",
            ),
        ]

    def __str__(self):
        return (
            f"TeamBookingCancellation #{self.id}: TB#{self.team_booking_id} "
            f"by {self.cancelled_by} ({self.status})"
        )


class TeamBookingFinancialLedger(models.Model):
    """
    Immutable append-only financial ledger for TeamBooking allocations and refund reversals.
    - Credits (+amount) are recorded once upon verified Razorpay payment.
    - Reversals (-amount) are recorded once upon verified Razorpay refund.
    - Idempotency key prevents duplicate entries on webhook/callback retries.
    """
    class EntryType(models.TextChoices):
        COMMISSION_CREDIT = "commission_credit", "Platform Commission Credit"
        COMMISSION_REVERSAL = "commission_reversal", "Platform Commission Reversal"
        ARTIST_ALLOCATION_CREDIT = "artist_allocation_credit", "Artist Allocation Credit"
        ARTIST_ALLOCATION_REVERSAL = "artist_allocation_reversal", "Artist Allocation Reversal"

    entry_type = models.CharField(
        max_length=40,
        choices=EntryType.choices,
        db_index=True,
    )
    team_booking = models.ForeignKey(
        TeamBooking,
        on_delete=models.PROTECT,
        related_name="ledger_entries",
    )
    payment = models.ForeignKey(
        Payment,
        on_delete=models.PROTECT,
        related_name="team_ledger_entries",
    )
    refund = models.ForeignKey(
        Refund,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="team_ledger_entries",
    )
    artist = models.ForeignKey(
        ArtistProfile,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="team_ledger_entries",
    )
    payout = models.ForeignKey(
        TeamBookingArtistPayout,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="ledger_entries",
    )
    amount = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        help_text="Signed amount in INR (+ for credits, - for reversals)",
    )
    idempotency_key = models.CharField(
        max_length=150,
        unique=True,
    )
    description = models.CharField(max_length=255, blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-id"]

    def __str__(self):
        return f"Ledger #{self.id}: {self.entry_type} TB#{self.team_booking_id} ({self.amount})"


class EmailNotificationLog(models.Model):
    """
    Tracks automated email notifications for idempotency, auditing, and failure diagnostics.
    Never stores SMTP credentials, tokens, or sensitive secrets.
    """

    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        SENT = "sent", "Sent"
        FAILED = "failed", "Failed"
        SKIPPED = "skipped", "Skipped"

    event_type = models.CharField(max_length=80, db_index=True)
    idempotency_key = models.CharField(max_length=191, unique=True)
    recipient_user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="email_notification_logs",
    )
    recipient_email = models.EmailField()
    booking = models.ForeignKey(
        Booking,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="email_logs",
    )
    team_booking = models.ForeignKey(
        TeamBooking,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="email_logs",
    )
    payment = models.ForeignKey(
        Payment,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="email_logs",
    )
    refund = models.ForeignKey(
        Refund,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="email_logs",
    )
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.PENDING,
        db_index=True,
    )
    error_message = models.TextField(blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)
    sent_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        indexes = [
            models.Index(fields=["event_type", "status"]),
        ]

    def __str__(self):
        return f"EmailLog #{self.id}: {self.event_type} -> {self.recipient_email} ({self.status})"


class ContactMessage(models.Model):
    """General Contact Us enquiries submitted by guests or authenticated users."""

    class Category(models.TextChoices):
        GENERAL_ENQUIRY = "general_enquiry", "General Enquiry"
        BOOKING_ISSUE = "booking_issue", "Booking Issue"
        PAYMENT_REFUND_ISSUE = "payment_refund_issue", "Payment & Refund Issue"
        ARTIST_ACCOUNT_VERIFICATION = "artist_account_verification", "Artist Account & Verification"
        COLLABORATION_TEAM_BOOKING = "collaboration_team_booking", "Collaboration & Team Booking"
        TECHNICAL_ISSUE = "technical_issue", "Technical Issue"
        REPORT_PROBLEM = "report_problem", "Report a Problem"
        FEEDBACK_SUGGESTIONS = "feedback_suggestions", "Feedback & Suggestions"
        OTHER = "other", "Other"

    class Status(models.TextChoices):
        NEW = "new", "New"
        IN_PROGRESS = "in_progress", "In Progress"
        RESOLVED = "resolved", "Resolved"
        CLOSED = "closed", "Closed"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="contact_messages",
        db_index=True,
    )
    reference_number = models.CharField(
        max_length=32,
        unique=True,
        db_index=True,
        editable=False,
    )
    full_name = models.CharField(max_length=150)
    email = models.EmailField(max_length=254, db_index=True)
    category = models.CharField(
        max_length=40,
        choices=Category.choices,
        default=Category.GENERAL_ENQUIRY,
        db_index=True,
    )
    message = models.TextField()
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.NEW,
        db_index=True,
    )
    admin_notes = models.TextField(blank=True, default="")
    admin_response = models.TextField(blank=True, default="")
    responded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="responded_contact_messages",
    )
    responded_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True, db_index=True)

    class Meta:
        ordering = ["-created_at", "-id"]

    def save(self, *args, **kwargs):
        if not self.reference_number:
            import uuid
            date_part = timezone.now().strftime("%Y%m%d")
            rand_part = uuid.uuid4().hex[:6].upper()
            self.reference_number = f"TH-CON-{date_part}-{rand_part}"
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.reference_number} - {self.full_name} ({self.get_status_display()})"


class AccountDeactivationRequest(models.Model):
    class Status(models.TextChoices):
        PENDING = "pending", "Pending Approval"
        APPROVED = "approved", "Approved"
        REJECTED = "rejected", "Rejected"
        CANCELLED = "cancelled", "Cancelled"
        AUTO_DELETED = "auto_deleted", "Auto-Deleted"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="deactivation_requests",
    )
    username_snapshot = models.CharField(max_length=150, blank=True, default="")
    user_email_snapshot = models.EmailField(blank=True, default="")
    user_role_snapshot = models.CharField(max_length=30, blank=True, default="customer")
    reason = models.TextField(blank=True, default="")
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.PENDING,
        db_index=True,
    )
    requested_at = models.DateTimeField(auto_now_add=True, db_index=True)
    scheduled_deletion_at = models.DateTimeField(db_index=True)
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="reviewed_deactivation_requests",
    )
    reviewed_at = models.DateTimeField(null=True, blank=True)
    admin_notes = models.TextField(blank=True, default="")
    completed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-requested_at", "-id"]

    def save(self, *args, **kwargs):
        if not self.scheduled_deletion_at:
            from datetime import timedelta
            self.scheduled_deletion_at = timezone.now() + timedelta(days=7)
        if self.user:
            if not self.username_snapshot:
                self.username_snapshot = self.user.username or ""
            if not self.user_email_snapshot:
                self.user_email_snapshot = self.user.email or ""
        super().save(*args, **kwargs)

    def __str__(self):
        label = self.username_snapshot or f"User #{self.user_id}"
        return f"DeactivationRequest #{self.id} - {label} ({self.get_status_display()})"


class ArtistOffer(models.Model):
    """
    Percentage-based promotional offer configured by an artist with flexible
    validity periods. Does not alter ArtistProfile.starting_price.
    """

    class OfferStatus(models.TextChoices):
        ACTIVE = "active", "Active"
        SCHEDULED = "scheduled", "Scheduled"
        EXPIRED = "expired", "Expired"
        INACTIVE = "inactive", "Inactive"

    artist = models.ForeignKey(
        ArtistProfile,
        on_delete=models.CASCADE,
        related_name="offers",
    )
    discount_percentage = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        help_text="Percentage discount between 0.01 and 99.99.",
    )
    is_active = models.BooleanField(
        default=True,
        db_index=True,
        help_text="Controls whether the offer is enabled. Expired offers are still treated as expired automatically.",
    )
    start_date = models.DateTimeField(
        null=True,
        blank=True,
        db_index=True,
        help_text="Optional start timestamp. When omitted, the offer starts immediately upon activation.",
    )
    end_date = models.DateTimeField(
        null=True,
        blank=True,
        db_index=True,
        help_text="Optional expiry timestamp. When omitted, the offer has no expiry.",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(discount_percentage__gt=Decimal("0.00"))
                & models.Q(discount_percentage__lt=Decimal("100.00")),
                name="artist_offer_discount_pct_between_0_and_100",
            ),
            models.CheckConstraint(
                condition=models.Q(start_date__isnull=True)
                | models.Q(end_date__isnull=True)
                | models.Q(end_date__gt=models.F("start_date")),
                name="artist_offer_end_date_after_start_date",
            ),
        ]
        indexes = [
            models.Index(fields=["artist", "is_active", "end_date"]),
        ]

    def get_status(self, now=None):
        """Return computed lifecycle status: inactive, expired, scheduled, or active."""
        current = now or timezone.now()
        if not self.is_active:
            return self.OfferStatus.INACTIVE
        if self.end_date is not None and current > self.end_date:
            return self.OfferStatus.EXPIRED
        if self.start_date is not None and current < self.start_date:
            return self.OfferStatus.SCHEDULED
        return self.OfferStatus.ACTIVE

    @property
    def status(self):
        return self.get_status()

    def is_expired(self, now=None):
        current = now or timezone.now()
        return self.end_date is not None and current > self.end_date

    def is_scheduled(self, now=None):
        return self.get_status(now) == self.OfferStatus.SCHEDULED

    def is_currently_active(self, now=None):
        return self.get_status(now) == self.OfferStatus.ACTIVE

    def clean(self):
        super().clean()
        errors = {}

        if self.discount_percentage is None:
            errors["discount_percentage"] = "Discount percentage is required."
        else:
            if (
                self.discount_percentage <= Decimal("0")
                or self.discount_percentage >= Decimal("100")
            ):
                errors["discount_percentage"] = (
                    "Discount percentage must be greater than 0 and less than 100."
                )

        if self.start_date and self.end_date and self.end_date <= self.start_date:
            errors["end_date"] = "End date must be after start date."

        now = timezone.now()
        if self.is_active and self.end_date is not None and self.end_date <= now:
            errors["end_date"] = "Cannot activate an offer whose end date is in the past."

        if errors:
            raise ValidationError(errors)

        if self.is_active and self.artist_id:
            conflict_qs = (
                ArtistOffer.objects.filter(
                    artist_id=self.artist_id,
                    is_active=True,
                )
                .exclude(pk=self.pk)
                .filter(
                    models.Q(end_date__isnull=True)
                    | models.Q(end_date__gte=now)
                )
            )
            if conflict_qs.exists():
                raise ValidationError(
                    "Artist already has an active or scheduled offer. "
                    "Deactivate or update the existing offer before creating or activating another."
                )

    def __str__(self):
        return f"{self.artist.stage_name} - {self.discount_percentage}% ({self.status})"










