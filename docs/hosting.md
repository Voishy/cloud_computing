# Hosting the API

For whoever looks after the server. One container, no database, nothing to back up.

## What it needs

| | Minimum |
|---|---|
| Memory | 4 GB, with 3.5 GB free for this container |
| Processor | 2 cores, x86-64 (ARM is not tested) |
| Disk | 10 GB free. The image takes 5.3 GB |
| Software | Docker with Compose 2, git |
| Network | A domain name that points to the server, ports 80 and 443 |

Measured on 27 December 2026 with 2 cores: ready about 10 seconds after the start, 1 second for a short recording, up to 3 GB of memory.

## Start

```bash
git clone https://github.com/Voishy/cloud_computing.git
cd cloud_computing
docker compose up -d --build
curl localhost:8000/health
```

The first build downloads about 3 GB. `{"status":"ok"}` means that it is ready. Is port 8000 taken? Put `VOISHY_PORT=8010` in a file named `.env`.

The container listens only on the server itself, uses at most 3.5 GB of memory and 2 cores, cannot write to the disk, and starts again after a crash or a reboot.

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
    reverse_proxy localhost:8000
}
```

The time limit stops visitors who start an upload and never finish it.

**A web server already runs there:** add a site to it. For nginx, next to the certificate settings:

```nginx
location / {
    proxy_pass http://127.0.0.1:8000;
    proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
    proxy_read_timeout 60s;
    client_max_body_size 4m;
    client_body_buffer_size 4m;
    client_body_timeout 30s;
}
```

Keep `client_body_buffer_size`: without it nginx writes each recording to the disk for a moment, and the app promises that recordings are not stored.

Only a web server on the same computer may name the visitor's address: `compose.yaml` trusts one address, `172.31.250.1`. If that network is already in use, change it in all three places there. If the web server runs in a container of its own, set `FORWARDED_ALLOW_IPS` to its address.

`X-Forwarded-For` is needed: without it all visitors count as one and share one limit. If Cloudflare or another service stands in front of the web server, its address is counted instead of the visitor's. Set up the web server to restore the real address first.

**The web server's own logs hold visitors' addresses.** The API logs none.

## Look after it

| Task | Command |
|---|---|
| Is it well? | `docker compose ps` |
| What happened? | `docker compose logs --tail 50`: time, status and duration, never the text |
| Update | `git pull && docker compose up -d --build` |
| Go back | `git checkout <older commit> && docker compose up -d --build` |
| Lower the limits | `VOISHY_PER_DAY=50` or `VOISHY_TOTAL_PER_DAY=200` in `.env`, then `docker compose up -d` |
| Stop | `docker compose down` |
| Remove everything | `docker compose down --rmi all && docker builder prune`, then delete the folder. `prune` also clears the build cache of other projects |

The counters of the limits start again after a restart.

## Other hosts

The same image should run on any host for containers with 4 GB of memory, such as Google Cloud Run. Modal needs a small extra file. **Neither has been tried.** There, set `FORWARDED_ALLOW_IPS` to the addresses of the host's own proxies, or all visitors share one limit.
