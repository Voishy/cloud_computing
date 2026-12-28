# Voishy cloud

The server between the Voishy Android app and its [scoring model](https://github.com/Voishy/machine_learning). The app sends one recorded sentence and its text, and gets a score for the sentence, each word and each sound.

**Status:** the API works with the real beta model, and is not online yet. The app uses it as in the [Android guide](docs/android.md), and [hosting](docs/hosting.md) explains the server. See the [spec](docs/specs/scoring-api.md) and the [plan](docs/superpowers/plans/2026-12-27-scoring-api.md). What came before: [the 2023 version](docs/legacy.md).

```bash
pip install -e .[dev]
pytest -q
VOISHY_SCORER=fake uvicorn voishy_api.main:app
curl -F audio=@recording.wav -F "text=She sells sea shells" localhost:8000/v1/scores
```

`docker compose up -d --build` runs it with the real model.

With the server running, `/docs` is Swagger UI, `/redoc` is the same reference to read, and `/openapi.json` is the contract.

**Being built:** the same server in [Django](docs/specs/server.md), in `src/voishy`. Its tests need a database:

```bash
docker run -d --name voishy-test-db -p 127.0.0.1:5433:5432 -e POSTGRES_USER=voishy -e POSTGRES_DB=voishy -e POSTGRES_PASSWORD=only-for-tests postgres:17-alpine
```

To run it with Docker, write its two secrets once to `.env`, which git ignores. Then start it on port 8001:

```bash
python -c "import secrets as s; print(f'VOISHY_SECRET_KEY={s.token_urlsafe(50)}\nVOISHY_DB_PASSWORD={s.token_urlsafe(24)}')" >> .env
docker compose -f compose.next.yaml up -d --build
```

The contract is [openapi.json](openapi.json). After a change to the API, write it again with `python manage.py spectacular --format openapi-json --file openapi.json`. This needs the two secrets, and any value will do.

The working rules are those of the [machine learning repo](https://github.com/Voishy/machine_learning/blob/main/docs/methodology.md). Most code in this repo is written with Claude (an AI coding agent) and reviewed by Nabiel Setiawan.
