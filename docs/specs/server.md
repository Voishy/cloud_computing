# Spec: the Voishy server in Django

Backlog items: V-10, V-19, V-20, V-21, V-23. **Status: approved by Nabiel on 28 December 2026, and built. Not online yet.** Plans: [the rewrite](../superpowers/plans/2026-12-28-django-rewrite.md) and [steps 5 to 11](../superpowers/plans/2026-12-28-server-steps-5-to-11.md). It replaces the draft for articles, movies and accounts. The contract of `POST /v1/scores` stays in [scoring-api.md](scoring-api.md).

## Why

The app needs articles, movies and a report of the user's progress. Nabiel needs one dashboard to manage them, and numbers to plan with. The server before this one only scored and stored nothing. Django is chosen because it has logins, permissions, forms and database changes built in, and because it is widely used in industry. No app uses the server yet and nothing is deployed, so changing now is cheap.

## Decided by Nabiel, 28 December 2026

1. The whole server is rewritten in Django with Django REST Framework.
2. Two services, `web` and `scorer`, and one PostgreSQL database. All run in Docker.
3. An admin dashboard, not only a CMS: articles, movies, accounts and reports. It starts with one admin.
4. Every phone has one account, made without signing up. No email address. A nickname is optional.
5. Stored for each phone: scores, practised words, articles read and the time. **No recordings.**
6. The data serves four goals: the user's report, the user's progress, the use of the app, and hints about the scorer.
7. The admin can search accounts, see their history, block them, delete them with their data and change their daily limit. Users can delete their own data.
8. History is deleted after 12 months without use. Totals without identity stay.
9. An article with an unknown word can be saved as a draft, but not published. The dashboard names the words.
10. Movies come from a TMDB search, from own entries, or from TMDB's top-rated list.
11. The report shows scores by week, the amount of practice, finished articles and the 10 words that need most practice. The user and the admin can see it. It says that the scores are beta.
12. The admin signs in with email and password. Nabiel sets the password. Repeated wrong passwords lock the login for a while.
13. A backup every day, kept for 14 days.

## Approaches

| | Good | Bad |
|---|---|---|
| A. Keep FastAPI and add an admin package | Least work | A second way of working next to the database code, less known in industry |
| B. Django in front, the FastAPI scorer stays | No rewrite of tested code | Two frameworks to look after |
| **C. All Django, two services (chosen)** | One framework, and the heavy scorer stays apart | Four pull requests without a new feature |
| D. One Django service for each subject | Each part can be released alone | Many programs and databases for one developer. See the [decision](../decisions/2026-12-28-two-django-services.md) |

## Shape

```
Android app ──┐
              ├─> web ──> PostgreSQL
Dashboard ────┘    │
                   └────> scorer (no database, not reachable from outside)
```

One repo and one code base, but two images, so that `web` does not carry the model.

| Part | Holds |
|---|---|
| `devices` | Phones, their keys, blocking, daily limits |
| `articles` | Articles, and the check for unknown words before publishing |
| `movies` | TMDB and own entries |
| `practice` | Scores, reports, totals, the forecast |
| `scorer` | The queue, the check of the WAV file, the model |

The parts call each other through functions, not through each other's tables. That keeps a later split possible.

## The API for the app

Every address below except `/health` and `POST /v1/devices` needs the header `Authorization: Bearer <key>`.

| Address | Does |
|---|---|
| `POST /v1/devices` | Makes an account, or finds it again after a new installation. Returns the key |
| `GET`, `PATCH`, `DELETE /v1/device` | Shows the account, changes the nickname, deletes the account and its data |
| `POST /v1/scores` | As today. Two optional fields, `article` and `sentence`, link it to an article |
| `GET /v1/articles`, `GET /v1/articles/{id}` | Published articles, already cut into sentences |
| `GET /v1/movies`, `GET /v1/movies/{id}` | Published movies |
| `GET /v1/report` | The user's report |
| `GET /health` | As today |

New error codes, in the shape that exists:

| Status | `code` | The app should |
|---|---|---|
| 401 | `device_unknown` | Make the account again |
| 403 | `device_blocked` | Tell the user |
| 404 | `not_found` | Go back to the list |

### Recognising a phone

The app sends Android's `ANDROID_ID`: 8 to 64 letters, digits or hyphens. `9774d56d682e549c` is refused, because a known fault gave it to many old phones. From Android 8 on it is different for every app and stays the same after a new installation, so the user keeps the report. A factory reset can change it. On Android 7 every app sees the same number, so there the app sends a random one, and a new installation is a new account.

- The server answers with a random key. It stores only fingerprints (hashes) of the number and the key.
- Registering the same number again returns the same account with a new key. The old key stops working.
- **Whoever knows the number can open that account**, so it is handled like a password: never logged, only sent over HTTPS.
- A blocked phone can still delete its data. The server then keeps only the fingerprint of its number, so that the block stays.
- Somebody can still invent numbers. The limits per address and in total stay for that reason.

## Data

| Table | Holds |
|---|---|
| Phone | Fingerprints, nickname, blocked or not, daily limit, the scores used today, first and last use |
| Article | Title, level, source or author, sentences, draft or published |
| Movie | Title, overview, poster, year, TMDB number or own entry, published or not |
| Practice | Phone, time, score, model, and the article and sentence if there are any |
| Practised word | Word and score. **Only for sentences of an article** |
| Daily total | Day, model, number of phones, new phones, number of practices, average score, and on a Sunday the phones of the whole week. No identity |
| Weekly word total | Week, model, word, number of phones, how often, average score in which every phone counts once. No identity, and only words practised by at least 5 phones |

