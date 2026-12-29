"""Counts searches that find nothing, without keeping who searched."""

from datetime import timedelta

from django.db.models import F
from django.utils import timezone

from .models import EmptySearch
from .page_views import is_counted

KEEP_DAYS = 90


def log_empty_search(request, place, text):
    text = " ".join(text.lower().split())[:80]
    if not text or not is_counted(request):
        return
    now = timezone.now()
    row, created = EmptySearch.objects.get_or_create(place=place, text=text, defaults={"last_searched": now})
    if not created:
        EmptySearch.objects.filter(pk=row.pk).update(times=F("times") + 1, last_searched=now)
    EmptySearch.objects.filter(last_searched__lt=now - timedelta(days=KEEP_DAYS)).delete()
