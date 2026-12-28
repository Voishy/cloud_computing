# Voishy cloud

The server between the Voishy Android app and its [scoring model](https://github.com/Voishy/machine_learning). The app sends one recorded sentence and its text, and gets a score for the sentence, each word and each sound. The server also has articles, movies and a report of the progress for each phone, and a dashboard for the admin.

**Status:** everything in the spec is built. It works with the real beta model, and is not online yet. The app uses it as in the [Android guide](docs/android.md), and [hosting](docs/hosting.md) explains the server. See the [spec](docs/specs/server.md) and why there are [two services](docs/decisions/2026-12-28-two-django-services.md). What came before: [the 2023 version](docs/legacy.md).

## Run it

Write the two secrets once to `.env`, which git ignores. Then start everything:

```bash
python -c "import secrets as s; print(f'VOISHY_SECRET_KEY={s.token_urlsafe(50)}\nVOISHY_DB_PASSWORD={s.token_urlsafe(24)}')" >> .env
docker compose up -d --build
curl -H "Content-Type: application/json" -d '{"number": "any-long-number-for-a-try"}' localhost:8000/v1/devices  # gives a key
curl -H "Authorization: Bearer <key>" -F audio=@recording.wav -F "text=She sells sea shells" localhost:8000/v1/scores
```

The first build downloads about 3 GB. For work on the app, a [fake scorer](compose.fake.yaml) needs none of that.

`/docs` is Swagger UI, `/redoc` is the same reference to read, and `/openapi.json` is the contract.

## Test it

```bash
docker run -d --name voishy-test-db -p 127.0.0.1:5433:5432 -e POSTGRES_USER=voishy -e POSTGRES_DB=voishy -e POSTGRES_PASSWORD=only-for-tests postgres:17-alpine
pip install -e .[dev]
pytest -q
```

The contract is [openapi.json](openapi.json). After a change to the API, write it again with `python manage.py spectacular --format openapi-json --file openapi.json`. This needs the two secrets, and any value will do.

The working rules are those of the [machine learning repo](https://github.com/Voishy/machine_learning/blob/main/docs/methodology.md). Most code in this repo is written with Claude (an AI coding agent) and reviewed by Nabiel Setiawan.
