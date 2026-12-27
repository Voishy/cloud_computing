"""The app that uvicorn starts."""

import os

from voishy_api.app import create_app
from voishy_api.scoring import FakeScorer, Scorer


def _scorer() -> Scorer:
    if os.environ.get("VOISHY_SCORER") == "fake":
        return FakeScorer()
    raise SystemExit("only VOISHY_SCORER=fake exists for now")


app = create_app(_scorer())
