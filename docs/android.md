# Guide for the Android app

How the app uses the server. The exact contract is [openapi.json](../openapi.json), the words are explained in [CONTEXT.md](../CONTEXT.md). The working code is in the [Android app](https://github.com/Voishy/mobile_development), in the [folder `server`](https://github.com/Voishy/mobile_development/tree/master/app/src/online/java/com/capstonebangkit/voishy/server) of its online build.

## 1. Work without the real server

Docker is needed, and an `.env` file with two secrets, see the [README](../README.md).

```bash
docker compose -f compose.yaml -f compose.fake.yaml up -d --build
```

- With the app: `./dev.ps1 online` does this for a phone on a USB cable.
- The emulator reaches your computer at `http://10.0.2.2:8000`. Android blocks plain HTTP by default, so allow that address in a network security config **for debug builds only**.
- A real phone on a USB cable: run `adb reverse tcp:8000 tcp:8000` and use `http://localhost:8000`.
- The fake server checks uploads like the real one. Every third word needs practice. The word "blorpt" gives `unknown_words`, and "unclear" gives `recording_unclear`.
- The fake server has the same limits as the real one. For a lot of testing, add `VOISHY_PER_PHONE=100000`, `VOISHY_PER_MINUTE=1000`, `VOISHY_PER_DAY=100000` and `VOISHY_TOTAL_PER_DAY=100000` to `.env`.
- Without Python: `npx @stoplight/prism-cli mock openapi.json`. It returns examples and does not check the recording.

## 2. An account for each phone

Nobody signs up. At the first start the app sends a number that only this phone has, and gets a key. Every other request except `/health` sends that key.

In the app: [Account.kt](https://github.com/Voishy/mobile_development/blob/master/app/src/online/java/com/capstonebangkit/voishy/server/Account.kt) and [Server.kt](https://github.com/Voishy/mobile_development/blob/master/app/src/online/java/com/capstonebangkit/voishy/server/Server.kt).

- From Android 8 on, `ANDROID_ID` stays the same after a new installation, so the user keeps the report. On Android 7 every app sees the same number, so a random one is better there.
- If the server refuses the number with `invalid_request`, send a random UUID instead and keep that one. Some old phones share a faulty number.
- **Whoever knows the number or the key can open the account.** Keep both in the app's private storage, leave them out of Android's backup (`android:allowBackup` or backup rules), and never log them.
- Registering again gives a new key, and the old one stops working. So register only without a key, or after `device_unknown`.
- `PATCH /v1/device` with `{"nickname": "Sari"}` changes the nickname. It is optional, has at most 30 characters and may be empty.
- `DELETE /v1/device` deletes the account and its history. Ask first, forget the key, and say: "Copies in our backups are gone after 14 days."

## 3. Record

Send **WAV, 16 kHz, mono, 16-bit**. `MediaRecorder` cannot write WAV, and the server refuses M4A. Use `AudioRecord` and put a 44-byte header in front.

In the app: [Recorder.kt](https://github.com/Voishy/mobile_development/blob/master/app/src/main/java/com/capstonebangkit/voishy/recording/Recorder.kt) and [Wav.kt](https://github.com/Voishy/mobile_development/blob/master/app/src/online/java/com/capstonebangkit/voishy/server/Wav.kt).

Stop below the limit of 15 seconds.

## 4. One sentence at a time

`GET /v1/articles` lists the articles, and `GET /v1/articles/{id}` gives one, already cut into numbered sentences. Show a passage sentence by sentence and send each recording on its own. The model was tested on short sentences, and the answer comes in seconds. Split a sentence of more than 30 words at a comma. Write numbers as words: "forty two", not "42". Both only matter for a text that the user typed: the articles are checked already.

## 5. Send

In the app: [ServerApi.kt](https://github.com/Voishy/mobile_development/blob/master/app/src/online/java/com/capstonebangkit/voishy/server/ServerApi.kt) and [ServerScorer.kt](https://github.com/Voishy/mobile_development/blob/master/app/src/online/java/com/capstonebangkit/voishy/server/ServerScorer.kt).

Send the text of a sentence exactly as it came, with the article's `id` and the sentence's `number`. Then the sentence counts for the report. For a text that the user typed, leave both out (`null`): the server then keeps only the score.

**Set the OkHttp read timeout to 60 seconds.** The default of 10 is too short when two others are waiting.

The request must say its size (`Content-Length`). OkHttp does this for a body of bytes, as in the app.

## 6. When it goes wrong

Read the error body as `Problem` and choose by `code`, never by `detail`.

| `code` | Show | Do |
|---|---|---|
| `device_unknown` | Nothing | Register again, then send the same request once more |
| `device_blocked` | "This phone is blocked." | Offer only to delete the data |
| `not_found` | "This is no longer available." | Load the list again |
| `recording_unclear` | "We could not hear the sentence. Try again in a quiet place." | Record again |
| `unknown_words` | "We cannot score: …" with `words` | Next sentence |
| `server_busy` | "Someone else is being scored." | Send the same recording again after `Retry-After` seconds, at most twice |
| `too_many_requests` | "You reached the limit." | Wait `Retry-After` seconds; this can be hours |
| `recording_too_long`, `upload_too_large` | "Please read one sentence." | Record again |
| `text_too_long`, `text_empty`, `not_wav`, `invalid_request` | A general error | A mistake in the app: fix it |
| A 503 without a readable body | "The server is busy." | Like `server_busy`, after 10 seconds |
| `internal_error`, no connection | A general error | Offer to try again |

## 7. Show the result honestly

- Colour a word from `start` to `end` in the text that was sent (`text.substring(start, end)` works, also after an emoji), and add a sign that is not a colour, such as an underline.
- **An unmarked word is not proven correct.** The beta misses about three in four badly said words. Write "Practise these words", not "The rest is perfect".
- Native speakers get about 8 of 10. Do not show 7.9 as "79%" or as a school grade.
- For "sounds to practise", take the lowest sounds of the words that need practice.
- Say that the scores come from a beta model, and that the recording is sent to a server and not kept.

## 8. The report

`GET /v1/report` gives the last 12 weeks (`start`, `practices` and the average `score`, or `null` for a week without practice), the `id` of each finished article, and at most 10 words that need most practice. Weeks start on Monday, in UTC. Say here too that the scores are beta.

An article is finished when every sentence was scored at least once. If the article changes, new sentences have to be read first.

## 9. Movies

`GET /v1/movies` gives the published movies. `poster` can be empty and `year` can be `null`. Load the pictures from the address that is given.

TMDB asks for its logo and this notice in the app, for example on an "About" page: "This application uses TMDB and the TMDB APIs but is not endorsed, certified, or otherwise approved by TMDB." Read [the rules for the logo](https://developer.themoviedb.org/docs/faq) before the release. A movie with `source` `own` does not come from TMDB.

## 10. Security

Put no secret in the app: anyone can read an APK. The server limits each phone (100 scores a day) and each address, and people on one mobile network can share an address.
