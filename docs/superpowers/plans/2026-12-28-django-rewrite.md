# Rewrite in Django, steps 1 to 4: implementation plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** `POST /v1/scores` and `GET /health` work exactly as today, but on Django, as two services with PostgreSQL ready for the next steps.

**Architecture:** One package, `src/voishy`, started in two roles. `web` talks to the app and owns the limits. `scorer` owns the queue, the WAV check and the model. The new code grows next to `voishy_api`, which keeps working until task 4 removes it.

**Tech stack:** Python 3.12, Django 5.2, Django REST Framework, drf-spectacular, httpx2, psycopg 3, PostgreSQL 17, gunicorn, pytest-django.

**Spec:** [server.md](../../specs/server.md), and [scoring-api.md](../../specs/scoring-api.md) for the contract. Tasks 1 to 4 are steps 1 to 4 of its order. Steps 5 to 11 get their own plans.

## Global constraints

- `tests/acceptance/` does not change. `.github/workflows/ci.yml` changes once, in task 1.
- One pull request for each task, at most 400 lines without generated files. Branch `feat/v-19-<slug>`, title `type(scope): lowercase description`, body `Refs: V-19`. Author KonekkoNekko. No AI attribution. Ask Nabiel before each push, and run gitleaks first.
- No recording on a disk, no text or address in a log, no key in the repo.
- Upload at most 3,000,000 bytes, 15 seconds, 30 words, 500 characters. One scoring at a time and 2 waiting.
- Limits: 10 a minute and 300 a day for each address, 500 a day all together.
- Tests must run on Windows too. gunicorn does not, so only the Docker checks use it.
- Every task ends green: `pytest -q`, `ruff check .`, `ruff format --check .`, `pyright`.

## Modules

Each one hides much behind few names. Tests use the same names as the callers.

| Module | Interface | Hides |
|---|---|---|
| `voishy/problems.py` | `Problem(code, detail, *, status, words, retry_after)`, `Guard`, `answer` | Every error shape, the size limit, what the log may say |
| `voishy/scorer/desk.py` | `Desk(scorer, waiting)`: `start()`, `ready`, `model`, `rate(file, text, deadline)` | WAV check, queue, deadline, the temporary file, loading |
| `voishy/practice/remote.py` | `RemoteScorer(url, transport=None, patience=50)`: `rate(file, text)`, `status()` | HTTP, time limits, a scorer that is off |
| `voishy/practice/limits.py` | `Limiter`: `take(address)`, `give_back(address)` | Days, minutes, IPv6 homes |
| `voishy/practice/visitor.py` | `visitor(request) -> str` | Which proxy may name an address |

There are two seams, and both have two real users: `Scorer` (the fake and the phoneme model), and the transport of `RemoteScorer` (the network, and in tests a call inside the process).

The two services share one error vocabulary: `scorer` answers with the same problem body as `web`, and `RemoteScorer` turns it back into a `Problem`. So `web` never translates errors.

## Findings from a trial on 28 December 2026

- With only `MemoryFileUploadHandler`, uploads up to `FILE_UPLOAD_MAX_MEMORY_SIZE` stay in memory. A larger one would be **dropped silently**, so `Guard` must refuse it first.
- Django reads no body without a `Content-Length`. Without a check, such an upload looks like an empty form.
- gunicorn does not take the visitor's address from `X-Forwarded-For`, unlike uvicorn. `visitor.py` is needed, or all visitors share one limit.
- Django REST Framework runs without the login tables if `UNAUTHENTICATED_USER` is `None`. So no table is made before step 6 adds Voishy's own user table with an email address, which is hard to change later.

## Review focus

1. A visitor who gives up: work whose deadline is over is never started. Task 2.
2. A recording between 2.5 and 3 MB: no file is written in `web`. Task 3.
3. The scorer stops in the middle: the app gets `server_busy`, and no turn is lost. Task 3.
4. Text with curly quotes, emoji and line breaks: the positions are the same after the hop between the services. Task 3.
5. An unexpected error in either service: the log holds the type of the error, never its message or the text. Tasks 1 and 2.

