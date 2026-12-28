"""Which phone is asking? Every address is closed unless its view says otherwise."""

from drf_spectacular.extensions import OpenApiAuthenticationExtension
from rest_framework.authentication import BaseAuthentication
from rest_framework.request import Request

from voishy.devices import accounts
from voishy.devices.models import Phone
from voishy.problems import Problem


class KeyAuthentication(BaseAuthentication):
    def authenticate(self, request: Request) -> tuple[Phone, None]:
        kind, _, key = request.headers.get("Authorization", "").partition(" ")
        phone = accounts.find(key) if kind.lower() == "bearer" and key else None
        if phone is None:
            raise Problem("device_unknown", "Make the account again.")
        if phone.blocked and (request.method, request.path) != ("DELETE", "/v1/device"):
            raise Problem("device_blocked", "This phone may only delete its data.")
        return phone, None


class KeyInOpenApi(OpenApiAuthenticationExtension):
    target_class = KeyAuthentication
    name = "key"

    def get_security_definition(self, auto_schema) -> dict:
        return {"type": "http", "scheme": "bearer"}
