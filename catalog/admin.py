from allauth.account.decorators import secure_admin_login
from django.contrib import admin

from .models import GraviSet, GuestActivity, OwnedSet, Piece, SetPiece, Track, TrackPiece

# Send admin sign-in through allauth, so rate limits and two-factor apply there too.
admin.autodiscover()
admin.site.login = secure_admin_login(admin.site.login)
admin.site.site_header = "GraviTrax"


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
class GuestActivityAdmin(admin.ModelAdmin):
    list_display = ["created_at", "visit", "action", "path", "detail"]
    list_filter = ["action", "created_at"]
    search_fields = ["visit", "path"]

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False
