"""What gunicorn starts."""

import os

from django.apps import apps
from django.conf import settings
from django.core.wsgi import get_wsgi_application

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "voishy.settings")
application = get_wsgi_application()
if settings.ROLE == "scorer":
    apps.get_app_config("scorer").desk.start()  # type: ignore[attr-defined]
