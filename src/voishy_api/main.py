"""The app that uvicorn starts."""

import logging
import os

from voishy.scorer.base import FakeScorer, Scorer
from voishy_api.app import create_app
from voishy_api.settings import Settings


def _scorer() -> Scorer:
    if os.environ.get("VOISHY_SCORER") == "fake":
        return FakeScorer()
    # Imported here: the fake server must run without PyTorch.
    from voishy.scorer.phoneme import PhonemeScorer

    return PhonemeScorer()


logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
app = create_app(_scorer(), Settings.from_environment())
