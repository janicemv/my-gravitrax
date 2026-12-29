import gettext
import re
from datetime import timedelta
from pathlib import Path
from unittest.mock import patch

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core import mail
from django.core.cache import cache
from django.core.management import call_command
from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.test import Client, SimpleTestCase, TestCase, TransactionTestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from openpyxl import Workbook

from .gravisheet import parse_tracks
from .loader import load
from .models import (
    EmptySearch,
    FavoriteTrack,
    GraviSet,
    GuestActivity,
    OwnedSet,
    PageView,
    SiteError,
    Track,
    TrackOpen,
    youtube_id,
)
from .services import get_inventory, missing_by_track

PLAIN_STATIC = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
}


def piece(slug, category="tiles", **extra):
    return {"slug": slug, "name": slug.title(), "category": category, "is_marble": False, "has_image": False} | extra


def track(row, contents, marbles=0, **extra):
    return {
        "source_row": row,
        "title": f"Track {row}",
        "contributor": "Ana",
        "app_code": f"CODE{row}",
        "video_url": "https://youtu.be/abc",
        "launch_url": "",
        "image_url": "",
        "notes": "",
        "notes_url": "",
        "marbles": marbles,
        "uses_pro": False,
        "uses_power": False,
        "uses_skytrax": False,
        "contents": contents,
    } | extra


def gravi_set(slug, contents):
    return {
        "slug": slug,
        "name": slug.title(),
        "category": "starter",
        "line": "core",
        "discontinued": False,
        "cost": "50",
        "currency": "USD",
        "video_url": "",
        "contents": contents,
    }


DATA = {
    "piece_categories": [{"slug": "tiles", "name": "Tiles"}, {"slug": "marbles", "name": "Marbles"}],
    "pieces": [piece("curve"), piece("lift"), piece("red", "marbles", is_marble=True), piece("blue", "marbles", is_marble=True)],
    "set_categories": [{"slug": "starter", "name": "Starter"}],
    "sets": [gravi_set("base", {"curve": 4, "red": 1, "blue": 1}), gravi_set("extra", {"lift": 1})],
    "tracks": [
        track(6, {"curve": 4}, marbles=2),
        track(7, {"curve": 5}),
        track(8, {"curve": 1, "lift": 1}),
        track(9, {}, marbles=3),
        track(10, {}, video_url="javascript:alert(1)"),
    ],
}


