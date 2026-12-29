from django.db.models import F
from django.urls import reverse
from django.utils import timezone

from .models import PageView

# Other account pages stay out, because their addresses can hold secret links.
ACCOUNT_PAGES = ["account_login", "account_signup"]
BOT_WORDS = ["bot", "crawl", "spider", "preview"]


def is_counted(request):
    """Whether this comes from someone using the app, and not from an admin, a bot or the browser itself."""
    if request.user.is_staff:
        return False
    # Browsers can load a page ahead of time without anyone opening it.
    if "prefetch" in request.headers.get("Sec-Purpose", ""):
        return False
    agent = request.headers.get("User-Agent", "").lower()
    return not any(word in agent for word in BOT_WORDS)


def page_for(request, response):
    """Address of the page to count, or None when this is not a visit to a page."""
    match = request.resolver_match
    if request.method != "GET" or response.status_code != 200 or match is None:
        return None
    if match.namespace != "catalog" and match.view_name not in ACCOUNT_PAGES:
        return None
    if not is_counted(request):
        return None
    # Built again from its parts, so /tracks/01/ and /tracks/1/ count as one page.
    return reverse(match.view_name, args=match.args, kwargs=match.kwargs)


def count_view(path):
    row, created = PageView.objects.get_or_create(day=timezone.localdate(), path=path, defaults={"views": 1})
    if not created:
        # Added up by the database, so visits at the same moment are all counted.
        PageView.objects.filter(pk=row.pk).update(views=F("views") + 1)


class PageViewMiddleware:
    """Counts how many times each page is opened per day, and nothing about who opened it."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        if path := page_for(request, response):
            count_view(path)
        return response
