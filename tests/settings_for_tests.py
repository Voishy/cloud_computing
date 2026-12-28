"""The real settings, with the values that a server gets from its `.env` file."""

import os

os.environ.setdefault("VOISHY_SECRET_KEY", "only-for-tests")
os.environ.setdefault("VOISHY_DB_PASSWORD", "only-for-tests")
os.environ.setdefault("VOISHY_DB_HOST", "127.0.0.1")
os.environ.setdefault("VOISHY_DB_PORT", "5433")

from voishy.settings import *
