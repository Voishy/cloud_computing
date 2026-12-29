from ipaddress import ip_network
from pathlib import Path

import pytest
from django.test import RequestFactory

from voishy.practice.visitor import visitor

COMPOSE = (Path(__file__).parents[1] / "compose.yaml").read_text()
PROXY = "172.31.250.1"


@pytest.mark.parametrize(
    ("peer", "header", "expected"),
    [
        (PROXY, "203.0.113.9", "203.0.113.9"),
        (PROXY, "9.9.9.9, 192.168.1.5", "192.168.1.5"),  # the first one is forged
        (PROXY, "9.9.9.9, 172.16.0.9", "172.16.0.9"),
        (PROXY, "2001:db8::1", "2001:db8::1"),
        (PROXY, "203.0.113.9:4711", "203.0.113.9"),
        (PROXY, "[2001:db8::1]:4711", "2001:db8::1"),
        (PROXY, None, PROXY),
        ("198.51.100.7", "9.9.9.9", "198.51.100.7"),  # did not come through the proxy
    ],
)
def test_only_the_proxy_may_name_the_visitor(settings, peer, header, expected):
    trusted = COMPOSE.split("VOISHY_TRUSTED_PROXIES: ")[1].split("\n")[0].strip()
    settings.TRUSTED_PROXIES = [ip_network(trusted)]
    headers = {} if header is None else {"x-forwarded-for": header}
    assert visitor(RequestFactory().get("/", REMOTE_ADDR=peer, headers=headers)) == expected


def test_two_proxies_in_a_row(settings):
    settings.TRUSTED_PROXIES = [ip_network(PROXY), ip_network("10.1.0.0/16")]
    headers = {"x-forwarded-for": "9.9.9.9, 203.0.113.9, 10.1.2.3"}
    request = RequestFactory().get("/", REMOTE_ADDR=PROXY, headers=headers)
    assert visitor(request) == "203.0.113.9"
