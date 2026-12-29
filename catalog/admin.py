from datetime import timedelta

from allauth.account.decorators import secure_admin_login
from django.contrib import admin
from django.db.models import CharField, Count, OuterRef, Q, Subquery, Sum, Value
from django.db.models.functions import Cast, Coalesce, Concat
from django.utils import timezone
from django.utils.html import format_html

from .models import (
    EmptySearch,
    GraviSet,
    GuestActivity,
    OwnedSet,
    PageView,
    Piece,
    PopularTrack,
    SetPiece,
    SiteError,
    Track,
    TrackOpen,
    TrackPiece,
)

# Send admin sign-in through allauth, so rate limits and two-factor apply there too.
admin.autodiscover()
admin.site.login = secure_admin_login(admin.site.login)
admin.site.site_header = "GraviTrax"


class ReadOnlyAdmin(admin.ModelAdmin):
    """For what the app writes by itself. Rows can be deleted, but not added or changed."""

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False


class SetPieceInline(admin.TabularInline):
    model = SetPiece
    autocomplete_fields = ["piece"]
    extra = 0


class TrackPieceInline(admin.TabularInline):
    model = TrackPiece
    autocomplete_fields = ["piece"]
    extra = 0


@admin.register(Piece)
class PieceAdmin(admin.ModelAdmin):
    list_display = ["name", "category"]
    list_filter = ["category"]
    search_fields = ["name"]


@admin.register(GraviSet)
class GraviSetAdmin(admin.ModelAdmin):
    list_display = ["name", "category", "line", "discontinued", "cost", "currency"]
    list_filter = ["category", "line", "discontinued"]
    search_fields = ["name"]
    inlines = [SetPieceInline]


@admin.register(Track)
class TrackAdmin(admin.ModelAdmin):
    list_display = ["__str__", "contributor", "app_code", "total_pieces"]
    list_filter = ["uses_pro", "uses_power", "uses_skytrax"]
    search_fields = ["title", "contributor", "app_code"]
    inlines = [TrackPieceInline]


@admin.register(OwnedSet)
class OwnedSetAdmin(admin.ModelAdmin):
    list_display = ["user", "gravi_set", "quantity"]
    list_select_related = ["user", "gravi_set"]


@admin.register(GuestActivity)
class GuestActivityAdmin(ReadOnlyAdmin):
    list_display = ["created_at", "visit", "action", "path", "detail"]
    list_filter = ["action", "created_at"]
    search_fields = ["visit", "path"]


@admin.register(PageView)
class PageViewAdmin(ReadOnlyAdmin):
    list_display = ["day", "path", "views"]
    list_filter = ["day"]
    search_fields = ["path"]
    date_hierarchy = "day"

    def changelist_view(self, request, extra_context=None):
        """Show the total for the days and pages on screen above the list."""
        response = super().changelist_view(request, extra_context)
        if changelist := getattr(response, "context_data", None) and response.context_data.get("cl"):
            total = changelist.queryset.aggregate(total=Sum("views"))["total"] or 0
            response.context_data["subtitle"] = f"Total views: {total}"
        return response


@admin.register(SiteError)
class SiteErrorAdmin(ReadOnlyAdmin):
    list_display = ["last_seen", "error", "message", "page", "times"]
    list_filter = ["last_seen", "error"]
    search_fields = ["error", "message", "page", "place"]
    fields = ["error", "message", "page", "place", "times", "first_seen", "last_seen", "code_path"]
    readonly_fields = ["code_path"]

    @admin.display(description="how it got there")
    def code_path(self, row):
        return format_html('<pre style="white-space: pre-wrap; overflow-wrap: anywhere">{}</pre>', row.traceback)


@admin.register(EmptySearch)
class EmptySearchAdmin(ReadOnlyAdmin):
    list_display = ["text", "place", "times", "last_searched"]
    list_filter = ["place", "last_searched"]
    search_fields = ["text"]


class PeriodFilter(admin.SimpleListFilter):
    """Counts views and opens in the last days only. Favorites have no date, so they stay the same."""

    title = "views and opens in"
    parameter_name = "days"

    def lookups(self, request, model_admin):
        return [("7", "Last 7 days"), ("30", "Last 30 days")]

    def queryset(self, request, queryset):
        since = timezone.localdate() - timedelta(days=int(self.value()) - 1) if self.value() in ("7", "30") else None
        return with_popularity(queryset, since)


def with_popularity(tracks, since=None):
    """Tracks with their views, favorites and opens, without the ones that have none."""
    recent = Q(day__gte=since) if since else Q()
    address = Concat(Value("/tracks/"), Cast(OuterRef("pk"), CharField()), Value("/"))
    views = PageView.objects.filter(recent, path=address).order_by().values("path").annotate(total=Sum("views"))
    opens = TrackOpen.objects.filter(recent, track=OuterRef("pk")).order_by().values("track").annotate(total=Sum("times"))
    return tracks.annotate(
        view_total=Coalesce(Subquery(views.values("total")), 0),
        favorite_total=Count("favorites"),
        open_total=Coalesce(Subquery(opens.values("total")), 0),
    ).exclude(view_total=0, favorite_total=0, open_total=0)


@admin.register(PopularTrack)
class PopularTrackAdmin(ReadOnlyAdmin):
    # Not named after the "favorites" and "opens" relations, or sorting would use those.
    list_display = ["track", "contributor", "view_count", "favorite_count", "open_count"]
    list_display_links = None
    list_filter = [PeriodFilter]
    search_fields = ["title", "contributor", "app_code"]
    show_full_result_count = False

    def get_ordering(self, request):
        return ["-view_total", "-open_total", "-favorite_total", "source_row"]

    def get_queryset(self, request):
        # Not sorted yet: the totals to sort by are added by the period filter.
        return PopularTrack.objects.all()

    def has_delete_permission(self, request, obj=None):
        return False

    @admin.display(description="track", ordering="title")
    def track(self, row):
        return format_html('<a href="{}">{}</a>', row.get_absolute_url(), row)

    @admin.display(description="views", ordering="view_total")
    def view_count(self, row):
        return row.view_total

    @admin.display(description="favorites", ordering="favorite_total")
    def favorite_count(self, row):
        return row.favorite_total

    @admin.display(description="opened in GraviTrax", ordering="open_total")
    def open_count(self, row):
        return row.open_total
