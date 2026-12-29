from itertools import groupby

from django.conf import settings
from django.contrib.auth.decorators import login_not_required
from django.contrib.auth.views import redirect_to_login
from django.core.paginator import Paginator
from django.db.models import F, Q, Sum
from django.http import HttpResponse, HttpResponseBadRequest, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.translation import gettext as _
from django.utils.translation import gettext_noop
from django.views.decorators.http import require_GET, require_POST

from activity.empty_searches import log_empty_search
from activity.models import EmptySearch, TrackOpen
from activity.page_views import is_counted

from . import services
from .forms import FavoriteForm, QuantityForm, SetFilterForm, TrackFilterForm, filters_from
from .guest import public_guest
from .models import FavoriteTrack, GraviSet, Line, OwnedSet, Piece, Track

TRACKS_PER_PAGE = 24
# Shown on the about page, picked to give an idea of how varied the pieces are.
ABOUT_PIECES = [
    "core-elements-cannon",
    "core-elements-loop",
    "core-elements-spiral-curve",
    "core-elements-volcano",
    "pro-elements-carousel",
    "core-elements-zipline",
    "marbles-blue-marble",
]


def group_by_category(items, key):
    return [(category, list(rows)) for category, rows in groupby(items, key=key)]


def filtered_sets(request):
    """Sets matching the page's filters, each with the quantity this user owns."""
    filters = filters_from(SetFilterForm(request.GET))
    sets = GraviSet.objects.select_related("category", "cover").annotate(piece_count=Sum("contents__quantity"))
    sets = sets.order_by("category__position", "position")
    if filters["q"]:
        sets = sets.filter(name__icontains=filters["q"])
        if not sets.exists():
            log_empty_search(request, EmptySearch.Place.SETS, filters["q"])
    if filters["line"]:
        sets = sets.filter(line=filters["line"])
    owned = dict(OwnedSet.objects.filter(user=request.user, quantity__gt=0).values_list("gravi_set_id", "quantity"))
    if filters["owned"]:
        sets = sets.filter(pk__in=owned)
    sets = list(sets)
    for item in sets:
        item.owned = owned.get(item.pk, 0)
    return filters, sets


@require_GET
def set_list(request):
    filters, sets = filtered_sets(request)
    return render(
        request,
        "catalog/set_list.html",
        {
            "tab": "sets",
            "filters": filters,
            "lines": Line.choices,
            "count": len(sets),
            "groups": group_by_category(sets, lambda s: s.category),
        },
    )


@require_GET
def set_detail(request, slug):
    item = get_object_or_404(GraviSet.objects.select_related("category", "cover"), slug=slug)
    contents = list(item.contents.select_related("piece__category").order_by("piece__position"))
    owned = OwnedSet.objects.filter(user=request.user, gravi_set=item).first()
    item.owned = owned.quantity if owned else 0
    return render(
        request,
        "catalog/set_detail.html",
        {
            "tab": "sets",
            "set": item,
            "piece_count": sum(row.quantity for row in contents),
            "groups": group_by_category(contents, lambda row: row.piece.category),
        },
    )


@require_GET
def collection(request):
    filters, sets = filtered_sets(request)
    return render(
        request,
        "catalog/collection.html",
        {
            "tab": "collection",
            "filters": filters,
            "lines": Line.choices,
            "summary": services.collection_summary(request.user),
            "groups": group_by_category(sets, lambda s: s.category),
        },
    )


@require_GET
def collection_pieces(request):
    inventory = services.get_inventory(request.user)
    pieces = list(Piece.objects.filter(pk__in=inventory.pieces).select_related("category"))
    for piece in pieces:
        piece.quantity = inventory.pieces[piece.pk]
    return render(
        request,
        "catalog/collection_pieces.html",
        {
            "tab": "collection",
            "summary": services.collection_summary(request.user),
            "groups": group_by_category(pieces, lambda p: p.category),
        },
    )


@require_POST
def set_quantity(request, slug):
    """Save how many of a set the user owns. Works as a plain form too."""
    item = get_object_or_404(GraviSet, slug=slug)
    form = QuantityForm(request.POST)
    wants_json = "application/json" in request.headers.get("Accept", "")
    if not form.is_valid():
        if wants_json:
            return JsonResponse({"error": _("Use a number from 0 to 99.")}, status=400)
        return redirect("catalog:collection")
    quantity = form.cleaned_data["quantity"]
    if quantity:
        OwnedSet.objects.update_or_create(user=request.user, gravi_set=item, defaults={"quantity": quantity})
    else:
        OwnedSet.objects.filter(user=request.user, gravi_set=item).delete()
    if wants_json:
        return JsonResponse({"quantity": quantity, "summary": services.collection_summary(request.user)})
    return redirect(f"{reverse('catalog:collection')}#{item.slug}")


def piece_choices(request):
    """Pieces that tracks can be filtered by, and the ones picked in the address.

    Pieces that no track uses are left out. So are marbles, since tracks take any color.
    """
    wanted = set(request.GET.getlist("pieces"))
    choices = list(Piece.objects.filter(in_tracks__quantity__gt=0).distinct().select_related("category").order_by("position"))
    picked = [piece for piece in choices if piece.slug in wanted]
    for piece in picked:
        piece.picked = True
        # What stays in the address when this one is removed
        piece.others = [other.slug for other in picked if other != piece]
    return choices, picked


