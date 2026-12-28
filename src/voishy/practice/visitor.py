"""Who is asking? gunicorn only knows the proxy in front of it."""

from ipaddress import ip_address, ip_network

from django.conf import settings
from django.http import HttpRequest


def visitor(request: HttpRequest) -> str:
    """The last address that a trusted proxy named. What stands before it can be forged."""
    named = request.headers.get("X-Forwarded-For", "")
    address = request.META["REMOTE_ADDR"]
    for before in reversed([part.strip() for part in named.split(",") if part.strip()]):
        if not _trusted(address):
            break
        address = before
    return address


def _trusted(address: str) -> bool:
    try:
        return any(ip_address(address) in ip_network(net) for net in settings.TRUSTED_PROXIES)
    except ValueError:
        return False
