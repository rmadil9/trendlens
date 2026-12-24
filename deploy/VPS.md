# Running TrendLens behind an existing proxy

For a server where another app's Caddy already owns ports 80 and 443.

```
browser ──HTTPS──▶ Caddy (other app) ──trendlens_proxy network──▶ nginx ─┬▶ backend ─┬▶ qdrant
                                                               └▶ mcp ─────┘
```

- Nothing in TrendLens publishes a port.
- Only nginx shares a network with Caddy.
- Assumes the repo is at `/opt/trendlens` and the domain points at the server.

`dc` below means `docker compose -f docker-compose.vps.yml`:

```bash
alias dc='docker compose -f docker-compose.vps.yml'   # run from /opt/trendlens
```

## 1. Code and settings

```bash
git clone https://github.com/rmadil9/trendlens.git /opt/trendlens
cd /opt/trendlens
echo "DOMAIN=trendlens.adil9.tech" > .env
cp backend/.env.example backend/.env
chmod 600 backend/.env
nano backend/.env        # GEMINI_API_KEY, ANTHROPIC_API_KEY; optional: GUARDRAIL_* and AWS_*
```

## 2. Network and containers

```bash
docker network create --subnet 172.30.0.0/24 trendlens_proxy
dc up -d --build
dc ps
```

A different subnet needs `PROXY_SUBNET=...` in `.env`.

## 3. Copy existing data (optional)

Both stores must move together: SQLite records which articles are indexed, and
Qdrant holds the index. Same Qdrant version and embedding model on both sides.

On the source machine, from the repo root, with local Qdrant running:

```bash
mkdir -p /tmp/trendlens-migrate && cd /tmp/trendlens-migrate

# a consistent copy, safe while the app is running
python3 -c "import sqlite3,sys; a=sqlite3.connect(sys.argv[1]); b=sqlite3.connect('trendlens.db'); a.backup(b)" \
  <repo>/backend/data/trendlens.db

name=$(curl -sf -X POST 'localhost:6333/collections/trendlens_gemini/snapshots?wait=true' \
  | python3 -c "import json,sys; print(json.load(sys.stdin)['result']['name'])")
curl -sf -o trendlens.snapshot "localhost:6333/collections/trendlens_gemini/snapshots/$name"
sha256sum trendlens.db trendlens.snapshot
```

Copy both files to `/root/trendlens-migrate/` on the server, compare the
checksums, then:

```bash
cd /opt/trendlens
dc stop backend
dc cp /root/trendlens-migrate/trendlens.db backend:/app/data/trendlens.db
dc run --rm --no-deps -u root backend chown app:app /app/data/trendlens.db
dc start backend

dc cp /root/trendlens-migrate/trendlens.snapshot backend:/tmp/trendlens.snapshot
dc exec -T backend python -m scripts.restore_snapshot /tmp/trendlens.snapshot
```

This replaces whatever the server already holds. Do it before the first
scheduled run.

## 4. Connect the proxy

This changes the other app. `$INFRA` is its folder with the Caddyfile.

```bash
cp -p $INFRA/Caddyfile /root/Caddyfile.before-trendlens
docker network connect trendlens_proxy infra-caddy-1      # live, no restart

# append in place: the container mounts this one file, and an editor that
# replaces the file would leave the container reading the old copy
{ echo; cat /opt/trendlens/deploy/Caddyfile.trendlens; } >> $INFRA/Caddyfile

docker exec infra-caddy-1 caddy validate --config /etc/caddy/Caddyfile
docker exec -w /etc/caddy infra-caddy-1 caddy reload
```

Reload only if `validate` passes.

`docker network connect` is lost when the Caddy container is recreated. To keep
it, add this to the other app's compose file and commit it there:

```yaml
services:
  caddy:
    networks: [default, trendlens_proxy]   # keep `default`, or it loses its own app

networks:
  trendlens_proxy:
    external: true
```

## 5. Scheduled indexing

```bash
crontab -l                               # must be empty, or merge by hand
crontab deploy/crontab.vps.example

# run both once by hand; the crontab sets this variable for scheduled runs
export TRENDLENS_COMPOSE_FILE=docker-compose.vps.yml
deploy/cron/ingest.sh && deploy/cron/embed.sh
```

Logs are in `logs/`.

## 6. Check

```bash
curl -fsS https://trendlens.adil9.tech/api/health
```

The MCP server, from a computer with Claude Code:

```bash
claude mcp add --transport http trendlens https://trendlens.adil9.tech/mcp
claude mcp list          # trendlens should show as connected
```

## Update later

```bash
cd /opt/trendlens && git pull && dc up -d --build && dc restart nginx
```

The restart matters: nginx looks up the backend's address only when it starts.

## Undo

```bash
cat /root/Caddyfile.before-trendlens > $INFRA/Caddyfile
docker exec -w /etc/caddy infra-caddy-1 caddy reload
docker network disconnect trendlens_proxy infra-caddy-1
crontab -r                               # only if TrendLens added the sole entries
cd /opt/trendlens && docker compose -f docker-compose.vps.yml down     # keeps data volumes
```
