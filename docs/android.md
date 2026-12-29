# Guide for the Android app

How the app uses the scoring API. The exact contract is [openapi.json](../openapi.json), the words are explained in [CONTEXT.md](../CONTEXT.md). The Kotlin code is a starting point and **has not been compiled yet**.

## 1. Work without the real server

Docker is needed, and an `.env` file with two secrets, see the [README](../README.md).

```bash
docker compose -f compose.yaml -f compose.fake.yaml up -d --build
```

- The emulator reaches your computer at `http://10.0.2.2:8000`. Android blocks plain HTTP by default, so allow that address in a network security config **for debug builds only**.
- A real phone on a USB cable: run `adb reverse tcp:8000 tcp:8000` and use `http://localhost:8000`.
- The fake server checks uploads like the real one. Every third word needs practice. The word "blorpt" gives `unknown_words`, and "unclear" gives `recording_unclear`.
- The fake server has the same limits as the real one. For a lot of testing, add `VOISHY_PER_PHONE=100000`, `VOISHY_PER_MINUTE=1000`, `VOISHY_PER_DAY=100000` and `VOISHY_TOTAL_PER_DAY=100000` to `.env`.
- Without Python: `npx @stoplight/prism-cli mock openapi.json`. It returns examples and does not check the recording.

## 2. Record

Send **WAV, 16 kHz, mono, 16-bit**. `MediaRecorder` cannot write WAV, and the server refuses M4A. Use `AudioRecord` and put a 44-byte header in front.

```kotlin
const val RATE = 16_000

/** Call from a background thread, with the RECORD_AUDIO permission granted. */
@RequiresPermission(Manifest.permission.RECORD_AUDIO)
fun recordWav(keepGoing: () -> Boolean): ByteArray {
    val size = maxOf(
        AudioRecord.getMinBufferSize(RATE, AudioFormat.CHANNEL_IN_MONO, AudioFormat.ENCODING_PCM_16BIT),
        RATE,
    )
    val recorder = AudioRecord(
        MediaRecorder.AudioSource.MIC, RATE,
        AudioFormat.CHANNEL_IN_MONO, AudioFormat.ENCODING_PCM_16BIT, size,
    )
    val sound = ByteArrayOutputStream()
    val buffer = ByteArray(size)
    try {
        recorder.startRecording()
        while (keepGoing() && sound.size() < 14 * RATE * 2) {
            val read = recorder.read(buffer, 0, buffer.size)
            if (read < 0) error("recording failed: $read")
            sound.write(buffer, 0, read)
        }
        recorder.stop()
    } finally {
        recorder.release()
    }
    return wavHeader(sound.size()) + sound.toByteArray()
}

fun wavHeader(bytes: Int): ByteArray = ByteBuffer.allocate(44).order(ByteOrder.LITTLE_ENDIAN).apply {
    put("RIFF".toByteArray()); putInt(36 + bytes); put("WAVEfmt ".toByteArray())
    putInt(16); putShort(1); putShort(1); putInt(RATE); putInt(RATE * 2); putShort(2); putShort(16)
    put("data".toByteArray()); putInt(bytes)
}.array()
```

The loop stops at 14 seconds, below the limit of 15.

## 3. One sentence at a time

Show a passage sentence by sentence and send each recording on its own. The model was tested on short sentences, and the answer comes in seconds. Split a sentence of more than 30 words at a comma. Write numbers as words: "forty two", not "42".

## 4. Send

```kotlin
interface VoishyApi {
    @Multipart
    @POST("v1/scores")
    suspend fun score(@Part audio: MultipartBody.Part, @Part("text") text: RequestBody): Response<Scores>
}

data class Scores(val score: Double, val words: List<WordScore>, val model: String)
data class WordScore(
    val text: String, val start: Int, val end: Int, val score: Double,
    @SerializedName("needs_practice") val needsPractice: Boolean, val sounds: List<SoundScore>,
)
data class SoundScore(val sound: String, val score: Double)
data class Problem(val title: String, val status: Int, val detail: String, val code: String, val words: List<String>?)

val audio = MultipartBody.Part.createFormData(
    "audio", "recording.wav", wav.toRequestBody("audio/wav".toMediaType()),
)
val answer = api.score(audio, sentence.toRequestBody("text/plain".toMediaType()))
```

**Set the OkHttp read timeout to 60 seconds.** The default of 10 is too short when two others are waiting.

The request must say its size (`Content-Length`). OkHttp does this for a recording that is sent as above.

## 5. When it goes wrong

Read the error body as `Problem` and choose by `code`, never by `detail`.

| `code` | Show | Do |
|---|---|---|
| `recording_unclear` | "We could not hear the sentence. Try again in a quiet place." | Record again |
| `unknown_words` | "We cannot score: …" with `words` | Next sentence |
| `server_busy` | "Someone else is being scored." | Send the same recording again after `Retry-After` seconds, at most twice |
| `too_many_requests` | "You reached the limit." | Wait `Retry-After` seconds; this can be hours |
| `recording_too_long`, `upload_too_large` | "Please read one sentence." | Record again |
| `text_too_long`, `text_empty`, `not_wav`, `invalid_request` | A general error | A mistake in the app: fix it |
| A 503 without a readable body | "The server is busy." | Like `server_busy`, after 10 seconds |
| `internal_error`, no connection | A general error | Offer to try again |

## 6. Show the result honestly

- Colour a word from `start` to `end` in the text that was sent (`text.substring(start, end)` works, also after an emoji), and add a sign that is not a colour, such as an underline.
- **An unmarked word is not proven correct.** The beta misses about three in four badly said words. Write "Practise these words", not "The rest is perfect".
- Native speakers get about 8 of 10. Do not show 7.9 as "79%" or as a school grade.
- For "sounds to practise", take the lowest sounds of the words that need practice.
- Say that the scores come from a beta model, and that the recording is sent to a server and not kept.

## 7. Security

Put no secret in the app: anyone can read an APK. First ask `POST /v1/devices` for a key, and send it with every request (see `/docs`). Keep that key in the app's private storage. The server limits requests per address, and people on one mobile network can share an address.
