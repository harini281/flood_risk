# Flood Intelligence: what the brief asks for and where it stands

Updated 27 December 2026. "Done" means built, tested with mocked answers and pushed. It does not
mean checked on a live server.

## The 17 modules

| Module | State | Where, or what is missing |
| --- | --- | --- |
| Property flood assessment | Done | Property check page, `app/property/` |
| FEMA flood zones | Done | FEMA's map server, with Esri's 2022 copy as a labelled backup |
| Historical flood events | Part | County disaster declarations and record river levels. NOAA storm events are missing |
| River and water gauges | Done | NOAA water service, on Property check and Live monitor |
| Rainfall | Part | Forecast and recent rain. NOAA rainfall frequency (Atlas 14) is missing |
| Elevation and terrain | Done | USGS 3DEP height and height next to the surroundings |
| Watershed and drainage | Part | Watershed name and size. Local drainage data differs by city |
| Soil permeability | Done | USDA soil survey |
| Impervious surface | Done | NLCD 2021, lower 48 states only |
| Flash flood susceptibility | Done | A rough screen in words, marked Estimated |
| Basement exposure | Done | A rough screen in words, marked Estimated |
| Sewer backup | Not possible nationally | No national dataset. Needs a city's own records |
| Flood prediction | Done | 7 day river forecast from 50 model runs (already in the app) |
| Scenario simulation | Part | 3D what-if with flat water. No hydraulic model |
| AI flood analyst | Not started | "In plain words" uses fixed rules, not AI. An AI analyst needs a paid API key |
| Automated reports | Part | Print or save as PDF, plus the situation report. No scheduled reports |
| Real-time alerts | Part | Telegram alerts for river forecasts. Not yet sent for official NWS alerts |

## The six interfaces

Overview (Home), map, property profile, live monitor and the 3D simulation (a tab on the property
page) exist. Reporting exists as buttons, not yet as its own page.

## Technology

The brief lists Next.js, Tailwind, shadcn/ui, Celery, Redis, MLflow and AWS. It also says to keep the
existing working app. The app runs on React with Vite, plain CSS, FastAPI, PostGIS and an in-process
scheduler, so those were kept. Moving to the listed tools is a rewrite and needs a decision first.

Admins sign in with their own account, and each user sees only their own properties and reports.
Not yet built: staff roles between user and admin, and an audit trail of who changed what.

## How the score works

`app/property/weights.json` holds the version and weights. Each factor is 0 to 1, and unknown factors
drop out and lower the confidence. Without a known FEMA zone there is no score at all. A high risk zone never scores
below 50 and a minimal risk zone never above 49, and the page says when that applied. The weights are
expert judgement and have **not** been tested against real flood losses, so the score is never shown as
a probability. Live alerts and forecasts are shown next to it and never change it.

## Honest limits

- FEMA's own server and the USDA soil service could not be reached while building this. Their code
  follows the published field names and still needs one check against live answers.
- The other formats were checked against real answers on 27 December 2026.
- Esri's backup copy leaves out minimal hazard areas, so a blank there is shown as "not known".
- The nearest gauge may be on a different river from the one that would flood the property.
- Addresses go to the US Census Bureau to be found. This app does not save them.
