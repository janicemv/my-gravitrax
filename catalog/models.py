import re
from urllib.parse import parse_qs, urlsplit

from django.conf import settings
from django.core.validators import MaxValueValidator
from django.db import models
from django.urls import reverse
from django.utils.translation import gettext as _

MAX_SETS_OWNED = 99
COVER_WIDTH = 800


def youtube_id(url):
    """Video id of a YouTube link, or "" for any other address."""
    parts = urlsplit(url)
    host = (parts.hostname or "").removeprefix("www.").removeprefix("m.")
    path = parts.path.strip("/").split("/")
    if host == "youtu.be":
        video = path[0]
    elif host == "youtube.com" and path[0] in ("shorts", "embed", "live"):
        video = path[1] if len(path) > 1 else ""
    elif host == "youtube.com" and path[0] == "watch":
        video = parse_qs(parts.query).get("v", [""])[0]
    else:
        return ""
    return video if re.fullmatch(r"[\w-]{11}", video, re.ASCII) else ""


def photo_cover(url):
    """Address of a cover-sized copy of a Google photo, or "" for any other address.

    Google resizes a photo by the width written after "=" in its address.
    """
    parts = urlsplit(url)
    if parts.scheme != "https" or parts.netloc != "lh3.googleusercontent.com":
        return ""
    return re.sub(r"=w\d+", f"=w{COVER_WIDTH}", url)


class Line(models.TextChoices):
    CORE = "core", "Core"
    PRO = "pro", "PRO"
    POWER = "power", "POWER"
    SKYTRAX = "skytrax", "Skytrax"


class PieceCategory(models.Model):
    slug = models.SlugField(unique=True)
    name = models.CharField("name", max_length=80)
    position = models.PositiveSmallIntegerField("position", default=0)

    class Meta:
        ordering = ["position"]
        verbose_name = "piece category"
        verbose_name_plural = "piece categories"

    def __str__(self):
        return self.name


class Piece(models.Model):
    slug = models.SlugField(max_length=120, unique=True)
    name = models.CharField("name", max_length=80)
    category = models.ForeignKey(PieceCategory, on_delete=models.CASCADE, related_name="pieces")
    position = models.PositiveSmallIntegerField("position", default=0)
    has_image = models.BooleanField("has image", default=False)
    # Tracks ask for marbles of any color, so all colors are counted together.
    is_marble = models.BooleanField("is a marble", default=False)

    class Meta:
        ordering = ["position"]
        verbose_name = "piece"

    def __str__(self):
        return self.name

    @property
    def image_path(self):
        return f"catalog/pieces/{self.slug}.webp" if self.has_image else ""


class SetCategory(models.Model):
    slug = models.SlugField(unique=True)
    name = models.CharField("name", max_length=80)
    position = models.PositiveSmallIntegerField("position", default=0)

    class Meta:
        ordering = ["position"]
        verbose_name = "set category"
        verbose_name_plural = "set categories"

    def __str__(self):
        return self.name


class GraviSet(models.Model):
    class Currency(models.TextChoices):
        USD = "USD", "$"
        EUR = "EUR", "€"

    slug = models.SlugField(max_length=120, unique=True)
    name = models.CharField("name", max_length=120)
    category = models.ForeignKey(SetCategory, on_delete=models.CASCADE, related_name="sets")
    line = models.CharField("line", max_length=10, choices=Line, default=Line.CORE)
    discontinued = models.BooleanField("discontinued", default=False)
    cost = models.DecimalField("cost", max_digits=8, decimal_places=2, null=True, blank=True)
    currency = models.CharField("currency", max_length=3, choices=Currency, default=Currency.USD)
    video_url = models.URLField("unboxing video", blank=True)
    position = models.PositiveSmallIntegerField("position", default=0)
    pieces = models.ManyToManyField(Piece, through="SetPiece", related_name="sets")
    # The set's most distinctive piece, shown as its picture.
    cover = models.ForeignKey(Piece, on_delete=models.SET_NULL, null=True, blank=True, related_name="+", verbose_name="cover")

    class Meta:
        ordering = ["position"]
        verbose_name = "set"

    def __str__(self):
        return self.name

    def get_absolute_url(self):
        return reverse("catalog:set_detail", args=[self.slug])

    @property
    def cost_label(self):
        return f"{self.get_currency_display()}{self.cost:.0f}" if self.cost else ""


