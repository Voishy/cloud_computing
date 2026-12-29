"""What has to happen once a day. Doing it twice changes nothing."""

import logging
import time
from collections.abc import Callable
from datetime import datetime, timedelta
from pathlib import Path
from tempfile import gettempdir

from django.apps import apps
from django.contrib.sessions.models import Session
from django.core.management.base import BaseCommand, CommandParser
from django.db import close_old_connections
from django.utils import timezone

from voishy.devices import accounts
from voishy.movies.refresh import refresh
from voishy.practice import totals

HOUR = 1  # UTC, 08:00 in Jakarta
DONE = Path(gettempdir()) / "voishy-daily-done"  # Docker looks at its age
log = logging.getLogger("voishy")


def until_next(now: datetime) -> float:
    """The seconds until the next run."""
    at = now.replace(hour=HOUR, minute=0, second=0, microsecond=0)
    return ((at if now < at else at + timedelta(days=1)) - now).total_seconds()


class Command(BaseCommand):
    help = "Totals, deletion of unused accounts, movies and old sign-ins."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("--forever", action="store_true", help="now, and then every day")

    def handle(self, *args, **options) -> None:
        if not options["forever"]:
            if not self._run():
                raise SystemExit(1)
            return
        while True:
            close_old_connections()  # the database may have been started again since yesterday
            wait = 86_400 if self._run() else 3600  # after a failure, try again in an hour
            time.sleep(min(wait, until_next(timezone.now())))

    def _run(self) -> bool:
        now = timezone.now()
        counted = self._part("totals", lambda: totals.make(now.date()))
        rest = [
            # A deleted phone can no longer be counted, so nothing is deleted without its totals.
            counted and self._part("unused accounts", accounts.forget_unused),
            self._part("movies", lambda: refresh(apps.get_app_config("movies").tmdb)),  # type: ignore[attr-defined]
            self._part("sign-ins", Session.objects.filter(expire_date__lt=now).delete),
        ]
        good = counted and all(rest)
        if good:
            DONE.touch()
        return good

    def _part(self, name: str, work: Callable[[], object]) -> bool:
        try:
            work()
        except Exception as error:  # noqa: BLE001 - the other parts must go on
            log.error("daily %s failed: %s", name, type(error).__name__)
            return False
        log.info("daily %s done", name)
        return True