@override_settings(DEBUG=True, SECURE_SSL_REDIRECT=False, STORAGES=PLAIN_STATIC)
class CatalogTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        load(DATA)
        cls.user = get_user_model().objects.create_user("ana", "ana@example.com", "x")
        cls.other = get_user_model().objects.create_user("bia", "bia@example.com", "x")

    def setUp(self):
        self.client.force_login(self.user)

    def own(self, slug, quantity):
        return self.client.post(
            reverse("catalog:set_quantity", args=[slug]), {"quantity": quantity}, headers={"accept": "application/json"}
        )

    def buildable_rows(self):
        page = self.client.get("/", {"buildable": 1}).context["page"]
        return [t.source_row for t in page]

    def test_pages_need_login(self):
        for url in ["/", "/sets/", "/sets/base/", "/collection/", "/collection/pieces/", f"/tracks/{Track.objects.first().pk}/"]:
            self.assertRedirects(Client().get(url), f"/account/login/?next={url}", fetch_redirect_response=False)
        response = Client().post("/sets/base/quantity/", {"quantity": 1})
        self.assertEqual(response.status_code, 302)
        self.assertFalse(OwnedSet.objects.exists())

    def test_every_page_opens(self):
        self.own("base", 1)
        urls = [
            "/",
            "/?sort=missing",
            "/?line=pro&page=abc",
            "/?line=bogus",
            "/sets/",
            "/sets/base/",
            "/collection/?owned=1",
            "/collection/pieces/",
        ]
        for url in urls + [t.get_absolute_url() for t in Track.objects.all()]:
            self.assertEqual(self.client.get(url).status_code, 200, url)

    def test_filter_shows_only_tracks_that_fit_owned_sets(self):
        self.assertEqual(self.buildable_rows(), [])
        self.own("base", 1)
        self.assertEqual(self.buildable_rows(), [6])
        self.own("base", 2)
        self.assertEqual(self.buildable_rows(), [6, 7, 9])
        self.own("extra", 1)
        self.assertEqual(self.buildable_rows(), [6, 7, 8, 9])

    def test_marbles_of_any_color_are_counted_together(self):
        self.own("base", 1)
        self.assertEqual(get_inventory(self.user).marbles, 2)

    def test_track_without_piece_list_is_never_buildable(self):
        unknown = Track.objects.get(source_row=10)
        self.assertNotIn(unknown.pk, missing_by_track(get_inventory(self.user)))

    def test_collections_are_private(self):
        self.own("base", 3)
        self.client.force_login(self.other)
        self.assertEqual(self.client.get("/collection/").context["summary"]["sets"], 0)

    def test_quantity_limits(self):
        for bad in ["-1", "100", "abc", ""]:
            self.assertEqual(self.own("base", bad).status_code, 400, bad)
        self.own("base", 1)
        self.own("base", 0)
        self.assertFalse(OwnedSet.objects.exists())

    def test_quantity_needs_csrf_token(self):
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.user)
        self.assertEqual(client.post("/sets/base/quantity/", {"quantity": 1}).status_code, 403)

    def test_reload_keeps_collections(self):
        self.own("base", 2)
        load(DATA)
        self.assertEqual(OwnedSet.objects.get(user=self.user).quantity, 2)

    def test_unsafe_links_are_dropped(self):
        self.assertEqual(Track.objects.get(source_row=10).video_url, "")

    def test_code_and_video_are_shown_and_escaped(self):
        Track.objects.filter(source_row=6).update(title="<script>x</script>")
        html = self.client.get("/").content.decode()
        self.assertIn('data-copy="CODE6"', html)
        self.assertIn('href="https://youtu.be/abc"', html)
        self.assertNotIn("<script>x", html)

    def test_youtube_plays_in_the_page_and_other_videos_stay_links(self):
        Track.objects.filter(source_row=6).update(video_url="https://youtu.be/kdGwGR0M04Y?si=x")
        Track.objects.filter(source_row=7).update(video_url="https://www.facebook.com/1/videos/2/")
        for url in ["/", Track.objects.get(source_row=6).get_absolute_url()]:
            page = self.client.get(url)
            self.assertContains(page, 'data-youtube="kdGwGR0M04Y"', count=1)
            # The cover and the "Video" button, which opens YouTube in another tab.
            self.assertContains(page, 'href="https://youtu.be/kdGwGR0M04Y?si=x" target="_blank"', count=2)
        other = self.client.get(Track.objects.get(source_row=7).get_absolute_url())
        self.assertNotContains(other, "data-youtube")
        self.assertContains(other, 'href="https://www.facebook.com/1/videos/2/"')

    def test_photo_is_the_cover_and_videos_still_play(self):
        photo = "https://lh3.googleusercontent.com/pw/abc=w2400"
        Track.objects.filter(source_row=6).update(image_url=photo, video_url="https://youtu.be/kdGwGR0M04Y")
        Track.objects.filter(source_row=7).update(image_url=photo, video_url="")
        Track.objects.filter(source_row=8).update(image_url="https://elsewhere.test/x.jpg", video_url="")
        for row, playable in [(6, 1), (7, 0)]:
            page = self.client.get(Track.objects.get(source_row=row).get_absolute_url())
            self.assertContains(page, 'src="https://lh3.googleusercontent.com/pw/abc=w800"', count=1)
            self.assertContains(page, "data-youtube=", count=playable)
        self.assertEqual(Track.objects.get(source_row=8).cover_url, "")
        self.assertContains(self.client.get("/"), 'class="cover blank"')
        self.assertIn("https://lh3.googleusercontent.com", self.client.get("/").headers["Content-Security-Policy"])

    def test_list_opens_tracks_in_the_app(self):
        Track.objects.filter(source_row=6).update(launch_url="https://gravitrax.link/abc")
        self.assertContains(self.client.get("/"), 'href="https://gravitrax.link/abc"', count=1)

    def favorite(self, row, value="1"):
        url = reverse("catalog:set_favorite", args=[Track.objects.get(source_row=row).pk])
        return self.client.post(url, {"favorite": value}, headers={"accept": "application/json"})

    def favorite_rows(self):
        return [t.source_row for t in self.client.get("/?favorites=1").context["page"]]

    def test_favorites_are_saved_per_account(self):
        self.favorite(7)
        self.favorite(7)
        self.favorite(9)
        self.assertEqual(self.favorite_rows(), [7, 9])
        self.assertContains(self.client.get("/"), 'aria-pressed="true"', count=2)
        self.assertContains(self.client.get(Track.objects.get(source_row=7).get_absolute_url()), 'aria-pressed="true"', count=1)
        self.favorite(7, "0")
        self.assertEqual(self.favorite_rows(), [9])
        self.client.force_login(self.other)
        self.assertEqual(self.favorite_rows(), [])

    def test_favorites_combine_with_the_other_filters(self):
        self.own("base", 1)
        self.favorite(6)
        self.favorite(7)
        page = self.client.get("/?favorites=1&buildable=1").context["page"]
        self.assertEqual([t.source_row for t in page], [6])

    def piece_rows(self, *slugs, **filters):
        return [t.source_row for t in self.client.get("/", {"pieces": slugs, **filters}).context["page"]]

    def test_piece_filter_shows_tracks_that_use_every_piece(self):
        self.assertEqual(self.piece_rows("curve"), [6, 7, 8])
        self.assertEqual(self.piece_rows("curve", "lift"), [8])
        self.assertEqual(self.piece_rows("lift", "lift"), [8])
        self.assertContains(self.client.get("/?pieces=lift"), 'value="lift" autocomplete="off" checked')

    def test_piece_filter_combines_with_the_other_filters(self):
        self.own("base", 1)
        self.assertEqual(self.piece_rows("curve", buildable=1), [6])
        self.assertEqual(self.piece_rows("curve", sort="small"), [8, 7, 6])
        self.favorite(7)
        self.assertEqual(self.piece_rows("curve", favorites=1), [7])
        response = self.client.get("/?pieces=lift&favorites=1")
        self.assertContains(response, 'href="?favorites=1"')

    def test_piece_filter_ignores_pieces_no_track_can_be_found_by(self):
        everything = self.piece_rows()
        self.assertEqual(self.piece_rows("red", "bogus", "\x00"), everything)
        self.assertEqual(self.piece_rows("bogus", "lift"), [8])
        self.assertNotContains(self.client.get("/"), 'name="pieces" value="red"')

    def test_favorite_needs_login_token_and_a_valid_value(self):
        self.assertEqual(self.favorite(6, "x").status_code, 400)
        url = reverse("catalog:set_favorite", args=[Track.objects.get(source_row=6).pk])
        self.assertEqual(self.client.get(url).status_code, 405)
        self.assertIn("/account/login/", Client().post(url, {"favorite": "1"}).url)
        strict = Client(enforce_csrf_checks=True)
        strict.force_login(self.user)
        self.assertEqual(strict.post(url, {"favorite": "1"}).status_code, 403)
        self.assertFalse(FavoriteTrack.objects.exists())

    def test_favorites_follow_tracks_that_move_in_the_sheet(self):
        self.favorite(6)
        self.favorite(8)
        # A new track on row 6 pushes the first two down, and CODE8 is gone.
        moved = [track(6, {}, app_code="NEW"), track(7, {}, app_code="CODE6"), track(8, {}, app_code="CODE7")]
        load(DATA | {"tracks": moved})
        self.assertEqual(self.favorite_rows(), [7])
        self.assertEqual(list(Track.objects.values_list("source_row", "app_code")), [(6, "NEW"), (7, "CODE6"), (8, "CODE7")])

    def test_every_page_credits_gravisheet(self):
        for client, url in [(self.client, "/"), (self.client, "/sets/"), (Client(), "/account/login/")]:
            page = client.get(url)
            self.assertContains(page, 'href="https://www.marbletrax.com/"', count=1)
            self.assertContains(page, 'href="https://www.patreon.com/cw/MaskedMarble"', count=1)

    def test_health_check_is_public(self):
        self.assertContains(Client().get("/health/"), "ok")

    def test_security_headers(self):
        headers = self.client.get("/").headers
        self.assertIn("default-src 'self'", headers["Content-Security-Policy"])
        self.assertEqual(headers["X-Frame-Options"], "DENY")

    def test_set_without_contents_still_listed(self):
        GraviSet.objects.create(slug="empty", name="Empty box", category_id=GraviSet.objects.first().category_id)
        self.assertContains(self.client.get("/sets/"), "Empty box")


