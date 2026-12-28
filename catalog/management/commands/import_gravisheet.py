import json
from pathlib import Path

from django.core.management import call_command
from django.core.management.base import BaseCommand

from catalog.gravisheet import parse

from .load_catalog import DATA_FILE

IMAGE_FOLDER = Path(__file__).resolve().parents[2] / "static" / "catalog" / "pieces"


class Command(BaseCommand):
    help = "Read a GraviSheet spreadsheet (.xlsx), update catalog.json and the images, and load them into the database."

    def add_arguments(self, parser):
        parser.add_argument("xlsx", type=Path)

    def handle(self, *args, xlsx, **options):
        data = parse(xlsx, IMAGE_FOLDER)
        for warning in data.pop("warnings"):
            self.stderr.write(self.style.WARNING(warning))
        if not any(t["app_code"] for t in data["tracks"]):
            # A download without access to the source sheet has piece counts but no names or codes.
            data["tracks"] = json.loads(DATA_FILE.read_text(encoding="utf-8"))["tracks"]
            self.stderr.write(self.style.WARNING("The spreadsheet has no track names or codes: kept the current tracks."))
        DATA_FILE.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
        call_command("load_catalog", stdout=self.stdout)
