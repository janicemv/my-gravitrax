import json
from pathlib import Path

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError

from catalog.loader import load, load_owned

DATA_FILE = Path(__file__).resolve().parents[2] / "data" / "catalog.json"


class Command(BaseCommand):
    help = "Carrega sets, peças e tracks no banco. Pode rodar de novo sem perder as coleções."

    def add_arguments(self, parser):
        parser.add_argument("--owner", metavar="EMAIL", help="também copia para esta conta os sets marcados na planilha")

    def handle(self, *args, owner=None, **options):
        data = json.loads(DATA_FILE.read_text(encoding="utf-8"))
        user = None
        if owner:
            user = get_user_model().objects.filter(email__iexact=owner).first()
            if user is None:
                raise CommandError(f"Nenhuma conta com o e-mail {owner}. Crie a conta no app primeiro.")
        counts = load(data)
        self.stdout.write(self.style.SUCCESS("{sets} sets, {pieces} peças e {tracks} tracks carregados.".format(**counts)))
        if user:
            self.stdout.write(self.style.SUCCESS(f"{load_owned(user, data['owned'])} sets copiados para {owner}."))
