"""Saves parsed GraviSheet data. Safe to run again: collections are kept."""

from collections import Counter
from urllib.parse import urlsplit

from django.db import transaction
from django.db.models import F

from .models import GraviSet, OwnedSet, Piece, PieceCategory, SetCategory, SetPiece, Track, TrackPiece


def safe_url(url):
    """Only web links get stored, since they end up in href attributes."""
    parts = urlsplit(url)
    return url if parts.scheme in ("http", "https") and "." in parts.netloc else ""


def upsert(model, key, items):
    """Create or update by ``key``, then return the saved objects by that key."""
    result = {}
    for position, item in enumerate(items):
        fields = {k: v for k, v in item.items() if k != key}
        if any(f.name == "position" for f in model._meta.fields):
            fields["position"] = position
        result[item[key]], _ = model.objects.update_or_create(**{key: item[key]}, defaults=fields)
    return result


def pick_covers(sets):
    """For each set, the piece found in the fewest sets (the latest in the sheet on a tie)."""
    seen_in = Counter(slug for s in sets for slug in s["contents"])
    return {s["slug"]: min(reversed(s["contents"]), key=seen_in.__getitem__) if s["contents"] else None for s in sets}


def follow_moved_tracks(items):
    """Give saved tracks the row they have now, so favorites follow the track and not the row.

    Tracks are recognized by app code. The ones that left the sheet stay out of the way,
    on rows past its end, until they are deleted.
    """
    rows = {item["app_code"]: item["source_row"] for item in items if item["app_code"]}
    saved = dict(Track.objects.values_list("source_row", "app_code"))
    if all(rows.get(code) == row for row, code in saved.items() if code):
        return
    past_the_end = max([*saved, *rows.values()]) + 1
    Track.objects.update(source_row=F("source_row") + past_the_end)
    for row, code in saved.items():
        if code in rows:
            Track.objects.filter(source_row=row + past_the_end).update(source_row=rows.pop(code))


@transaction.atomic
def load(data):
    piece_categories = upsert(PieceCategory, "slug", data["piece_categories"])
    pieces = upsert(Piece, "slug", [p | {"category": piece_categories[p["category"]]} for p in data["pieces"]])
    set_categories = upsert(SetCategory, "slug", data["set_categories"])

    covers = pick_covers(data["sets"])
    sets = upsert(
        GraviSet,
        "slug",
        [
            {k: v for k, v in s.items() if k != "contents"}
            | {"category": set_categories[s["category"]], "cover": pieces.get(covers[s["slug"]]), "video_url": safe_url(s["video_url"])}
            for s in data["sets"]
        ],
    )
    SetPiece.objects.filter(gravi_set__in=sets.values()).delete()
    SetPiece.objects.bulk_create(
        SetPiece(gravi_set=sets[s["slug"]], piece=pieces[slug], quantity=count)
        for s in data["sets"]
        for slug, count in s["contents"].items()
    )

    follow_moved_tracks(data["tracks"])
    tracks = upsert(
        Track,
        "source_row",
        [
            {k: v for k, v in t.items() if k not in ("contents", "marbles")}
            | {
                **{name: safe_url(t[name]) for name in ("video_url", "launch_url", "image_url", "notes_url")},
                "marbles_needed": t["marbles"],
                "total_pieces": t["marbles"] + sum(t["contents"].values()),
            }
            for t in data["tracks"]
        ],
    )
    Track.objects.exclude(source_row__in=tracks).delete()
    TrackPiece.objects.all().delete()
    TrackPiece.objects.bulk_create(
        (
            TrackPiece(track=tracks[t["source_row"]], piece=pieces[slug], quantity=count)
            for t in data["tracks"]
            for slug, count in t["contents"].items()
        ),
        batch_size=1000,
    )
    return {"sets": len(sets), "pieces": len(pieces), "tracks": len(tracks)}


@transaction.atomic
def load_owned(user, owned):
    sets = GraviSet.objects.in_bulk(owned, field_name="slug")
    for slug, count in owned.items():
        OwnedSet.objects.update_or_create(user=user, gravi_set=sets[slug], defaults={"quantity": count})
    return len(owned)
