# Roadmap v2: 3D Flood Risk Intelligence Platform

This is the master specification for turning the Flood Alert System into a professional
3D flood risk intelligence platform, kept as a roadmap. It is the spec as given, with the
corrections listed first. The section **Status** at the end says what is built and what
is left for later.

## Corrections to the original spec

These override anything below that says otherwise.

1. **Data sources** are only:
   - **GloFAS**, the Global Flood Awareness System, produced by ECMWF for the Copernicus
     Emergency Management Service: river discharge forecasts (50 members) and reanalysis.
   - **Open-Meteo**: the API that serves GloFAS data, plus rainfall forecasts, historical
     weather and place search.
   - **USGS** Water Data: US river gauge readings, for the research model (Layer 2) only.

   The base map uses OpenStreetMap tiles, and the 3D relief uses AWS Terrain Tiles for
   shape only. Neither is a flood data source.
2. **No "data health" percentage.** Show the real time of the last update and the real
   status of the latest alert check instead.
3. **No Redis** unless it already exists. It doesn't: caching stays in PostgreSQL
   (`api_cache`) and in memory.
4. **No river cross-sections, basin area or river length** until real data for them
   exists in the project.
5. **Honesty rules:** no water depth, flood extent or inundation maps, no uptime or
   health claims, no photos of flooded towns. Everything is labelled as a model estimate,
   a forecast or historical reanalysis; nothing is called an observation unless it is a
   gauge reading. The line "Follow official warnings from your national disaster
   authority" is visible on every page.

## Core requirement

Do not create a new project. Inspect the whole repository first (frontend, FastAPI
backend, PostgreSQL and PostGIS models, map, GloFAS integration, risk engine, Telegram
alerts, trip planner, ML evaluation and backtests, Docker and deployment, tests), and
preserve all working functionality.

## Visual design

A premium geospatial command centre: midnight navy background, professional dark panels,
electric cyan and blue accents, restrained glass effects, Montserrat headings and Inter
body text, refined charts, subtle transitions, consistent spacing, responsive desktop and
mobile layouts. It must look like a serious disaster intelligence and GIS tool, not a
generic AI dashboard or a game. Risk colours stay colour-blind safe and always come with
a text label.

## 3D geospatial experience

MapLibre GL JS and deck.gl, with terrain for relief and GPU-accelerated layers:

- interactive 3D terrain (decoration only, attributed)
- river network visualisation
- monitoring-point markers and 3D risk indicators
- searchable places
- rainfall and forecast overlays
- risk-level filters
- information panels
- 2D/3D switching and full-screen controls

No fabricated flood inundation or depth predictions; only scientifically supported
information.

## Pages

1. Command Centre
2. 3D Map Explorer
3. Forecast Intelligence
4. River Intelligence
5. Emergency Alerts
6. Historical Event Explorer (Historical Replay)
7. Model Transparency

## Forecast intelligence

Historical (reanalysis) and forecast river discharge, all 50 ensemble members, the
median, the 25th to 75th percentile band, the 2, 5 and 20 year flood levels, rainfall and
a 7 day risk timeline. Model estimates, forecasts and historical reanalysis are clearly
told apart.

## Advanced features

River basin visualisation, historical flood event replay, a hypothetical scenario
simulator, an ensemble forecast explorer, risk analytics, forecast uncertainty views and
data freshness monitoring. Hypothetical scenarios are always clearly marked and never
mixed with operational forecasts.

## Backend preservation

Keep the FastAPI endpoints, the risk classification method, the GloFAS integration,
PostgreSQL and PostGIS, accounts, Telegram, trips, the scheduled alert jobs and the
security protections. Do not rewrite the risk engine for the redesign; extend the API
only when needed.

## Engineering quality

TypeScript, reusable and strongly typed components, accessibility, responsive design,
lazy-loaded map modules, efficient rendering, loading and error states, API caching, a
WebGL fallback, automated tests, and nothing existing broken.

## Milestones in the original spec

1. Repository audit and plan.
2. Design system and application layout.
3. MapLibre migration and 3D terrain.
4. deck.gl overlays.
5. Forecast intelligence redesign.
6. Advanced analytics and historical replay.
7. Testing, optimisation and deployment.

## Status

**Built first, in one time-boxed milestone:** the design system (colours, Montserrat and
Inter) across the landing page and the app with the Hallmark fixes, the sidebar layout
with a top bar showing the real last update and latest check status, KPI cards with real
counts, the 3D Map Explorer (MapLibre, AWS terrain for relief, deck.gl level columns,
legend, 2D/3D switch, Leaflet fallback, reduced motion respected), the Historical Replay
of the May 2016 Kelani backtest, and the Model Transparency page.

**Left for later:**

- saving and showing all 50 ensemble members
- the scenario simulator
- a river network layer (for example HydroRIVERS)
- rain radar or gridded rain overlays
- Forecast Intelligence and River Intelligence as separate pages
- more replay events
- risk analytics
- an admin role on accounts (for example an `is_admin` flag set from the command line, never
  from the website), so the account menu can show Admin only to admins; until then Admin
  stays out of every menu and `#/admin` still asks for the admin token
