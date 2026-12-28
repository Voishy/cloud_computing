import os
from typing import TYPE_CHECKING

from django.apps import AppConfig
from django.conf import settings

if TYPE_CHECKING:
    from voishy.scorer.desk import Desk


class ScorerConfig(AppConfig):
    name = "voishy.scorer"
    desk: "Desk"

    def ready(self) -> None:
        """Make the desk. `wsgi.py` starts it, so that a command never loads the model."""
        if settings.ROLE != "scorer":
            return
        # Imported here: `web` and the fake server must run without PyTorch.
        from voishy.scorer.base import FakeScorer
        from voishy.scorer.desk import Desk

        if os.environ.get("VOISHY_SCORER") == "fake":
            scorer = FakeScorer()
        else:
            from voishy.scorer.phoneme import PhonemeScorer

            scorer = PhonemeScorer()
        self.desk = Desk(scorer, settings.VOISHY["waiting"])
