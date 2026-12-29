from django.apps import AppConfig
from django.conf import settings

from voishy.movies.tmdb import Tmdb


class MoviesConfig(AppConfig):
    name = "voishy.movies"

    def ready(self) -> None:
        self.tmdb = Tmdb(settings.TMDB_KEY)
