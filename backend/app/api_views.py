from django.db import models
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import (
    OpenApiExample,
    OpenApiParameter,
    OpenApiResponse,
    extend_schema,
    inline_serializer,
)
from rest_framework import serializers, status
from rest_framework.decorators import api_view, permission_classes, throttle_classes
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import AnonRateThrottle, UserRateThrottle

from .models import ArtistProfile, Category, City, District, Notification, State
from .serializers import (
    CategorySerializer,
    CitySerializer,
    DistrictSerializer,
    StateSerializer,
    SupportInquirySerializer,
)
from .throttling import SupportInquiryRateThrottle


@extend_schema(
    summary="List artist categories",
    description=(
        "Returns all artist categories ordered alphabetically along with the "
        "count of active artists (with active user accounts) in each category "
        "and the total active artist count."
    ),
    tags=["Categories"],
    auth=[],
    responses={
        200: inline_serializer(
            name="CategoriesResponse",
            fields={
                "categories": CategorySerializer(many=True),
                "total_artists": serializers.IntegerField(),
            },
        ),
        405: OpenApiResponse(description="Method not allowed (GET only)."),
        429: OpenApiResponse(description="Rate limit exceeded."),
    },
)
@api_view(["GET"])
@permission_classes([AllowAny])
@throttle_classes([AnonRateThrottle, UserRateThrottle])
def drf_categories_list_view(request):
    """
    Read-only DRF endpoint returning artist categories ordered alphabetically
    along with active artist counts (matching /api/artist/categories/).
    """
    categories = (
        Category.objects.annotate(
            artist_count=models.Count(
                "artists",
                filter=models.Q(artists__is_active=True, artists__user__is_active=True),
            )
        )
        .order_by("name")
    )
    total_artists = ArtistProfile.objects.filter(
        is_active=True,
        user__is_active=True,
    ).count()
    serializer = CategorySerializer(categories, many=True)
    return Response(
        {
            "categories": serializer.data,
            "total_artists": total_artists,
        }
    )


@extend_schema(
    summary="List states and union territories",
    description="Returns states ordered alphabetically, filtered by country code (defaults to IN).",
    tags=["Locations"],
    auth=[],
    parameters=[
        OpenApiParameter(
            name="country",
            type=OpenApiTypes.STR,
            location=OpenApiParameter.QUERY,
            required=False,
            description="ISO country code (defaults to 'IN').",
        ),
    ],
    responses={
        200: inline_serializer(
            name="StatesResponse",
            fields={"states": StateSerializer(many=True)},
        ),
        405: OpenApiResponse(description="Method not allowed (GET only)."),
        429: OpenApiResponse(description="Rate limit exceeded."),
    },
)
@api_view(["GET"])
@permission_classes([AllowAny])
@throttle_classes([AnonRateThrottle, UserRateThrottle])
def drf_location_states_view(request):
    """
    Return all Indian states and union territories (or filtered by country code).
    GET /api/drf/locations/states/?country=IN
    """
    country_code = request.query_params.get("country", "IN").strip().upper() or "IN"
    states = State.objects.filter(country__code__iexact=country_code).order_by("name")
    serializer = StateSerializer(states, many=True)
    return Response({"states": serializer.data}, status=status.HTTP_200_OK)


@extend_schema(
    summary="List or search Indian districts",
    description=(
        "Returns Indian districts belonging to a given state_id (alias: state), "
        "or searches Indian districts by query `q` (capped at 15 results)."
    ),
    tags=["Locations"],
    auth=[],
    parameters=[
        OpenApiParameter(
            name="state_id",
            type=OpenApiTypes.INT,
            location=OpenApiParameter.QUERY,
            required=False,
            description="Filter districts by Indian state ID.",
        ),
        OpenApiParameter(
            name="state",
            type=OpenApiTypes.INT,
            location=OpenApiParameter.QUERY,
            required=False,
            description="Alias for state_id.",
        ),
        OpenApiParameter(
            name="q",
            type=OpenApiTypes.STR,
            location=OpenApiParameter.QUERY,
            required=False,
            description="Case-insensitive substring search (max 15 results).",
        ),
    ],
    responses={
        200: inline_serializer(
            name="DistrictsResponse",
            fields={"districts": DistrictSerializer(many=True)},
        ),
        400: OpenApiResponse(
            description="Missing or invalid state_id query parameter."
        ),
        405: OpenApiResponse(description="Method not allowed (GET only)."),
        429: OpenApiResponse(description="Rate limit exceeded."),
    },
)
@api_view(["GET"])
@permission_classes([AllowAny])
@throttle_classes([AnonRateThrottle, UserRateThrottle])
def drf_location_districts_view(request):
    """
    Return Indian districts belonging to a given state_id, or search by query `q`.
    GET /api/drf/locations/districts/?state_id=<id>
    GET /api/drf/locations/districts/?q=<query>
    """
    state_id = (
        request.query_params.get("state_id")
        or request.query_params.get("state")
        or ""
    ).strip()
    q = request.query_params.get("q", "").strip()

    if not state_id and not q:
        return Response(
            {"error": "Valid state_id query parameter is required.", "districts": []},
            status=status.HTTP_400_BAD_REQUEST,
        )

    if state_id and not state_id.isdigit():
        return Response(
            {"error": "Valid state_id query parameter is required.", "districts": []},
            status=status.HTTP_400_BAD_REQUEST,
        )

    qs = District.objects.filter(state__country__code__iexact="IN")
    if state_id:
        qs = qs.filter(state_id=int(state_id))
    if q:
        qs = qs.filter(name__icontains=q)

    qs = qs.select_related("state").order_by("name")
    if q:
        qs = qs[:15]

    serializer = DistrictSerializer(qs, many=True)
    return Response({"districts": serializer.data}, status=status.HTTP_200_OK)


