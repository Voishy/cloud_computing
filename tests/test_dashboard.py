import logging
import time

import pytest
from axes.models import AccessAttempt, AccessFailureLog, AccessLog
from django.contrib.admin.models import LogEntry
from django.contrib.auth import get_user_model
from django.test import Client
from test_scores import ask, code
from test_start import start

from voishy.devices import accounts
from voishy.devices.models import Phone

EMAIL, PASSWORD = "admin@example.com", "correct horse battery"


@pytest.fixture
def nabiel(db):
    return get_user_model().objects.create_superuser(email="Admin@Example.com", password=PASSWORD)


def sign_in(email=EMAIL, password=PASSWORD, address="203.0.113.5"):
    form = {"username": email, "password": password}
    return Client(REMOTE_ADDR=address).post("/admin/login/?next=/admin/", form)


@pytest.mark.parametrize("email", [EMAIL, "ADMIN@example.COM", " Admin@example.com "])
def test_sign_in_with_email_in_any_case(nabiel, email):
    answer = sign_in(email)
    assert (answer.status_code, answer["location"]) == (302, "/admin/")


def test_five_wrong_passwords_lock_this_email_and_address(nabiel):
    # Other capitals are no way around it.
    tries = [sign_in(e, "wrong") for e in (EMAIL, EMAIL.upper(), "Admin@example.com", EMAIL, EMAIL)]
    assert [a.status_code for a in tries] == [200, 200, 200, 200, 429]
    assert sign_in().status_code == 429
    assert sign_in(address="198.51.100.7").status_code == 302


def test_the_lock_ends_after_15_minutes_whatever_is_tried(nabiel, monkeypatch):
    for _ in range(5):
        sign_in(password="wrong")
    now = time.time()
    monkeypatch.setattr(time, "time", lambda: now + 14 * 60)
    assert sign_in().status_code == 429
    monkeypatch.setattr(time, "time", lambda: now + 15 * 60 + 1)
    assert sign_in().status_code == 302


def test_no_address_and_no_email_is_kept(nabiel, caplog):
    caplog.set_level(logging.DEBUG)
    for _ in range(6):
        sign_in(password="wrong")
    for model in (AccessAttempt, AccessFailureLog, AccessLog):
        assert not model.objects.exists()
    assert "203.0.113.5" not in caplog.text and EMAIL not in caplog.text


def test_a_phone_key_does_not_open_the_dashboard(client):
    answer = client.get("/admin/")
    assert answer.status_code == 302 and "/admin/login/" in answer.headers["location"]


def test_the_admin_is_no_phone(admin):
    assert code(admin.get("/v1/device")) == (401, "device_unknown")


def test_the_address_without_its_last_slash(web):
    assert web.get("/admin").headers["location"] == "/admin/"


def test_find_block_and_change_the_limit_of_a_phone(admin, client):
    client.patch("/v1/device", json={"nickname": "Sari"})
    other, _ = accounts.register("another-phone")
    phone = Phone.objects.exclude(pk=other.pk).get()
    found = admin.get("/admin/devices/phone/?q=sari").content.decode()
    assert f"/phone/{phone.pk}/" in found and f"/phone/{other.pk}/" not in found

    page = f"/admin/devices/phone/{phone.pk}/change/"
    assert admin.post(page, {"daily_limit": "1"}).status_code == 302
    assert [ask(client).status_code for _ in range(2)] == [200, 429]
    ticked = {"action": "block", "_selected_action": [phone.pk]}
    assert admin.post("/admin/devices/phone/", ticked).status_code == 302
    assert code(client.get("/v1/device")) == (403, "device_blocked")
    assert admin.post("/admin/devices/phone/", ticked | {"action": "unblock"}).status_code == 302
    assert client.get("/v1/device").status_code == 200

    changes = [entry.get_change_message() for entry in LogEntry.objects.order_by("pk")]
    assert changes == ["Changed Scores a day.", "Blocked.", "Unblocked."]
    assert "Sari" not in str(LogEntry.objects.values())  # the log outlives the account


def test_deleting_a_phone(admin, client):
    phone = Phone.objects.get()
    answer = admin.post(f"/admin/devices/phone/{phone.pk}/delete/", {"post": "yes"})
    assert answer.status_code == 302 and not Phone.objects.exists()


def test_the_fingerprints_are_not_shown_and_phones_are_not_made_by_hand(admin, client):
    phone = Phone.objects.get()
    page = admin.get(f"/admin/devices/phone/{phone.pk}/change/").content.decode()
    assert phone.number_hash not in page and phone.key_hash not in page
    assert admin.get("/admin/devices/phone/add/").status_code == 403


def test_the_scorer_has_no_dashboard_and_no_database():
    ask_for = (
        "import voishy.wsgi; from django.db import connection;"
        "from django.test import Client;"
        "print(connection.vendor, Client().get('/admin/').status_code)"
    )
    started = start(ask_for, VOISHY_ROLE="scorer", VOISHY_SCORER="fake", VOISHY_HOSTS="testserver")
    assert started.stdout.split() == ["unknown", "404"], started.stderr


def test_cookies_only_travel_over_https_when_there_is_a_domain():
    show = (
        "from django.conf import settings as s;"
        "print(s.SESSION_COOKIE_SECURE, s.CSRF_COOKIE_SECURE, s.CSRF_TRUSTED_ORIGINS)"
    )
    assert start(show, VOISHY_HOSTS="").stdout.strip() == "False False []"
    with_domain = start(show, VOISHY_HOSTS="voishy.example.com").stdout.strip()
    assert with_domain == "True True ['https://voishy.example.com']"


def test_a_home_with_many_ipv6_addresses_is_locked_as_one(nabiel):
    tries = [sign_in(password="wrong", address=f"2001:db8:1:2::{i}") for i in range(5)]
    assert tries[-1].status_code == 429
    assert sign_in(address="2001:db8:1:2:ffff::9").status_code == 429
    assert sign_in(address="2001:db8:1:3::1").status_code == 302


def test_trying_many_emails_is_slowed_down(nabiel):
    """Each try costs the server a slow password hash."""
    tries = [sign_in(f"{i}@example.com", "wrong").status_code for i in range(11)]
    assert tries == [200] * 10 + [429]
    assert sign_in(address="198.51.100.7").status_code == 302


def test_the_dashboard_shows_no_lists_that_are_always_empty(admin):
    page = admin.get("/admin/").content.decode()
    assert "Phones" in page and "Access" not in page and "Groups" not in page
