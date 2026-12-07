import time

from django.core.management.base import BaseCommand, CommandError
from django.db import connections
from django.db.utils import OperationalError


class Command(BaseCommand):
    help = "Wait until the database accepts connections (used before migrations on startup)."

    def add_arguments(self, parser):
        parser.add_argument("--timeout", type=int, default=180, help="Seconds to wait before giving up.")

    def handle(self, *args, **options):
        deadline = time.time() + options["timeout"]
        attempt = 0
        while True:
            attempt += 1
            try:
                connections["default"].ensure_connection()
                self.stdout.write(self.style.SUCCESS(f"Database is ready (attempt {attempt})."))
                return
            except OperationalError as exc:
                if time.time() >= deadline:
                    raise CommandError(f"Database not available after {options['timeout']}s: {exc}")
                self.stdout.write(f"Waiting for database (attempt {attempt})...")
                time.sleep(2)
