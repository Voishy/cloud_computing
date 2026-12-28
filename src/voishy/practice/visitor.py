"""Who is asking? gunicorn only knows the proxy in front of it."""

from ipaddress import ip_address

from django.conf import settings
from django.http import HttpRequest

from voishy.practice.limits import household


def visitor(request: HttpRequest) -> str:
    """The last address that a trusted proxy named. What stands before it can be forged."""
    named = request.headers.get("X-Forwarded-For", "")
    address = request.META["REMOTE_ADDR"]
    for before in reversed([part.strip() for part in named.split(",") if part.strip()]):
        if not _trusted(address):
            break
        address = _without_port(before)
    return address


def home(request: HttpRequest) -> str:
    """The visitor, but one name for all IPv6 addresses of a home."""
    return household(visitor(request))


def _without_port(address: str) -> str:
    """Some proxies write 203.0.113.9:4711 or [2001:db8::1]:4711."""
    if address.startswith("["):
        return address[1:].partition("]")[0]
    return address.partition(":")[0] if address.count(":") == 1 else address


def _trusted(address: str) -> bool:
    try:
        return any(ip_address(address) in net for net in settings.TRUSTED_PROXIES)
    except ValueError:
        return False
