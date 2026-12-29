"""Keeps the errors that break a page, so they can be seen in the admin."""

import logging
import sys
import traceback
from datetime import timedelta

from django.conf import settings
from django.db.models import F
from django.utils import timezone

from .models import SiteError

KEEP_DAYS = 90
logger = logging.getLogger(__name__)


def place_of(frames):
    """The last line of this app that ran before the error, or of a package when there is none."""
    base = f"{settings.BASE_DIR}/"
    own = [frame for frame in frames if frame.filename.startswith(base) and "site-packages" not in frame.filename]
    frame = (own or frames)[-1]
    return f"{frame.filename.removeprefix(base)}:{frame.lineno}"


def page_and_message(request, error):
    """Where it broke and what the error says, leaving out what could be private.

    Addresses and messages from account pages can hold secret links or emails, and
    messages from the admin can hold account details. The lines after the first one
    can quote saved values.
    """
    match = request.resolver_match
    if match is None:
        return "", ""
    if match.namespace == "catalog":
        lines = str(error).splitlines()
        return request.path, lines[0] if lines else ""
    return f"/{match.route}", ""


def save_error(request, error):
    now = timezone.now()
    page, message = page_and_message(request, error)
    latest = {
        "last_seen": now,
        "page": page[:200],
        "message": message[:200],
        # Only the lines of code that ran, never the values they worked with.
        "traceback": "".join(traceback.format_tb(error.__traceback__)),
    }
    row, created = SiteError.objects.get_or_create(
        error=type(error).__name__[:100],
        place=place_of(traceback.extract_tb(error.__traceback__))[-200:],
        defaults=latest,
    )
    if not created:
        SiteError.objects.filter(pk=row.pk).update(times=F("times") + 1, **latest)
    SiteError.objects.filter(last_seen__lt=now - timedelta(days=KEEP_DAYS)).delete()


def log_error(sender, request=None, **kwargs):
    """Called by Django when a page breaks. Must never cause an error of its own."""
    error = sys.exc_info()[1]
    if request is None or error is None:
        return
    try:
        save_error(request, error)
    except Exception:
        # The database itself may be what broke. The server's log still has both errors.
        logger.exception("Could not save a site error")
