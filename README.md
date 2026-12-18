# Flood Alert System

Flood risk forecasts for any river point, and Telegram alerts for watched places.
River discharge comes from the free Open-Meteo Flood API (GloFAS). Each place gets
its own 2, 5 and 20 year flood levels, and the 50 member ensemble forecast is compared
with them to give a daily risk level: Low, Watch, Warning or Severe.

## Running it

```bash
cp .env.example .env    # then set ADMIN_TOKEN and TELEGRAM_BOT_TOKEN
docker compose up -d --build
```

The API runs at http://localhost:8000 and its interactive docs at http://localhost:8000/docs.
Never commit `.env`: it holds the admin and Telegram tokens.

Run the tests inside the API container. They use a separate test database and never
start the scheduler:

```bash
docker compose exec api python -m pytest
```

The test database is `flood_test` on the same Postgres server. To run test files in
parallel, give each run its own database with `TEST_DB_NAME`, for example
`docker compose exec -e TEST_DB_NAME=flood_test_2 api python -m pytest tests/test_jobs.py`.
Databases named `flood_test*` hold only test data: tests wipe them at the start of
every test, and they are safe to keep or drop.

## Automatic alert checks

The API checks every watched place on a timer and sends any Telegram alerts that are
due. A place is checked when its river is confirmed and it has at least one active
Telegram subscriber.

| Setting | Default | Meaning |
|---|---|---|
| `SCHEDULER_ENABLED` | `true` | Run checks on a timer inside the API. |
| `ALERT_CHECK_INTERVAL_HOURS` | `6` | Hours between checks. Fractions such as `0.5` work. |
| `RUN_CHECK_ON_STARTUP` | `true` in Docker Compose, `false` in tests | Also check as soon as the API starts. Without this, every restart pushes the next check back by a full interval. |

Set them in `.env`, then restart the API. A check never runs twice at the same time,
and checks missed while the computer was asleep run once, not several times.

Only one check sends alerts at a time, even if several API containers run: each check
takes a PostgreSQL advisory lock first. `POST /admin/alerts/run` starts a check by hand
and goes through the same lock.

## Job history: `GET /admin/jobs`

Admin only: send the `X-Admin-Token` header.

```bash
curl -H "X-Admin-Token: $ADMIN_TOKEN" http://localhost:8000/admin/jobs
```

It returns whether the scheduler is on, the time of the next scheduled check
(`next_run_at`, UTC), and the last 20 runs, newest first. Each run has its
`job_name` (`scheduled_alert_check` or `manual_alert_check`), start and finish times,
`status`, the check's `summary` and any `error`.

| Status | Meaning |
|---|---|
| `running` | The check is in progress. |
| `success` | The check finished. `summary` shows what was sent, skipped or failed for each place. A failed message to one subscriber does not fail the run. |
| `failed` | The check stopped with an error, shown in `error` with secrets removed. The next scheduled check still runs. `interrupted (process killed)` means the API stopped during the run; it is set at the next start, for runs older than 15 minutes. |
| `skipped_locked` | Another check held the lock, so this one sent nothing. A manual run that is skipped returns HTTP 409. |

## Dashboard

A map in `dashboard/` (React, Vite, TypeScript and Leaflet) shows every registered
place as a circle coloured by its latest risk level: green for Low, yellow for Watch,
orange for Warning and red for Severe. Grey means stale: the place has not been scored
yet, or its score is more than 12 hours old. Click a marker for the name, level and
when it was last scored, in your local time.

Each alert check scores every place, so the map updates on the same schedule. The
map reads `GET /map/locations`, which is public and returns only names, coordinates
and risk levels, never subscriber details.

You need Node.js 22.12 or newer. With the API running:

```bash
cd dashboard
cp .env.example .env    # VITE_API_URL: the API address, http://localhost:8000 by default
npm install
npm run dev             # open http://localhost:5173
npm test                # colour and stale rules
npm run build           # production build in dashboard/dist
```

The API only accepts browser requests from the addresses in `CORS_ORIGINS`
(`http://localhost:5173` by default). If you serve the dashboard from another address,
add it there and restart the API.
