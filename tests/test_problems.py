import pytest
from django.urls import path
from django.views.decorators.csrf import csrf_exempt
from rest_framework.views import APIView

from voishy.problems import Problem
from voishy.web_urls import handler400, handler404, handler500  # noqa: F401

NEXT = {}


class Raise(APIView):
    authentication_classes = ()

    def post(self, request):
        len(request.data)  # reads the form
        raise NEXT["error"]


@csrf_exempt
def broken(request):
    raise NEXT["error"]


urlpatterns = [path("raise", Raise.as_view()), path("broken", broken)]
pytestmark = pytest.mark.urls(__name__)


def code(answer):
    assert answer.headers["content-type"] == "application/problem+json"
    assert answer.json()["status"] == answer.status_code
    return answer.status_code, answer.json()["code"]


def test_a_problem_has_the_usual_shape(web):
    NEXT["error"] = Problem("text_empty", "Send words.")
    answer = web.post("/raise")
    assert code(answer) == (422, "text_empty")
    assert answer.json() == {
        "title": "The text has no words",
        "status": 422,
        "detail": "Send words.",
        "code": "text_empty",
    }


def test_words_and_a_wait_are_sent_too(web):
    NEXT["error"] = Problem("unknown_words", "Not known.", words=["blorpt"], retry_after=7)
    answer = web.post("/raise")
    assert answer.json()["words"] == ["blorpt"] and answer.headers["retry-after"] == "7"


@pytest.mark.parametrize("path", ["/raise", "/broken"])
def test_an_unexpected_error_tells_nothing(web, caplog, path):
    NEXT["error"] = RuntimeError("secret text")
    answer = web.post(path)
    assert code(answer) == (500, "internal_error")
    assert "secret" not in answer.text and "secret" not in caplog.text
    assert "RuntimeError" in caplog.text


@pytest.mark.parametrize(("path", "status"), [("/nothing", 404), ("/raise", 405)])
def test_other_errors_have_the_same_shape(web, path, status):
    assert code(web.get(path)) == (status, "invalid_request")


def test_a_broken_form_is_an_invalid_request(web):
    kind = {"content-type": "multipart/form-data"}  # without its boundary
    assert code(web.post("/raise", content=b"x", headers=kind)) == (422, "invalid_request")


def test_a_large_upload_is_refused(web):
    answer = web.post("/raise", content=b"0" * 3_000_001)
    assert code(answer) == (413, "upload_too_large")


def test_an_upload_without_a_size_is_refused(web):
    assert code(web.post("/raise", content=iter([b"0"]))) == (411, "invalid_request")


def test_an_unknown_host_is_refused(web, caplog):
    answer = web.post("/raise", headers={"host": "evil.example"})
    assert code(answer) == (400, "invalid_request")
    assert "evil" not in caplog.text
