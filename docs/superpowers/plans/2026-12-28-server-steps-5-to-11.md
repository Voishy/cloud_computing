# The server, steps 5 to 11: implementation plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Finish the server for the app: phones, dashboard, articles, reports, movies, totals, daily jobs and backups.

**Architecture:** `web` gets four Django apps (`devices`, `articles`, `movies`, `staff`) next to `practice`. They call each other through functions, never through each other's tables. `scorer` gets one new internal address and stays without a database. Two small containers do the daily work and the backup.

**Tech stack:** Python 3.12, Django 5.2, Django REST Framework, PostgreSQL 17. New packages: `django-axes` 9.1 (login lock) and `whitenoise` 6.12 (the dashboard's style files), both MIT.

**Spec:** [server.md](../../specs/server.md)

**Status: waits for Nabiel's approval. Nothing here is built.**

## Global constraints

- `tests/acceptance/` and `.github/workflows/` do not change.
- No recording is stored. No text, address, number or key in a log. A text that the user typed is never stored, and neither are its words.
- Limits: 100 scores a day for each phone; 10 a minute and 300 a day for each address; 500 a day all together; 10 new accounts a day for each address; everything else under `/v1/` 60 a minute for each address.
- Days and weeks are in UTC. A week starts on Monday.
- No database transaction stays open while `web` waits for the scorer or TMDB.
- Author KonekkoNekko, no AI attribution, `Refs: V-NN`. gitleaks before each push. Ask Nabiel before each push.
- Every task ends green: `pytest -q`, `ruff check .`, `ruff format --check .`, `pyright`, `python manage.py makemigrations --check`.

## Pull requests and their size

The limit of 400 lines came from a vendor study and is marked as a rule of thumb in the methodology. Steps 1 to 4 took 12 pull requests, each with its own wait. Stacking them also caused a mistake: #9 was merged into another branch and had to be made again. The real faults were found by a trial in Docker and by one separate reviewer who read everything together.

**Proposed new rule, needs Nabiel's yes:**

> One pull request is one part that works by itself, with at most about 1,000 new lines written by hand, tests and guides included. Deleted lines, generated files (`openapi.json`, migrations) and plans do not count. Above 400 lines, a separate reviewer reads it before it is opened.

The price: a large pull request is harder for Nabiel to read. The separate reviewer and a list of "look here first" in each description make up for a part of that.

| PR | Tasks | Branch | Title |
|---|---|---|---|
| 1 | 1, 2 | `feat/v-23-phones-and-dashboard` | `feat(api): give every phone an account and the admin a dashboard` |
| 2 | 3, 4 | `feat/v-21-articles-and-report` | `feat(api): serve articles and report the progress` |
| 3 | 5, 6 | `feat/v-20-movies-and-overview` | `feat(api): serve movies and show the use of the app` |
| 4 | 7, 8 | `feat/v-19-daily-work` | `feat(api): delete old data and make backups every day` |

All four are built one after another on the laptop. Then they are opened one at a time, each to `main`.

## Changes to the spec

Found while planning. Task 8 writes them into the spec.

1. Android gives no fixed length for `ANDROID_ID`, so 8 to 64 letters, digits or hyphens are accepted. `9774d56d682e549c` is refused: a known fault gave it to many old phones, which would share one account.
2. The 60 a minute counts only for `/v1/`. One page of the dashboard loads about 20 files.
3. The login lock counts in memory, so no address reaches the database. A restart ends a lock.
4. TMDB forbids keeping its data for more than 6 months. A TMDB movie that could not be refreshed for 180 days is deleted.
5. A sentence that no longer fits the article (the admin changed it while the user was reading) still gets its score. It is stored like a typed text: no words, no link.
6. The day's turns of a phone are stored with the phone, so a restart does not give them back.

## Review focus

1. A phone deletes its account while its recording is being scored: the user gets the score, nothing is stored, and no error appears. Task 4.
2. The app sends an article number with another text: the words are not stored. Task 4.
3. The server was off for some days: the totals of the missed days are still made, before old data is deleted. Task 7.
4. The admin edits a published article while the scorer is off: it is not saved with unchecked words, and what is published stays. Task 3.
5. The disk is full during a backup: old backups stay, and no broken file looks like a good one. Task 7.

---

### Task 1: Phones

**Files:** create `src/voishy/devices/{__init__,apps,models,accounts,key,serializers,views}.py`, `src/voishy/throttle.py`; modify `settings.py`, `web_urls.py`, `problems.py`, `practice/{views,limits}.py`, `scorer/views.py`, `tests/conftest.py`, `tests/test_openapi.py`; test `tests/test_devices.py`.

**Interfaces, produces:**
- `Phone` model: `number_hash`, `key_hash` (null), `nickname` (30), `blocked`, `daily_limit` (null means the setting `per_phone`), `used_on`, `used`, `first_seen`, `last_seen` (a date, written at most once a day).
- `accounts.register(number: str) -> tuple[Phone, str]`, `accounts.find(key: str) -> Phone | None`, `accounts.forget(phone: Phone) -> None`, `accounts.take_turn(phone: Phone) -> int | None` (seconds to wait, or `None`), `accounts.give_turn_back(phone: Phone) -> None`.
- `KeyAuthentication` and `HasPhone` are the defaults of the framework, so a new address is closed unless it says otherwise. In a view, `request.user` is the `Phone`.
- `Problem` codes `device_unknown` (401), `device_blocked` (403), `not_found` (404).
- `PerAddress` throttle with the scopes `register` (10/day) and `other` (60/min).
- Test fixtures: `client` sends the key of a new phone; `register(number) -> httpx2.Client` gives another phone.

- [ ] **Step 1: Failing tests** in `tests/test_devices.py`:

```python
def test_a_new_phone_gets_a_key(web):                      # 201, {"key", "nickname": "", "blocked": False}
def test_the_same_number_finds_the_account_again(web):     # same nickname, the old key gives 401
def test_only_fingerprints_are_stored(web):                # neither number nor key in any column
@pytest.mark.parametrize("number", ["", "1234567", "a" * 65, "has space", "9774d56d682e549c", None])
def test_a_useless_number_is_refused(web, number):         # 422 invalid_request
@pytest.mark.parametrize("header", [None, "", "Bearer", "Bearer wrong", "Basic x"])
def test_without_a_valid_key(web, header):                 # 401 device_unknown on /v1/scores and /v1/device
def test_nickname(client):                                 # PATCH, at most 30 characters, spaces trimmed
def test_deleting_leaves_nothing(client):                  # 204, then 401, Phone.objects.count() == 0
def test_a_blocked_phone_can_only_delete(client):          # 403 device_blocked, DELETE 204, the row keeps only number_hash and blocked
def test_a_block_survives_deleting_and_registering(web):
def test_the_limit_of_a_phone(client):                     # daily_limit=1: second score is 429 with Retry-After
def test_the_limit_of_one_phone_does_not_touch_another(register):
def test_the_address_limit_wins_over_a_higher_phone_limit(serve):
def test_ten_new_accounts_a_day_for_each_address(web):     # the 11th is 429
def test_sixty_requests_a_minute_for_everything_else(client):
def test_every_v1_address_needs_a_key():                   # walks through urlpatterns, only POST /v1/devices is open
```

A mistake in the recording gives both turns back, the phone's and the address's: extend `test_a_mistake_does_not_cost_a_turn`.

- [ ] **Step 2: Run, expect** import errors for `voishy.devices`.
- [ ] **Step 3: Implement.** Key: `secrets.token_urlsafe(32)`. Fingerprint: SHA-256; both inputs are long and random. `take_turn` locks the row in a short transaction. Order in `Scores`: text, phone's turn, address's turn, scorer. If the address refuses, the phone's turn goes back. Throttle: DRF's `SimpleRateThrottle` with `get_ident` from `visitor` and `_household` (made public), in a cache of its own with 10,000 places. The apps with tables are installed only for the role `web`.
- [ ] **Step 4: Small faults that were put off**, a failing test first where the behaviour can be tested: `give_back` leaves no empty entry; an unknown host logs no traceback (`django.security.DisallowedHost`); 411 is in `openapi.json`; a port behind an address in `X-Forwarded-For` is ignored; `compose.yaml` limits the log of `database`.
- [ ] **Step 5: Run everything, regenerate `openapi.json`, commit.**

### Task 2: The dashboard and its sign-in

**Files:** create `src/voishy/staff/{__init__,apps,models}.py`, `src/voishy/devices/admin.py`; modify `settings.py`, `web_urls.py`, `Dockerfile`, `compose.yaml`, `pyproject.toml`, `constraints.txt`, `docs/hosting.md`; test `tests/test_dashboard.py`.

**Interfaces, produces:**
- `staff.Admin`: Django's `AbstractUser` without `username`; `email` is unique, stored in lower case and found in any case. It is `AUTH_USER_MODEL` from the first migration on, because that is hard to change later.
- `/admin/`. Fixture `admin`: a Django test client that is signed in.

- [ ] **Step 1: Failing tests:**

```python
def test_sign_in_with_email_in_any_case(...)
def test_five_wrong_passwords_lock_this_email_and_address(...)   # the right password gives 429, another address gets in
def test_the_lock_ends_after_15_minutes(...)
def test_no_address_is_stored(...)                                # axes.AccessAttempt is empty
def test_a_phone_key_does_not_open_the_dashboard(...)
def test_find_block_and_change_the_limit_of_a_phone(admin)        # and the change is in the admin's log
def test_deleting_a_phone_deletes_its_data(admin)
def test_the_fingerprints_are_not_shown(admin)
def test_the_scorer_role_has_no_admin_and_no_database()           # in a process of its own, as in test_start.py
```

- [ ] **Step 2: Run, expect** 404 for `/admin/`.
- [ ] **Step 3: Implement.** Axes as tried on 28 December 2026: `AXES_HANDLER = "axes.handlers.cache.AxesCacheHandler"`, `AXES_FAILURE_LIMIT = 5`, `AXES_COOLOFF_TIME = timedelta(minutes=15)`, `AXES_LOCKOUT_PARAMETERS = [["username", "ip_address"]]`, `AXES_CLIENT_IP_CALLABLE = "voishy.practice.visitor.visitor"`. With `VOISHY_HOSTS` set: secure cookies, and `CSRF_TRUSTED_ORIGINS` with `https://` before each name. Phones cannot be added by hand. Block and unblock are actions on the list.
- [ ] **Step 4: Docker.** `collectstatic` while building the image. `web` runs `migrate` before gunicorn. Check: `docker compose up -d --build`, then the sign-in page has its style, and `/admin/` works through a real Caddy with HTTPS on `localhost`.
- [ ] **Step 5: Run everything, commit. A separate reviewer reads PR 1; fix; next.**

Nabiel makes the admin himself: `docker compose exec web python manage.py createsuperuser`.

### Task 3: Articles

**Files:** create `src/voishy/articles/{__init__,apps,models,texts,admin,serializers,views}.py`; modify `scorer/{base,phoneme,desk,views}.py`, `scorer_urls.py`, `practice/remote.py`, `settings.py`, `web_urls.py`; test `tests/test_articles.py`, and additions to `test_phoneme.py`, `test_desk.py`, `test_remote.py`.

**Interfaces, produces:**
- `Article`: `title`, `level` (`A1` to `C1`), `author`, `source`, `published`, `changed`. `Sentence`: `article`, `number` (from 1), `text`.
- `Scorer.unknown_words(text: str) -> list[str]`, `Desk.unknown_words(...)`, `POST /internal/words`, `RemoteScorer.unknown_words(text: str) -> list[str]` (raises `Problem`). It needs no place in the queue: it only looks in the dictionary.
- `texts.write(article: Article, lines: list[str]) -> None`: a sentence whose text did not change keeps its row, so progress is kept.
- `texts.find(article: int, number: int, text: str) -> Sentence | None`: only for a published article, and only if the text is the same.
- `GET /v1/articles` gives `id`, `title`, `level`, `author`. `GET /v1/articles/{id}` adds `source` and `sentences: [{"number", "text"}]`.

- [ ] **Step 1: Failing tests:**

```python
def test_only_published_articles_are_served(client)           # a draft is 404 not_found
def test_one_line_is_one_sentence(admin)                      # empty lines are skipped
def test_a_sentence_must_fit_the_scorer(admin)                # 31 words, 501 characters or no word: the form names the line
def test_a_draft_may_hold_an_unknown_word(admin)
def test_publishing_names_the_unknown_words(admin)            # "blorpt" is in the error, published stays False
def test_nothing_is_published_while_the_scorer_is_off(admin)  # a clear message, no 500
def test_a_published_article_stays_when_an_edit_is_refused(admin)
def test_a_changed_title_needs_no_scorer(admin)
def test_unchanged_sentences_keep_their_rows(...)             # also when a line moves or stands twice
```

- [ ] **Step 2: Run, expect** import errors. **Step 3: Implement.** The form has one large text field; the check runs in `clean`, before anything is saved, and saving is one transaction.
- [ ] **Step 4: Run everything, regenerate `openapi.json`, commit.**

### Task 4: Stored scores and the report

**Files:** create `src/voishy/practice/{models,history,report,admin}.py`, `src/voishy/practice/templates/`; modify `practice/{views,serializers,apps}.py`, `devices/admin.py`, `web_urls.py`; test `tests/test_history.py`, `tests/test_report.py`.

**Interfaces, produces:**
- `Practice`: `phone` (deleted with it), `at`, `score`, `model`, `sentence` (null, set to null when the sentence goes). `PractisedWord`: `practice`, `word` (lower case), `score`.
- `history.remember(phone: Phone, rating: Rating, model: str, sentence: Sentence | None, words: list[Word]) -> None`.
- `report.report(phone: Phone) -> dict`, for `GET /v1/report` and for the page in the dashboard:

```json
{"beta": true, "practices": 41, "finished_articles": [3],
 "weeks": [{"start": "2026-12-21", "practices": 12, "score": 7.4}],
 "words": [{"word": "sea", "score": 4.6, "times": 3}]}
```

`weeks` holds the last 12, also empty ones with `"score": null`. `words` holds at most 10, the lowest first, with an average below 6 in those 12 weeks.

- [ ] **Step 1: Failing tests:**

```python
def test_a_score_for_an_article_is_stored_with_its_words(client)
def test_a_typed_text_is_not_stored(client)                    # neither the text nor a word of it in any table
def test_an_article_number_with_another_text_stores_no_words(client)
@pytest.mark.parametrize("parts", [{"article": "x", "sentence": "1"}, {"article": "1"}, {"sentence": "1"}])
def test_half_a_link_is_an_invalid_request(client, parts)
def test_a_refused_recording_is_not_stored(client)
def test_the_score_arrives_when_the_phone_is_deleted_meanwhile(serve)
def test_the_score_arrives_when_storing_fails(client)          # the log holds the type of the error only
def test_two_phones_cannot_see_each_other(register)
def test_the_weeks_of_the_report(client)                       # Sunday 23:59 and Monday 00:00 UTC
def test_an_article_is_finished_when_every_sentence_was_scored(client)   # and no longer after a sentence is added
def test_the_ten_words(client)                                 # below 6, lowest first, at most 10
def test_the_report_of_a_new_phone_is_empty_not_an_error(client)
def test_the_admin_sees_the_same_report(admin, client)
def test_deleting_the_account_deletes_the_history(client)
```

- [ ] **Step 2: Run, expect** import errors. **Step 3: Implement.**
- [ ] **Step 4: Run everything, regenerate `openapi.json`, commit. A separate reviewer reads PR 2; fix; next.**

### Task 5: Movies

**Files:** create `src/voishy/movies/{__init__,apps,models,tmdb,admin,serializers,views}.py` and its template; modify `settings.py`, `web_urls.py`, `compose.yaml`; test `tests/test_movies.py`.

**Interfaces, produces:**
- `Movie`: `title`, `overview`, `poster` (an `https` address or empty), `year` (null), `tmdb_id` (unique, null for an own entry), `published`, `refreshed`.
- `Tmdb(key: str, transport=None)`: `.search(text: str) -> list[Found]`, `.top_rated() -> list[Found]`, `.movie(tmdb_id: int) -> Found | None` (`None` when TMDB no longer has it). Raises only `TmdbOff`. Addresses `https://api.themoviedb.org/3/search/movie`, `/movie/top_rated`, `/movie/{id}`, header `Authorization: Bearer`, timeout 10 s. Posters: `https://image.tmdb.org/t/p/w500` and the path.
- `refresh(tmdb: Tmdb) -> None`, used by task 7: movies older than 7 days are fetched again, one that TMDB dropped is unpublished, one not refreshed for 180 days is deleted.
- `GET /v1/movies` and `/v1/movies/{id}` give `id`, `title`, `overview`, `poster`, `year`, `source` (`"tmdb"` or `"own"`; the app shows TMDB's notice for the first).
- Setting `VOISHY_TMDB_KEY`, empty by default.

- [ ] **Step 1: Failing tests**, all with `httpx2.MockTransport`; no test calls TMDB:

```python
def test_only_published_movies_are_served(client)
def test_pick_a_movie_from_a_search(admin)                   # filled in, not yet published
def test_pick_from_the_top_rated_list(admin)
def test_picking_twice_makes_one_movie(admin)
def test_missing_poster_and_date(admin)                      # TMDB sends null and ""
@pytest.mark.parametrize("trouble", ["no key", "refused key", "timeout", "nonsense"])
def test_without_tmdb_own_entries_still_work(admin, trouble) # a message, no 500, and the key is not in the log
def test_fields_from_tmdb_cannot_be_edited_by_hand(admin)
def test_refresh(...)                                        # the three rules above; TmdbOff changes nothing
```

- [ ] **Step 2: Run, expect** import errors. **Step 3: Implement. Step 4: Run everything, commit.**

Everything here works without a key. **One real search needs Nabiel's key**, which he writes to `.env` himself after reading the [terms](https://www.themoviedb.org/api-terms-of-use).

### Task 6: Totals, overview and forecast

**Files:** create `src/voishy/practice/{totals,forecast}.py` and the page's template; modify `practice/{models,admin}.py`; test `tests/test_totals.py`, `tests/test_forecast.py`.

**Interfaces, produces:**
- `DailyTotal`: `day`, `model` (empty means all models together), `phones`, `new_phones` (only on the row for all), `practices`, `average` (null). Unique for day and model.
- `WeeklyWordTotal`: `week`, `model`, `word`, `times`, `average`. Only words practised by at least 5 phones.
- `totals.make(today: date) -> None`: every finished day and week that has no total yet. Running it twice changes nothing.
- `forecast.line(weeks: list[int]) -> list[int] | None`: the next 4 weeks from the last 8, with `statistics.linear_regression`, never below 0. `None` below 4 weeks.
- `/admin/practice/practice/overview/`: 12 finished weeks with active phones, practices and average score, the forecast, and up to 20 words with an average below 6.

- [ ] **Step 1: Failing tests:**

```python
def test_totals_of_a_day(...)                        # two models, two phones, one new
def test_today_is_not_counted_yet(...)
def test_missed_days_are_made_later(...)
def test_a_word_of_four_phones_leaves_no_trace(...)  # five phones do
def test_totals_stay_when_a_phone_is_deleted(...)
def test_forecast():                                 # [10,20,30,40] -> [50,60,70,80]; falling -> 0; three weeks -> None
def test_the_overview_with_no_data_at_all(admin)
def test_the_overview_says_what_it_is(admin)         # "beta", and "a hint, not a proof" next to the words
```

- [ ] **Step 2: Run, expect** import errors. **Step 3: Implement.**
- [ ] **Step 4: Run everything, commit. A separate reviewer reads PR 3; fix; next.**

### Task 7: Daily work and backups

**Files:** create `src/voishy/practice/management/commands/daily.py` (with its two `__init__.py`), `deploy/backup.sh`, `.gitattributes` (`*.sh text eol=lf`); modify `compose.yaml`, `Dockerfile`; test `tests/test_daily.py`.

**Interfaces, produces:**
- `python manage.py daily`: in this order totals, deletion of phones without use for 12 months (`accounts.forget`, so a block stays), movies refresh, expired sign-ins. A part that fails is logged by type and does not stop the next, but **nothing is deleted when the totals failed**. The exit code is 1 then. `--forever` runs at the start and then each day at 01:00 UTC.
- Service `jobs`: the image of `web`, `daily --forever`, 256 MB. It starts when `web` is healthy.
- Service `backup`: `postgres:17-alpine`, volume `backups`, network `back` only. `backup.sh` runs each day and with the word `now`: `pg_dump -Fc` to a `.part` file, `pg_restore --list` as a check, then the final name. Only after that it removes backups older than 14 days. Unhealthy when the newest is older than 26 hours.

- [ ] **Step 1: Failing tests:**

```python
def test_a_phone_is_deleted_after_12_months_without_use(...)   # a day less: it stays
def test_a_blocked_phone_keeps_only_its_block(...)
def test_missed_totals_come_before_the_deletion(...)
def test_nothing_is_deleted_when_the_totals_fail(...)
def test_a_part_that_fails_does_not_stop_the_others(...)
def test_twice_a_day_changes_nothing(...)
```

- [ ] **Step 2: Run, expect** "Unknown command: 'daily'". **Step 3: Implement.**
- [ ] **Step 4: Check in Docker.** Make a phone, an article and a score. `docker compose exec backup sh /backup.sh now`. Delete the phone. Restore. The score is back, and the old key works. Then fill the volume (a 1 MB tmpfs in a separate project): the run fails, the old backup stays, no new final file appears.
- [ ] **Step 5: Run everything, commit.**

### Task 8: Guides and the last check

**Files:** modify `docs/android.md`, `docs/hosting.md`, `docs/specs/{server,scoring-api}.md`, `CONTEXT.md`, `README.md`; create `docs/privacy-draft.md`.

- [ ] **Step 1: `android.md`:** register and keep the key; a new account after `device_unknown`; `ANDROID_ID`, and a random number on Android 7 or when the number is refused; articles, `article` and `sentence`; report; movies with TMDB's notice in the words of its terms; deleting the account, and that backups keep it for up to 14 days.
- [ ] **Step 2: `hosting.md`:** first start, `createsuperuser`, five containers, a backup before each update, restoring step by step, a copy on another computer, measured memory.
- [ ] **Step 3: Spec and words:** the changes listed above, status "built", and in `scoring-api.md` the key and the limit for each phone. `CONTEXT.md` gets **Phone**, **Key**, **Article**, **Practice**, **Report**, **Total**.
- [ ] **Step 4: `privacy-draft.md`:** what is stored, why, how long, and how to delete it. Marked as a draft for Nabiel, not legal advice.
- [ ] **Step 5: The whole way with the real model in Docker,** as an app would go: register, read an article, send a recording for a sentence, see the report, delete the account. Look through every table and log for the text, the number, the key and the address: none.
- [ ] **Step 6: Run everything, commit. A separate reviewer reads PR 4; fix. Then ask Nabiel before the first push.**

## Needs from Nabiel

| What | When | If it is missing |
|---|---|---|
| A yes to the new size of pull requests | Before task 1 | Eight pull requests or more instead of four |
| The admin's email and password | After PR 1 | The dashboard cannot be opened; the work goes on |
| A TMDB key | After PR 3 | Own movies work, the TMDB search is not tried for real |
| The privacy text | Before others use the app | The work goes on |

## Not in this plan

Deployment, the Android app, stored recordings, Google sign-in, more admin roles, the teacher view, notifications.
