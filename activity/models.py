"""What the app records about its own use, for the admin.

These models started in the catalog app. They keep its table names, so what was
already recorded stayed in place.
"""

from django.db import models

from catalog.models import Track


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
        db_table = "catalog_guestactivity"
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
        db_table = "catalog_pageview"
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
        db_table = "catalog_trackopen"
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
        db_table = "catalog_emptysearch"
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
        db_table = "catalog_siteerror"
        ordering = ["-last_seen"]
        constraints = [models.UniqueConstraint(fields=["error", "place"], name="unique_site_error")]
        verbose_name = "site error"

    def __str__(self):
        return f"{self.error} in {self.place}"
