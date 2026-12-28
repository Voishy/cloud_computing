import threading
from datetime import timedelta

import pytest
from django.db import connection
from django.utils import timezone
from test_scores import ask, code

from voishy import web_urls
from voishy.devices import accounts
from voishy.devices.models import Phone

NUMBER = "9f86d081884c7d65"


def sign_up(web, number=NUMBER, **options):
    return web.post("/v1/devices", json={"number": number}, **options)


def with_key(key):
    return {"headers": {"authorization": f"Bearer {key}"}}


def test_a_new_phone_gets_a_key(web):
    answer = sign_up(web)
    assert answer.status_code == 201
    key = answer.json()["key"]
    assert answer.json() == {"key": key, "nickname": "", "blocked": False}
    assert len(key) >= 40
    assert web.get("/v1/device", **with_key(key)).json() == {"nickname": ""}


def test_the_same_number_finds_the_account_again(web):
    old = sign_up(web).json()["key"]
    web.patch("/v1/device", json={"nickname": "Sari"}, **with_key(old))
    again = sign_up(web).json()
    assert again["nickname"] == "Sari" and Phone.objects.count() == 1
    assert code(web.get("/v1/device", **with_key(old))) == (401, "device_unknown")
    assert web.get("/v1/device", **with_key(again["key"])).status_code == 200


def test_only_fingerprints_are_stored(web):
    key = sign_up(web).json()["key"]
    stored = str(Phone.objects.values().get())
    assert NUMBER not in stored and key not in stored


@pytest.mark.parametrize(
    "number",
    ["", "1234567", "a" * 65, "has space", "abcdefgh\n", "9774d56d682e549c", "0" * 16, None, ["a"]],
)
def test_a_useless_number_is_refused(web, number):
    assert code(sign_up(web, number)) == (422, "invalid_request")
    assert not Phone.objects.exists()


@pytest.mark.parametrize("body", [{"content": b"{"}, {"json": [1]}, {"json": {}}, {"content": b""}])
def test_a_broken_sign_up_is_refused(web, body):
    answer = web.post("/v1/devices", headers={"content-type": "application/json"}, **body)
    assert code(answer) == (422, "invalid_request")


@pytest.mark.parametrize("header", [None, "", "Bearer", "Bearer wrong", "Bearer é", "Basic x"])
def test_without_a_valid_key(web, header):
    headers = {} if header is None else {"authorization": header.encode()}
    for answer in (web.get("/v1/device", headers=headers), ask(web, headers=headers)):
        assert code(answer) == (401, "device_unknown")
        assert answer.headers["www-authenticate"] == "Bearer"


def test_every_v1_address_needs_a_key(web):
    paths = [str(p.pattern) for p in web_urls.urlpatterns]
    paths = ["/" + p.replace("<int:number>", "1") for p in paths if p.startswith("v1/")]
    assert len(paths) >= 3
    for path in set(paths) - {"/v1/devices"}:
        for method in ("GET", "POST", "PATCH", "DELETE"):
            assert code(web.request(method, path)) == (401, "device_unknown"), path


def test_nickname(client):
    answer = client.patch("/v1/device", json={"nickname": "  Sari  "})
    assert answer.json() == {"nickname": "Sari"}
    assert client.get("/v1/device").json() == {"nickname": "Sari"}
    for wrong in ("a" * 31, None, "a\0b"):
        refused = client.patch("/v1/device", json={"nickname": wrong})
        assert code(refused) == (422, "invalid_request")
    assert client.patch("/v1/device", json={"nickname": ""}).json() == {"nickname": ""}


def test_deleting_leaves_nothing(client):
    assert client.delete("/v1/device").status_code == 204
    assert code(client.get("/v1/device")) == (401, "device_unknown")
    assert not Phone.objects.exists()


def test_a_blocked_phone_can_only_delete(web):
    key = with_key(sign_up(web).json()["key"])
    web.patch("/v1/device", json={"nickname": "Sari"}, **key)
    Phone.objects.update(blocked=True, daily_limit=7)
    for answer in (web.get("/v1/device", **key), ask(web, **key)):
        assert code(answer) == (403, "device_blocked")
    assert code(web.patch("/v1/device", json={"nickname": "x"}, **key)) == (403, "device_blocked")
    assert web.delete("/v1/device", **key).status_code == 204
    left = {name: value for name, value in Phone.objects.values().get().items() if value}
    assert set(left) == {"id", "number_hash", "blocked"}


