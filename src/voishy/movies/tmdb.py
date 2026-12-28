"""The Movie Database, https://developer.themoviedb.org"""

from dataclasses import dataclass

import httpx2


class TmdbOff(Exception):
    """TMDB gave no usable answer. The message is for the admin."""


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
        return None if answer is None else _found(answer)

    def _list(self, path: str, **params: str) -> list[Found]:
        answer = self._get(path, **params)
        try:
            return [_found(one) for one in answer["results"]]  # type: ignore[index]
        except (KeyError, TypeError):
            raise TmdbOff("TMDB sent a strange answer.") from None

    def _get(self, path: str, **params: str) -> dict | None:
        if not self._key:
            raise TmdbOff("There is no TMDB key. Put VOISHY_TMDB_KEY in .env.")
        try:
            headers = {"Authorization": f"Bearer {self._key}"}
            answer = self._http.get(path, params=params, headers=headers)
            if answer.status_code == 404:
                return None
            if answer.status_code == 401:
                raise TmdbOff("TMDB refuses the key in VOISHY_TMDB_KEY.")
            if answer.status_code == 200:
                return answer.json()
        except (httpx2.HTTPError, ValueError):  # also a key that fits in no header
            pass
        raise TmdbOff("TMDB does not answer. Try again later.")


def _found(one: dict) -> Found:
    try:
        date = one.get("release_date") or ""
        path = one.get("poster_path")
        return Found(
            tmdb_id=int(one["id"]),
            title=one["title"][:300],
            overview=one.get("overview") or "",
            poster=f"https://image.tmdb.org/t/p/w500{path}" if path else "",
            year=int(date[:4]) if date[:4].isdecimal() else None,
        )
    except (KeyError, TypeError, ValueError, AttributeError):
        raise TmdbOff("TMDB sent a strange answer.") from None
