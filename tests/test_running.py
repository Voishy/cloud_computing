import asyncio
import logging
import socket
import threading
import time
from pathlib import Path

import httpx2
import uvicorn
from conftest import make_audio
from fastapi.testclient import TestClient
from uvicorn.middleware.proxy_headers import ProxyHeadersMiddleware

from voishy.scorer.base import FakeScorer
from voishy_api.app import create_app
from voishy_api.settings import Settings


def ask(client, text="secret sentence", **options):
    files = {"audio": make_audio()}
    return client.post("/v1/scores", files=files, data={"text": text}, **options)


def code(answer):
    return answer.status_code, answer.json()["code"]


class Slow(FakeScorer):
    def __init__(self):
        self.gate = threading.Event()

    def load(self):
        self.gate.wait(10)


def test_the_server_says_when_the_model_is_loaded():
    scorer = Slow()
    with TestClient(create_app(scorer)) as client:
        answer = client.get("/health")
        assert (answer.status_code, answer.json()["status"]) == (503, "loading")
        answer = ask(client)
        assert code(answer) == (503, "server_busy") and int(answer.headers["retry-after"]) > 0
        scorer.gate.set()
        for _ in range(500):
            if client.get("/health").status_code == 200:
                break
        assert ask(client).status_code == 200


def test_too_many_requests_and_a_forged_address():
    settings = Settings(per_minute=2)
    with TestClient(create_app(FakeScorer(), settings)) as client:
        client.get("/health")
        answers = [ask(client, headers={"x-forwarded-for": f"9.9.9.{i}"}) for i in range(3)]
    assert [a.status_code for a in answers] == [200, 200, 429]
    assert code(answers[2]) == (429, "too_many_requests")
    assert 0 < int(answers[2].headers["retry-after"]) <= 60


def test_a_mistake_does_not_cost_a_turn():
    with TestClient(create_app(FakeScorer(), Settings(per_minute=1))) as client:
        assert code(ask(client, "...")) == (422, "text_empty")
        assert ask(client).status_code == 200


def test_a_full_queue_is_busy_and_costs_no_turn():
    class Blocked(FakeScorer):
        started, gate = threading.Event(), threading.Event()

        def score(self, wav, text):
            self.started.set()
            self.gate.wait(10)
            return super().score(wav, text)

    scorer = Blocked()
    with TestClient(create_app(scorer, Settings(waiting=0, per_minute=2))) as client:
        first = threading.Thread(target=ask, args=(client,))
        first.start()
        assert scorer.started.wait(10)
        for _ in range(3):
            assert code(ask(client)) == (503, "server_busy")
        scorer.gate.set()
        first.join()
        assert ask(client).status_code == 200


def test_logs_hold_no_text_and_no_address(caplog):
    caplog.set_level(logging.DEBUG)
    with TestClient(create_app(FakeScorer()), client=("203.0.113.9", 1)) as client:
        ask(client)
        ask(client, "secret blorpt")
    lines = [r.getMessage() for r in caplog.records if r.name == "voishy"]
    assert any("200" in line for line in lines)
    assert any("422 unknown_words" in line for line in lines)
    assert "secret" not in str(lines) and "203.0.113" not in str(lines)


def test_settings_come_from_the_environment(monkeypatch):
    monkeypatch.setenv("VOISHY_PER_DAY", "7")
    assert Settings.from_environment().per_day == 7
    assert Settings.from_environment().per_minute == 10


def test_the_log_names_every_kind_of_error(caplog):
    caplog.set_level(logging.INFO)
    with TestClient(create_app(FakeScorer())) as client:
        client.post("/v1/scores")
        client.post("/v1/scores", files={"audio": b"0" * 3_100_000}, data={"text": "sea"})
    lines = str([r.getMessage() for r in caplog.records if r.name == "voishy"])
    assert "422 invalid_request" in lines and "413 upload_too_large" in lines


def test_nobody_is_scored_after_leaving_the_queue():
    class Blocked(FakeScorer):
        started, gate, texts = threading.Event(), threading.Event(), []

        def score(self, wav, text):
            self.texts.append(text)
            self.started.set()
            self.gate.wait(10)
            return super().score(wav, text)

    scorer = Blocked()
    # A real server: the test client cannot hang up.
    server = uvicorn.Server(uvicorn.Config(create_app(scorer), log_config=None))
    with socket.socket() as door:
        door.bind(("127.0.0.1", 0))
        running = threading.Thread(target=server.run, kwargs={"sockets": [door]})
        running.start()
        url = f"http://127.0.0.1:{door.getsockname()[1]}/v1/scores"

        def send(text, seconds):
            files = {"audio": make_audio()}
            return httpx2.post(url, files=files, data={"text": text}, timeout=seconds)

        try:
            first = threading.Thread(target=send, args=("first", 20))
            first.start()
            assert scorer.started.wait(10)
            try:
                send("gone", 1)
            except httpx2.ReadTimeout:
                pass
            time.sleep(0.3)
            scorer.gate.set()
            first.join()
            assert send("last", 10).status_code == 200
        finally:
            scorer.gate.set()
            server.should_exit = True
            running.join()
    assert scorer.texts == ["first", "last"]


def test_a_visitor_on_the_local_network_cannot_forge_an_address():
    """The proxy adds the visitor's address at the end. Only the proxy itself may be skipped."""
    compose = (Path(__file__).parents[1] / "compose.yaml").read_text()
    trusted = compose.split("FORWARDED_ALLOW_IPS: ")[1].split("\n")[0].strip()
    seen = []

    async def app(scope, receive, send):
        seen.append(scope["client"][0])

    async def ask_as(visitor):
        headers = [(b"x-forwarded-for", f"9.9.9.9, {visitor}".encode())]
        scope = {"type": "http", "client": ("172.31.250.1", 1), "headers": headers}
        await ProxyHeadersMiddleware(app, trusted)(scope, None, None)

    for visitor in ("192.168.1.5", "172.16.0.9", "10.0.0.7", "203.0.113.9"):
        asyncio.run(ask_as(visitor))
    assert seen == ["192.168.1.5", "172.16.0.9", "10.0.0.7", "203.0.113.9"]
