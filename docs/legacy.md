# The 2023 version

The Bangkit 2023 capstone team (CH2-PS580) built an article API here with Firebase Cloud Functions, Express and Firestore. The code is kept, unchanged, under the tag [`bangkit-2023`](https://github.com/Voishy/cloud_computing/tree/bangkit-2023).

| Endpoint | What it did |
|---|---|
| `POST /api/create` | Saved an article: title, reading time, text |
| `GET /api/getAll` | Listed all articles. The Android app used only this one |
| `GET /api/get/:id` | Returned one article |
| `PUT /api/update/:id` | Changed an article |
| `DELETE /api/delete/:id` | Deleted an article |

## Checked on 27 December 2026

The code ran on a computer with a stand-in database and a made-up key.

- Every endpoint answered for a normal article.
- There was no login check: anyone could create, change and delete articles.
- An empty article was saved, and a missing article was answered with "Success".
- `npm audit` listed 34 known problems in the packages, 4 of them critical.
- The public server no longer worked: five requests gave one 500 and four 503 answers.

## The old key

The 2023 commit holds `serviceAccountKey.json`, the key of the team's Firebase project. It is gone from `main`, but **it stays in the git history, so it must be treated as public**. Only the owner of that Firebase project can switch it off. Nobody has tested whether it still works.
