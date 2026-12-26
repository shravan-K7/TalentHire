"""
Reusable role-aware DRF permission classes for TalentHire.

Role determination mirrors TalentHire's existing canonical logic in
``app.views.serialize_user`` and ``app.admin_views.admin_required``:
- Admin: ``user.is_staff or user.is_superuser``
- Artist: ``getattr(user, "artist_profile", None) is not None``
- Customer: authenticated, not admin, and no ``artist_profile``
  (note: ``CustomerProfile`` may be created lazily on first dashboard visit).
"""

from rest_framework.permissions import BasePermission


def _is_authenticated(request) -> bool:
    user = getattr(request, "user", None)
    return bool(user and user.is_authenticated)


def _is_admin(user) -> bool:
    return bool(user.is_staff or user.is_superuser)


def _has_artist_profile(user) -> bool:
    return getattr(user, "artist_profile", None) is not None


class IsPlatformAdmin(BasePermission):
    """Allow access only to authenticated staff or superuser accounts."""

    message = "Administrator privileges required."

    def has_permission(self, request, view) -> bool:
        if not _is_authenticated(request):
            return False
        return _is_admin(request.user)


class IsArtist(BasePermission):
    """Allow access only to authenticated users with an ArtistProfile."""

    message = "Performing artist profile required."

    def has_permission(self, request, view) -> bool:
        if not _is_authenticated(request):
            return False
        return _has_artist_profile(request.user)


class IsCustomer(BasePermission):
    """
    Allow access only to authenticated non-admin users without an ArtistProfile.
    Safely allows customers whose CustomerProfile row has not yet been created.
    """

    message = "Customer account required."

    def has_permission(self, request, view) -> bool:
        if not _is_authenticated(request):
            return False
        if _is_admin(request.user):
            return False
        return not _has_artist_profile(request.user)
