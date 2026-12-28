import json
import logging
from datetime import timedelta

import httpx2
import pytest
from django.apps import apps
from django.contrib.admin.models import LogEntry
from django.utils import timezone
from test_scores import code

from voishy.movies.models import Movie
from voishy.movies.refresh import refresh
from voishy.movies.tmdb import Tmdb, TmdbOff

KEY = "a-secret-key"
TMDB = "/admin/movies/movie/tmdb/"
ADD = "/admin/movies/movie/add/"
FINDING = {
    "id": 12,
    "title": "Finding Nemo",
    "overview": "A fish looks for his son.",
    "poster_path": "/nemo.jpg",
    "release_date": "2003-05-30",
}
BARE = {"id": 13, "title": "Lost", "overview": None, "poster_path": None, "release_date": ""}


def tmdb(answer=None, key=KEY, seen=None):
    """TMDB with two movies, or one that always gives this answer."""

    def handle(request):
        if seen is not None:
            seen.append(request)
        if isinstance(answer, Exception):
            raise answer
        if answer is not None:
            return answer
        path = request.url.path.removeprefix("/3")
        if path in ("/search/movie", "/movie/top_rated"):
            return httpx2.Response(200, json={"results": [FINDING, BARE]})
        movies = {f"/movie/{movie['id']}": movie for movie in (FINDING, BARE)}
        found = path in movies
        return httpx2.Response(200 if found else 404, json=movies.get(path, {}))

    return Tmdb(key, httpx2.MockTransport(handle))


@pytest.fixture
def use(monkeypatch):
    return lambda service: monkeypatch.setattr(apps.get_app_config("movies"), "tmdb", service)


def own(browser, page=ADD, **changes):
    form = {"title": "My film", "overview": "Mine.", "poster": "", "year": ""}
    return browser.post(page, form | changes)


def test_only_published_movies_are_served(client):
    first = Movie.objects.create(title="B", overview="x", year=2001, published=True)
    second = Movie.objects.create(title="A", tmdb_id=12, poster="https://p/1", published=True)
    hidden = Movie.objects.create(title="C")
    bodies = [
        {
            "id": second.pk,
            "title": "A",
            "overview": "",
            "poster": "https://p/1",
            "year": None,
            "source": "tmdb",
        },
        {
            "id": first.pk,
            "title": "B",
            "overview": "x",
            "poster": "",
            "year": 2001,
            "source": "own",
        },
    ]
    assert client.get("/v1/movies").json() == bodies
    assert client.get(f"/v1/movies/{first.pk}").json() == bodies[1]
    assert code(client.get(f"/v1/movies/{hidden.pk}")) == (404, "not_found")


def test_tmdb_is_asked_as_it_wants(use):
    seen = []
    service = tmdb(seen=seen)
    found = service.search("nemo & co")
    service.top_rated()
    assert seen[0].url.host == "api.themoviedb.org" and seen[0].url.params["query"] == "nemo & co"
    assert seen[1].url.path == "/3/movie/top_rated"
    assert {request.headers["authorization"] for request in seen} == {f"Bearer {KEY}"}
    assert (found[0].poster, found[0].year) == ("https://image.tmdb.org/t/p/w500/nemo.jpg", 2003)
    assert (found[1].overview, found[1].poster, found[1].year) == ("", "", None)


@pytest.mark.parametrize("query", ["?q=nemo", "?top=1"])
def test_pick_a_movie_from_a_search_or_the_top_rated_list(admin, use, query):
    use(tmdb())
    page = admin.get(TMDB + query).content.decode()
    assert "Finding Nemo" in page and "2003" in page and "not endorsed" in page
    answer = admin.post(TMDB, {"tmdb_id": "12"})
    movie = Movie.objects.get()
    assert answer["location"] == f"/admin/movies/movie/{movie.pk}/change/"
    assert (movie.title, movie.year, movie.tmdb_id) == ("Finding Nemo", 2003, 12)
    assert movie.published is False
    assert LogEntry.objects.count() == 1


def test_picking_twice_makes_one_movie(admin, use):
    use(tmdb())
    for _ in range(2):
        admin.post(TMDB, {"tmdb_id": "12"})
    assert Movie.objects.count() == 1


@pytest.mark.parametrize("number", ["", "x", "99", "9" * 40])
def test_picking_what_does_not_exist(admin, use, number):
    use(tmdb())
    assert admin.post(TMDB, {"tmdb_id": number}).status_code == 302
    assert not Movie.objects.exists()


@pytest.mark.parametrize(
    "service",
    [
        tmdb(key=""),
        tmdb(key="wróng–key"),
        tmdb(httpx2.Response(401, json={})),
        tmdb(httpx2.ReadTimeout("x")),
        tmdb(httpx2.Response(200, text="<html>")),
        tmdb(httpx2.Response(200, json={"results": 5})),
    ],
    ids=["no key", "odd key", "refused key", "timeout", "nonsense", "half an answer"],
)
def test_without_tmdb_own_entries_still_work(admin, use, service, caplog):
    caplog.set_level(logging.DEBUG)
    use(service)
    page = admin.get(TMDB + "?q=nemo")
    assert page.status_code == 200 and "TMDB" in page.content.decode()
    assert "errornote" in page.content.decode()
    assert admin.post(TMDB, {"tmdb_id": "12"}).status_code == 302
    assert not Movie.objects.exists()
    assert own(admin, published="on").status_code == 302
    assert Movie.objects.get().published
    assert KEY not in caplog.text + page.content.decode()