---

### Task 1: Django starts, with a database

Branch `feat/v-19-django-start`. Title `feat(api): start the django server with a database`.

**Files:**
- Create: `manage.py`, `src/voishy/__init__.py`, `src/voishy/settings.py`, `src/voishy/wsgi.py`, `src/voishy/web_urls.py`, `src/voishy/problems.py`, `src/voishy/live.py`, `compose.next.yaml`, `Dockerfile.next`
- Modify: `pyproject.toml`, `constraints.txt`, `README.md`, `.dockerignore` (it must let `manage.py` through), `.github/workflows/ci.yml`
- Test: `tests/test_problems.py`, `tests/test_live.py`

**Interfaces:**
- Produces: `Problem`, with `.body: dict` and `.headers: dict[str, str]`. `answer(error: Exception, context: dict) -> Response` is the exception handler of Django REST Framework. `Guard` is the first middleware.
- Produces: the settings `VOISHY: dict` with `max_upload_bytes`, `max_seconds`, `max_words`, `max_characters`, `waiting`, `per_minute`, `per_day`, `total_per_day`. The last four come from `VOISHY_WAITING` and so on, as today.
- Produces: `VOISHY_ROLE=web|scorer` picks `voishy.web_urls` or `voishy.scorer_urls`.

- [ ] **Step 1: Write the failing tests**

`tests/test_problems.py`, against a small test-only URL list with a view that raises what the test asks for:

```python
def test_a_problem_has_the_usual_shape(web):          # Problem("text_empty", "Send words.")
    assert answer.status_code == 422
    assert answer.headers["content-type"] == "application/problem+json"
    assert answer.json() == {"title": "The text has no words", "status": 422,
                             "detail": "Send words.", "code": "text_empty"}

def test_a_wait_is_sent_as_retry_after(web):          # retry_after=7
    assert answer.headers["retry-after"] == "7"

def test_an_unexpected_error_tells_nothing(web, caplog):   # RuntimeError("secret text")
    assert (answer.status_code, answer.json()["code"]) == (500, "internal_error")
    assert "secret" not in answer.text and "secret" not in caplog.text
    assert "RuntimeError" in caplog.text

@pytest.mark.parametrize(("method", "path", "status"),
                         [("GET", "/nothing", 404), ("GET", "/raise", 405)])
def test_other_errors_have_the_same_shape(web, method, path, status):
    assert (answer.status_code, answer.json()["code"]) == (status, "invalid_request")

def test_a_large_upload_is_refused(web):              # content-length 3_000_001
    assert (answer.status_code, answer.json()["code"]) == (413, "upload_too_large")

def test_an_upload_without_a_size_is_refused(web):    # a body from a generator
    assert (answer.status_code, answer.json()["code"]) == (411, "invalid_request")

def test_an_unknown_host_is_refused(web):             # Host: evil.example
    assert (answer.status_code, answer.json()["code"]) == (400, "invalid_request")
```

`tests/test_live.py`:

```python
@pytest.mark.django_db
def test_live_when_the_database_answers(web):
    assert (answer.status_code, answer.json()) == (200, {"status": "ok"})

def test_not_live_without_the_database(web, monkeypatch):   # the cursor raises OperationalError
    assert (answer.status_code, answer.json()["code"]) == (503, "server_busy")
```

`web` is an `httpx2.Client(transport=httpx2.WSGITransport(app=application, raise_app_exceptions=False), base_url="http://localhost")`, in `tests/conftest.py` next to the old `client`.

- [ ] **Step 2: Run them.** `pytest tests/test_problems.py tests/test_live.py -q`. Expected: errors, there is no module `voishy`.

- [ ] **Step 3: Dependencies.** In `pyproject.toml` add `django>=5.2,<5.3`, `djangorestframework>=3.18`, `drf-spectacular>=0.30`, `httpx2>=2.18`, `psycopg[binary]>=3.3` and `gunicorn>=27`. In `dev` add `pytest-django>=4.14`, `django-stubs>=5.2,<5.3` and `djangorestframework-stubs>=3.18`. Set `DJANGO_SETTINGS_MODULE = "voishy.settings"` for pytest. Add the same packages with exact versions to `constraints.txt`.

