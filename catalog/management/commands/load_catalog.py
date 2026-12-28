import json
from pathlib import Path

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError

from catalog.loader import load, load_owned

DATA_FILE = Path(__file__).resolve().parents[2] / "data" / "catalog.json"


class Command(BaseCommand):
    help = "Load sets, pieces and tracks into the database. Safe to run again: collections are kept."

    def add_arguments(self, parser):
        parser.add_argument("--owner", metavar="EMAIL", help="also copy the sets marked in the spreadsheet to this account")

    def handle(self, *args, owner=None, **options):
        data = json.loads(DATA_FILE.read_text(encoding="utf-8"))
        user = None
        if owner:
            user = get_user_model().objects.filter(email__iexact=owner).first()
            if user is None:
                raise CommandError(f"No account with the email {owner}. Create it in the app first.")
        counts = load(data)
        self.stdout.write(self.style.SUCCESS("Loaded {sets} sets, {pieces} pieces and {tracks} tracks.".format(**counts)))
        if user:
            self.stdout.write(self.style.SUCCESS(f"{load_owned(user, data['owned'])} sets copied to {owner}."))
