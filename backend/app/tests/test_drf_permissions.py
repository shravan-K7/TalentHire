import json

from django.contrib.auth import get_user_model
from django.contrib.auth.models import AnonymousUser
from django.test import TestCase
from rest_framework.test import APIClient, APIRequestFactory

from app.models import ArtistProfile, Category, CustomerProfile
from app.permissions import IsArtist, IsCustomer, IsPlatformAdmin

User = get_user_model()


class DRFPermissionsUnitTests(TestCase):
    def setUp(self):
        self.factory = APIRequestFactory()
        self.client = APIClient()

        self.category, _ = Category.objects.get_or_create(name="DRF Perm Singers")

        # Customer WITH CustomerProfile
        self.customer_user = User.objects.create_user(
            username="perm_customer", password="Password@123"
        )
        CustomerProfile.objects.create(user=self.customer_user)

        # Customer WITHOUT CustomerProfile (newly registered)
        self.customer_no_profile = User.objects.create_user(
            username="perm_customer_no_profile", password="Password@123"
        )

        # Artist WITH ArtistProfile
        self.artist_user = User.objects.create_user(
            username="perm_artist", password="Password@123"
        )
        ArtistProfile.objects.create(
            user=self.artist_user,
            category=self.category,
            stage_name="Perm Artist",
            location="Kochi",
            is_active=True,
        )

        # Platform Admin (staff)
        self.admin_staff = User.objects.create_user(
            username="perm_admin_staff",
            password="Password@123",
            is_staff=True,
        )

        # Platform Admin (superuser)
        self.admin_super = User.objects.create_superuser(
            username="perm_admin_super",
            email="perm_super@talenthire.in",
            password="Password@123",
        )

        self.is_customer = IsCustomer()
        self.is_artist = IsArtist()
        self.is_admin = IsPlatformAdmin()

    def _make_request(self, user, data=None):
        request = self.factory.post("/fake/", data or {}, format="json")
        request.user = user
        return request

    def test_unauthenticated_denied_all_role_permissions(self):
        req = self._make_request(AnonymousUser())
        self.assertFalse(self.is_customer.has_permission(req, None))
        self.assertFalse(self.is_artist.has_permission(req, None))
        self.assertFalse(self.is_admin.has_permission(req, None))

    def test_customer_with_profile_permissions(self):
        req = self._make_request(self.customer_user)
        self.assertTrue(self.is_customer.has_permission(req, None))
        self.assertFalse(self.is_artist.has_permission(req, None))
        self.assertFalse(self.is_admin.has_permission(req, None))

    def test_customer_without_profile_handled_safely(self):
        req = self._make_request(self.customer_no_profile)
        self.assertTrue(self.is_customer.has_permission(req, None))
        self.assertFalse(self.is_artist.has_permission(req, None))
        self.assertFalse(self.is_admin.has_permission(req, None))

    def test_artist_permissions_no_customer_confusion(self):
        req = self._make_request(self.artist_user)
        self.assertFalse(self.is_customer.has_permission(req, None))
        self.assertTrue(self.is_artist.has_permission(req, None))
        self.assertFalse(self.is_admin.has_permission(req, None))

    def test_admin_staff_and_superuser_permissions(self):
        for admin in (self.admin_staff, self.admin_super):
            req = self._make_request(admin)
            self.assertFalse(self.is_customer.has_permission(req, None))
            self.assertFalse(self.is_artist.has_permission(req, None))
            self.assertTrue(self.is_admin.has_permission(req, None))

    def test_client_supplied_role_is_ignored(self):
        req = self._make_request(
            self.customer_user, data={"role": "admin", "is_staff": True}
        )
        self.assertTrue(self.is_customer.has_permission(req, None))
        self.assertFalse(self.is_artist.has_permission(req, None))
        self.assertFalse(self.is_admin.has_permission(req, None))

    def test_public_drf_endpoints_accessible_without_auth(self):
        for url in (
            "/api/drf/categories/",
            "/api/drf/locations/states/",
            "/api/drf/locations/districts/?q=Ernakulam",
            "/api/drf/locations/cities/?q=Kochi",
        ):
            res = self.client.get(url)
            self.assertEqual(res.status_code, 200, f"Expected 200 for {url}")

    def test_support_endpoints_require_auth_and_preserve_existing_rules(self):
        payload = {"subject": "Permission test", "message": "Checking auth rules."}

        # Unauthenticated rejected on both DRF and legacy endpoints
        res_drf_anon = self.client.post("/api/drf/support/inquiry/", payload, format="json")
        self.assertIn(res_drf_anon.status_code, (401, 403))

        res_legacy_anon = self.client.post(
            "/api/customer/support/",
            data=json.dumps(payload),
            content_type="application/json",
        )
        self.assertEqual(res_legacy_anon.status_code, 401)

        # Authenticated user allowed on both
        self.client.force_login(self.customer_user)
        res_drf_auth = self.client.post("/api/drf/support/inquiry/", payload, format="json")
        self.assertEqual(res_drf_auth.status_code, 200)

        res_legacy_auth = self.client.post(
            "/api/customer/support/",
            data=json.dumps(payload),
            content_type="application/json",
        )
        self.assertEqual(res_legacy_auth.status_code, 200)
