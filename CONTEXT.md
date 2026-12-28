# Words used in this project

| Word | Meaning |
|---|---|
| **Recording** | One WAV file with one spoken sentence, at most 15 seconds |
| **Text** | The sentence the user was asked to read, at most 30 words |
| **Word** | A part of the text. "Let's" is one word, "re-do" is two |
| **Sound** | The smallest unit that gets a score, named as in CMUdict: `IY` is the sound in "sea" |
| **Score** | 0 to 10. For the recording, a word or a sound |
| **Needs practice** | A word scored below 6 |
| **Unclear** | The recording does not hold the text: silence, noise or something else. No score is given |
| **Unknown word** | A word without a known pronunciation, such as a name or a number in digits |
| **Scorer** | The part that turns a recording and a text into scores. Real or fake |
| **Web** | The service that the app talks to. It has the database and the limits |
| **Scorer service** | The service that holds the scorer and its queue. Only web talks to it |
