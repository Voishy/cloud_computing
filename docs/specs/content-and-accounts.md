# Spec: articles, movies, accounts and saved recordings

Backlog items: V-10, V-19, V-20, V-21, V-22, V-23. **Status: draft. Nothing here is built. Nabiel decides the six questions below first.**

## Why

The app of 2023 had an article list, a movie list and one fixed text to read. Its article server no longer answers, and its movie key was inside the app. The new server only scores speech. This draft says what the rest needs, and what it does not need.

## Questions for Nabiel

| # | Question | Proposal | Why |
|---|---|---|---|
| 1 | Where do articles live? | In a file in this repo | No database, no admin page. A change is a reviewed commit |
| 2 | Do movies stay? | Yes, through the server | The key stays out of the app |
| 3 | Accounts in version 1? | **No** | Nothing in version 1 needs them, and they bring passwords, a database and deletion duties |
| 4 | Where is the user's progress kept? | On the phone | Works offline and without an account |
| 5 | Are recordings kept on the server? | **No** | The app now promises that nothing is stored |
| 6 | How is one device limited? | Keep the limit per address, add an optional device number | See "Limits" |

With these answers version 1 needs **no database at all**. V-19 and V-22 then move to a later version.

## Approaches

| | Good | Bad |
|---|---|---|
| **A. Add content to the scoring server, no accounts (proposed)** | One container, small, free | No progress on a second phone |
| B. A, with accounts and SQLite on the server | Progress follows the user | Backups, password or Google login, deletion on request |
| C. Firebase for accounts and content | Little code for login | A second system, and the old project is out of our hands |

A does not block B: accounts can be added later without changing the endpoints below.

## The API

`GET /v1/articles` lists all articles, without their text:

```json
{"articles": [{"id": "small-talk", "title": "Small talk", "minutes": 2, "level": "easy"}]}
```

`GET /v1/articles/{id}` adds the sentences:

```json
{"id": "small-talk", "title": "Small talk", "minutes": 2, "level": "easy",
 "sentences": ["Hello, how are you today?", "It is nice to meet you."]}
```

- The text is already cut into sentences, because the scorer takes one sentence at a time.
- A test sends every sentence through the scorer's own rules: at most 30 words, no unknown word. An article that cannot be scored never reaches the app.
- Every article names its source or author in the file. Only own texts or texts with a free licence.

`GET /v1/movies` and `GET /v1/movies/{id}` give the fields that the app shows, and nothing else:

```json
{"movies": [{"id": 278, "title": "…", "overview": "…", "poster_url": "https://image.tmdb.org/…", "year": 1994}]}
```

- The server asks TMDB with its own key, from the setting `VOISHY_TMDB_KEY`. Without a key both endpoints answer 503, and scoring still works.
- Answers are kept in memory for one day. If TMDB does not answer, the old copy is used.
- The app must show TMDB's logo and its notice, see the [FAQ](https://developer.themoviedb.org/docs/faq). The API is free for non-commercial use only.

New error codes, in the shape that exists:

| Status | `code` | The app should |
|---|---|---|
| 404 | `not_found` | Go back to the list |
| 503 | `movies_unavailable`, with `Retry-After` | Hide the movie list |

`POST /v1/scores` does not change.

## Limits

Today 100 requests a day count per address, and people on one mobile network can share an address.

- The app makes a random number at its first start and sends it as `X-Voishy-Device`. It names no person and changes when the app is installed again.
- With a number: 30 scores a day for the device, and still 100 for the address and 500 for everyone.
- **This is fairness, not protection.** Anyone can make up numbers, so the limits per address and in total stay.
- The number is only counted in memory, never logged.
- Article and movie requests get their own limit, 60 a minute per address, so reading does not use up scores.

## Later: accounts (V-19) and saved recordings (V-22)

Only if question 3 or 5 is answered with yes. The least that they need:

- Sign-in with Google, so that no password is stored here.
- One SQLite file: user, scores, and the date of consent.
- An endpoint and a button that delete everything about the user.
- Recordings only after a separate consent, switched off by default, deleted after a fixed number of days, and never used for training without a third, separate consent.
- A privacy page. Backups, because losing the file then means losing users' data.

The teacher view (V-50) needs accounts too, so it waits as well.

## Order of building

Each step is one pull request of at most 400 lines, tested with the fake scorer.

1. Articles: the file, two endpoints, the test on every sentence. Needs a list of texts.
2. Movies: two endpoints with a fake TMDB in the tests. **Needs a new TMDB key from Nabiel.**
3. The device limit.
4. The Android guide and `openapi.json` for all three.

## Not in this stage

Deployment, an admin page, search, translations, accounts, saved recordings, the teacher view.

## What is not checked

- How much memory the movie copies take. Expected to be small.
- The full TMDB terms. Read them before the key is made, above all on how long data may be kept.