- [ ] **Step 4: `settings.py`.** No `django.contrib` app is installed yet. The values that matter:

| Setting | Value |
|---|---|
| `SECRET_KEY` | From `VOISHY_SECRET_KEY`. Without it Django stops, except in tests |
| `ALLOWED_HOSTS` | From `VOISHY_HOSTS`, default `localhost,127.0.0.1,10.0.2.2,scorer` |
| `DATABASES` | PostgreSQL from `VOISHY_DB_HOST`, `_PORT`, `_NAME`, `_USER`, `_PASSWORD`. Only for the role `web` |
| `MIDDLEWARE` | `voishy.problems.Guard`, `SecurityMiddleware`, `CommonMiddleware` |
| `FILE_UPLOAD_HANDLERS` | Only `MemoryFileUploadHandler` |
| `FILE_UPLOAD_MAX_MEMORY_SIZE`, `DATA_UPLOAD_MAX_MEMORY_SIZE` | 3,100,000 |
| `APPEND_SLASH` | `False` |
| `REST_FRAMEWORK` | JSON answers only, `EXCEPTION_HANDLER` is `voishy.problems.answer`, `UNAUTHENTICATED_USER` is `None`, no authentication or permission classes |
| `LOGGING` | `voishy` at INFO to the console. `django.request` is silent, because its log can hold user text |

- [ ] **Step 5: `problems.py`.** Move the codes, statuses, titles and texts from `voishy_api/errors.py` unchanged. `Guard` refuses by `Content-Length`, refuses a chunked body with 411, and turns any other escaped error into `internal_error`. It lets paths below `/internal/` pass the size limit, because the inner form is a little larger than the outer one. A 400 inside a form stays 422, as today. An unknown host is 400.

- [ ] **Step 6: `live.py`.** `GET /live` runs `SELECT 1`. It is for Docker only. The contract's `/health` comes in task 3.

- [ ] **Step 7: Database for tests.** `compose.next.yaml` has `database` (`postgres:17-alpine`, a named volume, port `127.0.0.1:5433`, 256 MB) and `web`, both with secrets from `.env`. Tests use the same settings with fixed test values, set in `tests/conftest.py`. The README gets the command that writes random values to `.env`, which is already ignored by git. Check that with `git check-ignore .env`.

- [ ] **Step 8: Run the tests.** `docker compose -f compose.next.yaml up -d database`, then `pytest -q`. Expected: the 9 new cases and all old tests pass.

- [ ] **Step 9: CI.** In `ci.yml` add the service `postgres:17-alpine` on port 5433 with a health check. Nothing else changes.

- [ ] **Step 10: Docker.** `Dockerfile.next` has a target `web`: Python slim, user `voishy`, no PyTorch, `gunicorn voishy.wsgi --workers 1 --threads 16`, health check on `/live`. Check: `docker compose -f compose.next.yaml up -d --build`, then `curl localhost:8001/live`. Expected: `{"status":"ok"}`, and `docker compose ps` says healthy.

- [ ] **Step 11: Commit.**

---

### Task 2: The scorer service

Branch `feat/v-19-django-scorer`. Title `feat(scorer): run the model as a service of its own`.

**Files:**
- Move: `voishy_api/scoring.py` to `voishy/scorer/base.py`, except `Word` and `find_words`, which go to `voishy/words.py`. `voishy_api/phoneme.py` and `voishy_api/download.py` to `voishy/scorer/`. `Turnstile` and `Busy` from `voishy_api/limits.py` to `voishy/scorer/desk.py`. `voishy_api` imports them from there, so nothing exists twice.
- Create: `src/voishy/scorer/desk.py`, `apps.py`, `views.py`, `src/voishy/scorer_urls.py`
- Modify: `Dockerfile` (the path of `download.py`), `Dockerfile.next`, `compose.next.yaml`, the imports of the old tests
- Test: `tests/test_desk.py`, `tests/test_scorer_service.py`

