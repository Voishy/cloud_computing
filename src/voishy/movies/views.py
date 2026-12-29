from drf_spectacular.utils import extend_schema
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from voishy.movies.models import Movie
from voishy.movies.serializers import MovieBody
from voishy.practice.serializers import USUAL_ERRORS, problems
from voishy.problems import Problem

SHOWN = Movie.objects.filter(published=True).order_by("title", "id")


class Movies(APIView):
    @extend_schema(
        operation_id="v1_movies_list",
        summary="All published movies",
        responses={200: MovieBody(many=True), **problems(*USUAL_ERRORS)},
    )
    def get(self, request: Request) -> Response:
        return Response(MovieBody(SHOWN.all(), many=True).data)


class OneMovie(APIView):
    @extend_schema(
        summary="One movie",
        responses={200: MovieBody, **problems("not_found", *USUAL_ERRORS)},
    )
    def get(self, request: Request, number: int) -> Response:
        movie = SHOWN.filter(pk=number).first()
        if movie is None:
            raise Problem("not_found", "This movie is gone.")
        return Response(MovieBody(movie).data)
