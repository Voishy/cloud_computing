from dataclasses import asdict
from typing import cast

from django.apps import apps
from django.contrib import admin, messages
from django.core.exceptions import PermissionDenied
from django.http import HttpRequest, HttpResponse
from django.shortcuts import redirect, render
from django.urls import path
from django.utils import timezone

from voishy.movies.models import Movie
from voishy.movies.tmdb import Found, Tmdb, TmdbOff


def _tmdb() -> Tmdb:
    return apps.get_app_config("movies").tmdb  # type: ignore[attr-defined]


@admin.register(Movie)
class MovieAdmin(admin.ModelAdmin):
    list_display = ("title", "year", "source", "published", "refreshed")
    list_filter = ("published",)
    search_fields = ("title",)
    ordering = ("title",)
    fields = ("title", "overview", "poster", "year", "published")

    def get_readonly_fields(self, request: HttpRequest, obj: Movie | None = None) -> tuple:
        from_tmdb = obj is not None and obj.tmdb_id is not None
        return ("title", "overview", "poster", "year", "refreshed") if from_tmdb else ()

    def get_urls(self) -> list:
        page = self.admin_site.admin_view(self.tmdb)
        return [path("tmdb/", page, name="movies_movie_tmdb"), *super().get_urls()]

    def tmdb(self, request: HttpRequest) -> HttpResponse:
        """Search at TMDB, or see its top-rated list, and pick one."""
        if not self.has_add_permission(request):
            raise PermissionDenied
        if request.method == "POST":
            return self._pick(request, request.POST.get("tmdb_id", ""))
        text, found, error = request.GET.get("q", "").strip(), [], ""
        try:
            if "top" in request.GET:
                found = _tmdb().top_rated()
            elif text:
                found = _tmdb().search(text)
        except TmdbOff as off:
            error = str(off)
        context = self.admin_site.each_context(request) | {
            "title": "Pick a movie from TMDB",
            "opts": self.opts,
            "text": text,
            "found": found,
            "error": error,
            "asked": bool(text or "top" in request.GET),
        }
        return render(request, "movies/tmdb.html", context)

    def _pick(self, request: HttpRequest, number: str) -> HttpResponse:
        try:
            known = number.isdecimal() and len(number) < 19
            found = _tmdb().movie(int(number)) if known else None
        except TmdbOff as off:
            messages.error(request, str(off))
            return redirect("admin:movies_movie_tmdb")
        if found is None:
            messages.error(request, "TMDB does not have this movie.")
            return redirect("admin:movies_movie_tmdb")
        movie, new = self._store(found)
        if new:
            self.log_addition(request, movie, "Picked from TMDB.")
            messages.success(request, "Saved, but not published yet.")
        return redirect("admin:movies_movie_change", movie.pk)

    def _store(self, found: Found) -> tuple[Movie, bool]:
        data = asdict(found) | {"refreshed": timezone.now()}
        return cast(
            tuple[Movie, bool],
            Movie.objects.get_or_create(tmdb_id=data.pop("tmdb_id"), defaults=data),
        )
