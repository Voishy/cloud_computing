"""Keep what TMDB said up to date."""

import logging
from dataclasses import asdict
from datetime import timedelta

from django.utils import timezone

from voishy.movies.models import Movie
from voishy.movies.tmdb import Strange, Tmdb, TmdbOff

log = logging.getLogger("voishy")


def refresh(tmdb: Tmdb) -> None:
    """Ask again for what is older than a week. TMDB forbids keeping its data over 6 months."""
    now, failed = timezone.now(), 0
    for movie in Movie.objects.filter(refreshed__lt=now - timedelta(days=7)).order_by("refreshed"):
        row = Movie.objects.filter(pk=movie.pk)
        try:
            found = tmdb.movie(movie.tmdb_id)  # type: ignore[arg-type]
        except Strange as error:
            log.warning("movie %s not refreshed: %s", movie.tmdb_id, error)
            continue
        except TmdbOff as error:
            log.warning("movies not refreshed: %s", error)
            failed += 1
            if failed == 3:
                break
            continue
        failed = 0
        if found is None:
            log.warning("movie %s unpublished: TMDB no longer has it", movie.tmdb_id)
            row.update(published=False)
        else:
            row.update(**asdict(found) | {"refreshed": now})
    Movie.objects.filter(refreshed__lt=now - timedelta(days=180)).delete()
