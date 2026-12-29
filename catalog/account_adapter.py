from allauth.account.adapter import DefaultAccountAdapter
from django.conf import settings
from django.core.exceptions import PermissionDenied

from .guest import is_guest


class AccountAdapter(DefaultAccountAdapter):
    def is_open_for_signup(self, request):
        return settings.ALLOW_SIGNUP

    def set_password(self, user, password):
        """Used by password changes and by reset links, which work without signing in."""
        if is_guest(user):
            raise PermissionDenied
        super().set_password(user, password)