**Interfaces:**
- Consumes: `Problem` and `Guard` from task 1. `Scorer`, `Rating`, `Unclear` and `UnknownWords`, unchanged.
- Produces: `Desk.rate(file: BinaryIO, text: str, deadline: float) -> Rating`, where `deadline` is a `time.time()` value. It raises only `Problem`.
- Produces: `POST /internal/rate`, form fields `audio` and `text`, header `X-Deadline`. It answers 200 `{"total": 7.9, "words": [8.1], "sounds": [[["S", 8.1]]], "model": "fake"}` or a problem body.
- Produces: `GET /internal/status`, always 200, `{"ready": true, "model": "fake"}`.
- Produces: `apps.get_app_config("scorer").desk`, which tests replace.

- [ ] **Step 1: Write the failing tests for `Desk`** in `tests/test_desk.py`:

```python
LATER = lambda: time.time() + 60

def test_a_good_recording_is_rated():
    assert desk.rate(wav(), "she sells", LATER()).total == 7.9

@pytest.mark.parametrize(("audio", "code"), [
    (b"", "not_wav"), (b"this is not audio", "not_wav"), (make_audio(kind="FLAC"), "not_wav"),
    (make_audio(seconds=0.001, rate=1_000_003), "not_wav"), (make_audio(channels=3), "not_wav"),
    (with_values(np.nan), "not_wav"), (with_values(np.inf), "not_wav"),
    (make_audio(seconds=15.1), "recording_too_long")])
def test_an_unusable_recording_is_refused(audio, code): ...

def test_work_whose_time_is_over_is_never_started():
    with pytest.raises(Problem) as problem:
        desk.rate(wav(), "she", time.time() - 1)
    assert problem.value.body["code"] == "server_busy" and scorer.texts == []

def test_time_that_runs_out_in_the_queue_counts_too():      # a blocked scorer, deadline in 0.2 s
    assert scorer.texts == ["first"]

def test_a_full_queue_is_busy_at_once(): ...                 # waiting=0, code server_busy, retry-after 10
def test_two_recordings_are_never_rated_together(): ...      # the most at one time is 1
def test_busy_until_the_model_is_loaded(): ...               # ready False, then True
@pytest.mark.parametrize("ending", [Rating(5, [5], [[("S", 5)]]), RuntimeError("secret text")])
def test_the_recording_is_deleted_after_every_answer(ending): ...
def test_an_error_in_the_model_tells_nothing(caplog): ...    # internal_error, the type in the log only
def test_a_model_that_cannot_load_stops_the_process(monkeypatch): ...   # os.kill gets SIGTERM
```

- [ ] **Step 2: Run them.** `pytest tests/test_desk.py -q`. Expected: errors, there is no `Desk`.

- [ ] **Step 3: Implement `Desk`.** Take the bodies of `_check_recording`, `_ask` and `_load` from `voishy_api/app.py`. The order inside `rate`: WAV check, model ready, a place in the queue, the turn, the deadline, the model. The WAV check needs no place, so a bad file never blocks the queue.

- [ ] **Step 4: Run them.** Expected: all pass.

- [ ] **Step 5: Write the failing tests for the service** in `tests/test_scorer_service.py`:

```python
def test_a_rating_travels_whole(internal): ...               # the body shown under Interfaces
def test_a_refusal_travels_as_a_problem(internal):           # "she blorpt"
    assert (answer.status_code, answer.json()["words"]) == (422, ["blorpt"])
def test_a_missing_or_wrong_deadline_is_an_invalid_request(internal): ...
def test_the_status_names_the_model(internal): ...
def test_web_does_not_have_the_internal_paths(): ...          # resolve("/internal/rate", "voishy.web_urls") raises Resolver404
```

- [ ] **Step 6: Implement the views and `apps.py`.** `VOISHY_SCORER=fake` picks the fake scorer, as today. The model starts to load in `wsgi.py` and only for the role `scorer`, so that `manage.py` and the tests never load it.

- [ ] **Step 7: Run everything.** `pytest -q`. Expected: all pass, the old tests too.