@pytest.mark.parametrize("poster", ["http://x.example/a.jpg", "javascript:alert(1)", "a.jpg"])
def test_a_poster_is_an_https_address(admin, poster):
    assert own(admin, poster=poster).status_code == 200
    assert not Movie.objects.exists()
    assert own(admin, poster="https://x.example/a.jpg", year="1999").status_code == 302


def test_fields_from_tmdb_cannot_be_edited_by_hand(admin, use):
    use(tmdb())
    admin.post(TMDB, {"tmdb_id": "12"})
    page = f"/admin/movies/movie/{Movie.objects.get().pk}/change/"
    assert own(admin, page, published="on").status_code == 302
    movie = Movie.objects.get()
    assert (movie.title, movie.published) == ("Finding Nemo", True)


def movie_from(days, number, **more):
    then = timezone.now() - timedelta(days=days)
    return Movie.objects.create(title="Old", tmdb_id=number, refreshed=then, published=True, **more)


def test_refresh(db):
    old, dropped, fresh, expired = (
        movie_from(8, 12),
        movie_from(8, 99),
        movie_from(6, 13),
        movie_from(181, 98),
    )
    mine = Movie.objects.create(title="Mine", published=True)
    refresh(tmdb())
    for movie in (old, dropped, fresh, mine):
        movie.refresh_from_db()
    assert (old.title, old.year, old.published) == ("Finding Nemo", 2003, True)
    assert timezone.now() - old.refreshed < timedelta(minutes=1)
    assert (dropped.title, dropped.published) == ("Old", False)
    assert (fresh.title, mine.published) == ("Old", True)
    assert not Movie.objects.filter(pk=expired.pk).exists()


def test_refresh_without_tmdb(db):
    """Its data may only be kept for 6 months, also when nobody can ask for it."""
    movie_from(8, 12)
    movie_from(181, 13)
    seen = []
    refresh(tmdb(httpx2.ReadTimeout("x"), seen=seen))
    assert [m.tmdb_id for m in Movie.objects.filter(published=True, title="Old")] == [12]


def test_refresh_does_not_wait_for_every_movie_when_tmdb_is_down(db):
    for number in range(20):
        movie_from(8, number)
    seen = []
    refresh(tmdb(httpx2.ReadTimeout("x"), seen=seen))
    assert len(seen) == 3


def test_one_strange_answer_does_not_stop_the_refresh(db):
    movie_from(9, 14)  # the oldest, so it comes first
    good = movie_from(8, 12)

    def handle(request):
        if request.url.path.endswith("/14"):
            return httpx2.Response(500)
        return httpx2.Response(200, json=FINDING)

    refresh(Tmdb(KEY, httpx2.MockTransport(handle)))
    good.refresh_from_db()
    assert good.title == "Finding Nemo"


def test_an_error_of_tmdb_is_always_the_same_kind():
    with pytest.raises(TmdbOff):
        tmdb(httpx2.Response(200, json=[])).search("x")


ODD = [
    {"title": None},
    {"title": "a\0b"},
    {"title": "\ud800"},
    {"overview": 5},
    {"poster_path": "/" + "a" * 500},
    {"poster_path": 7},
    {"release_date": 2003},
    {"id": -1},
    {"id": 10**30},
    {"id": "12"},
    {"id": float("inf")},
]


@pytest.mark.parametrize("odd", ODD, ids=str)
def test_an_odd_movie_is_never_stored_and_stops_nothing(admin, use, odd):
    movie_from(9, 14)
    good = movie_from(8, 12)

    def handle(request):
        body = FINDING | {"id": 14} | odd
        if request.url.path.endswith("/12"):
            body = FINDING
        elif not request.url.path.endswith("/14"):
            body = {"results": [body, FINDING]}
        return httpx2.Response(200, text=json.dumps(body))

    service = Tmdb(KEY, httpx2.MockTransport(handle))
    assert [found.tmdb_id for found in service.search("x")] == [12]
    refresh(service)
    good.refresh_from_db()
    assert good.title == "Finding Nemo"
    assert Movie.objects.get(tmdb_id=14).title == "Old"
    use(service)
    Movie.objects.all().delete()
    assert admin.post(TMDB, {"tmdb_id": "14"}).status_code == 302
    assert not Movie.objects.exists()


def test_another_movie_in_the_answer_changes_nothing(db):
    movie_from(8, 14)
    refresh(tmdb(httpx2.Response(200, json=FINDING)))
    assert Movie.objects.get().title == "Old"


def test_movies_with_strange_answers_do_not_use_up_the_patience(db):
    for number in range(100, 105):
        movie_from(20, number)
    good = movie_from(8, 12)

    def handle(request):
        fine = request.url.path.endswith("/12")
        return httpx2.Response(200 if fine else 500, json=FINDING)

    refresh(Tmdb(KEY, httpx2.MockTransport(handle)))
    good.refresh_from_db()
    assert good.title == "Finding Nemo"


def test_an_unpublished_movie_is_in_the_log_and_an_empty_answer_is_no_reason(db, caplog):
    movie_from(8, 99)
    refresh(tmdb(httpx2.Response(200, text="null")))
    assert Movie.objects.get().published
    refresh(tmdb())
    assert not Movie.objects.get().published and "99" in caplog.text
