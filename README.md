# Flood Alert System

Flood risk for the next 7 days at river points anywhere in the world, with a public
risk map, a trip planner and Telegram alerts, piloted in Sri Lanka. It compares each
river's 50-member GloFAS forecast with that river's own 2, 5 and 20 year flood levels,
gives a level (Low, Elevated, High or Severe), and messages people when it rises.

**This system does not replace official warnings.** Always follow official warnings
from your national disaster authority; in Sri Lanka, the Disaster Management Centre (DMC).

![The Command Centre: live counts by level, a 3D map of rivers as columns, high risk places, alert activity and the selected river's forecast](docs/screenshots/command-centre.png)

## Try it

It isn't online yet. [docs/deploy.md](docs/deploy.md) shows how to put it on a server.
To run it on your own computer you need Docker:

```bash
git clone https://github.com/harini281/flood_risk.git && cd flood_risk
cp .env.example .env     # set ADMIN_TOKEN; add TELEGRAM_BOT_TOKEN for alerts
docker compose up -d --build
```

Then open these:

- **Start:** http://localhost:5173. Press **Check my location** for the river near you,
  open the **Command Centre** (`#/command`) or the **3D Map Explorer** (`#/map3d`), or
  replay the May 2016 Kelani floods day by day (`#/replay`).
- **Sign up, then My trips:** plan a trip; each stop shows the forecast or, further
  ahead, the river's flood history for that month. Confirmation links are written to
  `docker compose logs api`.
- **Admin:** enter `ADMIN_TOKEN` to see counts, recent checks and a "Run the alert check now" button.
- **Telegram:** with your bot token set, press "Get Telegram alerts" on a place, or
  send `/start` to the bot.

[docs/demo_script.md](docs/demo_script.md) is a 2 minute walk-through, and
[CHANGELOG.md](CHANGELOG.md) lists what each version added.

## Architecture

```text
 Browser ── HTTPS ──> Caddy ──┬── /       dashboard (React, MapLibre GL, deck.gl, Leaflet,
                              │           Recharts; static files)
                              └── /api/*  API (FastAPI) ──── PostgreSQL + PostGIS
                                           │  scheduler: alert check every 6 h
 Telegram <── bot worker (one copy) ──────┤  (risk snapshots, alerts, trip alerts)
                                           └── Open-Meteo: GloFAS flood forecasts,
                                               reanalysis, rainfall, place search
 backup: nightly pg_dump, 7 days kept
```

- **API** (`app/`): risk rules, accounts, trips and the admin and public endpoints. It
  also runs the scheduled alert check under a database lock, so only one copy sends alerts.
- **Bot worker** (`app/bot/`): the only process that reads Telegram updates.
- **Database:** schema changes go through Alembic migrations, which run at startup.
- **Public place pages** read saved risk snapshots, so viewing them never calls Open-Meteo.
  The explorer and trip lookups call it on demand, cached per river cell.
- **`ml/`**: the backtests and the Layer 2 model. They are offline research and are not
  part of the live alerts.
- **Production** (`docker-compose.prod.yml`): Caddy with automatic HTTPS in front of
  everything, health checks, restart policies and nightly backups.
- **CI** (`.github/workflows/ci.yml`): runs every test and builds the images on each push.

## How it works

**Data.** River discharge comes from the free Open-Meteo Flood API, which serves the
GloFAS river model on a grid of about 5 km. Each place is matched to a river grid
cell; because the nearest cell can be a side stream, the API lists nearby cells by
flow so the right river can be chosen and confirmed.

**Flood levels.** For each river cell, the yearly maximum discharge from the GloFAS v4
reanalysis (1997 to 2022) is fitted with a Gumbel distribution to give the 2, 5 and
20 year flood levels: the flows exceeded on average once every 2, 5 and 20 years.
Levels are saved and refitted after 30 days.

**Risk rules.** The forecast has 50 ensemble members, each a slightly different
version of the next 7 days. For each day we count the share of members above each
flood level:

| Level | Rule |
|---|---|
| Severe | 30% or more of members above the 20 year level |
| High | 60% or more above the 2 year level, or 30% or more above the 5 year level |
| Elevated | 30% or more above the 2 year level |
| Low | anything less |

The place's risk is the highest level in the next 7 days, and the first day it occurs.

**Alerts.** Every few hours the API scores every place for the map and checks places
whose river is confirmed and that have Telegram subscribers. A subscriber gets an
alert only when the level rises above the last one they were sent, and an all clear
when it drops back to Low. Each check also saves a risk snapshot of every confirmed place
(its 7 days and flood levels), which is all the public dashboard reads, so page views never
call the forecast API. Every message tells people to follow official warnings,
and names the official service where we know it: the National Weather Service in the US,
and the DMC in Sri Lanka. US messages also say they are not a National Weather Service
watch or warning. For the same reason the levels are called Elevated and High, not Watch
and Warning, which are its official terms. Messages are in English for now; Tamil and
Sinhala wait for a native speaker's check.

## Results

Every number below comes from the replays and evaluations in `ml/`. None is typed in by hand.

### Backtest: would it have flagged the May 2017 floods?

No. We replayed 10 May to 10 June 2017 on four river points hit by the floods of
25 and 26 May (the Kalu Ganga at Ratnapura and near Kalutara, the Gin Ganga and the
Nilwala Ganga). None ever rose above Low: the river model's discharge barely moved
during the floods and peaked only on 3 June, at 30 to 47% of the 2 year flood level,
even on the larger Kalu Ganga near Kalutara. The gridded rainfall did not show the
downpour either, about 9 to 31 mm a day on 25 and 26 May, so the coarse river model
and rain grid both smooth out short, intense rain on these small, steep rivers.

The discharge-only baseline therefore would not have warned of May 2017. Adding rainfall
features was the planned fix (Layer 2, below); this backtest shows they would need
rainfall finer than this grid to see a storm like this one.

**Limits.** Open-Meteo has no archived forecasts for 2017, so the backtest uses the
reanalysis (the model's estimate of what happened) instead of the forecasts the system
would have had. It tests our flood levels, not how many days ahead a warning would
have come. The flood levels were fitted on years that include 2017. In this river
model, these rivers run highest in November and December rather than in the May to
June monsoon, another sign the model misses south-west monsoon rain here.

![Discharge against the flood levels, with rainfall, May to June 2017](docs/backtest_may2017.png)

### Other backtests: what they show

We also replayed four other events, listed in
[ml/backtest/events.json](ml/backtest/events.json), with the same rules:

| Event | Peak as % of 2 year level | Highest level | First flagged |
|---|---|---|---|
| Kelani Ganga at Hanwella, May 2016 (both candidate cells) | 216% and 211% | Severe | 15 May |
| Rhine at Cologne, January 2003 | 121% | Elevated | 3 January |
| Rhine at Cologne, January 2011 | 172% | Severe | 8 January |
| Rhine at Cologne, January 2018 | 137% | High | 5 January |
| Rhine at Cologne, November 2011 low flow (control) | 15% | Low | never |
| May 2017, four Sri Lankan points | 30 to 47% | Low | never |

So the baseline does not miss floods everywhere. When the river model's discharge
rises, the rules flag it: the Kelani in May 2016 went straight to Severe a day after
the floods began, the three Rhine high waters were flagged within one to two days of
the approximate dates we listed, and the dry-month control stayed Low. The May 2017
miss comes from the river model itself, whose discharge on the flood days was only 1.0
to 1.1 times its median over the replayed weeks. River size does not explain it: the Kalu
Ganga near Kalutara, which missed, has a higher 2 year level (629 m³/s) than the
Kelani at Hanwella (475 m³/s), which was caught. With only two Sri Lankan events we
cannot yet say which storms or basins the model misses; the Week 2 comparison with
real gauge readings is the next check.

Every flood date in the events file is approximate, and every result here is from the
reanalysis, so none of them measures how many days ahead a forecast would have warned.

Full tables and one chart per event: [docs/results.md](docs/results.md).

### Layer 2: does machine learning on gauge data do better?

Can a machine learning model trained on real gauge observations detect floods better than
the current rule (GloFAS discharge above its own 2 year level)? Sri Lankan daily gauge
data is not openly available, so this was tested on 28 USGS gauges in 22 US states,
training on 1997-2014 and testing on 2018-2022.

**Not on these data.** The model's CSI was within 0.02 of the rule's in all four tests:
detection and 3 day lead, on the trained gauges and on 5 gauges it never saw (for example
0.33 against 0.34 for detection, 0.29 against 0.27 for the 3 day lead). Its probabilities
are informative (a Brier score 23-31% lower than always forecasting the usual flood rate),
but its yes/no flags were no better than the rule. Matching each gauge to a GloFAS cell
checks size as well as correlation, which moved 3 gauges off small side streams; for 3
others (Sandusky, Elwha, Verde) no nearby cell is the right size, a limit of the coarse
grid. Results are from reanalysis, not archived forecasts, and from US rivers only.

Tables, per gauge results and plots: [docs/layer2_results.md](docs/layer2_results.md).
What the model is and where not to trust it: [docs/model_card.md](docs/model_card.md).
Notes on why some gauges did better than others, as hypotheses: [docs/layer2_notes.md](docs/layer2_notes.md).

## Limits

- **The river model is coarse.** GloFAS cells are about 5 km. They can miss short,
  intense storms on small, steep rivers, as in May 2017, and the nearest cell can be a
  side stream. The app warns about side streams and lets you choose the river, but it
  cannot know which river affects a place.
- **No forecast lead time has been measured.** Open-Meteo has no archived forecasts for
  past floods, so every backtest replays the reanalysis.
- **Few real floods tested.** Two Sri Lankan events and three Rhine high waters; one
  dry month as a control.
- **Layer 2 is not used for alerts.** On 28 US gauges it did no better than the simple
  rule, and it has not been tested on Sri Lankan gauges, whose daily data is not open.
- **The Hanwella gauge comparison is still open.** Which Kelani cell best matches the
  official Hanwella gauge needs daily gauge readings, which are not public. Hanwella was
  removed from the live map; its backtests are kept.
- **Translations and checklist are drafts.** Tamil and Sinhala messages wait for a
  native speaker, and the trip "what to prepare" checklist waits for review by someone
  with disaster-management knowledge.
- **Not yet tested from a real phone.** The bot's commands, the sign-up link, Telegram
  account linking and trip alerts are only covered by automated tests so far. A TEST
  message has been delivered to a real chat.

## Running it

```bash
cp .env.example .env    # then set ADMIN_TOKEN and TELEGRAM_BOT_TOKEN
docker compose up -d --build
```

The dashboard runs at http://localhost:5173, the API at http://localhost:8000 and its
interactive docs at http://localhost:8000/docs.
Never commit `.env`: it holds the admin and Telegram tokens.

Run the tests inside the API container. They use a separate test database, make no
live API calls and never start the scheduler:

```bash
docker compose exec api python -m pytest
```

The test database is `flood_test` on the same Postgres server. To run test files in
parallel, give each run its own database with `TEST_DB_NAME`, for example
`docker compose exec -e TEST_DB_NAME=flood_test_2 api python -m pytest tests/test_jobs.py`.
Databases named `flood_test*` hold only test data: tests wipe them at the start of
every test, and they are safe to keep or drop.

To run the backtests again and copy their results out. The events are in
`ml/backtest/events.json`; the run calls the Open-Meteo APIs and waits a minute
whenever it hits their rate limit, so it can take a few minutes:

```bash
docker compose exec api python -m ml.pipeline.backtest --out /tmp/backtest
docker compose cp api:/tmp/backtest/. docs/
```

To check which river cell matches a real gauge best (for Hanwella, the Week 2 check),
save the gauge's daily readings as a CSV with a `date` column (YYYY-MM-DD) and one
reading column, then run:

```bash
docker compose cp hanwella_gauge.csv api:/tmp/hanwella_gauge.csv
docker compose exec api python -m ml.pipeline.gauge_compare /tmp/hanwella_gauge.csv --flood-level <gauge flood level> --out /tmp/gauge
docker compose cp api:/tmp/gauge/. docs/
```

It compares the three Hanwella candidate cells by default (`--cell LAT,LON` to choose
others). Gauges give water level and the model gives discharge, so it scores whether
each cell rises, falls and peaks with the gauge, and, with `--flood-level`, whether
the cell is above its own 2 year level on the gauge's flood days. Neighbouring cells
rise and fall almost identically, so the readings need to cover several floods
before the cells can be told apart.

## Database migrations

The schema is managed with Alembic (`app/migrations/`). The API and the bot worker run
`alembic upgrade head` at startup, under a PostgreSQL lock so only one runs it at a time.
Startup never drops data:

- An empty database gets every migration.
- A database created before migrations existed is checked, given any missing tables or
  columns, and marked as being at migration `0001`. Nothing is removed.
- Tables that are not ours, such as the PostGIS extension tables, are ignored.

To change the schema, edit `app/db_models.py`, then generate and review a migration:

```bash
docker compose exec api alembic revision --autogenerate -m "describe the change"
# read the new file in app/migrations/versions/ before committing it
docker compose exec api alembic upgrade head
```

`tests/test_migrations.py` runs the migrations on an empty database and on an older one,
and checks the result matches the models exactly.

## Automatic alert checks

The API checks on a timer. Each check scores every confirmed place and saves its risk
snapshot for the dashboard, then sends any Telegram alerts that are due to subscribers,
trip owners and saved places.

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

The dashboard in `dashboard/` is built with React, Vite and TypeScript, Leaflet and
Recharts, plus MapLibre GL and deck.gl for the 3D map. Its public pages:

- **Map:** every confirmed place on a world map, with a pin that shows its highest risk
  level in the next 7 days as a shape and a word, and the 5 km river cell it follows as a
  square. Selecting a place zooms in and shows its nearby cells faintly, so you can see
  which river is followed. Beside the map, each place has a 7 day risk strip: one square
  per day, coloured and marked by level.
- **Place page:** four summary cards (river flow today against the 2 year flood level,
  rain in the last 24 hours and 7 days, rain forecast for the next 3 days, and the
  highest risk), each in plain words with a trend arrow; then a **hydrograph**: one date
  axis from 30 days ago to 7 days ahead, rain hanging down from the top as bars (mm, right
  axis), river flow as the line below (m³/s, left axis) dashed where it is a forecast,
  the middle half of the 50 forecasts as a band, the 2, 5 and 20 year flood levels, a
  "Today" line, and each forecast day shaded and labelled by its level. Below it: the
  next 48 hours of rain per hour with the heaviest hours highlighted, a day by day table,
  and a **Get Telegram alerts** button. Past values are model estimates (GloFAS for the
  river, Open-Meteo's weather models for rain), never gauge readings.
- **About:** what the system does, how the levels work, the backtest and Layer 2 results
  in plain words, the data sources, and that it does not replace official warnings.
- **Admin:** asks for the admin token, then shows subscriber counts per place (never
  contacts), the recent alert checks, and a button to run a check now. The token is kept
  in the page's memory only, never in browser storage, and is forgotten on reload.

Every level is shown as a word and a shape as well as a colour, so it reads without
colour. The level colours are chosen for colour-blind readers: Low is blue, and Elevated,
High and Severe get darker in turn, so they differ in brightness as well as hue. The
dashboard opens in a dark theme, with a Light / Dark switch in the header. On a phone the hydrograph scrolls
sideways rather than squashing 37 days into the screen. If a place's latest check is more than 12 hours old, its page says the data may
be stale. Every page works on a phone and has loading and error states.

| Map | Explore (your location) | About |
|---|---|---|
| ![Map](docs/screenshots/map.png) | ![Your location](docs/screenshots/my-location.png) | ![About](docs/screenshots/about.png) |

**Signing up.** The button opens `https://t.me/nexor_flood_alert_bot?start=sub_<place id>`.
Telegram then sends the bot `/start sub_<id>`, and the bot subscribes that chat to that
place in English and confirms. Unknown or unconfirmed ids are refused, an existing
subscription keeps its language, and plain `/start` still just welcomes.

**Explore any place.** Click anywhere on the home map, or search a town by name (with its
region and country, from Open-Meteo's geocoding), to open the explorer for that point:
the same summary cards, hydrograph and 48 hour rain chart, a small map of the followed
5 km cell and its 8 neighbours, and the small-stream and larger-river warnings with a
one-click switch to the larger river. Every explored point has a shareable link, such as
`/#/explore?lat=6.9100&lon=80.0800&name=Kaduwela` (add `rlat` and `rlon` to pick a cell).
Results are worked out on demand by `GET /public/explore?lat=&lon=[&river_lat=&river_lon=]`
and `GET /public/places/search?q=`, never saved as locations, and cached per river cell
for 3 hours, so many visitors cause one set of Open-Meteo calls. Each visitor may explore
8 points and search 20 times a minute; if Open-Meteo itself is busy (429), the answer is
a 503 asking to try again in a minute, which the page shows as a calm notice.

**Rivers on the map.** The map covers the United States (`MAP_REGION=US`, the default): 16
rivers from the Willamette to the Merrimack. The API places any that are missing before each
scheduled check, so a new installation fills its own map in about 10 minutes; nothing needs to
be run by hand. For each river it takes the 9 river cells around a point on the main channel,
keeps the one carrying the most water, and saves it only if that flow is plausibly the big
river. Fourteen of the points are USGS gauges whose cell was checked in Layer 2. Set
`MAP_REGION=WORLD` and run `python -m app.showcase` for 20 more rivers in other countries. Place
search also returns US places only while the region is US.

**Replays.** `GET /public/replays` lists past US floods (the Mississippi at Memphis in 2011 and
the Susquehanna at Wilkes-Barre in 2011). The first visit builds a replay from the river model's
record and keeps it in the cache. The crest dates and heights come from the National Weather
Service; every flow and level is the model's, whatever it shows.

**Without Telegram.** With no bot token, forecasts, the map and accounts all work. Only the
messages are left out, and the pages do not offer Telegram.

**Units and time.** A switch in the header shows river flow in m³/s or cubic feet per
second and rain in millimetres or inches; US units come first and the choice is remembered in the browser. Data
is stored in m³/s and mm either way. Times are shown in your own time zone, and chart
tooltips name the place's time zone.

**Where the chart data comes from.** Every alert check saves, with each confirmed
place's snapshot, the last 30 days of river discharge (the flood API's past days), the
last 30 days and next 7 days of daily rain, and the next 48 hours of hourly rain (the
weather API), plus the nearby river cells. Page views read only these snapshots, never
Open-Meteo. Checks pause a second between places to stay inside Open-Meteo's free limits.

**Public API.** The dashboard reads these endpoints, which need no token. They are rate
limited (60 requests a minute per address, then 429) and return only the fields below,
never subscribers, contacts or tokens:

| Endpoint | Returns |
|---|---|
| `GET /public/locations` | Confirmed places: name, position, river point, latest highest level and its day, `computed_at`, and `stale` (no snapshot, or over 12 hours old) |
| `GET /public/locations/{id}` | The same, plus the 2, 5 and 20 year levels and the 7 days: level, share of forecasts above each flood level, closest approach, and the forecast flow's mean, max, 25th and 75th percentiles |
| `GET /public/overview` | Last update time, whether it is stale, the latest check's status, and alert message counts for the last 7 days |
| `GET /public/prepare` | The "what to prepare" checklist for each level |
| `GET /public/explore`, `GET /public/places/search` | The explorer and place search (see "Explore any place"), with their own lower limits |

The admin page also uses `GET /admin/subscriber-counts` (counts per place, admin token
required).

**Running it.** `docker compose up -d --build` builds the dashboard and serves it at
http://localhost:5173. `DASHBOARD_API_URL` in `.env` sets the API address the browser
calls (default `http://localhost:8000`). To work on it with live reload, stop the
`dashboard` container first, since both use port 5173. You need Node.js 22.12 or newer:

```bash
docker compose stop dashboard
cd dashboard
cp .env.example .env    # VITE_API_URL: the API address; VITE_TELEGRAM_BOT: the bot's username
npm install
npm run dev             # open http://localhost:5173
npm test                # level, stale and route rules, the badge and stale notice, About numbers
npm run build           # type check and production build in dashboard/dist
```

The About page's numbers are copied from this README and `docs/`; `npm test` fails if
one of them no longer appears there.

The API only accepts browser requests from the addresses in `CORS_ORIGINS`
(`http://localhost:5173` by default). If you serve the dashboard from another address,
add it there and restart the API.

## Command Centre, 3D map, replay and Model Transparency

The app has a dark command-centre layout: a sidebar (Command Centre, 3D Map Explorer,
Forecasts, Alerts, Trips, Historical Replay, Model Transparency, Settings, Help; a menu on
phones) and a top bar with the real time of the last update and how the latest alert
check went. Headings use Montserrat and text uses Inter, both served from the app itself.
The risk colours are the same colour-blind safe set, always with a word and a symbol.
Signed-in users land on the Command Centre; visitors still see the landing page first.

- **Command Centre** (`#/command`): cards with the number of monitored rivers and the
  count and share at each level; the 3D map; a list of rivers at Elevated or above; a donut
  of alert messages tried in the last 7 days (alerts, all clears, tests, failures, from
  the alert logs); and, for the riskiest river, its hydrograph, a daily rain forecast and
  the 7 day strip. `GET /public/overview` gives the last update time, the latest check's
  status and those message counts, and nothing about people, chats or places.
- **3D Map Explorer** (`#/map3d`): MapLibre GL with OpenStreetMap tiles and hillshade
  relief from [AWS Terrain Tiles](https://registry.opendata.aws/terrain-tiles/), which is
  only there for orientation and is never used in any calculation. Each river is a
  deck.gl column: its colour and label give the highest level in the next 7 days, its
  height the highest forecast mean flow as a % of the 2 year flood level
  (`peak_pct_2y` in `/public/locations`). Level filters, search, a 3D/2D switch and a
  full-screen button. Without WebGL it shows the Leaflet map instead; on slow devices,
  with data saver, or when the device asks for less motion, it starts flat and does not
  animate. MapLibre and deck.gl load only on map pages.
- **Historical Replay** (`#/replay`): the May 2016 Kelani Ganga backtest, day by day,
  with play, pause and a timeline driving the cards, the map column and a chart of flow
  and rain. A large "REPLAY: historical model data" label stays on screen. The replay
  reads `GET /public/replays`.
  rain. It never calls the live API, and the live warning banner is hidden there.
- **Model Transparency** (`#/transparency`): how a level is made, the backtest table
  (Kelani 2016 caught, May 2017 missed and why), the Layer 2 table (the model did not beat
  the rule), the data sources and the limits. A test checks that every number on the
  page appears in the docs.

| Command Centre | 3D Map Explorer | Replay | Model Transparency |
|---|---|---|---|
| ![Command Centre](docs/screenshots/command-centre.png) | ![3D Map Explorer](docs/screenshots/map3d.png) | ![Replay of May 2016](docs/screenshots/replay.png) | ![Model Transparency](docs/screenshots/transparency.png) |

The rest of the plan, and what is left for later, is in
[docs/roadmap_v2.md](docs/roadmap_v2.md).

## Landing page, your location, warnings and Telegram

**Landing page.** Visitors first see the promise ("Know when the river near you may flood,
anywhere on Earth"), a turnable globe with every showcase river marked by its level, and
three buttons: **Check my location**, **Search a place** and **Sign up free**. Below are
the world summary, a live hydrograph of the river with the highest level today, a real
trip page, an example Telegram message (labelled as made up) and the data's limits.
Signed-in users go straight to the Command Centre; the map page (`#/map`) adds a "Your
places, trips and alerts" panel, and the landing page stays one click away in the footer.

**Your location.** "Check my location" first says why it wants the position, then asks
the browser. The globe turns to you and the explorer opens for that point. If you say no,
it suggests searching instead. Nothing is stored unless you choose **Save this place**;
saved places (Home, Work, Parents' house…) are rounded to 2 decimals, about 1 km, and
managed on **My places** (`#/places`), up to 10 per account.

**Warnings.** When a saved place, an active trip stop or your current location is at
Elevated or above in the next 7 days, a banner at the top of every page names the level
(icon and word, never colour alone), the place and the day, with a **What to do** button
that opens the checklist. The checklist is still marked as a draft until someone with
disaster-management knowledge reviews it. High and Severe are bolder and pulse gently,
unless the device asks for less motion. Place pages open with a large status card, such
as "High on Friday: 30% of forecasts put the river above its 5 year flood level".
Browser notifications are optional and only asked for after **Enable browser alerts**.
`#/demo/warnings` shows all of this with clearly labelled sample data.

**Telegram alerts** (`#/account/telegram`) shows Connected or Not connected. Connecting
uses the one-time link as a button and as a QR code for phones; once connected you can
choose which places and trips send alerts and send a test message. Messages now start
with the level's symbol, say what the forecast means, and have **What to do** and
**Stop alerts** buttons (plus **Open on map** once the dashboard has a public https
address). `/start` welcomes you with **Check a place**, **My places** and **Help**
buttons. The BotFather steps only the bot owner can do are in
[docs/telegram_bot_setup.md](docs/telegram_bot_setup.md).

**Public map.** It shows only the showcase rivers. The Hanwella and Cologne pilot places
were removed from the live data; their backtests and results above are unchanged.

| Landing | Your location | Sample warnings | Telegram alerts |
|---|---|---|---|
| ![Landing page](docs/screenshots/landing.png) | ![The explorer for your location](docs/screenshots/my-location.png) | ![Warning banner and status cards with sample data](docs/screenshots/warnings-sample.png) | ![Telegram alerts page with a QR code](docs/screenshots/telegram.png) |

## Branding, languages, situation reports and accessibility

**Branding.** One config, `app/branding.py`, set with these lines in `.env`:

```bash
BRAND_NAME=Flood Intelligence        # organisation name
BRAND_LOGO_URL=                      # an https:// URL, or a path such as /brand/logo.svg
BRAND_PRIMARY_COLOUR=#1f8fb3         # #RRGGBB; colours the brand mark and report header
BRAND_CONTACT=                       # e.g. "Duty desk: +94 11 000 0000"
```

The API serves it at `GET /public/brand`, and the dashboard header, footer, browser tab,
situation reports, Telegram messages (a sign-off line before the official-warnings line) and
account emails all read it from there. Restart the API after changing it; the dashboard does
not need rebuilding. Nothing else names the organisation. Unsafe values are dropped: only
`https://` or same-site logo paths, and only `#RRGGBB` colours.

**Languages.** A switcher in the header offers English, Sinhala and Tamil for the main
interface text (navigation, header, status line, footer, Command Centre). The text lives in
`dashboard/src/locales/`. Sinhala and Tamil are drafts marked `"reviewed": false`, so until a
native speaker checks them and sets `reviewed` to `true`, the interface stays in English with a
small "translation under review" note. Nothing is machine-translated at runtime, and level
words (Low, Elevated, High, Severe) and warning text are never in the translation files.

**Situation report.** "Download situation report (PDF)" on the Command Centre and on each
place page opens a print-ready report (`#/report`, or `#/report/<id>` for one river) and the
browser's print dialog, where "Save as PDF" makes the file. It has the brand and contact, when
it was generated and the data time, the counts at each level, a top risks table, the river's
hydrograph and daily table (for a place), the data sources, and the official-warnings line.
Printing any page uses a white, paper-friendly layout without the app's frame.

**Trust details.** Each Command Centre panel ends with its source and data time, and terms
such as "2 year flood level" are explained in one line where they first appear.

| Command Centre, light theme | Situation report |
|---|---|
| ![Command Centre in the light theme, with sources under each panel](docs/screenshots/command-centre-light.png) | ![Situation report for one river: brand, times, hydrograph, daily table, counts, top risks, sources](docs/screenshots/report.png) |

**Accessibility (WCAG 2.1 AA).**
- `npm test` runs axe-core on every page with sample data (names, labels, roles, headings,
  landmarks, tables, ARIA), plus a control test that proves the check catches problems.
- `npm run a11y` runs axe-core in a real browser, including colour contrast, on every public
  page in both themes. It needs the app running and Chrome or Edge, and exits 1 on any serious
  or critical problem.
- Every level is a word and a symbol as well as a colour; focus outlines are always visible;
  small text is at least 14px; animations stop when the device asks for less motion.

## Accounts and trip planner

Signed-in users can plan a trip and see the flood risk along it. Anyone can still use the
map and place pages without an account.

| Sign in | Trip page |
|---|---|
| ![Sign in page](docs/screenshots/signin.png) | ![A sample trip: Colombo, Ratnapura and Galle this week, Kandy next month](docs/screenshots/trip.png) |

**Accounts.**
- **Signing up and in:** you sign up and sign in with an email address and a password of at least 10 characters.
- **Passwords:** they are hashed with argon2id and are never stored or logged as typed.
- **Staying signed in:** a session cookie keeps you signed in for 7 days. The cookie is httpOnly and SameSite=Lax, and it is Secure everywhere except localhost. The database keeps only a hash of it.
- **CSRF protection:** every change a signed-in browser makes must carry the session's CSRF token in `X-CSRF-Token`, and changes sent from pages on other sites are refused.
- **Same error either way:** sign in and sign up give the same answer whether or not the email already has an account.
- **Rate limits:** sign in is limited to 10 tries a minute per address and 5 every 15 minutes per email; sign up to 5 every 10 minutes per address. After that the answer is 429.
- **Email links:** links to confirm an email address or reset a password work once, for 30 minutes. With `SMTP_HOST` empty, as in development, the link is written to the API log (`docker compose logs api`) instead of being emailed; set the `SMTP_*` settings to send real email.
- **Account page:** change your password, which signs out your other browsers. Link Telegram for trip alerts, through a one-time `t.me/nexor_flood_alert_bot?start=link_<code>` link that the bot handles; this needs a confirmed email. Or **Delete my account and data**, which removes the account, its sessions and codes, its trips and stops, its trip alerts, and the linked chat's Telegram subscriptions.

**Log in with Telegram.** Off until `TELEGRAM_LOGIN_DOMAIN` is set; Telegram's widget only
works on the domain registered with BotFather's `/setdomain` (see `docs/deploy.md`). The
server checks the widget's signed data with the bot token, as Telegram documents, and
refuses data older than an hour. A Telegram login only signs in to an account that has
already linked that Telegram account, through the bot or with the widget while signed in
with email. It never matches accounts by name and never creates one, so nobody can take
over an account with a Telegram account that was not linked to it.

**Trip planner.**
- **Building a trip:** a trip has up to 10 stops, each with arrival and leave dates. You add a stop by searching for a place (Open-Meteo geocoding, which shows the region and country) or by clicking the map. Each user keeps at most 20 trips.
- **River followed:** each stop follows the nearest flood-model river cell. It shows that cell's recent flow and distance, warns if a much larger river is close by, and lets you switch to another nearby cell.
- **Stops in the next 7 days:** the daily risk level, the forecast rain, and the wettest of the 50 forecast runs as a share of the 2-year flood level.
- **Later stops:** no risk level. They show how many past years (1997–2022 reanalysis) that month's river flow passed its 2-year level, labelled "History, not a forecast. Check again within 7 days of your trip."
- **Trip summary:** the highest level across all stops and days, with its stop and day.
- **What to prepare:** a fixed checklist for that level, from `app/alerts/prepare.json`. Nothing is written by AI at runtime. *The checklist is a draft and has not been reviewed by someone with disaster-management knowledge yet; set `reviewed_by` and `reviewed_on` in that file once it has.*
- **Official warnings:** every trip page shows the official-warnings line, and names the Disaster Management Centre (DMC) for stops in Sri Lanka.
- **Caching:** answers from Open-Meteo are cached in the `api_cache` table, so many users do not cause many calls. Place searches are kept for 30 days, river cells for 7 days, forecast risk and rain for 3 hours per river cell, and monthly history for a year.

**Trip alerts.** A trip's owner can turn on "Alert me on Telegram if risk rises for my
stops during my trip" once Telegram is linked. The scheduled alert check then uses the
same send rules as place subscriptions for each stop, in English: an alert when the
level rises above the last one sent, and an all clear when it drops back to Low. Alerts
run only between the trip's first arrival and last leave date. Sending `/stop` to the bot
also turns trip alerts off.

**Privacy.** Trips are visible only to their owner: another user's trip answers 404. We
store an email, a password hash, the optional Telegram chat id and the trips you add.
`GET /admin/usage` (admin token) shows counts only: users, confirmed and linked
accounts, trips, trips with alerts, and stops. It never shows emails or trips.