A text that the user typed is never stored, and neither are its words, because it can be private. Only its score is.

A sentence that no longer fits the article, because the admin changed it while the user was reading, still gets its score. It is stored like a typed text.

On a day with only one phone, the daily total is that person's average, without a name.

TMDB forbids keeping its data for more than 6 months. A movie from TMDB that could not be asked again for 180 days is deleted. Each one is asked again once a week, and one that TMDB no longer has is taken off the app.

An article counts as finished when every sentence of the current version was scored at least once.

## The dashboard

Django's own admin site, with three pages of our own:

- **Overview:** active phones, practices and average score for each week, and a forecast for the next 4 weeks.
- **Report of one phone:** the same report that the user sees.
- **TMDB search:** pick a movie, and its data is filled in. A switch shows TMDB's top-rated list as well. Without a TMDB key, or when TMDB is down, own entries and saved movies still work.

The forecast is a straight line through the last 8 weeks. Below 4 weeks of data it shows no forecast. A list shows words that score low for nearly everyone. That is a hint only: the word can be hard, or the scorer can be wrong. Without recordings this data cannot train the scorer.

The sign-in locks for 15 minutes after 5 wrong passwords for the same email and address. The lock counts in memory, so no address reaches the database, and a restart ends a lock. The admin site keeps a log of every change.

## Scoring

1. `web` checks the key, the size, the text and the limits.
2. `web` sends the recording over the internal network to `scorer`.
3. `scorer` checks the WAV file, waits for its turn, scores, and deletes its copy.
4. `web` stores the scores and answers the app.

- Both services keep a recording in memory only. Django normally writes uploads above 2.5 MB to a file, so that is switched off. The 3 MB limit is checked while reading.
- A mistake in the request costs nothing from the daily limit, as today.
- If `scorer` is off, the app gets `server_busy`. Articles, movies, reports and the dashboard keep working, but no article can be published.

**Two changes in behaviour.** Today the server notices that a visitor has left the queue and skips the work. In Django `web` gives up after a fixed time instead, and `scorer` skips work whose time is over. Somebody who leaves early can therefore still be scored once.

An upload that does not say its size is refused at once with status 411 and `invalid_request`. Today it is read up to 3 MB. Android's usual HTTP libraries send the size.

## Limits

| Limit | Value |
|---|---|
| Scores for each phone | 100 a day, can be changed for each phone |
| Scores for each address | 10 a minute, 300 a day (today 100) |
| Scores all together | 500 a day |
| New accounts for each address | 10 a day |
| Everything else under `/v1/` for each address | 60 a minute |
| Sign-ins to the dashboard for each address | 10 a minute |

The address limit goes up because phones on one network can share an address, and because a higher limit for one phone would otherwise have no effect. The limits per address and in total always win.

The counts for addresses stay in memory, so no address is stored. This needs `web` to run as one process with several threads. More processes need a shared counter first.

## Every day

A small job deletes phones without use for 12 months, writes the totals and refreshes the TMDB data. A second one makes the backup and removes backups older than 14 days. **Deleted data therefore stays in the backups for up to 14 days**, and the app must say so.

The backups lie on the same computer. That helps against mistakes, not against a broken disk. A copy elsewhere belongs to the deployment.

## Tools

Python 3.12, Django 5.2 (the version with long support), Django REST Framework, drf-spectacular for `openapi.json`, django-axes for the login lock, psycopg, PostgreSQL 17, gunicorn, pytest. Exact versions are checked when each is added.

## How we know that it works

- `tests/acceptance/` does not change and passes on Django. Its helper sends a key.
- Every behaviour that `tests/` checks today has a test in Django, except the two changed ones above.
- New tests: a blocked phone, two phones that cannot see each other's data, deletion that leaves nothing behind, a typed text that is not stored, an article with an unknown word, the lock after wrong passwords, a backup that can be restored.
- The old code is removed only after that.

## Order of building

Steps 1 to 4 were pull requests of at most 400 lines. From step 5 on, one pull request is one part that works by itself, with at most about 1,000 new lines written by hand. Above 400 lines, a separate reviewer reads it first.

1. Django, PostgreSQL and Docker Compose, with `/health`.
2. The `scorer` service.
3. `POST /v1/scores` in `web`, with all contract tests.
4. The switch: Docker Compose, the guides, and the FastAPI code removed. Removed lines can take this one over 400.
5. Phones: accounts, keys, limits, blocking.
6. The sign-in and articles.
7. Stored scores and the report.
8. Movies. **Needs a TMDB key from Nabiel.**
9. Totals, overview and forecast.
10. Daily deletion and backups.
11. The guides for Android and hosting, for everything new.

## Needs from Nabiel

- Permission to change `.github/workflows/ci.yml` once, in step 1: the tests need PostgreSQL. **Given on 28 December 2026.**
- The admin password, in step 6.
- A TMDB key, in step 8, after reading its terms. The app must show the [TMDB notice](https://developer.themoviedb.org/docs/faq), and free use is for non-commercial projects only.
- A privacy text for the app before anyone outside the team uses it.

## Not in this stage

Deployment, saved recordings (V-22), accounts with Google sign-in, moving to a new phone, more than one admin role, the teacher view (V-50), notifications.

## What is not checked

- The search at the real TMDB: there is no key yet.
- The Kotlin code in the guide has not been compiled.
- A free place for PostgreSQL. It matters only for the deployment.
- The privacy law. This page is not legal advice.
