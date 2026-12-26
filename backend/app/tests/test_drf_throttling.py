import json

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from app.views import _check_chat_rate_limit, CHAT_RATE_LIMIT_MAX_REQUESTS

User = get_user_model()


def _reload_throttle_rates(rates):
    """Apply overridden throttle rates to DRF's AnonRateThrottle/UserRateThrottle."""
    from rest_framework.throttling import AnonRateThrottle, UserRateThrottle
    from app.throttling import SupportInquiryRateThrottle

    old = {
        "anon": AnonRateThrottle.THROTTLE_RATES,
        "user": UserRateThrottle.THROTTLE_RATES,
        "support": SupportInquiryRateThrottle.THROTTLE_RATES,
    }
    AnonRateThrottle.THROTTLE_RATES = rates
    UserRateThrottle.THROTTLE_RATES = rates
    SupportInquiryRateThrottle.THROTTLE_RATES = rates
    return old


def _restore_throttle_rates(old):
    from rest_framework.throttling import AnonRateThrottle, UserRateThrottle
    from app.throttling import SupportInquiryRateThrottle

    AnonRateThrottle.THROTTLE_RATES = old["anon"]
    UserRateThrottle.THROTTLE_RATES = old["user"]
    SupportInquiryRateThrottle.THROTTLE_RATES = old["support"]


@override_settings(
    CACHES={
        "default": {
            "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
            "LOCATION": "drf-throttle-test-cache",
        }
    }
)
class DRFThrottlingTests(TestCase):
    def setUp(self):
        cache.clear()
        self.user = User.objects.create_user(
            username="throttle_user",
            email="throttle@talenthire.in",
            password="Password@123",
        )
        self.anon_client = APIClient()
        self.auth_client = APIClient()
        self.auth_client.force_authenticate(user=self.user)
        self._old_rates = _reload_throttle_rates(
            {"anon": "2/minute", "user": "3/minute", "support": "2/hour"}
        )

    def tearDown(self):
        _restore_throttle_rates(self._old_rates)
        cache.clear()

    def test_anon_within_and_exceeding_limit(self):
        r1 = self.anon_client.get("/api/drf/categories/")
        r2 = self.anon_client.get("/api/drf/categories/")
        r3 = self.anon_client.get("/api/drf/categories/")

        self.assertEqual(r1.status_code, 200)
        self.assertEqual(r2.status_code, 200)
        self.assertEqual(r3.status_code, 429)
        self.assertIn("Retry-After", r3.headers)

    def test_authenticated_user_throttling(self):
        for _ in range(3):
            res = self.auth_client.get("/api/drf/locations/states/")
            self.assertEqual(res.status_code, 200)

        blocked = self.auth_client.get("/api/drf/locations/states/")
        self.assertEqual(blocked.status_code, 429)
        self.assertIn("Retry-After", blocked.headers)

    def test_support_specific_throttle_scope(self):
        payload = {"subject": "Throttle check", "message": "Testing support limit."}
        r1 = self.auth_client.post("/api/drf/support/inquiry/", payload, format="json")
        r2 = self.auth_client.post("/api/drf/support/inquiry/", payload, format="json")
        r3 = self.auth_client.post("/api/drf/support/inquiry/", payload, format="json")

        self.assertEqual(r1.status_code, 200)
        self.assertEqual(r2.status_code, 200)
        self.assertEqual(r3.status_code, 429)
        self.assertIn("Retry-After", r3.headers)

    def test_legacy_endpoints_remain_unaffected_by_drf_throttling(self):
        # Exhaust DRF anon limit
        self.anon_client.get("/api/drf/categories/")
        self.anon_client.get("/api/drf/categories/")
        self.assertEqual(self.anon_client.get("/api/drf/categories/").status_code, 429)

        # Legacy endpoint is NOT throttled by DRF
        for _ in range(4):
            legacy = self.anon_client.get("/api/artist/categories/")
            self.assertEqual(legacy.status_code, 200)

        # Legacy support endpoint still works even if DRF support scope is exhausted
        payload = {"subject": "Legacy ok", "message": "Checking no DRF throttle."}
        self.auth_client.post("/api/drf/support/inquiry/", payload, format="json")
        self.auth_client.post("/api/drf/support/inquiry/", payload, format="json")
        self.assertEqual(
            self.auth_client.post("/api/drf/support/inquiry/", payload, format="json").status_code,
            429,
        )

        session_client = APIClient()
        session_client.force_login(self.user)
        legacy_support = session_client.post(
            "/api/customer/support/",
            data=json.dumps(payload),
            content_type="application/json",
        )
        self.assertEqual(legacy_support.status_code, 200)

    def test_existing_chatbot_rate_limit_unchanged(self):
        # Verify the existing chatbot limiter allows exactly CHAT_RATE_LIMIT_MAX_REQUESTS
        for i in range(CHAT_RATE_LIMIT_MAX_REQUESTS):
            self.assertTrue(
                _check_chat_rate_limit(self.user.id),
                f"Request {i + 1} should be allowed",
            )
        self.assertFalse(_check_chat_rate_limit(self.user.id))
