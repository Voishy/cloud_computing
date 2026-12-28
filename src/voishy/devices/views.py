from typing import cast

from drf_spectacular.utils import extend_schema
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from voishy.devices import accounts
from voishy.devices import serializers as shapes
from voishy.devices.models import Phone
from voishy.practice.serializers import problems
from voishy.problems import Problem
from voishy.throttle import NewAccounts


class Devices(APIView):
    authentication_classes = ()

    @extend_schema(
        summary="Make the account of this phone, or find it again",
        description="Every call gives a new key, and the old one stops working.",
        request=shapes.SignUp,
        responses={
            201: shapes.NewKey,
            **problems("invalid_request", "too_many_requests", "internal_error"),
        },
    )
    def post(self, request: Request) -> Response:
        sent = shapes.SignUp(data=request.data)
        if not sent.is_valid():
            detail = "Send a number of 8 to 64 letters, digits or hyphens that only this phone has."
            raise Problem("invalid_request", detail)
        number = sent.validated_data["number"]
        if not accounts.known(number):
            NewAccounts().check(request)
        phone, key = accounts.register(number)
        body = {"key": key, "nickname": phone.nickname, "blocked": phone.blocked}
        return Response(body, 201)


class Device(APIView):
    errors = problems(
        "invalid_request", "device_unknown", "device_blocked", "too_many_requests", "internal_error"
    )

    @extend_schema(summary="The account of this phone", responses={200: shapes.Account, **errors})
    def get(self, request: Request) -> Response:
        return Response({"nickname": cast(Phone, request.user).nickname})

    @extend_schema(
        summary="Change the nickname",
        request=shapes.Account,
        responses={200: shapes.Account, **errors},
    )
    def patch(self, request: Request) -> Response:
        sent = shapes.Account(data=request.data)
        if not sent.is_valid():
            raise Problem("invalid_request", "Send a nickname of at most 30 characters.")
        nickname = sent.validated_data["nickname"]
        Phone.objects.filter(pk=cast(Phone, request.user).pk).update(nickname=nickname)
        return Response({"nickname": nickname})

    @extend_schema(summary="Delete the account and all its data", responses={204: None, **errors})
    def delete(self, request: Request) -> Response:
        accounts.forget(cast(Phone, request.user))
        return Response(status=204)
