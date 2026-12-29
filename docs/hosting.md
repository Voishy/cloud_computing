# Hosting the API

For whoever looks after the server. Five containers: `web` answers the app and shows the dashboard, `scorer` holds the model, `database` is PostgreSQL, `jobs` does the daily work, and `backup` saves the database every day.

## What it needs

| | Minimum |
|---|---|
| Memory | 4 GB, with 3.5 GB free for the scorer |
| Processor | 2 cores, x86-64 (ARM is not tested) |
| Disk | 10 GB free. The image takes 5.3 GB |
| Software | Docker with Compose 2, git |
| Network | A domain name that points to the server, ports 80 and 443 |

Measured on 28 December 2026 with 2 cores: ready about 14 seconds after the start, 2 seconds for a short recording. `web` takes 70 MB of memory, `database` 25 MB, and `scorer` 1.3 GB for one short recording. The old server went up to 3 GB with the longest ones, so keep its limit.

## Start

```bash
git clone https://github.com/Voishy/cloud_computing.git
cd cloud_computing
python3 -c "import secrets as s; print(f'VOISHY_SECRET_KEY={s.token_urlsafe(50)}\nVOISHY_DB_PASSWORD={s.token_urlsafe(24)}')" >> .env
echo "VOISHY_HOSTS=voishy.example.com" >> .env
docker compose up -d --build
curl localhost:8000/health
```

`.env` holds two secrets and your domain name. Write it once and keep it: the database only opens with the password of its first start. A request for another domain name gets a 400.

The first build downloads about 3 GB. `{"status":"ok"}` means that it is ready. Is port 8000 taken? Put `VOISHY_PORT=8010` in `.env`.

Only `web` can be reached, and only from the server itself. `web` and `scorer` cannot write to the disk. All five start again after a crash or a reboot. The scorer uses at most 3.5 GB of memory and 2 cores. It has no way to the internet.

## The dashboard

It is at `/admin/`. Make the one admin yourself. The command asks for an email address and a password, and shows neither in a log:

```bash
docker compose exec web python manage.py createsuperuser
```

A new password: the same with `changepassword <email>`, with the email in small letters. Five wrong passwords lock the sign-in for 15 minutes, for that email from that address. `docker compose restart web` ends a lock.

Every Monday, look at the overview there. `docker compose ps` shows whether the daily work and the backup still run: both must be `healthy`.

For the movie search, put the "API Read Access Token" of your TMDB account in `.env` as `VOISHY_TMDB_KEY=...`, then `docker compose up -d`. Without it you can still write movies yourself.

## HTTPS

**Nothing runs on ports 80 and 443 yet:** install [Caddy](https://caddyserver.com/docs/install) and use this `Caddyfile`. It gets the certificate by itself.

```
{
    servers {
        timeouts {
            read_body 30s
        }
    }
}

voishy.example.com {
    request_body {
        max_size 4MB
    }
    reverse_proxy localhost:8000 {
        request_buffers 4MB
    }
}
```

The time limit stops visitors who start an upload and never finish it. Keep `request_buffers` too: it lets Caddy wait for slow uploads. Without it, 16 slow uploads at once stop the API for everybody. nginx below waits by itself.

**A web server already runs there:** add a site to it. For nginx, next to the certificate settings:

```nginx
location / {
    proxy_pass http://127.0.0.1:8000;
    proxy_set_header Host $host;
    proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
    proxy_read_timeout 60s;
    client_max_body_size 4m;
    client_body_buffer_size 4m;
    client_body_timeout 30s;
}
```

Keep `client_body_buffer_size`: without it nginx writes each recording to the disk for a moment, and the app promises that recordings are not stored.

Only a web server on the same computer may name the visitor's address: `compose.yaml` trusts one address, `172.31.250.1`. If that network is already in use, change it in all three places there. If the web server runs in a container of its own, put its address in `VOISHY_TRUSTED_PROXIES` there.

`X-Forwarded-For` is needed: without it all visitors count as one and share one limit. If Cloudflare or another service stands in front of the web server, its address is counted instead of the visitor's. Set up the web server to restore the real address first.

**The web server's own logs hold visitors' addresses.** The API logs none.

## Look after it

| Task | Command |
|---|---|
| Is it well? | `docker compose ps` |
| What happened? | `docker compose logs --tail 50`: time, status and duration, never the text |
| Is the model off? | `/health` answers 503 and the app gets `server_busy`. `docker compose restart scorer` loads it again |
| Make a backup now | `docker compose exec backup sh /backup.sh now` |
| Update | Make a backup, then `git pull && docker compose up -d --build` |
| Go back | `git checkout <older commit> && docker compose up -d --build`. If the tables changed since then, also restore the backup from before the update |
| Lower the limits | `VOISHY_PER_PHONE=50`, `VOISHY_PER_DAY=50` or `VOISHY_TOTAL_PER_DAY=200` in `.env`, then `docker compose up -d` |
| Stop | `docker compose down` |
| Remove everything | `docker compose down --rmi all && docker builder prune`, then delete the folder. Add `--volumes` only if the database may be lost too. `prune` also clears the build cache of other projects |

The counters for addresses start again after a restart. The one for each phone does not.

## Every day

At 01:00 UTC, at each start, and an hour after a failure, `jobs` writes the totals, deletes the accounts without use for 12 months, asks TMDB for changes and removes old sign-ins. Nothing is deleted if the totals fail. By hand: `docker compose exec jobs python manage.py daily`. Twice does no harm.

`backup` saves the database once a day and removes old files before they are 14 days old, but only after a new one is good. If it is `unhealthy`, repair it soon: the old files then stay longer than the app promises. A backup does not hold `.env`, so keep a copy of that somewhere safe.

**A copy on another computer** is up to you: these backups lie on the same disk as the database. This puts them in a folder that you can then copy:

```bash
docker compose cp backup:/backups ./voishy-backups
```

The files hold the scores of all users, and the admin's email address, password (as a hash) and open sign-ins. Keep them private, and delete your copies after 14 days too: the app promises that.

## Restore a backup

This replaces the whole database. Use the version of the code that made the backup, and update after that.

```bash
docker compose exec backup ls /backups
docker compose stop web jobs
docker compose exec backup sh /backup.sh restore <file name>
docker compose up -d
```

- First it saves what is there now, and gives you the name of that file. That is the way back if something goes wrong.
- Users who deleted their account after the backup was made would come back. So the command deletes every account that the database no longer has now.
- **Did you delete accounts by mistake, or is the database broken?** Put `all` behind the file name. Then everything in the backup comes back, also accounts that users deleted, and it goes on if the database now cannot be saved. The app told those users that their data is gone, so delete them again if you know them.
- A phone that registered after the backup makes its account again by itself.

On a new server, start everything once and bring the file in like this. `docker compose cp` keeps the wrong owner. Then do the steps above.

```bash
docker compose exec -T backup sh -c 'cat > /backups/mine.dump' < mine.dump
```

## Other hosts

The images should run on any host for containers that also offers PostgreSQL and a private network between the two services. **None has been tried.** There, set `VOISHY_TRUSTED_PROXIES` to the addresses of the host's own proxies, or all visitors share one limit.