@override_settings(DEBUG=True, SECURE_SSL_REDIRECT=False, STORAGES=PLAIN_STATIC, GUEST_USERNAME="guest")
class GuestAccountTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        load(DATA)
        cls.guest = get_user_model().objects.create_user("guest", "guest@example.com", "public-password")
        cls.user = get_user_model().objects.create_user("ana", "ana@example.com", "x")

    def setUp(self):
        cache.clear()
        self.addCleanup(cache.clear)

    def test_guest_signs_in_uses_the_app_and_signs_out(self):
        self.client.post("/account/login/", {"login": "guest", "password": "public-password"})
        self.assertEqual(self.client.get("/").status_code, 200)
        self.client.post("/sets/base/quantity/", {"quantity": 2})
        self.assertEqual(OwnedSet.objects.get(user=self.guest).quantity, 2)
        self.assertEqual(self.client.get("/account/logout/").status_code, 200)
        self.client.post("/account/logout/")
        self.assertEqual(self.client.get("/").status_code, 302)

    def test_guest_cannot_change_how_the_account_signs_in(self):
        self.client.force_login(self.guest)
        for name in [
            "account_email",
            "account_change_password",
            "account_set_password",
            "account_reset_password",
            "account_reauthenticate",
            "mfa_index",
            "mfa_activate_totp",
            "mfa_generate_recovery_codes",
        ]:
            self.assertContains(self.client.get(reverse(name)), "Guest account", status_code=403)
            self.assertEqual(self.client.post(reverse(name)).status_code, 403, name)
        self.client.post("/account/email/", {"action_add": "", "email": "new@example.com"})
        self.assertFalse(self.guest.emailaddress_set.filter(email="new@example.com").exists())
        new = {"oldpassword": "public-password", "password1": "another-long-one", "password2": "another-long-one"}
        self.client.post("/account/password/change/", new)
        self.guest.refresh_from_db()
        self.assertTrue(self.guest.check_password("public-password"))

    def test_reset_link_cannot_change_the_guest_password(self):
        self.client.post("/account/password/reset/", {"email": "guest@example.com"})
        link = re.search(r"/account/password/reset/key/\S+", mail.outbox[0].body)[0]
        form = self.client.get(link, follow=True)
        response = self.client.post(form.request["PATH_INFO"], {"password1": "another-long-one", "password2": "another-long-one"})
        self.assertEqual(response.status_code, 403)
        self.guest.refresh_from_db()
        self.assertTrue(self.guest.check_password("public-password"))

    def test_other_accounts_keep_their_pages(self):
        self.client.force_login(self.user)
        for url in ["/account/email/", "/account/password/change/", "/account/2fa/"]:
            self.assertContains(self.client.get(url), "Two-step verification", msg_prefix=url)

    @override_settings(GUEST_USERNAME="")
    def test_no_guest_when_the_setting_is_empty(self):
        self.client.force_login(self.guest)
        self.assertEqual(self.client.get("/account/email/").status_code, 200)


