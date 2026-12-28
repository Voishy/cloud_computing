# Two Django services, not one and not six

Decided by Nabiel on 28 December 2026.

## Decision

The server has two services: `web` for everything with data, and `scorer` for the model. They share one repo. Only `web` uses the database.

## Why the scorer is separate

It needs about 3 GB of memory, handles one recording at a time, and may need a graphics card later. If it stops, articles, reports and the dashboard keep working.

## Why the rest is not split

- A report needs phones, articles and scores together. In one database that is one query.
- Deleting an account must remove everything. In one database that is one step that cannot stop halfway.
- One developer looks after it, and it must cost nothing. Every service adds a program to run, watch and update.

Separate services help when several teams must release on their own. That is not the case here.

## When to look again

When one part needs its own team, its own release rhythm or far more computers than the rest. The parts of `web` are separate Django apps, so each has a clear border to cut along.
