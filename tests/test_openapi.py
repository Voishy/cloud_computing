import json
from pathlib import Path

from drf_spectacular.generators import SchemaGenerator

SAVED = json.loads((Path(__file__).parents[1] / "openapi.json").read_text(encoding="utf-8"))


def test_openapi_file_is_current():
    now = json.loads(json.dumps(SchemaGenerator().get_schema(public=True)))
    assert now == SAVED, (
        "run: python manage.py spectacular --format openapi-json --file openapi.json"
    )


def fields(name):
    schema = SAVED["components"]["schemas"][name]
    return set(schema["properties"]), set(schema["required"])


def test_the_contract_with_the_app_is_still_whole():
    """What the file promised before the move to Django."""
    assert {"/health", "/v1/scores"} <= set(SAVED["paths"])
    assert not {path for path in SAVED["paths"] if "internal" in path or "live" in path}
    post = SAVED["paths"]["/v1/scores"]["post"]
    codes = {
        "401": ["device_unknown"],
        "403": ["device_blocked"],
        "411": ["invalid_request"],
        "413": ["upload_too_large"],
        "415": ["not_wav"],
        "422": [
            "recording_too_long",
            "text_too_long",
            "text_empty",
            "unknown_words",
            "recording_unclear",
            "invalid_request",
        ],
        "429": ["too_many_requests"],
        "500": ["internal_error"],
        "503": ["server_busy"],
    }
    assert set(post["responses"]) == {"200", *codes}
    for status, names in codes.items():
        answer = post["responses"][status]
        assert all(f"`{name}`" in answer["description"] for name in names)
        assert list(answer["content"]) == ["application/problem+json"]
    assert list(post["requestBody"]["content"]) == ["multipart/form-data"]
    everything = {"score", "words", "model"}
    assert fields("Scores") == (everything, everything)
    everything = {"text", "start", "end", "score", "needs_practice", "sounds"}
    assert fields("WordScore") == (everything, everything)
    assert fields("SoundScore") == ({"sound", "score"}, {"sound", "score"})
    always = {"title", "status", "detail", "code"}
    assert fields("ProblemBody") == (always | {"words"}, always)


def test_the_pages_for_developers(web):
    for path in ("/docs", "/redoc"):
        answer = web.get(path)
        assert answer.status_code == 200 and "/openapi.json" in answer.text
    assert web.get("/openapi.json").json() == SAVED


def test_the_nickname_is_needed_to_change_it():
    body = SAVED["paths"]["/v1/device"]["patch"]["requestBody"]
    assert body["content"]["application/json"]["schema"]["$ref"].endswith("/AccountRequest")
    assert fields("AccountRequest") == ({"nickname"}, {"nickname"})
