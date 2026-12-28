import re
from urllib.parse import parse_qs, urlsplit

from django.conf import settings
from django.core.validators import MaxValueValidator
from django.db import models
from django.urls import reverse
from django.utils.translation import gettext as _

MAX_SETS_OWNED = 99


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


class Line(models.TextChoices):
    CORE = "core", "Core"
    PRO = "pro", "PRO"
    POWER = "power", "POWER"
    SKYTRAX = "skytrax", "Skytrax"


class PieceCategory(models.Model):
    slug = models.SlugField(unique=True)
    name = models.CharField("nome", max_length=80)
    position = models.PositiveSmallIntegerField("posição", default=0)

    class Meta:
        ordering = ["position"]
        verbose_name = "categoria de peça"
        verbose_name_plural = "categorias de peças"

    def __str__(self):
        return self.name


class Piece(models.Model):
    slug = models.SlugField(max_length=120, unique=True)
    name = models.CharField("nome", max_length=80)
    category = models.ForeignKey(PieceCategory, on_delete=models.CASCADE, related_name="pieces")
    position = models.PositiveSmallIntegerField("posição", default=0)
    has_image = models.BooleanField("tem imagem", default=False)
    # Tracks ask for marbles of any color, so all colors are counted together.
    is_marble = models.BooleanField("é bolinha", default=False)

    class Meta:
        ordering = ["position"]
        verbose_name = "peça"

    def __str__(self):
        return self.name

    @property
    def image_path(self):
        return f"catalog/pieces/{self.slug}.webp" if self.has_image else ""


class SetCategory(models.Model):
    slug = models.SlugField(unique=True)
    name = models.CharField("nome", max_length=80)
    position = models.PositiveSmallIntegerField("posição", default=0)

    class Meta:
        ordering = ["position"]
        verbose_name = "categoria de set"
        verbose_name_plural = "categorias de sets"

    def __str__(self):
        return self.name


class GraviSet(models.Model):
    class Currency(models.TextChoices):
        USD = "USD", "$"
        EUR = "EUR", "€"

    slug = models.SlugField(max_length=120, unique=True)
    name = models.CharField("nome", max_length=120)
    category = models.ForeignKey(SetCategory, on_delete=models.CASCADE, related_name="sets")
    line = models.CharField("linha", max_length=10, choices=Line, default=Line.CORE)
    discontinued = models.BooleanField("fora de linha", default=False)
    cost = models.DecimalField("preço", max_digits=8, decimal_places=2, null=True, blank=True)
    currency = models.CharField("moeda", max_length=3, choices=Currency, default=Currency.USD)
    video_url = models.URLField("vídeo de unboxing", blank=True)
    position = models.PositiveSmallIntegerField("posição", default=0)
    pieces = models.ManyToManyField(Piece, through="SetPiece", related_name="sets")
    # The set's most distinctive piece, shown as its picture.
    cover = models.ForeignKey(Piece, on_delete=models.SET_NULL, null=True, blank=True, related_name="+", verbose_name="capa")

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
    quantity = models.PositiveSmallIntegerField("quantidade")

    class Meta:
        ordering = ["piece__position"]
        constraints = [models.UniqueConstraint(fields=["gravi_set", "piece"], name="unique_set_piece")]
        verbose_name = "conteúdo do set"
        verbose_name_plural = "conteúdo do set"

    def __str__(self):
        return f"{self.quantity} × {self.piece}"


class Track(models.Model):
    source_row = models.PositiveIntegerField("linha na planilha", unique=True)
    title = models.CharField("título", max_length=200, blank=True)
    contributor = models.CharField("autor", max_length=200, blank=True)
    app_code = models.CharField("código do app", max_length=40, blank=True)
    video_url = models.URLField("vídeo", max_length=500, blank=True)
    launch_url = models.URLField("abrir no app", max_length=500, blank=True)
    image_url = models.URLField("foto", max_length=500, blank=True)
    notes = models.TextField("notas", blank=True)
    notes_url = models.URLField("link das notas", max_length=500, blank=True)
    marbles_needed = models.PositiveSmallIntegerField("bolinhas (qualquer cor)", default=0)
    total_pieces = models.PositiveIntegerField("total de peças", default=0)
    uses_pro = models.BooleanField("usa PRO", default=False)
    uses_power = models.BooleanField("usa POWER", default=False)
    uses_skytrax = models.BooleanField("usa Skytrax", default=False)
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
        return self.title or _("Sem título (%(code)s)") % {"code": self.app_code or self.source_row}

    @property
    def youtube_id(self):
        return youtube_id(self.video_url)


class TrackPiece(models.Model):
    track = models.ForeignKey(Track, on_delete=models.CASCADE, related_name="requirements")
    piece = models.ForeignKey(Piece, on_delete=models.CASCADE, related_name="in_tracks")
    quantity = models.PositiveSmallIntegerField("quantidade")

    class Meta:
        ordering = ["piece__position"]
        constraints = [models.UniqueConstraint(fields=["track", "piece"], name="unique_track_piece")]
        verbose_name = "peça necessária"
        verbose_name_plural = "peças necessárias"

    def __str__(self):
        return f"{self.quantity} × {self.piece}"


class OwnedSet(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="owned_sets")
    gravi_set = models.ForeignKey(GraviSet, on_delete=models.CASCADE, related_name="ownerships")
    quantity = models.PositiveSmallIntegerField("quantidade", validators=[MaxValueValidator(MAX_SETS_OWNED)])

    class Meta:
        constraints = [models.UniqueConstraint(fields=["user", "gravi_set"], name="unique_owned_set")]
        verbose_name = "set da coleção"
        verbose_name_plural = "sets da coleção"

    def __str__(self):
        return f"{self.quantity} × {self.gravi_set}"
