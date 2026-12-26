from rest_framework.throttling import UserRateThrottle


class SupportInquiryRateThrottle(UserRateThrottle):
    """Stricter per-user throttle scope for DRF support inquiry submissions."""

    scope = "support"
