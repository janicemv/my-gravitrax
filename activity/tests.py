from datetime import timedelta
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.core.management import call_command
from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.test import Client, TestCase, TransactionTestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from catalog.loader import load
from catalog.models import FavoriteTrack, Track
from catalog.tests import DATA, PLAIN_STATIC

from .models import EmptySearch, GuestActivity, PageView, SiteError, TrackOpen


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
        url = reverse("admin:activity_guestactivity_changelist")
        self.assertContains(self.client.get(url), "Signed in")
        self.assertEqual(self.client.get(reverse("admin:activity_guestactivity_add")).status_code, 403)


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

    def test_counts_the_about_and_login_pages_for_visitors(self):
        self.client.logout()
        self.client.get("/", follow=True)
        self.client.get("/sets/", follow=True)
        self.assertEqual(self.views(), {"/about/": 1, reverse("account_login"): 1})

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
        address = reverse("admin:activity_pageview_changelist")
        self.assertContains(self.client.get(address), "Total views: 7")
        self.assertContains(self.client.get(address, {"q": "collection"}), "Total views: 2")
        self.assertEqual(self.client.get(reverse("admin:activity_pageview_add")).status_code, 403)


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
        with patch("activity.site_errors.save_error", side_effect=RuntimeError), self.assertLogs("activity.site_errors", "ERROR"):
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
        rows = self.client.get(reverse("admin:activity_populartrack_changelist"), params).context["cl"].result_list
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
        error = reverse("admin:activity_siteerror_change", args=[SiteError.objects.get().pk])
        self.assertContains(self.client.get(error), "&lt;b&gt;broken&lt;/b&gt;")
        self.assertContains(self.client.get(reverse("admin:activity_siteerror_changelist")), "ValueError")
        self.assertContains(self.client.get(reverse("admin:activity_emptysearch_changelist")), "zipline")
        for name in ("siteerror", "emptysearch", "populartrack"):
            self.assertEqual(self.client.get(reverse(f"admin:activity_{name}_add")).status_code, 403)


class MoveFromCatalogTests(TransactionTestCase):
    """What was recorded while these models were in the catalog app must survive the move."""

    def test_rows_stay_in_place(self):
        self.addCleanup(call_command, "migrate", verbosity=0)
        before = [("catalog", "0007_site_logs"), ("activity", None)]
        executor = MigrationExecutor(connection)
        executor.migrate(before)
        apps = executor.loader.project_state([before[0]]).apps
        now = timezone.now()
        track = apps.get_model("catalog", "Track").objects.create(source_row=6)
        apps.get_model("catalog", "PageView").objects.create(day=now.date(), path="/sets/", views=5)
        apps.get_model("catalog", "GuestActivity").objects.create(visit="abc", action="page", path="/sets/")
        apps.get_model("catalog", "TrackOpen").objects.create(day=now.date(), track=track, times=2)
        apps.get_model("catalog", "EmptySearch").objects.create(place="sets", text="zipline", last_searched=now)
        apps.get_model("catalog", "SiteError").objects.create(error="KeyError", place="x", last_seen=now)
        call_command("migrate", verbosity=0)
        self.assertEqual(PageView.objects.get().views, 5)
        self.assertEqual(GuestActivity.objects.get().visit, "abc")
        self.assertEqual(TrackOpen.objects.get().track.source_row, 6)
        self.assertEqual(EmptySearch.objects.get().text, "zipline")
        self.assertEqual(SiteError.objects.get().error, "KeyError")
