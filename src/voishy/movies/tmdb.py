"""The Movie Database, https://developer.themoviedb.org"""

from contextlib import suppress
from dataclasses import dataclass
from typing import Any

import httpx2


class TmdbOff(Exception):
    """TMDB gave no usable answer. The message is for the admin."""


class Strange(TmdbOff):
    """Only this answer cannot be used. Another movie may be fine."""


@dataclass(frozen=True)
class Found:
    tmdb_id: int
    title: str
    overview: str
    poster: str
    year: int | None


class Tmdb:
    def __init__(self, key: str, transport: httpx2.BaseTransport | None = None):
        self._key = key
        self._http = httpx2.Client(
            base_url="https://api.themoviedb.org/3", transport=transport, timeout=10
        )

    def search(self, text: str) -> list[Found]:
        return self._list("/search/movie", query=text)

    def top_rated(self) -> list[Found]:
        return self._list("/movie/top_rated")

    def movie(self, tmdb_id: int) -> Found | None:
        """`None` when TMDB no longer has it."""
        answer = self._get(f"/movie/{tmdb_id}")
        if answer is None:
            return None
        found = _found(answer)
        if found.tmdb_id != tmdb_id:
            raise Strange("TMDB sent another movie.")
        return found

    def _list(self, path: str, **params: str) -> list[Found]:
        answer = self._get(path, **params) or {}
        if not isinstance(answer.get("results"), list):
            raise Strange("TMDB sent a strange answer.")
        movies = []
        for one in answer["results"]:
            with suppress(Strange):
                movies.append(_found(one))
        return movies

    def _get(self, path: str, **params: str) -> dict | None:
        if not self._key:
            raise TmdbOff("There is no TMDB key. Put VOISHY_TMDB_KEY in .env.")
        try:
            headers = {"Authorization": f"Bearer {self._key}"}
            answer = self._http.get(path, params=params, headers=headers)
        except (httpx2.HTTPError, ValueError):  # also a key that fits in no header
            raise TmdbOff("TMDB does not answer. Try again later.") from None
        if answer.status_code == 404:
            return None
        if answer.status_code == 401:
            raise TmdbOff("TMDB refuses the key in VOISHY_TMDB_KEY.")
        if answer.status_code == 429:
            raise TmdbOff("TMDB gets too many questions. Try again later.")
        if answer.status_code != 200:
            raise Strange("TMDB does not answer. Try again later.")
        try:
            body = answer.json()
        except ValueError:
            body = None
        if not isinstance(body, dict):
            raise Strange("TMDB sent a strange answer.")
        return body


def _found(one: Any) -> Found:
    """What fits in the table, or `Strange`."""
    try:
        number = one["id"]
        if type(number) is not int or not 0 < number < 2**63:
            raise ValueError
        title, path = _text(one, "title"), _text(one, "poster_path")
        date = _text(one, "release_date")
        if not title or len(path) > 400:
            raise ValueError
        return Found(
            tmdb_id=number,
            title=title[:300],
            overview=_text(one, "overview"),
            poster=f"https://image.tmdb.org/t/p/w500{path}" if path else "",
            year=int(date[:4]) if date[:4].isdecimal() else None,
        )
    except (KeyError, TypeError, ValueError, AttributeError):
        raise Strange("TMDB sent a strange answer.") from None


def _text(one: dict, name: str) -> str:
    text = one.get(name) or ""
    text.encode()  # half a character fits in no table, and neither does a NUL
    if "\0" in text:
        raise ValueError
    return text
