"""Write `openapi.json`: python -m voishy_api.openapi"""

import json
from pathlib import Path

from voishy_api.app import create_app
from voishy_api.scoring import FakeScorer

if __name__ == "__main__":
    text = json.dumps(create_app(FakeScorer()).openapi(), indent=2)
    Path("openapi.json").write_text(text + "\n")
