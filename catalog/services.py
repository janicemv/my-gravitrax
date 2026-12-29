"""Inventory rules, matching the formulas in GraviSheet."""

from collections import Counter, defaultdict
from dataclasses import dataclass

from django.db.models import Count, F, Sum

from .models import OwnedSet, Piece, Track, TrackPiece


@dataclass(frozen=True)
class Inventory:
    pieces: dict[int, int]
    marbles: int

    @property
    def total(self):
        return sum(self.pieces.values())


def get_inventory(user) -> Inventory:
    """Pieces a user has: each set's contents times the number of sets owned."""
    rows = (
        OwnedSet.objects.filter(user=user, quantity__gt=0, gravi_set__contents__isnull=False)
        .values_list("gravi_set__contents__piece")
        .annotate(total=Sum(F("quantity") * F("gravi_set__contents__quantity")))
    )
    pieces = dict(rows)
    marble_ids = Piece.objects.filter(is_marble=True).values_list("pk", flat=True)
    return Inventory(pieces=pieces, marbles=sum(pieces.get(pk, 0) for pk in marble_ids))


def missing_by_track(inventory: Inventory) -> dict[int, int]:
    """Map each track with a known piece list to how many pieces are missing.

    A track is buildable when the value is 0. Tracks with no piece list are left out,
    because nothing can be said about them.
    """
    missing = Counter()
    listed = Track.objects.filter(total_pieces__gt=0).values_list("pk", "marbles_needed")
    for pk, marbles in listed:
        missing[pk] = max(0, marbles - inventory.marbles)
    for track_id, piece_id, needed in TrackPiece.objects.order_by().values_list("track_id", "piece_id", "quantity"):
        missing[track_id] += max(0, needed - inventory.pieces.get(piece_id, 0))
    return dict(missing)


def buildable_count(inventory: Inventory) -> int:
    return sum(1 for value in missing_by_track(inventory).values() if value == 0)


def tracks_using_all(pieces):
    """Ids of the tracks that use every one of these pieces, in any quantity."""
    return (
        TrackPiece.objects.filter(piece__in=pieces, quantity__gt=0)
        .order_by()
        .values("track")
        .annotate(found=Count("piece"))
        .filter(found=len(pieces))
        .values("track")
    )


def collection_cost(user) -> list[str]:
    """Total cost per currency. The sheet mixes dollars and euros, which can't be added up."""
    totals = defaultdict(int)
    owned = OwnedSet.objects.filter(user=user, quantity__gt=0, gravi_set__cost__gt=0).select_related("gravi_set")
    for item in owned:
        totals[item.gravi_set.get_currency_display()] += item.quantity * item.gravi_set.cost
    return [f"{symbol}{value:.0f}" for symbol, value in sorted(totals.items())]


def collection_summary(user) -> dict:
    inventory = get_inventory(user)
    sets = OwnedSet.objects.filter(user=user).aggregate(total=Sum("quantity"))["total"] or 0
    return {
        "sets": sets,
        "pieces": inventory.total,
        "buildable": buildable_count(inventory),
        "cost": " + ".join(collection_cost(user)) or "–",
    }