@extend_schema(
    summary="List or search cities",
    description=(
        "Returns cities belonging to a district_id (alias: district) or state_id "
        "(alias: state), or searches Indian cities globally by `q` (capped at 15 results)."
    ),
    tags=["Locations"],
    auth=[],
    parameters=[
        OpenApiParameter(
            name="district_id",
            type=OpenApiTypes.INT,
            location=OpenApiParameter.QUERY,
            required=False,
            description="Filter cities by district ID.",
        ),
        OpenApiParameter(
            name="district",
            type=OpenApiTypes.INT,
            location=OpenApiParameter.QUERY,
            required=False,
            description="Alias for district_id.",
        ),
        OpenApiParameter(
            name="state_id",
            type=OpenApiTypes.INT,
            location=OpenApiParameter.QUERY,
            required=False,
            description="Filter cities by state ID.",
        ),
        OpenApiParameter(
            name="state",
            type=OpenApiTypes.INT,
            location=OpenApiParameter.QUERY,
            required=False,
            description="Alias for state_id.",
        ),
        OpenApiParameter(
            name="q",
            type=OpenApiTypes.STR,
            location=OpenApiParameter.QUERY,
            required=False,
            description="Case-insensitive substring search (max 15 results when unscoped).",
        ),
    ],
    responses={
        200: inline_serializer(
            name="CitiesResponse",
            fields={"cities": CitySerializer(many=True)},
        ),
        400: OpenApiResponse(
            description="Missing or invalid district_id/state_id query parameter."
        ),
        405: OpenApiResponse(description="Method not allowed (GET only)."),
        429: OpenApiResponse(description="Rate limit exceeded."),
    },
)
@api_view(["GET"])
@permission_classes([AllowAny])
@throttle_classes([AnonRateThrottle, UserRateThrottle])
def drf_location_cities_view(request):
    """
    Return cities belonging to a given district_id/state_id, or search Indian cities by `q`.
    GET /api/drf/locations/cities/?district_id=<id>&q=<query>
    """
    district_id = (
        request.query_params.get("district_id")
        or request.query_params.get("district")
        or ""
    ).strip()
    state_id = (
        request.query_params.get("state_id")
        or request.query_params.get("state")
        or ""
    ).strip()
    q = request.query_params.get("q", "").strip()

    if district_id:
        if not district_id.isdigit():
            return Response(
                {"error": "Valid district_id query parameter is required.", "cities": []},
                status=status.HTTP_400_BAD_REQUEST,
            )
        qs = City.objects.filter(district_id=int(district_id))
    elif state_id:
        if not state_id.isdigit():
            return Response(
                {"error": "Valid state_id query parameter is required.", "cities": []},
                status=status.HTTP_400_BAD_REQUEST,
            )
        qs = City.objects.filter(state_id=int(state_id))
    elif q:
        qs = City.objects.filter(state__country__code__iexact="IN")
    else:
        return Response(
            {"error": "district_id or state_id query parameter is required.", "cities": []},
            status=status.HTTP_400_BAD_REQUEST,
        )

    if q:
        qs = qs.filter(name__icontains=q)

    qs = qs.select_related("district", "state").order_by("name")
    if q and not district_id and not state_id:
        qs = qs[:15]

    serializer = CitySerializer(qs, many=True)
    return Response({"cities": serializer.data}, status=status.HTTP_200_OK)


@extend_schema(
    summary="Submit customer support inquiry",
    description=(
        "Creates a general support acknowledgement notification for the authenticated user. "
        "Requires Django session authentication and CSRF token. "
        "Throttled to 5 requests/hour per user (support scope)."
    ),
    tags=["Support"],
    request=SupportInquirySerializer,
    examples=[
        OpenApiExample(
            "Valid Support Inquiry",
            value={
                "subject": "Booking reschedule question",
                "message": "I would like to confirm the steps to reschedule my event.",
            },
            request_only=True,
        ),
    ],
    responses={
        200: inline_serializer(
            name="SupportInquirySuccessResponse",
            fields={"message": serializers.CharField()},
        ),
        400: OpenApiResponse(description="Validation error in subject or message."),
        403: OpenApiResponse(description="Authentication credentials were not provided."),
        405: OpenApiResponse(description="Method not allowed (POST only)."),
        429: OpenApiResponse(description="Support inquiry rate limit exceeded."),
    },
)
@api_view(["POST"])
@permission_classes([IsAuthenticated])
@throttle_classes([UserRateThrottle, SupportInquiryRateThrottle])
def drf_customer_support_inquiry_view(request):
    """
    DRF serializer-validated support inquiry endpoint for authenticated users.
    POST /api/drf/support/inquiry/
    """
    serializer = SupportInquirySerializer(data=request.data)
    if not serializer.is_valid():
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

    subject = serializer.validated_data["subject"]

    Notification.objects.create(
        user=request.user,
        title=f"Support Request: {subject[:60]}",
        message="Your help request has been received. Our team will review and reply within 24 hours.",
        notification_type=Notification.NotificationType.GENERAL,
    )

    return Response(
        {
            "message": "Support request submitted successfully. Our team will get back to you shortly.",
        },
        status=status.HTTP_200_OK,
    )