class SetPiece(models.Model):
    gravi_set = models.ForeignKey(GraviSet, on_delete=models.CASCADE, related_name="contents")
    piece = models.ForeignKey(Piece, on_delete=models.CASCADE, related_name="in_sets")
    quantity = models.PositiveSmallIntegerField("quantity")

    class Meta:
        ordering = ["piece__position"]
        constraints = [models.UniqueConstraint(fields=["gravi_set", "piece"], name="unique_set_piece")]
        verbose_name = "set contents"
        verbose_name_plural = "set contents"

    def __str__(self):
        return f"{self.quantity} × {self.piece}"


class Track(models.Model):
    source_row = models.PositiveIntegerField("spreadsheet row", unique=True)
    title = models.CharField("title", max_length=200, blank=True)
    contributor = models.CharField("contributor", max_length=200, blank=True)
    app_code = models.CharField("app code", max_length=40, blank=True)
    video_url = models.URLField("video", max_length=500, blank=True)
    launch_url = models.URLField("open in app", max_length=500, blank=True)
    image_url = models.URLField("photo", max_length=500, blank=True)
    notes = models.TextField("notes", blank=True)
    notes_url = models.URLField("notes link", max_length=500, blank=True)
    marbles_needed = models.PositiveSmallIntegerField("marbles (any color)", default=0)
    total_pieces = models.PositiveIntegerField("total pieces", default=0)
    uses_pro = models.BooleanField("uses PRO", default=False)
    uses_power = models.BooleanField("uses POWER", default=False)
    uses_skytrax = models.BooleanField("uses Skytrax", default=False)
    pieces = models.ManyToManyField(Piece, through="TrackPiece", related_name="tracks")

    class Meta:
        ordering = ["source_row"]
        verbose_name = "track"

    def __str__(self):
        return self.display_title

    def get_absolute_url(self):
        return reverse("catalog:track_detail", args=[self.pk])

    @property
    def display_title(self):
        return self.title or _("Untitled (%(code)s)") % {"code": self.app_code or self.source_row}

    @property
    def youtube_id(self):
        return youtube_id(self.video_url)

    @property
    def cover_url(self):
        """The track's own photo or, without one, the picture of its YouTube video."""
        return photo_cover(self.image_url) or self.video_cover_url

    @property
    def video_cover_url(self):
        return f"https://i.ytimg.com/vi/{self.youtube_id}/hqdefault.jpg" if self.youtube_id else ""


class TrackPiece(models.Model):
    track = models.ForeignKey(Track, on_delete=models.CASCADE, related_name="requirements")
    piece = models.ForeignKey(Piece, on_delete=models.CASCADE, related_name="in_tracks")
    quantity = models.PositiveSmallIntegerField("quantity")

    class Meta:
        ordering = ["piece__position"]
        constraints = [models.UniqueConstraint(fields=["track", "piece"], name="unique_track_piece")]
        verbose_name = "required piece"
        verbose_name_plural = "required pieces"

    def __str__(self):
        return f"{self.quantity} × {self.piece}"


class OwnedSet(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="owned_sets")
    gravi_set = models.ForeignKey(GraviSet, on_delete=models.CASCADE, related_name="ownerships")
    quantity = models.PositiveSmallIntegerField("quantity", validators=[MaxValueValidator(MAX_SETS_OWNED)])

    class Meta:
        constraints = [models.UniqueConstraint(fields=["user", "gravi_set"], name="unique_owned_set")]
        verbose_name = "owned set"
        verbose_name_plural = "owned sets"

    def __str__(self):
        return f"{self.quantity} × {self.gravi_set}"


