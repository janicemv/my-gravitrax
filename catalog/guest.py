"""Keeps the shared guest account usable: its password is public, so nobody may change how it signs in."""

from django.conf import settings
from django.contrib.auth import get_user_model
from django.shortcuts import render

ALLOWED_ACCOUNT_PAGES = {"account_login", "account_logout", "account_signup"}


def is_guest(user):
    guest = settings.GUEST_USERNAME.lower()
    return bool(guest) and user.get_username().lower() == guest


def public_guest():
    """Username and password to show to visitors, or None when there is no guest account to use."""
    if not (settings.GUEST_USERNAME and settings.GUEST_PASSWORD):
        return None
    guest = get_user_model().objects.filter(username__iexact=settings.GUEST_USERNAME, is_active=True).first()
    return {"username": guest.get_username(), "password": settings.GUEST_PASSWORD} if guest else None


class GuestAccountMiddleware:
    """Closes the password, email and two-step verification pages to the guest account."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        return self.get_response(request)

    def process_view(self, request, view, args, kwargs):
        page = request.resolver_match.url_name or ""
        if not page.startswith(("account_", "mfa_")):
            return None
        request.is_guest = is_guest(request.user)
        if request.is_guest and page not in ALLOWED_ACCOUNT_PAGES:
            return render(request, "account/guest.html", status=403)
        return None
