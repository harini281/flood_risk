# Changelog

All notable changes to this project. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and versions follow
[Semantic Versioning](https://semver.org/).

## [Unreleased]

### Fixed
- A river that went to Severe, fell and rose to Severe again without reaching Low sent no second
  alert. A new rise now sends one, at most every 12 hours. Also for trips and saved places.
- A check where every forecast failed was recorded as a success. It is now failed, or partial when
  only some parts failed.
- `/health` answered 200 with the database down. It now answers 503.
- A property in a high risk FEMA zone could show as Medium exposure, below one in a minimal risk
  zone. High risk zones now start at 50 (Large) and minimal risk zones stop at 49. Reports saved
  earlier keep their old score until the property is checked again.

### Security
- The admin dashboard needs a signed-in administrator account. The admin key is no longer typed
  into the page. Accounts become administrators only through a command on the server.
- Adding a place to the shared map, and subscribing a contact, were open to anyone. Both now
  need an administrator or the server key. Contacts can be read only with the server key. People still subscribe through the Telegram bot or their own saved places.
- The raw forecast endpoints have a limit per visitor.
- A test tries every endpoint in the app without signing in.

### Added
- **My dashboard**: save up to 10 properties, each with its last 10 flood reports. Private to you.
- **Admin dashboard**: monitored places, alerts per day, users and system activity, on phones too.
- New **Property check**: any US address, with its FEMA zone, an explainable 0 to 100 exposure score,
  official alerts, river gauges, past floods, ground, soil and a 3D what-if on the real terrain.
- New **Live monitor**: national flood alerts and measured river levels.
- Every number is marked Official, Observed, Estimated, Forecast or Simulated, with its source.
- Dark navy with cyan is now the default look. The light theme is in Settings.
- What the brief asks for and what is still open: `docs/flood_intelligence.md`.
- The map, place search, examples, units and safety lines are for the United States
  (`MAP_REGION=US`). 16 US rivers are placed automatically on a new installation.
- Replays of two past US floods, built from the river model's record on the first visit.
- The 3D river heads every inner page, at that page's level, and stands beside the sign in and
  sign up forms.
- "The next 7 days": one bar per day next to a normal flood, readable at a glance.
- Tabs on the river, explore, about, account and transparency pages, so they scroll less.
- Home page opens with a 3D river valley that rises to the highest level forecast now: in its
  channel at Low, to its banks at Elevated, over them at High and into the town at Severe, with
  clouds and rain. People can try each level, play the rise, or pause it. It is labelled as an
  illustration, not a map of real water. Slow devices and people who ask for less motion get a
  still picture, and without WebGL the page still works.
- US places name the National Weather Service (weather.gov) in Telegram messages, trips, place
  pages, the explorer and the situation report, and say our levels are not its watches or
  warnings. Country codes decide first; otherwise the real US outline (Natural Earth) does, and
  within 5 km of the land border the general line is used.
- Eight more US rivers for the public map, each at a USGS gauge whose GloFAS cell was checked in
  Layer 2. Run `python -m app.showcase` to place them.

### Changed
- The admin river picker shows distances in miles instead of kilometres.
- `docs/demo_script.md` matches the merged app and its 2 minute 6 second demo video.
- README and demo script rewritten for the US app, with new screenshots (sample data).
- Calmer pages: Property check opens with one answer and three facts, with the reasons, sources and
  technical data one press away. Live monitor lists only rivers near or above flood stage. The menu
  has four places; trips open from My alerts and How it works from the footer.
- Risk levels renamed: **Watch is now Elevated and Warning is now High**. Low and Severe stay.
  Watch and Warning are official National Weather Service terms. The rules and thresholds are
  the same. Migration 0006 renames the saved levels, so nobody gets a repeat alert, and buttons
  on older Telegram messages still work. The API now returns the new names.

### Fixed
- **Without a Telegram token no forecast was ever saved, so the map stayed empty.** Forecasts are
  now scored and saved either way; only the messages need the token.
- Pages no longer offer Telegram alerts when the server cannot send them.
- One overview test was skipped on every run (missing asyncio marker) and its
  test data was incomplete; it now runs and passes.

## [1.1.0] - 2026-12-23

Client-grade polish for a company or government client. No features, data or honesty
rules changed.

### Added
- Client branding from one config (`BRAND_NAME`, `BRAND_LOGO_URL`, `BRAND_PRIMARY_COLOUR`,
  `BRAND_CONTACT`), served at `GET /public/brand` and used in the dashboard, situation
  reports, Telegram messages and emails. The default is a neutral "Flood Intelligence".
- Language switcher for English, Sinhala and Tamil, from translation files. Unreviewed
  languages fall back to English with a "translation under review" note.
- Situation report, printable or saved as PDF, for all rivers or one river.
- Source and data time on every Command Centre panel; one-line explanations of the flood
  levels and risk levels.
- Accessibility checks: axe-core on every page in `npm test`, and `npm run a11y` in a real
  browser with colour contrast, in both themes.

### Changed
- Calmer, more official style: no glows, flatter panels, higher text contrast, larger small
  text, one button hierarchy, visible labels on the header controls.
- Consistent dates and wording ("rivers", not "places", in the counts).
- Map attribution links are underlined, so they don't rely on colour alone.

## [1.0.0] - 2026-12-23

The first complete version: a flood risk service that runs on one computer or one small
server, with honest results and its limits written down. It is a research prototype and
does not replace official warnings.

### Forecasts and risk
- Worldwide 7 day river forecasts from GloFAS (through the Open-Meteo Flood API), with
  50 ensemble members per river cell.
- 2, 5 and 20 year flood levels for each river cell, from a Gumbel fit to the 1997–2022
  reanalysis.
- Four risk levels (Low, Watch, Warning, Severe) from the share of forecasts above each
  flood level.
- River cell choice: nearby cells listed by flow, a warning when a place may follow a small
  stream, and a one-click switch to the larger river.
- 22 showcase rivers on every inhabited continent, each placed only if its flow is
  plausibly the main river.

### Alerts
- Telegram alerts that are sent only when the level rises, with an all clear when it
  drops back to Low.
- Scheduled checks every 6 hours under a database lock, a job history, and a manual run
  for admins.
- Bot commands (`/start`, `/locations`, `/subscribe`, `/status`, `/stop`, `/help`), one-tap
  sign-up links, inline buttons, and a per-chat rate limit.
- Trip alerts and saved-place alerts for signed-in users, only while they apply.
- Tamil and Sinhala drafts that are never sent until a native speaker marks them reviewed.

### Dashboard
- Landing page with a globe, "Check my location" and place search.
- Command Centre with level counts, a 3D map (MapLibre GL, deck.gl columns, hillshade
  relief), rivers at Watch or above, and alert activity.
- Place pages and an explorer for any point on Earth: summary cards, a hydrograph with
  rain hanging from the top and flow below, the forecast range and flood levels, and
  48 hour rain. Each explored point has a shareable link.
- Historical Replay of the May 2016 Kelani floods, clearly labelled and kept apart from
  live data.
- Model Transparency page with the backtests, the Layer 2 results, data sources and
  limits; a test checks every number against the docs.
- Warning banner, status cards, and optional browser notifications.
- m³/s or ft³/s, mm or inches, local time zones, dark and light themes, and colour-blind
  safe levels that always come with a word and a symbol.

### Accounts and trips
- Email accounts with argon2id passwords, httpOnly session cookies, CSRF protection, rate
  limits and one-time email links.
- Account deletion that removes all of the user's data.
- Log in with Telegram, off until a domain is set.
- Trip planner with up to 10 stops: forecasts for stops in the next 7 days, monthly flood
  history for later ones, a trip summary, and a fixed "what to prepare" checklist (still a
  draft awaiting expert review).

### Research (`ml/`)
- Backtests: May 2016 Kelani and three Rhine high waters were flagged, and a dry-month
  control stayed Low. May 2017 in Sri Lanka was missed because the river model barely rose.
- Layer 2: a LightGBM model on 28 USGS gauges did not beat the simple rule (CSI within
  0.02 in all four tests), though its probabilities were informative.
- A gauge comparison tool, ready for real Hanwella readings.

### Operations
- Alembic migrations that never drop data.
- Production compose file with Caddy HTTPS, health checks, restart policies and nightly
  backups kept for 7 days. Restore steps were tested locally.
- GitHub Actions CI runs the backend and dashboard tests and builds the images.
- A deployment guide comparing a VPS, Render and Railway, and a 2 minute demo script.

### Known limits
- Not deployed online yet.
- The bot commands, Telegram linking and trip alerts have not been tried from a real phone.
- The checklist and the Tamil and Sinhala messages await expert review.
- No forecast lead time has been measured, because there are no archived forecasts for
  past floods.

[1.1.0]: https://github.com/harini281/flood_risk/releases/tag/v1.1.0
[1.0.0]: https://github.com/harini281/flood_risk/releases/tag/v1.0.0
