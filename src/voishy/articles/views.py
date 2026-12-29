from drf_spectacular.utils import extend_schema
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from voishy.articles.models import Article
from voishy.articles.serializers import ArticleBody, ArticleTitle
from voishy.practice.serializers import USUAL_ERRORS, problems
from voishy.problems import Problem

SHOWN = Article.objects.filter(published=True).order_by("level", "title", "id")


class Articles(APIView):
    @extend_schema(
        operation_id="v1_articles_list",
        summary="All published articles",
        responses={200: ArticleTitle(many=True), **problems(*USUAL_ERRORS)},
    )
    def get(self, request: Request) -> Response:
        return Response(ArticleTitle(SHOWN.all(), many=True).data)


class OneArticle(APIView):
    @extend_schema(
        summary="One article, sentence by sentence",
        responses={200: ArticleBody, **problems("not_found", *USUAL_ERRORS)},
    )
    def get(self, request: Request, number: int) -> Response:
        article = SHOWN.filter(pk=number).prefetch_related("sentences").first()
        if article is None:
            raise Problem("not_found", "This article is gone.")
        return Response(ArticleBody(article).data)
