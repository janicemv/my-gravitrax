from datetime import timedelta

from django.utils import timezone
from django.utils.crypto import get_random_string

from catalog.guest import is_guest

from .models import GuestActivity

KEEP_DAYS = 90
VISIT_KEY = "guest_visit"
# The only form values that are kept. Never add passwords or email addresses here.
LOGGED_FIELDS = ["quantity", "favorite"]
# Requests the page sends by itself to count something. The guest changed nothing.
COUNTERS = ["track_opened", "piece_not_found"]


def action_for(request, response, was_guest, now_guest):
    """What the guest just did, or None when there is nothing to log."""
    if response.status_code >= 400:
        return None
    if now_guest and not was_guest:
        return GuestActivity.Action.SIGN_IN
    if request.method == "GET":
        return GuestActivity.Action.PAGE if response.status_code == 200 else None
    if request.method != "POST" or request.resolver_match.url_name in COUNTERS:
        return None
    if was_guest and not now_guest and request.resolver_match.url_name == "account_logout":
        return GuestActivity.Action.SIGN_OUT
    return GuestActivity.Action.CHANGE


class GuestLogMiddleware:
    """Logs what is done with the shared guest account. Other accounts are never logged.

    Each sign-in gets a random visit code, so visits can be told apart without
    keeping IP addresses or anything else about the person.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        was_guest = is_guest(request.user)
        # Read before the view, because signing out clears the session.
        visit = request.session.get(VISIT_KEY) if was_guest else None
        response = self.get_response(request)
        now_guest = is_guest(request.user)
        if not (was_guest or now_guest):
            return response
        action = action_for(request, response, was_guest, now_guest)
        if action is None:
            return response
        if not visit:
            visit = get_random_string(8)
            if now_guest:
                request.session[VISIT_KEY] = visit
        if action == GuestActivity.Action.SIGN_IN:
            GuestActivity.objects.filter(created_at__lt=timezone.now() - timedelta(days=KEEP_DAYS)).delete()
        values = [f"{name}: {request.POST[name]}" for name in LOGGED_FIELDS if name in request.POST]
        GuestActivity.objects.create(visit=visit, action=action, path=request.path[:200], detail=", ".join(values)[:100])
        return response