@override_settings(DEBUG=True, SECURE_SSL_REDIRECT=False, STORAGES=PLAIN_STATIC)
class LanguageTests(TestCase):
    TITLES = {"pt-br": "Tracks para montar", "en": "Tracks to build", "nl": "Banen om te bouwen", "fr": "Circuits à construire"}

    @classmethod
    def setUpTestData(cls):
        load(DATA)
        cls.user = get_user_model().objects.create_user("ana", "ana@example.com", "x")

    def test_choosing_a_language_changes_the_pages(self):
        self.client.force_login(self.user)
        for code, title in self.TITLES.items():
            response = self.client.post("/language/", {"language": code, "next": "/"}, follow=True)
            self.assertContains(response, title)
            self.assertContains(response, f'<html lang="{code}">')

    def test_language_can_change_before_login_and_stays_on_this_site(self):
        response = self.client.post("/language/", {"language": "nl", "next": "https://evil.test/"})
        self.assertEqual(response.url, "/")
        self.assertContains(self.client.get("/account/login/"), '<html lang="nl">')

    def test_first_visit_follows_the_browser_and_falls_back_to_english(self):
        for browser, code in [("fr-BE,fr;q=0.9", "fr"), ("nl-BE", "nl"), ("de-DE", "en"), ("pt-PT", "pt-br")]:
            response = Client().get("/account/login/", headers={"accept-language": browser})
            self.assertContains(response, f'<html lang="{code}">')

    def test_every_language_translates_the_same_texts(self):
        texts = {}
        for code in ["pt_BR", "nl", "fr"]:
            path = Path(settings.BASE_DIR, "locale", code, "LC_MESSAGES", "django.mo")
            with path.open("rb") as file:
                texts[code] = {key for key, value in gettext.GNUTranslations(file)._catalog.items() if key and value}
            texts[code] = {key[0] if isinstance(key, tuple) else key for key in texts[code]}
        self.assertEqual(texts["pt_BR"], texts["nl"])
        self.assertEqual(texts["pt_BR"], texts["fr"])