- [ ] **Step 8: Docker.** Add the target `scorer` to `Dockerfile.next`: today's image, but with `gunicorn voishy.wsgi --workers 1 --threads 8`. In `compose.next.yaml` it keeps every restriction of today's `api` (3500 MB, 2 cores, read-only, `/tmp` in memory). It joins only the network `back`, which is `internal: true`, and has no port. Its health check wants `"ready": true`, not only an answer. Check from the container `web` that `http://scorer:8000/internal/status` answers `"ready": true`, and that `curl` from the laptop cannot reach it.

- [ ] **Step 9: Commit.**

---

### Task 3: Scores through the web service

Branch `feat/v-19-django-scores`. Title `feat(api): answer the scoring contract with django`.

**Files:**
- Create: `src/voishy/practice/__init__.py`, `remote.py`, `limits.py` (moved), `visitor.py`, `views.py`, `serializers.py`
- Modify: `src/voishy/web_urls.py`, `tests/conftest.py`, `tests/test_limits.py`, `compose.next.yaml` (the network `front` and the trusted address of today's `compose.yaml`)
- Delete: `tests/test_running.py`, and all of `tests/test_app.py` except `test_openapi_file_is_current`
- Test: `tests/test_remote.py`, `tests/test_visitor.py`, `tests/test_scores.py`, and `tests/acceptance/` as it is

**Interfaces:**
- Consumes: the two internal paths of task 2, `find_words`, `Problem`.
- Produces: `RemoteScorer.rate(file: BinaryIO, text: str) -> tuple[Rating, str]`, the rating and the name of the model. `RemoteScorer.status() -> tuple[bool, str]`. Both only raise `Problem`.
- Produces: `Limiter.give_back(address: str) -> None`.
- Produces: the settings `VOISHY_SCORER_URL`, default `http://scorer:8000`, and `VOISHY_TRUSTED_PROXIES`, default empty.

- [ ] **Step 1: Point the contract tests at Django.** In `conftest.py`, `client` becomes the Django client. Its `RemoteScorer` uses an `httpx2.WSGITransport` to the same process, with a test URL list that holds the paths of both services, and a `Desk(FakeScorer(), waiting=2)`. Each test gets a fresh `Limiter`. Run `pytest tests/acceptance -q`. Expected: FAIL with 404.

- [ ] **Step 2: Write the other failing tests.**

`tests/test_remote.py`:

```python
def test_a_scorer_that_is_off_is_busy(): ...           # ConnectError: server_busy, retry-after 10
def test_a_scorer_that_is_too_slow_is_busy(): ...      # ReadTimeout: server_busy
def test_a_scorer_that_answers_nonsense(): ...         # 502 with HTML: internal_error
def test_the_deadline_is_the_patience(): ...           # X-Deadline is now + 50, within 1 second
@pytest.mark.parametrize("text", ["Let’s re-do SEA!", "😀 she", "she\r\nsells", "she\nsells"])
def test_the_text_arrives_unchanged(text): ...
```

`tests/test_visitor.py`, with the trusted address read from the Compose file, as today:

```python
@pytest.mark.parametrize(("peer", "header", "visitor"), [
    ("172.31.250.1", "203.0.113.9", "203.0.113.9"),
    ("172.31.250.1", "9.9.9.9, 192.168.1.5", "192.168.1.5"),   # the first one is forged
    ("198.51.100.7", "9.9.9.9", "198.51.100.7"),                # not from the proxy
    ("172.31.250.1", None, "172.31.250.1")])
```

`tests/test_limits.py` keeps its cases and gets:

```python
def test_a_turn_given_back_can_be_used_again(clock):     # Limiter(1, 100, 500)
    assert limiter.take("a") is None and limiter.take("a") == 60
    limiter.give_back("a")
    assert limiter.take("a") is None

def test_giving_back_never_helps_somebody_else(clock): ...
```

`tests/test_scores.py`: move every case that is left in `test_app.py` and `test_running.py` to the new `client`, with the same assertions, except the two that the spec changes. For one pull request the old FastAPI code has no tests. Nothing in it changes in that time, and task 4 removes it. New cases:

```python
def test_a_large_recording_never_touches_the_disk(send, monkeypatch):   # 2.9 MB, 15 s, 48 kHz, stereo
    # tempfile raises in web; only the desk may write, to its folder in memory
    assert answer.status_code == 200

def test_a_scorer_that_is_off_costs_no_turn(...): ...    # per_minute=1: 503, then 200 when it is back
def test_a_bad_recording_costs_no_turn(...): ...         # per_minute=1: 415, then 200
def test_an_unclear_recording_costs_a_turn(...): ...     # per_minute=1: 422, then 429
def test_health_is_loading_when_the_scorer_is_off(...): ...   # 503, {"status": "loading", "model": "unknown"}
```

- [ ] **Step 3: Run them.** Expected: FAIL.

- [ ] **Step 4: Implement.** The view: text check, `take`, `rate`, shape the answer. It gives the turn back for `not_wav`, `recording_too_long` and `server_busy`, and for nothing else. That is today's rule. One log line for each request, `scores <status> <code> <seconds> s`, as today. The default for `per_day` becomes 300.

- [ ] **Step 5: Run everything.** `pytest -q`. Expected: all pass, and `git diff origin/main -- tests/acceptance` is empty.

- [ ] **Step 6: Commit.**

---

### Task 4: The switch

Branch `feat/v-19-django-switch`. Title `feat(api)!: run the server on django`.

**Files:**
- Delete: `src/voishy_api/`, `Dockerfile`, `compose.yaml`, `tests/test_app.py`
- Rename: `Dockerfile.next` to `Dockerfile`, `compose.next.yaml` to `compose.yaml`
- Modify: `pyproject.toml`, `constraints.txt`, `openapi.json` (generated), `README.md`, `docs/hosting.md`, `docs/android.md`, `docs/specs/scoring-api.md`, `CONTEXT.md`
- Test: `tests/test_openapi.py`

- [ ] **Step 1: Write the failing test.** `test_openapi_file_is_current` compares `openapi.json` with the output of drf-spectacular. `test_the_contract_is_still_there` checks that the file names the same paths, answer fields, status codes and error codes as the last version from FastAPI, listed in the test. `/internal/` and `/live` are not in the file.

- [ ] **Step 2: Implement.** Describe the answers with `extend_schema`. The command is `python manage.py spectacular --format openapi-json --file openapi.json`. Swagger UI stays at `/docs`, and Redoc at `/redoc`.

- [ ] **Step 3: Remove FastAPI.** Delete the files, and drop `fastapi`, `uvicorn` and `python-multipart`. Check: `grep -rn -i "fastapi\|uvicorn\|voishy_api" --include=* . ` finds only old plans, decisions and specs.

- [ ] **Step 4: Compose.** `web` takes port `127.0.0.1:${VOISHY_PORT:-8000}` and the network `front` with the trusted address of today. `database` and `scorer` are only in `back`. The database port for tests moves to `compose.dev.yaml`, together with a normal network, because Docker publishes no port from an internal one.

- [ ] **Step 5: Check with the real model.** `docker compose up -d --build`, then with one generated English WAV file:
  - `/health` goes from 503 to 200, and `/v1/scores` gives scores.
  - The scores equal those of today's server for the same file, taken before the switch.
  - `docker compose stop scorer`: `/live` stays 200, `/v1/scores` gives `server_busy`. After `start` it works again.
  - `docker stats` gives the memory of all three. Write it in `docs/hosting.md`, and set the limits of `web` and `database` from it.
  - The logs of all three hold no text and no address.

- [ ] **Step 6: Guides.** `hosting.md`: three containers, the `.env` file, `VOISHY_HOSTS` with the domain name, the database volume that must not be deleted, and Caddy or nginx as today. `android.md`: how to start the fake server now. `CONTEXT.md` gets **Web** and **Scorer service**.

- [ ] **Step 7: Run everything, then commit.**

## After task 4

One separate reviewer reads all four branches against the spec and the review focus, before the last push.
