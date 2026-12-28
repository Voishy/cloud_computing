# Spec: scoring API

Backlog items: V-10, V-16, V-17, V-23, and V-02 and V-06 for this repo. Status: approved by Nabiel on 27 December 2026.

**Changed on 28 December 2026, see [server.md](server.md):** two Django services instead of approach A, a database, an account for each phone, and scores that are stored. This page is still right about the request, the answer, the errors and the limits of `POST /v1/scores`.

## Why

The scoring model exists, but the Android app cannot use it. The 2023 server only stored articles, had no login check and no longer answers (500 and 503 on 27 December 2026).

## What it does

The app sends one recorded sentence and its text. The server asks the model and returns scores for the sentence, each word and each sound. It stores nothing.

## Decided by Nabiel, 27 December 2026

1. This stage only scores speech. Articles, movies, accounts and saved recordings come later, each with its own spec.
2. One recording is one sentence: at most 15 seconds and 30 words. The app splits a paragraph.
3. The app sends the text. The server has no database.
4. No login. The number of requests is limited.
5. The 2023 Firebase code is kept under the tag `bangkit-2023` and removed from `main`.
6. Approach A below.

## Approaches

| | Good | Bad |
|---|---|---|
| **A. One server with the model inside (chosen)** | One container, runs on a VPS or on Modal | Needs 4 GB of memory |
| B. A small server that calls a separate model server | The first server stays light | Two things to run and connect, too much for a pilot |
| C. Functions written for Modal | No server to look after | Hard to move to a VPS |

The model sits behind one small interface, so A can become B without changing the API.

## The API

`POST /v1/scores` with the header `Authorization: Bearer <key>`, multipart form: `audio` (WAV file), `text`, and for a sentence of an article its `article` and `sentence` numbers.

```json
{
  "score": 7.9,
  "words": [
    {"text": "sea", "start": 8, "end": 11, "score": 4.2, "needs_practice": true,
     "sounds": [{"sound": "S", "score": 3.8}, {"sound": "IY", "score": 4.1}]}
  ],
  "model": "v0.1.0-beta"
}
```

- Scores run from 0 to 10 with one decimal and are not rescaled. Native speakers get about 8, so the app must not present 10 as normal.
- `start` and `end` are positions in the sent text, in UTF-16 units as in Kotlin, so the app can colour the word.
- `needs_practice` is true below 6, decided before rounding. The beta misses about three in four badly said words, so the app must not call an unmarked word correct.
- `sound` is a CMUdict sound without its stress number.

`GET /health` answers 200 when the model is loaded and 503 before that.

Errors use `application/problem+json` with `title`, `status`, `detail` and a fixed `code`:

| Status | `code` | The app should |
|---|---|---|
| 401 | `device_unknown` | Make the account again |
| 403 | `device_blocked` | Tell the user |
| 411 | `invalid_request` | Send the size of the upload (`Content-Length`) |
| 413 | `upload_too_large` | Record again, shorter |
| 415 | `not_wav` | Send WAV |
| 422 | `recording_too_long`, `text_too_long`, `text_empty` | Split the sentence |
| 422 | `unknown_words`, with `words` | Show the words |
| 422 | `recording_unclear` | Ask to record again: silence, noise or another text |
| 422 | `invalid_request` | Fix the request |
| 429 | `too_many_requests`, with `Retry-After` | Wait |
| 503 | `server_busy`, with `Retry-After` | Try again soon |
| 500 | `internal_error` | Show a general error |

## Limits

| Limit | Value | Why |
|---|---|---|
| Upload | 3 MB | 15 seconds of 44.1 kHz stereo WAV is 2.6 MB |
| Scoring at the same time | 1, and 2 waiting | Memory, and 2 CPU cores |
| Per phone | 100 a day, can be changed for each phone | One phone cannot use up everything |
| Per address | 10 a minute, 300 a day | A key inside an APK can be read, so the server must limit |
| All together | 500 a day | Protects the host's VPS |

The values are settings. The counts for addresses are kept in memory and start again after a restart. The one for each phone is in the database. People on one mobile network can share an address, so they can share a limit.

## Privacy

Audio is never stored. A text is never stored or logged; for a sentence of an article, its words are stored with their scores. Logs hold the time, status, `code` and duration, and no address.

## Not in this stage

Real deployment, the Android app, articles, movies, accounts, saved recordings, M4A.

## Known limits

- The 2.7 GB memory peak was measured for short recordings.
- `serviceAccountKey.json` stays in the git history. Deleting it from `main` does not make the key safe. Nobody has tested whether it still works.