class SetAddressMigrationTests(TransactionTestCase):
    """Quantities saved before the addresses became English must survive the update."""

    def migrate(self, name):
        executor = MigrationExecutor(connection)
        executor.migrate([("catalog", name)])
        return executor.loader.project_state([("catalog", name)]).apps

    def test_quantities_follow_the_renamed_sets(self):
        self.addCleanup(call_command, "migrate", verbosity=0)
        apps = self.migrate("0002_track_photo_and_note_links")
        category = apps.get_model("catalog", "SetCategory").objects.create(slug="extensoes", name="Extensões")
        old = apps.get_model("catalog", "GraviSet").objects.create(slug="extensoes-trax", name="Trax", category=category)
        user = get_user_model().objects.create_user("ana", "ana@example.com", "x")
        apps.get_model("catalog", "OwnedSet").objects.create(user_id=user.pk, gravi_set=old, quantity=3)
        self.migrate("0003_english_set_addresses")
        load(
            DATA
            | {
                "set_categories": [{"slug": "extensions", "name": "Extensions"}],
                "sets": [gravi_set("extensions-trax", {"curve": 1}) | {"category": "extensions"}],
            }
        )
        owned = OwnedSet.objects.get(user=user)
        self.assertEqual((owned.gravi_set.slug, owned.quantity), ("extensions-trax", 3))
        self.assertEqual(GraviSet.objects.count(), 1)


class CacheTests(TestCase):
    def test_busy_cache_keeps_entries_that_have_not_expired(self):
        self.addCleanup(cache.clear)
        for number in range(1000):
            cache.set(f"entry-{number}", number, 300)
        kept = sum(cache.get(f"entry-{number}") == number for number in range(1000))
        self.assertEqual(kept, 1000)


class YoutubeIdTests(SimpleTestCase):
    def test_link_formats(self):
        for url in [
            "https://youtu.be/kdGwGR0M04Y?si=abc",
            "https://www.youtube.com/watch?v=kdGwGR0M04Y&list=x",
            "https://youtube.com/shorts/kdGwGR0M04Y?feature=share",
            "https://m.youtube.com/live/kdGwGR0M04Y",
        ]:
            self.assertEqual(youtube_id(url), "kdGwGR0M04Y", url)
        for url in [
            "",
            "https://youtu.be/",
            "https://youtube.com/shorts",
            "https://youtube.com.evil.test/watch?v=kdGwGR0M04Y",
            "https://youtu.be/kdGwGR0M%22x",
        ]:
            self.assertEqual(youtube_id(url), "", url)


class TrackSheetTests(TestCase):
    def test_reads_names_links_and_pieces(self):
        sheet = Workbook().active
        pieces = [piece(f"p{i}", "platforms") for i in range(6)] + [piece("red", "marbles", is_marble=True), piece("stacker", "height")]
        for col, value in {3: "Liam", 4: "Trigger  Happy", 5: "📽️", 6: "ABC123", 8: "Note", 13: 2, 19: 4, 20: 7}.items():
            sheet.cell(6, col, value)
        sheet.cell(6, 5).hyperlink = "https://youtu.be/xyz"
        sheet.cell(7, 2, "#REF!")
        [result] = parse_tracks(sheet, sheet, pieces, [])
        self.assertEqual((result["title"], result["contributor"], result["app_code"]), ("Trigger Happy", "Liam", "ABC123"))
        self.assertEqual((result["video_url"], result["marbles"]), ("https://youtu.be/xyz", 4))
        self.assertEqual(result["contents"], {"p0": 2, "stacker": 7})


