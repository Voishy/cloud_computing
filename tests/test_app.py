import json
from pathlib import Path

from voishy.scorer.base import FakeScorer
from voishy_api.app import create_app


def test_openapi_file_is_current():
    saved = json.loads((Path(__file__).parents[1] / "openapi.json").read_text())
    assert saved == create_app(FakeScorer()).openapi(), "run: python -m voishy_api.openapi"
