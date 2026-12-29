"""Does this service answer? Only for Docker. The app asks `/health`."""

from django.db import Error, connection
from drf_spectacular.utils import extend_schema
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from voishy.problems import Problem


@extend_schema(exclude=True)
class Live(APIView):
    authentication_classes = ()

    def get(self, request: Request) -> Response:
        try:
            with connection.cursor() as cursor:
                cursor.execute("SELECT 1")
        except Error:
            raise Problem("server_busy", "The database does not answer.") from None
        return Response({"status": "ok"})