def test_a_block_survives_deleting_and_registering(web):
    key = with_key(sign_up(web).json()["key"])
    Phone.objects.update(blocked=True)
    web.delete("/v1/device", **key)
    again = sign_up(web).json()
    assert again["blocked"] is True
    assert code(web.get("/v1/device", **with_key(again["key"]))) == (403, "device_blocked")


def test_the_limit_of_a_phone(client):
    Phone.objects.update(daily_limit=1)
    assert ask(client).status_code == 200
    refused = ask(client)
    assert code(refused) == (429, "too_many_requests")
    assert 0 < int(refused.headers["retry-after"]) <= 86_400
    Phone.objects.update(used_on=timezone.now().date() - timedelta(days=1))
    assert ask(client).status_code == 200


def test_the_usual_limit_of_a_phone(client, settings):
    settings.VOISHY = settings.VOISHY | {"per_phone": 1}
    assert [ask(client).status_code for _ in range(2)] == [200, 429]
    Phone.objects.update(daily_limit=0)  # nought is a limit too
    assert ask(client).status_code == 429


def test_the_limit_of_one_phone_does_not_touch_another(client, register):
    Phone.objects.update(daily_limit=1)
    ask(client)
    assert ask(register("another-phone")).status_code == 200


def test_the_address_limit_wins_over_a_higher_phone_limit(serve):
    client = serve(per_day=1)
    Phone.objects.update(daily_limit=1000)
    assert [ask(client).status_code for _ in range(2)] == [200, 429]
    assert Phone.objects.get().used == 1  # the refused one costs the phone nothing


def test_a_mistake_costs_the_phone_nothing(client):
    assert ask(client, audio=b"no sound").status_code == 415
    assert Phone.objects.get().used == 0


def test_a_turn_given_back_after_midnight_changes_nothing(db):
    phone, _ = accounts.register(NUMBER)
    assert accounts.take_turn(phone) is None
    Phone.objects.update(used_on=timezone.now().date() + timedelta(days=1), used=3)
    accounts.give_turn_back(phone)
    assert Phone.objects.get().used == 3


def test_ten_new_accounts_a_day_for_each_address(web):
    answers = [sign_up(web, f"phone-number-{i}") for i in range(11)]
    assert [a.status_code for a in answers] == [201] * 10 + [429]
    assert code(answers[-1]) == (429, "too_many_requests")
    assert int(answers[-1].headers["retry-after"]) > 60
    # A phone that is known makes no new account.
    assert sign_up(web, "phone-number-3").status_code == 201


def test_sixty_requests_a_minute_for_everything_else(client, web):
    assert {client.get("/v1/device").status_code for _ in range(59)} == {200}
    assert web.get("/v1/device").status_code == 401  # this one counts as well
    refused = client.get("/v1/device")
    assert code(refused) == (429, "too_many_requests")
    assert 0 < int(refused.headers["retry-after"]) <= 60
    assert ask(client).status_code == 200  # has limits of its own
    assert client.get("/health").status_code == 200


def test_the_day_of_the_last_use_is_kept(client):
    today = timezone.now().date()
    Phone.objects.update(first_seen=today - timedelta(days=9), last_seen=today - timedelta(days=9))
    client.get("/v1/device")
    phone = Phone.objects.get()
    assert (phone.first_seen, phone.last_seen) == (today - timedelta(days=9), today)


def test_a_phone_deleted_just_before_its_turn(client, monkeypatch):
    phone = Phone.objects.get()
    Phone.objects.all().delete()
    monkeypatch.setattr(accounts, "find", lambda key: phone)
    assert code(ask(client)) == (401, "device_unknown")


def test_a_block_that_comes_just_before_the_deletion_stays(db):
    phone, _ = accounts.register(NUMBER)
    Phone.objects.update(blocked=True)  # `phone` does not know it yet
    accounts.forget(phone)
    assert Phone.objects.get().blocked
    accounts.forget(phone)  # the same request once more
    assert Phone.objects.count() == 1


@pytest.mark.django_db(transaction=True)
def test_signing_up_and_deleting_at_the_same_time():
    failed = []

    def work(change):
        try:
            for _ in range(100):
                change()
        except Exception as error:  # noqa: BLE001 - whatever it is, the app would get a 500
            failed.append(repr(error))
        finally:
            connection.close()

    def delete():
        for phone in Phone.objects.all():
            accounts.forget(phone)

    jobs = [delete, lambda: accounts.register(NUMBER)]
    threads = [threading.Thread(target=work, args=(job,)) for job in jobs]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert not failed