@override_settings(DEBUG=True, SECURE_SSL_REDIRECT=False, STORAGES=PLAIN_STATIC, GUEST_USERNAME="guest")
class GuestLogTests(TestCase):
    PASSWORD = "roll-the-marbles-1"  # noqa: S105

    @classmethod
    def setUpTestData(cls):
        load(DATA)
        users = get_user_model().objects
        cls.guest = users.create_user("guest", "guest@example.com", cls.PASSWORD)
        cls.other = users.create_user("ana", "ana@example.com", cls.PASSWORD)
        cls.admin = users.create_superuser("boss", "boss@example.com", cls.PASSWORD)

    def setUp(self):
        cache.clear()

    def sign_in(self, username, client=None):
        data = {"login": username, "password": self.PASSWORD}
        response = (client or self.client).post(reverse("account_login"), data)
        self.assertEqual(response.status_code, 302)

    def rows(self):
        return list(GuestActivity.objects.order_by("pk").values_list("action", "path", "detail"))

    def test_logs_a_whole_visit(self):
        self.sign_in("guest")
        self.client.get("/sets/", {"q": "private search"})
        self.client.post("/sets/base/quantity/", {"quantity": 2}, headers={"accept": "application/json"})
        self.client.post(reverse("account_logout"))
        self.assertEqual(
            self.rows(),
            [
                ("sign_in", "/account/login/", ""),
                ("page", "/sets/", ""),
                ("change", "/sets/base/quantity/", "quantity: 2"),
                ("sign_out", "/account/logout/", ""),
            ],
        )
        self.assertEqual(GuestActivity.objects.values("visit").distinct().order_by().count(), 1)

    def test_tells_visits_apart(self):
        self.sign_in("guest")
        self.sign_in("guest", Client())
        self.assertEqual(GuestActivity.objects.values("visit").distinct().order_by().count(), 2)

    def test_other_accounts_are_not_logged(self):
        self.client.get(reverse("account_login"))
        self.sign_in("ana")
        self.client.get("/sets/")
        self.client.post("/sets/base/quantity/", {"quantity": 2})
        self.assertEqual(self.rows(), [])

    def test_blocked_account_changes_are_not_logged(self):
        self.sign_in("guest")
        GuestActivity.objects.all().delete()
        data = {"oldpassword": self.PASSWORD, "password1": "another-marble-22", "password2": "another-marble-22"}
        response = self.client.post(reverse("account_change_password"), data)
        self.assertEqual(response.status_code, 403)
        self.assertEqual(self.rows(), [])

    def test_failed_requests_are_not_logged(self):
        self.sign_in("guest")
        GuestActivity.objects.all().delete()
        self.client.get("/sets/nothing-here/")
        self.client.post("/sets/base/quantity/", {"quantity": 500}, headers={"accept": "application/json"})
        self.assertEqual(self.rows(), [])

    def test_sign_in_deletes_old_rows(self):
        old = GuestActivity.objects.create(visit="old", action="page", path="/")
        GuestActivity.objects.filter(pk=old.pk).update(created_at=timezone.now() - timedelta(days=91))
        self.sign_in("guest")
        self.assertEqual([row[0] for row in self.rows()], ["sign_in"])

    def test_admin_shows_the_log_read_only(self):
        self.sign_in("guest")
        self.client.force_login(self.admin)
        url = reverse("admin:catalog_guestactivity_changelist")
        self.assertContains(self.client.get(url), "Signed in")
        self.assertEqual(self.client.get(reverse("admin:catalog_guestactivity_add")).status_code, 403)


@override_settings(DEBUG=True, SECURE_SSL_REDIRECT=False, STORAGES=PLAIN_STATIC)
class PageViewTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        load(DATA)
        users = get_user_model().objects
        cls.ana = users.create_user("ana", "ana@example.com")
        cls.admin = users.create_superuser("boss", "boss@example.com")

    def setUp(self):
        self.client.force_login(self.ana)

    def views(self):
        return dict(PageView.objects.values_list("path", "views"))

    def test_counts_each_page_per_day(self):
        self.client.get("/sets/", {"q": "private search"})
        self.client.get("/sets/")
        self.client.get("/sets/base/")
        self.assertEqual(self.views(), {"/sets/": 2, "/sets/base/": 1})
        PageView.objects.update(day=timezone.localdate() - timedelta(days=1))
        self.client.get("/sets/")
        self.assertEqual(PageView.objects.filter(path="/sets/").count(), 2)

    def test_addresses_of_the_same_page_are_counted_together(self):
        pk = Track.objects.first().pk
        self.client.get(f"/tracks/{pk}/")
        self.client.get(f"/tracks/00{pk}/")
        self.assertEqual(self.views(), {f"/tracks/{pk}/": 2})

    def test_counts_the_login_page_for_visitors(self):
        self.client.logout()
        self.client.get("/", follow=True)
        self.assertEqual(self.views(), {reverse("account_login"): 1})

    def test_skips_what_is_not_a_visit(self):
        self.client.get("/health/")
        self.client.get("/sets/missing/")
        self.client.get(reverse("account_email"))
        self.client.get(reverse("account_reset_password_from_key", args=["1", "secret"]), follow=True)
        self.client.post("/sets/base/quantity/", {"quantity": 2})
        self.client.get("/sets/", headers={"user-agent": "Googlebot/2.1"})
        self.client.get("/sets/", headers={"sec-purpose": "prefetch"})
        self.client.force_login(self.admin)
        self.client.get("/sets/")
        self.assertEqual(self.views(), {})

    def test_admin_shows_the_total_of_what_is_filtered(self):
        today = timezone.localdate()
        PageView.objects.create(day=today, path="/sets/", views=5)
        PageView.objects.create(day=today, path="/collection/", views=2)
        self.client.force_login(self.admin)
        address = reverse("admin:catalog_pageview_changelist")
        self.assertContains(self.client.get(address), "Total views: 7")
        self.assertContains(self.client.get(address, {"q": "collection"}), "Total views: 2")
        self.assertEqual(self.client.get(reverse("admin:catalog_pageview_add")).status_code, 403)


