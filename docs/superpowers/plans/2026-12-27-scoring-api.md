# Scoring API Implementation Plan (V-02, V-06, V-10, V-16, V-17, V-23)

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A tested server that lets the future Android app use the scoring model, with a guide for the app.

**Architecture:** One FastAPI app with the model inside, behind a small `Scorer` interface with a fake for tests and for app development. The model package comes from the `machine_learning` repo at a fixed commit, after a change there that lowers its memory use.

**Tech Stack:** Python 3.12, FastAPI, uvicorn, python-multipart, soundfile, `voishy-scoring[phoneme]`, pytest, ruff, pyright, pip-audit, Docker.

**Spec:** `docs/specs/scoring-api.md`

## Approvals

Approving this plan is Nabiel's yes to these. Anything else is asked first.

| # | Decision |
|---|---|
| 1 | The spec, with its limits and error codes |
| 2 | New packages: fastapi, uvicorn, python-multipart, httpx2 (tests only) |
| 3 | Claude writes the first CI workflow of this repo. After it is merged, Claude does not edit it |
| 4 | Claude pushes the tag `bangkit-2023` on e5bb096, then deletes the 2023 code and the key file from `main` through a PR |
| 5 | Claude pushes the branches below and opens the PRs. Nabiel reads and merges each one |

Not covered: a real deployment, a licence, rewriting the git history, testing the old key.

## Global Constraints

- One PR is at most 400 changed lines, without generated files and the deleted 2023 code. Branch `<type>/v-NN-<slug>`, title `type(scope): lowercase description`, `Refs: V-NN`, author KonekkoNekko, no AI trailer, squash merge by Nabiel.
- Scores must not change: at most 0.001 difference from the released scorer. The test half of the dataset is not used.
- No audio, text or address is stored or logged. No key or weights file is committed.
- Cost Rp0.

## Review Focus

- A client that disconnects while waiting: its place in the queue is given back.
- An error inside the model: 500 without details, and the next request still works.
- A WAV header that claims another length or format than the content: refused, no crash.
- Curly apostrophes, hyphens and capitals in the text: positions still point at the right letters.
- A forged `X-Forwarded-For` header: ignored unless it comes from the trusted proxy.

---

### Task 1: The model uses less memory (`machine_learning`, `feat/v-13-less-memory`)

**Files:** Modify `src/voishy_scoring/methods/phoneme.py`, `src/voishy_scoring/phoneme/lexicon.py`, `README.md`. Create `src/voishy_scoring/phoneme/compact.py`. Test `tests/test_compact.py`, `tests/test_phoneme.py`, `tests/test_lexicon.py`.

**Interfaces:** Produces `keep_half(model: nn.Module) -> nn.Module`: linear, convolution, normalisation and embedding layers hold 16-bit weights and use 32-bit copies only while they run; parametrised layers and `RatingNetwork.context` stay 32-bit. Produces `UnknownWord.words: list[str]`.

- [ ] **Step 1: Failing tests:** `test_answers_stay_the_same` (tiny `RatingNetwork` and tiny `Wav2Vec2ForCTC`, 16-bit weights, before and after `keep_half`: difference at most 1e-5), `test_weights_are_half_between_calls` (dtype is `float16` after a call, also after a call that raised), `test_loading_leaves_nothing_empty` (no parameter or buffer on the `meta` device), `test_unknown_words_are_listed` (`UnknownWord.words == ["blorpt"]`).
- [ ] **Step 2:** Run them. Expected: FAIL, `compact` and `words` do not exist.
- [ ] **Step 3: Implement.** `load_network` builds the network on the `meta` device and uses `load_state_dict(assign=True)`. Only the CPU path uses `keep_half`; a GPU keeps full 32-bit.
- [ ] **Step 4:** Full suite, ruff and pyright. Expected: all pass.
- [ ] **Step 5: Compare with the released code** on the same 100 training recordings, not in CI. Expected: refusals equal, largest difference at most 0.001, peak at most 3.0 GB. Also measure 15 seconds of audio: at most 3.2 GB. If not, stop and report.
- [ ] **Step 6:** README memory figure, commit `feat(scoring): load the model in less memory`, push, open the PR.

### Task 2: Clean start for this repo (`chore/v-02-clean-start`)

**Files:** Delete `restapifirebase/`. Create `README.md`, `.gitignore`, `pyproject.toml`, `src/voishy_api/__init__.py`, `tests/test_package.py`, `.github/workflows/ci.yml`, `.claude/settings.json`, `docs/legacy.md`, this plan and the spec.

- [ ] **Step 1:** Push the annotated tag `bangkit-2023` on e5bb096. If the session may not push tags, Nabiel gets the one-line command. Check with `git ls-remote --tags origin`.
- [ ] **Step 2:** Delete the 2023 code. `docs/legacy.md` says what it did, its endpoints, the result of the check on 27 December 2026, and where the tag is.
- [ ] **Step 3: CI** on every PR and on `main`: ruff check, ruff format, pyright, pytest, pip-audit, and a gitleaks scan of only the new commits, because the old key stays in the history. `.gitignore` holds `serviceAccountKey.json`, `.env`, `*.safetensors`, `*.wav`.
- [ ] **Step 4:** `.claude/settings.json` as in `machine_learning`: attribution off, no edits to `.github/workflows/` and `tests/acceptance/`.
- [ ] **Step 5:** Run every CI command locally. Expected: green. Push, open the PR.

