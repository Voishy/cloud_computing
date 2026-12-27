# Voishy cloud

The server between the Voishy Android app and its [scoring model](https://github.com/Voishy/machine_learning). The app sends one recorded sentence and its text, and gets a score for the sentence, each word and each sound.

**Status:** being rebuilt. See the [spec](docs/specs/scoring-api.md) and the [plan](docs/superpowers/plans/2026-12-27-scoring-api.md). What came before: [the 2023 version](docs/legacy.md).

```bash
pip install -e .[dev]
pytest -q
```

The working rules are those of the [machine learning repo](https://github.com/Voishy/machine_learning/blob/main/docs/methodology.md). Most code in this repo is written with Claude (an AI coding agent) and reviewed by Nabiel Setiawan.
