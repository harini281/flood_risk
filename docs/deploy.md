# Deploying Flood Alert

This guide puts the app online with HTTPS on your own domain. The steps marked
**YOU** need your accounts, your money, or your phone. Nothing in this repository creates
accounts or spends money.

What has to run all the time:

- **PostgreSQL with PostGIS**: the database.
- **The API**: it also runs the alert check every 6 hours.
- **The Telegram bot worker**: it polls Telegram. Run exactly one copy anywhere: two
  copies of the same bot fight over its messages, and that includes your local
  `docker compose` bot.
- **The dashboard**: static files.
- **Nightly database backups.**

Measured on the local production stack (23 December 2026), the containers use about
300 MB of memory at rest: database 90 MB, API 120 MB, bot 64 MB, Caddy 18 MB, backup
3 MB. The API image is 811 MB on disk.

## Hosting options compared

Prices were checked on each provider's own pricing page on **23 December 2026**. They
change, so check again before paying.

| | Small VPS running `docker-compose.prod.yml` | Render | Railway |
|---|---|---|---|
| **Pages checked** | [DigitalOcean droplets](https://www.digitalocean.com/pricing/droplets); [Hetzner cost-optimized](https://www.hetzner.com/cloud/cost-optimized/) and [regular-performance](https://www.hetzner.com/cloud/regular-performance/) | [render.com/pricing](https://render.com/pricing), [PostgreSQL extensions](https://render.com/docs/postgresql-extensions), [background workers](https://render.com/docs/background-workers) | [railway.com/pricing](https://railway.com/pricing), [plans](https://docs.railway.com/reference/pricing/plans), [PostgreSQL guide](https://docs.railway.com/guides/postgresql) |
| **Stated prices** | DigitalOcean Basic: 1 GiB / 1 vCPU / 25 GiB SSD / 1,000 GiB transfer **$6.00/month**; 2 GiB **$12.00/month**; public IPv4 included. Hetzner CX23: 2 vCPU / 4 GB / 40 GB **€5.99/month excl. VAT**, but marked "currently unavailable" when checked. | Web service and worker from **$7/month** each (512 MB). Postgres from **$6/month** (256 MB), storage $0.30/GB. Free plans exist with usage limits. | Hobby **$5/month including $5 of usage**. Usage: about $10 per GB of memory a month, $20 per vCPU a month, $0.15 per GB of volume a month. |
| **This app, per month** | **$6** (DigitalOcean 1 GiB), or €5.99 + VAT on Hetzner when it is back in stock | About **$20** + storage: an API service ($7), a bot worker ($7), Postgres ($6); the dashboard as a static site | Roughly **$5 to $10**. This is our estimate from the memory measured above and the stated rates, not a price on the page. |
| **Always-on bot and scheduler** | Yes: you run the containers. | Yes: "Background workers are services that run continuously". The pricing page doesn't say whether free web services sleep, so use paid ones. | Yes on Hobby: "Hobby and above run always-on". Free-plan services sleep after 5 to 10 minutes, which stops the bot. |
| **PostGIS** | Yes: the same `postgis/postgis` image as development. | Yes: `postgis` is a supported extension (`CREATE EXTENSION postgis`). | Yes: listed in Railway's Postgres extensions. |
| **Backups** | The included nightly `pg_dump` keeps 7 days on the server. Copy them off the server yourself. DigitalOcean's own server backups cost 20% (weekly) or 30% (daily) of the droplet price. | Point-in-time recovery: 3 days on Hobby. | Not checked. Use `pg_dump` yourself. |
| **Limits** | You patch the operating system and watch the disk. 1 GiB is tight for building the images, so add swap (step 4). | Changes the layout: no Caddy, a separate service each. `docker-compose.prod.yml` isn't used. | Volumes are limited to 5 GB on Hobby. Same layout change as Render. At a hard spending limit, services are taken offline. |

**Recommendation for a student budget: a small VPS running `docker-compose.prod.yml`.**
- **Cost:** it's the cheapest at $6 a month.
- **Tested:** it runs exactly what was tested locally: HTTPS, backups, health checks and restore.
- **No limits that matter here:** the always-on bot, the scheduler and PostGIS all just work.

Choose DigitalOcean's 1 GiB droplet with the swap file from step 4, or the 2 GiB droplet
($12) if you'd rather not think about memory. A Hetzner CX23 has more memory for the
price, so use it instead if it's back in stock.

Railway is the best managed alternative, at about $5 to $10 a month, if you'd rather not run a
server. It needs the services set up one by one instead of with this compose file.

## Step by step: a VPS with `docker-compose.prod.yml`

You'll need a domain. Any registrar works; the domain's price isn't included above.

### 1. Create the server (YOU)

1. Create a DigitalOcean account and add a payment method.
2. Create a Droplet:
   - **Image:** Ubuntu 24.04 LTS.
   - **Plan:** Basic, 1 GiB, $6/month.
   - **Region:** the region nearest your users.
   - **Authentication:** an **SSH key**, not a password.
3. Note the droplet's public IPv4 address. Below it is written as `203.0.113.10`.

### 2. Point the domain at it (YOU)

At your registrar's DNS settings, add an **A record**:
- **Name:** `flood`, to use `flood.yourdomain.org`, or `@` for the bare domain.
- **Value:** the droplet's IPv4 address.

Wait until `nslookup flood.yourdomain.org` shows that address; this usually takes minutes.
Caddy can only get a certificate once the address is in place.

### 3. Secure the server

```bash
ssh root@203.0.113.10
apt update && apt upgrade -y
ufw allow OpenSSH && ufw allow 80/tcp && ufw allow 443/tcp && ufw allow 443/udp
ufw --force enable
```

### 4. Add swap (1 GiB droplets)

Building the images needs more than 1 GiB of memory.

```bash
fallocate -l 2G /swapfile && chmod 600 /swapfile && mkswap /swapfile && swapon /swapfile
echo '/swapfile none swap sw 0 0' >> /etc/fstab
```

### 5. Install Docker

Use Docker's official install script:

```bash
curl -fsSL https://get.docker.com | sh
docker compose version
```

### 6. Get the code

```bash
git clone https://github.com/harini281/flood_risk.git /opt/flood-alert
cd /opt/flood-alert
```

### 7. Set the secrets (YOU)

```bash
cp .env.prod.example .env.prod
chmod 600 .env.prod
openssl rand -hex 24   # paste as POSTGRES_PASSWORD
openssl rand -hex 32   # paste as ADMIN_TOKEN
nano .env.prod
```

Fill in:
- `DOMAIN`: for example `flood.yourdomain.org`.
- `POSTGRES_PASSWORD` and `ADMIN_TOKEN`: from the two commands above.
- `TELEGRAM_BOT_TOKEN`: from @BotFather.

Leave `TELEGRAM_LOGIN_DOMAIN` empty for now. Never paste these values into a chat,
issue or commit; `.env.prod` is ignored by git.

If a required value is missing, `docker compose` stops and names it. If one is too weak,
such as a short admin token or the default database password, the API and bot refuse to
start and list what to fix in their logs.

### 8. Stop any other copy of the bot (YOU)

On your own computer, run `docker compose stop bot`. Otherwise two copies poll the same
bot and messages get lost.

### 9. Start everything

```bash
docker compose -f docker-compose.prod.yml --env-file .env.prod up -d --build --wait
docker compose -f docker-compose.prod.yml --env-file .env.prod ps
```

All five services should say `healthy`. Then check:

- `https://flood.yourdomain.org` shows the map. The padlock means Caddy got a Let's
  Encrypt certificate.
- `https://flood.yourdomain.org/api/health` returns `{"status":"ok","database":"ok"}`.
- `https://flood.yourdomain.org/api/docs` returns 404, because docs are off in
  production.

### 10. Add the pilot locations

The production database starts empty. Add the pilot places with their chosen river cells;
choosing the river marks it confirmed:

```bash
D=https://flood.yourdomain.org/api
curl -s -X POST $D/locations -H "Content-Type: application/json" \
  -d '{"name":"Hanwella","lat":6.91,"lon":80.08,"river_lat":6.925,"river_lon":80.025}'
curl -s -X POST $D/locations -H "Content-Type: application/json" \
  -d '{"name":"Cologne","lat":50.94,"lon":6.96,"river_lat":50.925,"river_lon":6.925}'
```

Hanwella's cell is provisional until the gauge comparison. Then run a check so the map
fills in, with the admin token from `.env.prod` in place of `$ADMIN_TOKEN`:

```bash
curl -s -X POST $D/admin/alerts/run -H "X-Admin-Token: $ADMIN_TOKEN"
```

### 11. Turn on "Log in with Telegram" (YOU, optional)

1. In Telegram, open @BotFather, send `/setdomain`, choose `@nexor_flood_alert_bot` and
   send your domain, for example `flood.yourdomain.org`.
2. On the server, set `TELEGRAM_LOGIN_DOMAIN=flood.yourdomain.org` in `.env.prod`, then
   run:
   ```bash
   docker compose -f docker-compose.prod.yml --env-file .env.prod up -d api
   ```
3. The sign-in page now shows Telegram's button. It only signs in to accounts that have
   already linked Telegram.

### 12. Real email (optional)

Until `SMTP_*` is set, confirmation and reset links are only written to the API log:

```bash
docker compose -f docker-compose.prod.yml --env-file .env.prod logs api | grep "DEV EMAIL"
```

Any SMTP provider works. Set the `SMTP_*` lines in `.env.prod` and restart the API.

## Backups and restore

The `backup` service writes `flood-YYYY-MM-DD.dump` into the `backups` volume:
- the first one as soon as the database answers
- then every night at `BACKUP_HOUR` (UTC, default 02:00)

It keeps `BACKUP_KEEP_DAYS` days (default 7).

```bash
C="docker compose -f docker-compose.prod.yml --env-file .env.prod"
$C exec backup ls -la /backups                           # list backups
$C logs backup | tail                                    # last backup result
```

**Copy backups off the server (YOU).** A backup on the same disk doesn't survive losing
the server. For example, from your own computer, once a week:

```bash
scp root@203.0.113.10:/var/lib/docker/volumes/flood-alert_backups/_data/flood-2026-12-23.dump .
```

**Restore** one backup. This replaces the whole database, so everything written after
that backup is lost:

```bash
sh deploy/restore.sh flood-2026-12-23.dump
```

The script:
1. Stops the web server, API and bot.
2. Drops and recreates the database.
3. Loads the backup with `pg_restore`.
4. Starts everything again.

Tested locally on 23 December 2026: after deleting all users from the production stack,
the restore brought them back, kept the migration version (`0001`), and the API came back
healthy.

To restore a backup you copied off the server, put it back in the volume first:

```bash
docker cp flood-2026-12-23.dump "$($C ps -q backup)":/backups/
```

## Updating

```bash
cd /opt/flood-alert
git pull
docker compose -f docker-compose.prod.yml --env-file .env.prod up -d --build --wait
```

Database migrations run automatically when the API and bot start, and never drop data.
Take a backup before big updates:

```bash
$C exec backup sh -c 'PGPASSWORD=$POSTGRES_PASSWORD pg_dump -h db -U $POSTGRES_USER -d $POSTGRES_DB -Fc -f /backups/before-update.dump'
```

## Trying the production setup on your own computer

Caddy gives `localhost` a certificate from its own local authority, so the browser warns
about it. `LOCAL_TEST=true` lets `localhost` pass the production checks. Never set it on
a server.

1. Make a file such as `env.prod.local` (not in the repo) with these lines:
   - `DOMAIN=localhost`
   - `POSTGRES_PASSWORD=`: 32 random hex characters
   - `ADMIN_TOKEN=`: 64 random hex characters
   - `TELEGRAM_BOT_TOKEN=`: a fake value such as `1234567890:AAFake-local-test-token-not-real-abcd`, so it doesn't compete with your real bot
   - `LOCAL_TEST=true`
2. Run:
   ```bash
   docker compose -p flood-prod -f docker-compose.prod.yml --env-file env.prod.local up -d --build --wait
   ```
3. Open https://localhost.

`-p flood-prod` keeps it apart from your development containers and their data. Remove it
with `docker compose -p flood-prod -f docker-compose.prod.yml --env-file env.prod.local down`.
Add `-v` to delete its test volumes too.
