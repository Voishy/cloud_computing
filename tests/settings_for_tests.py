"""The real settings, with the values that a server gets from its `.env` file."""

import os

os.environ.setdefault("VOISHY_SECRET_KEY", "only-for-tests")
os.environ.setdefault("VOISHY_DB_PASSWORD", "only-for-tests")
os.environ.setdefault("VOISHY_DB_HOST", "127.0.0.1")
os.environ.setdefault("VOISHY_DB_PORT", "5433")

from voishy.settings import *

PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]  # quick
# The style files are only collected in the image.
STORAGES = {"staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"}}
MIDDLEWARE = [name for name in MIDDLEWARE if "whitenoise" not in name]