@override_settings(DEBUG=True, SECURE_SSL_REDIRECT=False, STORAGES=PLAIN_STATIC)
class SiteLogTests(TestCase):
    """Site errors, searches without results and popular tracks."""

    @classmethod
    def setUpTestData(cls):
        load(DATA)
        users = get_user_model().objects
        cls.ana = users.create_user("ana", "ana@example.com")
        cls.guest = users.create_user("gravi_guest", "guest@example.com")
        cls.admin = users.create_superuser("boss", "boss@example.com")

    def setUp(self):
        self.client.force_login(self.ana)
        self.client.raise_request_exception = False

    def break_page(self, path, error):
        with patch("catalog.views.services.get_inventory", side_effect=error), self.assertLogs("django.request", "ERROR"):
            self.assertEqual(self.client.get(path, {"q": "private"}).status_code, 500)

    def test_same_error_is_one_row(self):
        self.break_page("/", ValueError("first\nDETAIL: (email)=(ana@example.com)"))
        self.break_page("/", ValueError("second"))
        self.break_page("/collection/pieces/", ValueError("other place"))
        row = SiteError.objects.get(page="/")
        self.assertEqual((row.error, row.message, row.times), ("ValueError", "second", 2))
        self.assertRegex(row.place, r"^catalog/views\.py:\d+$")
        self.assertIn("get_inventory", row.traceback)
        self.assertEqual(SiteError.objects.count(), 2)

    def test_error_keeps_nothing_private(self):
        self.break_page("/", ValueError("first\nDETAIL: (email)=(ana@example.com)"))
        self.client.logout()
        address = reverse("account_reset_password_from_key", args=["1", "secret"])
        with (
            patch("allauth.account.views.PasswordResetFromKeyView.dispatch", side_effect=ValueError("secret")),
            self.assertLogs("django.request", "ERROR"),
        ):
            self.client.get(address)
        self.assertEqual(SiteError.objects.count(), 2)
        for row in SiteError.objects.values():
            for private in ("private", "ana@", "secret"):
                self.assertNotIn(private, str(row))

    def test_missing_pages_are_not_errors(self):
        self.client.get("/sets/missing/")
        self.assertFalse(SiteError.objects.exists())

    def test_a_failure_to_save_does_not_change_the_answer(self):
        with patch("catalog.site_errors.save_error", side_effect=RuntimeError), self.assertLogs("catalog.site_errors", "ERROR"):
            self.break_page("/", ValueError("x"))

    def test_old_errors_are_deleted(self):
        SiteError.objects.create(error="Old", place="x", last_seen=timezone.now() - timedelta(days=91))
        self.break_page("/", ValueError("x"))
        self.assertEqual([row.error for row in SiteError.objects.all()], ["ValueError"])

    def searches(self):
        return {(row.place, row.text): row.times for row in EmptySearch.objects.all()}

    def test_searches_that_find_nothing_are_counted(self):
        self.client.get("/", {"q": "Loop  Tower"})
        self.client.get("/", {"q": "loop tower", "sort": "missing"})
        self.client.get("/sets/", {"q": "zipline"})
        self.client.get("/collection/", {"q": "zipline"})
        self.assertEqual(self.searches(), {("tracks", "loop tower"): 2, ("sets", "zipline"): 2})

    def test_searches_emptied_by_another_filter_are_not_counted(self):
        response = self.client.get("/", {"q": "Track 7", "favorites": "1"})
        self.assertEqual(response.context["page"].paginator.count, 0)
        self.client.get("/collection/", {"q": "base", "owned": "1"})
        self.client.force_login(self.admin)
        self.client.get("/", {"q": "nothing"})
        self.assertEqual(self.searches(), {})

    def test_piece_searches_are_checked_again(self):
        address = reverse("catalog:piece_not_found")
        for text in ("Curva", "curve", "", "x" * 500):
            self.assertEqual(self.client.post(address, {"q": text}).status_code, 204)
        self.assertEqual(self.searches(), {("pieces", "curva"): 1, ("pieces", "x" * 80): 1})
        self.assertEqual(self.client.get(address).status_code, 405)

    def test_old_searches_are_deleted(self):
        EmptySearch.objects.create(place="sets", text="old", last_searched=timezone.now() - timedelta(days=91))
        self.client.get("/sets/", {"q": "new"})
        self.assertEqual(self.searches(), {("sets", "new"): 1})

    def open_in_app(self, track):
        return self.client.post(reverse("catalog:track_opened", args=[track.pk]))

    def test_opens_are_counted_per_day(self):
        track = Track.objects.get(source_row=6)
        self.assertEqual(self.open_in_app(track).status_code, 204)
        self.open_in_app(track)
        self.client.force_login(self.admin)
        self.open_in_app(track)
        row = TrackOpen.objects.get()
        self.assertEqual((row.track, row.day, row.times), (track, timezone.localdate(), 2))

    def test_counters_need_a_login_and_token(self):
        for address in (reverse("catalog:track_opened", args=[Track.objects.first().pk]), reverse("catalog:piece_not_found")):
            self.assertEqual(Client().post(address).status_code, 302)
            strict = Client(enforce_csrf_checks=True)
            strict.force_login(self.ana)
            self.assertEqual(strict.post(address).status_code, 403)

    def test_counters_are_not_logged_as_guest_changes(self):
        self.client.force_login(self.guest)
        self.open_in_app(Track.objects.first())
        self.assertFalse(GuestActivity.objects.exists())

    def popular(self, **params):
        rows = self.client.get(reverse("admin:catalog_populartrack_changelist"), params).context["cl"].result_list
        return [(row.source_row, row.view_total, row.favorite_total, row.open_total) for row in rows]

    def test_admin_ranks_tracks(self):
        first, second, third = Track.objects.filter(source_row__in=(6, 7, 8))
        for _ in range(2):
            self.client.get(second.get_absolute_url())
        PageView.objects.update(day=timezone.localdate() - timedelta(days=10))
        self.client.get(first.get_absolute_url())
        self.open_in_app(first)
        FavoriteTrack.objects.create(user=self.ana, track=third)
        FavoriteTrack.objects.create(user=self.guest, track=third)
        self.client.force_login(self.admin)
        self.assertEqual(self.popular(), [(7, 2, 0, 0), (6, 1, 0, 1), (8, 0, 2, 0)])
        self.assertEqual(self.popular(days="7"), [(6, 1, 0, 1), (8, 0, 2, 0)])
        self.assertEqual(self.popular(o="-3"), [(8, 0, 2, 0), (7, 2, 0, 0), (6, 1, 0, 1)])
        self.assertEqual(self.popular(days="30", o="-4")[0], (6, 1, 0, 1))
        self.assertEqual(self.popular(q="Track 6"), [(6, 1, 0, 1)])

    def test_admin_shows_the_logs_read_only(self):
        self.break_page("/", ValueError("<b>broken</b>"))
        self.client.get("/sets/", {"q": "zipline"})
        self.client.force_login(self.admin)
        error = reverse("admin:catalog_siteerror_change", args=[SiteError.objects.get().pk])
        self.assertContains(self.client.get(error), "&lt;b&gt;broken&lt;/b&gt;")
        self.assertContains(self.client.get(reverse("admin:catalog_siteerror_changelist")), "ValueError")
        self.assertContains(self.client.get(reverse("admin:catalog_emptysearch_changelist")), "zipline")
        for name in ("siteerror", "emptysearch", "populartrack"):
            self.assertEqual(self.client.get(reverse(f"admin:catalog_{name}_add")).status_code, 403)