### Task 3: The contract, a fake server and the app guide (`feat/v-10-api-contract`)

**Files:** Create `src/voishy_api/{app,errors,schemas,scoring,settings}.py`, `openapi.json` (generated), `docs/android.md`, `CONTEXT.md`. Test `tests/acceptance/test_contract.py`, `tests/test_words.py`, `tests/test_openapi.py`.

**Interfaces:**
- `class Scorer(Protocol)`: `model: str`, `score(self, wav: Path, text: str) -> Rating`, raising `Unclear` or `UnknownWords(words)`.
- `Rating(total: float, words: list[float], sounds: list[list[tuple[str, float]]])`.
- `FakeScorer`: fixed scores. The words "blorpt" and "unclear" trigger the two errors, so the app can test them.
- `find_words(text: str) -> list[Word]` with `text`, `start`, `end`.
- `create_app(scorer: Scorer, settings: Settings) -> FastAPI`.

- [ ] **Step 1: Failing acceptance tests**, one for each row of the error table except 429 and 503, and one for the answer in the spec, field by field. Nabiel approves this file in the PR.
- [ ] **Step 2: Failing tests** `test_positions_point_at_the_word` ("Let’s re-do SEA!" gives `let's`, `re`, `do`, `sea`, and each slice of the text matches) and `test_openapi_file_is_current` (`openapi.json` equals `app.openapi()`).
- [ ] **Step 3:** Run. Expected: FAIL. Implement: plain `def` endpoint, FastAPI's `max_body_size`, `soundfile.info` for format and length before scoring, problem+json handlers for all errors, also the 413. Run again. Expected: PASS.
- [ ] **Step 4: `docs/android.md`:** record 16 kHz mono 16-bit WAV with `AudioRecord`, split a paragraph, Retrofit call and data classes, what to show for each `code`, how to show a beta score honestly, and two ways to work without the real server: `VOISHY_SCORER=fake uvicorn voishy_api.main:app`, or Prism with `openapi.json`. Android facts are checked in the official docs first. `CONTEXT.md` fixes the words: recording, text, word, sound, score, needs practice, unclear.
- [ ] **Step 5:** Start the fake server and call it with `curl` as the guide says. Expected: the answer from the spec. Push, open the PR.

### Task 4: The real model, the queue and the limits (`feat/v-17-real-scorer`)

**Files:** Create `src/voishy_api/{phoneme,limits,main}.py`. Modify `app.py`, `settings.py`, `pyproject.toml`. Test `tests/test_phoneme.py`, `tests/test_limits.py`, `tests/test_queue.py`, `tests/test_health.py`.

**Interfaces:** `PhonemeScorer` wraps `voishy_scoring.methods.phoneme.Phoneme` from the commit merged in Task 1. `Limiter(per_minute, per_day, total_per_day, now).take(address) -> int | None`, the seconds to wait or `None`. `Turnstile(waiting).enter()`, a context manager that raises `Busy`.

- [ ] **Step 1: Failing tests:** eleventh request in a minute gets 429 and `Retry-After`; the counts of two addresses are separate; the total applies to all; a new day starts at zero; three requests at once are served one after the other and the fourth gets 503; a failed request frees its place; `find_words` and the model's `split_words` give the same words; sounds have no stress number; `/health` is 503 before loading and 200 after; a forged `X-Forwarded-For` does not change the address; logs contain no text and no address.
- [ ] **Step 2:** Run. Expected: FAIL. Implement. The model loads once at start in the app's lifespan. Run again. Expected: PASS.
- [ ] **Step 3: With the real model**, not in CI: five training recordings through HTTP. Expected: the same scores as calling the scorer directly, after rounding. Note time and memory in the PR.
- [ ] **Step 4:** Push, open the PR.

### Task 5: Docker and the hosting guide (`feat/v-16-docker`)

**Files:** Create `Dockerfile`, `.dockerignore`, `compose.yaml`, `docs/hosting.md`, `constraints.txt`. Modify `README.md`.

- [ ] **Step 1:** Image: Python 3.12 slim, CPU build of PyTorch, exact versions from `constraints.txt`, both models downloaded at build time and checked by hash or fixed revision, no root user, offline at run time, health check. `compose.yaml`: 3.5 GB of memory, 2 CPUs, restart unless stopped, read-only with a `tmpfs` for uploads, port only on localhost.
- [ ] **Step 2: Check:** build, start with the network off, wait for health, score a recording, send four at once, stop. Expected: 200, one 503, peak under the limit. If Docker cannot run here, a manual GitHub job builds and checks it instead, and the PR says so.
- [ ] **Step 3: `docs/hosting.md`:** minimum computer (4 GB RAM, 2 vCPU, 10 GB disk, x86-64), start, update, go back to the last version, stop and remove everything; HTTPS with Caddy, or behind a web server that is already there; Modal as a later option, marked as not tested.
- [ ] **Step 4:** Push, open the PR. After the merge: update the backlog and the handover.

## If something goes wrong

- Memory stays above 3.2 GB or scores change: stop after Task 1 and discuss. Tasks 2 and 3 do not depend on it.
- The friend says no: nothing here changes. The same image goes to another host.
