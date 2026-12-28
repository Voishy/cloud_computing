"""Each test starts the server in a process of its own, because settings are read only once."""

import os
import subprocess
import sys
from pathlib import Path

SRC = Path(__file__).parents[1] / "src"


def start(code, **environment):
    needed = {"DJANGO_SETTINGS_MODULE": "voishy.settings", "PYTHONPATH": str(SRC)}
    secrets = {"VOISHY_SECRET_KEY": "x", "VOISHY_DB_PASSWORD": "x"}
    return subprocess.run(
        [sys.executable, "-c", code],
        env=os.environ | needed | secrets | environment,
        check=False,
        capture_output=True,
        text=True,
        timeout=60,
    )


def test_a_wrong_proxy_stops_the_start():
    """Otherwise all visitors would silently share one limit."""
    code = "from django.conf import settings; settings.TRUSTED_PROXIES"
    assert start(code, VOISHY_TRUSTED_PROXIES="172.31.250.1, 10.0.0.0/8").returncode == 0
    wrong = start(code, VOISHY_TRUSTED_PROXIES="172.31.250.1/24")
    assert wrong.returncode != 0 and "172.31.250.1/24" in wrong.stderr


def test_the_domain_name_is_let_in_next_to_the_built_in_names():
    code = "from django.conf import settings; print(settings.ALLOWED_HOSTS)"
    names = start(code, VOISHY_HOSTS="voishy.example.com").stdout
    assert "voishy.example.com" in names and "localhost" in names


def test_the_scorer_service_loads_its_model():
    code = (
        "import voishy.wsgi; from django.apps import apps;"
        "print(apps.get_app_config('scorer').desk.ready)"
    )
    started = start(code, VOISHY_ROLE="scorer", VOISHY_SCORER="fake")
    assert started.stdout.strip() == "True", started.stderr