class FavoriteTrack(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="favorite_tracks")
    track = models.ForeignKey(Track, on_delete=models.CASCADE, related_name="favorites")

    class Meta:
        constraints = [models.UniqueConstraint(fields=["user", "track"], name="unique_favorite_track")]

    def __str__(self):
        return f"{self.user} ♥ {self.track}"


class GuestActivity(models.Model):
    """One thing done with the shared guest account. Written by GuestLogMiddleware."""

    class Action(models.TextChoices):
        SIGN_IN = "sign_in", "Signed in"
        PAGE = "page", "Opened a page"
        CHANGE = "change", "Changed something"
        SIGN_OUT = "sign_out", "Signed out"

    created_at = models.DateTimeField("when", auto_now_add=True, db_index=True)
    visit = models.CharField("visit", max_length=8)
    action = models.CharField("action", max_length=10, choices=Action)
    path = models.CharField("page", max_length=200)
    detail = models.CharField("detail", max_length=100, blank=True)

    class Meta:
        ordering = ["-created_at", "-pk"]
        verbose_name = "guest activity"
        verbose_name_plural = "guest activity"

    def __str__(self):
        return f"{self.visit}: {self.get_action_display()} {self.path}"


class PageView(models.Model):
    """How many times a page was opened on one day. Written by PageViewMiddleware."""

    day = models.DateField("day")
    path = models.CharField("page", max_length=200)
    views = models.PositiveIntegerField("views", default=0)

    class Meta:
        ordering = ["-day", "-views", "path"]
        constraints = [models.UniqueConstraint(fields=["day", "path"], name="unique_page_view_day")]
        # Popular tracks looks views up by page.
        indexes = [models.Index(fields=["path"], name="page_view_path")]
        verbose_name = "page views"
        verbose_name_plural = "page views"

    def __str__(self):
        return f"{self.day} {self.path}: {self.views}"


class TrackOpen(models.Model):
    """How many times a track was opened in the GraviTrax app on one day."""

    day = models.DateField("day")
    track = models.ForeignKey(Track, on_delete=models.CASCADE, related_name="opens")
    times = models.PositiveIntegerField("times", default=0)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["track", "day"], name="unique_track_open_day")]

    def __str__(self):
        return f"{self.day} {self.track}: {self.times}"


class PopularTrack(Track):
    """The tracks again, for the admin page that ranks them."""

    class Meta:
        proxy = True
        verbose_name = "popular track"


class EmptySearch(models.Model):
    """A text that was searched for and not found. Written by log_empty_search."""

    class Place(models.TextChoices):
        TRACKS = "tracks", "Tracks"
        SETS = "sets", "Sets"
        PIECES = "pieces", "Pieces"

    place = models.CharField("searched in", max_length=10, choices=Place)
    text = models.CharField("text", max_length=80)
    times = models.PositiveIntegerField("times", default=1)
    last_searched = models.DateTimeField("last searched", db_index=True)

    class Meta:
        ordering = ["-times", "-last_searched"]
        constraints = [models.UniqueConstraint(fields=["place", "text"], name="unique_empty_search")]
        verbose_name = "search without results"
        verbose_name_plural = "searches without results"

    def __str__(self):
        return f"{self.text} ({self.get_place_display()})"


class SiteError(models.Model):
    """An error that broke a page. The same error in the same place is one row. Written by log_error."""

    error = models.CharField("error", max_length=100)
    place = models.CharField("line of code", max_length=200)
    times = models.PositiveIntegerField("times", default=1)
    first_seen = models.DateTimeField("first seen", auto_now_add=True)
    last_seen = models.DateTimeField("last seen", db_index=True)
    # These describe the last time it happened.
    page = models.CharField("page", max_length=200, blank=True)
    message = models.CharField("message", max_length=200, blank=True)
    traceback = models.TextField("traceback", blank=True)

    class Meta:
        ordering = ["-last_seen"]
        constraints = [models.UniqueConstraint(fields=["error", "place"], name="unique_site_error")]
        verbose_name = "site error"

    def __str__(self):
        return f"{self.error} in {self.place}"