@login_not_required
@require_GET
def about(request):
    """What the app is and how to get in. The first page for visitors."""
    return render(
        request,
        "catalog/about.html",
        {
            "tab": "about",
            "pieces": Piece.objects.filter(slug__in=ABOUT_PIECES, has_image=True).order_by("position"),
            "track_count": Track.objects.count(),
            "set_count": GraviSet.objects.count(),
            "signup_open": settings.ALLOW_SIGNUP,
            "guest": public_guest(),
        },
    )


@login_not_required
@require_GET
def track_list(request):
    if not request.user.is_authenticated:
        # A shared link to a search still leads there after signing in.
        return redirect_to_login(request.get_full_path()) if request.GET else redirect("catalog:about")
    filters = filters_from(TrackFilterForm(request.GET))
    pieces, picked = piece_choices(request)
    missing = services.missing_by_track(services.get_inventory(request.user))
    buildable = [pk for pk, count in missing.items() if count == 0]

    tracks = Track.objects.all()
    if filters["q"]:
        q = filters["q"]
        tracks = tracks.filter(Q(title__icontains=q) | Q(contributor__icontains=q) | Q(app_code__iexact=q))
        # Checked before the other filters, which can also leave the list empty.
        if not tracks.exists():
            log_empty_search(request, EmptySearch.Place.TRACKS, q)
    if filters["line"] == Line.CORE:
        tracks = tracks.filter(uses_pro=False, uses_power=False, uses_skytrax=False)
    elif filters["line"]:
        tracks = tracks.filter(**{f"uses_{filters['line']}": True})
    if filters["buildable"]:
        tracks = tracks.filter(pk__in=buildable)
    if filters["favorites"]:
        tracks = tracks.filter(favorites__user=request.user)
    if picked:
        tracks = tracks.filter(pk__in=services.tracks_using_all(picked))
    if filters["sort"] == "small":
        tracks = tracks.order_by("total_pieces", "source_row")
    elif filters["sort"] == "big":
        tracks = tracks.order_by("-total_pieces", "source_row")
    elif filters["sort"] == "missing":
        tracks = sorted(tracks, key=lambda t: (missing.get(t.pk, float("inf")), t.source_row))

    page = Paginator(tracks, TRACKS_PER_PAGE).get_page(request.GET.get("page"))
    favorites = set(FavoriteTrack.objects.filter(user=request.user).values_list("track_id", flat=True))
    for track in page:
        track.missing = missing.get(track.pk)
        track.is_favorite = track.pk in favorites
    return render(
        request,
        "catalog/track_list.html",
        {
            "tab": "favorites" if filters["favorites"] else "tracks",
            "filters": filters,
            "form": TrackFilterForm,
            "piece_groups": group_by_category(pieces, lambda p: p.category),
            "picked": picked,
            "page": page,
            "buildable_total": len(buildable),
            "has_sets": OwnedSet.objects.filter(user=request.user, quantity__gt=0).exists(),
        },
    )


@require_POST
def set_favorite(request, pk):
    """Add a track to the user's favorites or take it out. Works as a plain form too."""
    track = get_object_or_404(Track, pk=pk)
    form = FavoriteForm(request.POST)
    if not form.is_valid():
        return HttpResponseBadRequest()
    favorite = form.cleaned_data["favorite"]
    if favorite:
        FavoriteTrack.objects.get_or_create(user=request.user, track=track)
    else:
        FavoriteTrack.objects.filter(user=request.user, track=track).delete()
    if "application/json" in request.headers.get("Accept", ""):
        return JsonResponse({"favorite": favorite})
    return redirect(track)


@require_POST
def track_opened(request, pk):
    """Count a tap on "Open in the app". The link itself goes straight to the app."""
    track = get_object_or_404(Track, pk=pk)
    if is_counted(request):
        row, created = TrackOpen.objects.get_or_create(day=timezone.localdate(), track=track, defaults={"times": 1})
        if not created:
            TrackOpen.objects.filter(pk=row.pk).update(times=F("times") + 1)
    return HttpResponse(status=204)


@require_POST
def piece_not_found(request):
    """Count a piece search that found nothing. The browser does that search, so it reports it here."""
    text = request.POST.get("q", "").strip()[:80]
    choices, _picked = piece_choices(request)
    if not any(text.lower() in piece.name.lower() for piece in choices):
        log_empty_search(request, EmptySearch.Place.PIECES, text)
    return HttpResponse(status=204)


@require_GET
def track_detail(request, pk):
    track = get_object_or_404(Track, pk=pk)
    track.is_favorite = track.favorites.filter(user=request.user).exists()
    inventory = services.get_inventory(request.user)
    rows = []
    if track.marbles_needed:
        marble = Piece.objects.filter(is_marble=True, has_image=True).first()
        rows.append(
            {
                "category": gettext_noop("Marbles"),
                "name": _("Marbles of any color"),
                "image": marble.image_path if marble else "",
                "needed": track.marbles_needed,
                "owned": inventory.marbles,
            }
        )
    for item in track.requirements.select_related("piece__category").order_by("piece__position"):
        rows.append(
            {
                "category": item.piece.category.name,
                "name": item.piece.name,
                "image": item.piece.image_path,
                "needed": item.quantity,
                "owned": inventory.pieces.get(item.piece_id, 0),
            }
        )
    for row in rows:
        row["short"] = max(0, row["needed"] - row["owned"])
    return render(
        request,
        "catalog/track_detail.html",
        {
            "tab": "tracks",
            "track": track,
            "missing": sum(row["short"] for row in rows) if rows else None,
            "short_rows": [row for row in rows if row["short"]],
            "groups": group_by_category(rows, lambda row: row["category"]),
        },
    )
