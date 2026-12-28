from itertools import groupby

from django.core.paginator import Paginator
from django.db.models import Q, Sum
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils.translation import gettext as _
from django.utils.translation import gettext_noop
from django.views.decorators.http import require_GET, require_POST

from . import services
from .forms import QuantityForm, SetFilterForm, TrackFilterForm, filters_from
from .models import GraviSet, Line, OwnedSet, Piece, Track

TRACKS_PER_PAGE = 24


def group_by_category(items, key):
    return [(category, list(rows)) for category, rows in groupby(items, key=key)]


def filtered_sets(request):
    """Sets matching the page's filters, each with the quantity this user owns."""
    filters = filters_from(SetFilterForm(request.GET))
    sets = GraviSet.objects.select_related("category", "cover").annotate(piece_count=Sum("contents__quantity"))
    sets = sets.order_by("category__position", "position")
    if filters["q"]:
        sets = sets.filter(name__icontains=filters["q"])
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
    return render(request, "catalog/set_list.html", {
        "tab": "sets",
        "filters": filters,
        "lines": Line.choices,
        "count": len(sets),
        "groups": group_by_category(sets, lambda s: s.category),
    })


@require_GET
def set_detail(request, slug):
    item = get_object_or_404(GraviSet.objects.select_related("category", "cover"), slug=slug)
    contents = list(item.contents.select_related("piece__category").order_by("piece__position"))
    owned = OwnedSet.objects.filter(user=request.user, gravi_set=item).first()
    item.owned = owned.quantity if owned else 0
    return render(request, "catalog/set_detail.html", {
        "tab": "sets",
        "set": item,
        "piece_count": sum(row.quantity for row in contents),
        "groups": group_by_category(contents, lambda row: row.piece.category),
    })


@require_GET
def collection(request):
    filters, sets = filtered_sets(request)
    return render(request, "catalog/collection.html", {
        "tab": "collection",
        "filters": filters,
        "lines": Line.choices,
        "summary": services.collection_summary(request.user),
        "groups": group_by_category(sets, lambda s: s.category),
    })


@require_GET
def collection_pieces(request):
    inventory = services.get_inventory(request.user)
    pieces = list(Piece.objects.filter(pk__in=inventory.pieces).select_related("category"))
    for piece in pieces:
        piece.quantity = inventory.pieces[piece.pk]
    return render(request, "catalog/collection_pieces.html", {
        "tab": "collection",
        "summary": services.collection_summary(request.user),
        "groups": group_by_category(pieces, lambda p: p.category),
    })


@require_POST
def set_quantity(request, slug):
    """Save how many of a set the user owns. Works as a plain form too."""
    item = get_object_or_404(GraviSet, slug=slug)
    form = QuantityForm(request.POST)
    wants_json = "application/json" in request.headers.get("Accept", "")
    if not form.is_valid():
        if wants_json:
            return JsonResponse({"error": _("Use um número de 0 a 99.")}, status=400)
        return redirect("catalog:collection")
    quantity = form.cleaned_data["quantity"]
    if quantity:
        OwnedSet.objects.update_or_create(user=request.user, gravi_set=item, defaults={"quantity": quantity})
    else:
        OwnedSet.objects.filter(user=request.user, gravi_set=item).delete()
    if wants_json:
        return JsonResponse({"quantity": quantity, "summary": services.collection_summary(request.user)})
    return redirect(f"{reverse('catalog:collection')}#{item.slug}")


@require_GET
def track_list(request):
    filters = filters_from(TrackFilterForm(request.GET))
    missing = services.missing_by_track(services.get_inventory(request.user))
    buildable = [pk for pk, count in missing.items() if count == 0]

    tracks = Track.objects.all()
    if filters["q"]:
        q = filters["q"]
        tracks = tracks.filter(Q(title__icontains=q) | Q(contributor__icontains=q) | Q(app_code__iexact=q))
    if filters["line"] == Line.CORE:
        tracks = tracks.filter(uses_pro=False, uses_power=False, uses_skytrax=False)
    elif filters["line"]:
        tracks = tracks.filter(**{f"uses_{filters['line']}": True})
    if filters["buildable"]:
        tracks = tracks.filter(pk__in=buildable)
    if filters["sort"] == "small":
        tracks = tracks.order_by("total_pieces", "source_row")
    elif filters["sort"] == "big":
        tracks = tracks.order_by("-total_pieces", "source_row")
    elif filters["sort"] == "missing":
        tracks = sorted(tracks, key=lambda t: (missing.get(t.pk, float("inf")), t.source_row))

    page = Paginator(tracks, TRACKS_PER_PAGE).get_page(request.GET.get("page"))
    for track in page:
        track.missing = missing.get(track.pk)
    return render(request, "catalog/track_list.html", {
        "tab": "tracks",
        "filters": filters,
        "form": TrackFilterForm,
        "page": page,
        "buildable_total": len(buildable),
        "has_sets": OwnedSet.objects.filter(user=request.user, quantity__gt=0).exists(),
    })


@require_GET
def track_detail(request, pk):
    track = get_object_or_404(Track, pk=pk)
    inventory = services.get_inventory(request.user)
    rows = []
    if track.marbles_needed:
        marble = Piece.objects.filter(is_marble=True, has_image=True).first()
        rows.append({
            "category": gettext_noop("Bolinhas"),
            "name": _("Bolinhas de qualquer cor"),
            "image": marble.image_path if marble else "",
            "needed": track.marbles_needed,
            "owned": inventory.marbles,
        })
    for item in track.requirements.select_related("piece__category").order_by("piece__position"):
        rows.append({
            "category": item.piece.category.name,
            "name": item.piece.name,
            "image": item.piece.image_path,
            "needed": item.quantity,
            "owned": inventory.pieces.get(item.piece_id, 0),
        })
    for row in rows:
        row["short"] = max(0, row["needed"] - row["owned"])
    return render(request, "catalog/track_detail.html", {
        "tab": "tracks",
        "track": track,
        "missing": sum(row["short"] for row in rows) if rows else None,
        "short_rows": [row for row in rows if row["short"]],
        "groups": group_by_category(rows, lambda row: row["category"]),
    })
