// One US property's flood picture. The top answers four questions at a glance and keeps them
// apart: long-term exposure, FEMA's zone, what is happening now, and the coming week.
import { type FormEvent, type ReactNode, useState } from "react";
import { exploreAt, type ExploreResult } from "../api";
import { FloodSim } from "../components/FloodSim";
import { KindTag } from "../components/KindTag";
import { LevelBadge } from "../components/LevelBadge";
import { Skeleton } from "../components/Panels";
import { SceneBand } from "../components/Scene";
import { ErrorMessage } from "../components/States";
import { Tabs } from "../components/Tabs";
import { day, fetchProperty, findAddress, type Gauge, type Layer, type Property, STAGE_WORDS, when } from "../property";
import { dayLabel, isRiskLevel } from "../risk";
import { href, type Route } from "../router";
import { type AsyncState, useAsync } from "../useAsync";

type PropertyRoute = Extract<Route, { page: "property" }>;

export function PropertyPage({ route }: { route: PropertyRoute }) {
  if (route.lat === undefined || route.lon === undefined) {
    return (
      <div className="page property">
        <SceneBand title="Check a property" lead="Type a US address to see its flood zone, ground, past floods and what is happening there now.">
          <AddressSearch />
        </SceneBand>
        <ul className="property-promise">
          <li><strong>FEMA flood zone</strong> The official map, and what it means</li>
          <li><strong>Exposure out of 100</strong> With every reason shown</li>
          <li><strong>Now and this week</strong> Official alerts, river gauges and the forecast</li>
          <li><strong>3D what-if</strong> Raise the water on the real ground</li>
        </ul>
      </div>
    );
  }
  return <Profile lat={route.lat} lon={route.lon} name={route.name} />;
}

export function AddressSearch({ find = findAddress }: { find?: typeof findAddress }) {
  const [text, setText] = useState("");
  const [state, setState] = useState<{ busy: boolean; error?: string; found?: Awaited<ReturnType<typeof findAddress>> }>({ busy: false });
  const submit = async (e: FormEvent) => {
    e.preventDefault();
    if (text.trim().length < 5) return setState({ busy: false, error: "Type a street address with its city and state." });
    setState({ busy: true });
    try {
      const found = await find(text.trim());
      if (found.length === 1) window.location.hash = href.property(found[0].lat, found[0].lon, found[0].address);
      setState({ busy: false, found });
    } catch (err) {
      setState({ busy: false, error: err instanceof Error ? err.message : "The search failed. Try again." });
    }
  };
  return (
    <div className="address-search">
      <form className="search-row" role="search" onSubmit={(e) => void submit(e)}>
        <label htmlFor="address" className="visually-hidden">US street address</label>
        <input id="address" type="search" value={text} onChange={(e) => setText(e.target.value)} maxLength={200}
          autoComplete="off" placeholder="125 N Main St, Memphis, TN" />
        <button type="submit" className="button" disabled={state.busy}>{state.busy ? "Searching…" : "Check"}</button>
      </form>
      {state.error && <p className="notice notice-warning" role="status">{state.error}</p>}
      {state.found?.length === 0 && <p role="status">No match. Include the street number, city and state.</p>}
      {state.found && state.found.length > 1 && (
        <ul className="search-results" aria-label="Addresses found">
          {state.found.map((f) => <li key={`${f.lat},${f.lon}`}><a href={href.property(f.lat, f.lon, f.address)}>{f.address}</a></li>)}
        </ul>
      )}
    </div>
  );
}

function Profile({ lat, lon, name }: { lat: number; lon: number; name?: string }) {
  const [state, reload] = useAsync(() => fetchProperty(lat, lon), [lat, lon]);
  const [week] = useAsync(() => exploreAt(lat, lon), [lat, lon]);
  const level = week.status === "ready" && isRiskLevel(week.data.highest_level) ? week.data.highest_level : "Low";
  const county = state.status === "ready" ? state.data.layers.county.data : null;
  return (
    <div className="page property">
      <SceneBand level={level} title={name ?? `${lat.toFixed(4)}, ${lon.toFixed(4)}`} back={<a href={href.propertySearch}>← Check another address</a>}
        lead={county ? `${county.name}, ${county.state}` : undefined}>
        <button type="button" className="button button-secondary" onClick={() => window.print()}>Print or save as PDF</button>
      </SceneBand>
      {state.status === "loading" && (
        <>
          <p role="status" className="muted">Asking FEMA, USGS, NOAA and USDA about this spot. This can take half a minute.</p>
          <Skeleton what="this property" blocks={["cards", "chart"]} />
        </>
      )}
      {state.status === "error" && <ErrorMessage message={state.error} onRetry={reload} />}
      {state.status === "ready" && <ProfileBody p={state.data} week={week} />}
    </div>
  );
}

export function ProfileBody({ p, week }: { p: Property; week: AsyncState<ExploreResult> }) {
  const L = p.layers;
  const bad = Object.values(L).filter((l) => l.status === "unavailable");
  return (
    <>
      <div className="property-top">
        <Exposure p={p} />
        <div className="property-facts">
          <ZoneCard p={p} />
          <NowCard p={p} />
          <WeekCard p={p} week={week} />
        </div>
      </div>
      {bad.length > 0 && (
        <p className="notice notice-warning">
          {bad.length === 1 ? "One source" : `${bad.length} sources`} did not answer: {bad.map((l) => l.label.toLowerCase()).join(", ")}. Those
          parts are left blank, not guessed.
        </p>
      )}
      <Tabs
        label="More about this property"
        tabs={[
          { id: "sim", label: "3D what-if", content: <FloodSim lat={p.lat} lon={p.lon} femaDepth={p.flood_depth?.feet ?? null} /> },
          { id: "summary", label: "In plain words", content: <Plain p={p} /> },
          { id: "past", label: "Past floods", content: <Past p={p} /> },
          { id: "rivers", label: "River gauges", content: <Gauges layer={L.gauges} /> },
          { id: "ground", label: "Ground and water", content: <Ground p={p} /> },
          { id: "sources", label: "Sources", content: <Sources p={p} /> },
        ]}
      />
      <p className="muted small">
        For information only: not an official flood determination, an insurance quote or a survey. Follow warnings from the
        National Weather Service (weather.gov) and your local emergency officials.
      </p>
    </>
  );
}

function Exposure({ p }: { p: Property }) {
  const e = p.exposure;
  const known = e.factors.filter((f) => f.points !== null);
  return (
    <section className="card exposure" aria-labelledby="exposure-h">
      <h2 id="exposure-h">Long-term exposure <KindTag kind="estimated" /></h2>
      {e.value === null ? (
        <p className="exposure-none">{e.why_not}</p>
      ) : (
        <div className="exposure-main">
          <div className="dial" style={{ ["--at" as string]: `${e.value * 1.8}deg` }} role="img" aria-label={`${e.value} out of 100, ${e.band} exposure`}>
            <div className="dial-arc" />
            <div className="dial-text"><strong>{e.value}</strong><span>out of 100</span></div>
          </div>
          <div>
            <p className="exposure-band">{e.band}</p>
            <p className="muted">Confidence: <strong>{e.confidence}</strong><br />{Math.round(e.coverage * 100)}% of the inputs known</p>
          </div>
        </div>
      )}
      <ul className="factor-list">
        {[...known, ...e.factors.filter((f) => f.points === null)].map((f) => (
          <li key={f.key}>
            <span>{f.label}</span>
            <span className="factor-points">{f.points === null ? "Not known" : e.value === null ? "" : `+${Math.round(f.points)}`}</span>
            {e.value !== null && <span className="factor-bar" aria-hidden="true"><i style={{ width: `${f.points ?? 0}%` }} /></span>}
            <span className="muted small">{f.because}</span>
          </li>
        ))}
      </ul>
      <p className="muted small">A ranking from expert weights, not a chance of flooding. It has not been tested against real losses.</p>
    </section>
  );
}

function Fact({ title, tag, children }: { title: string; tag: ReactNode; children: ReactNode }) {
  return (
    <section className="card fact">
      <h2>{title} {tag}</h2>
      {children}
    </section>
  );
}

function ZoneCard({ p }: { p: Property }) {
  const l = p.layers.fema_zone;
  const z = l.data;
  return (
    <Fact title="FEMA flood zone" tag={<KindTag kind="official" />}>
      {z ? (
        <>
          <p className="fact-big">Zone {z.zone}</p>
          <p>{p.zone_meaning}{z.subtype ? `. ${z.subtype[0].toUpperCase()}${z.subtype.slice(1).toLowerCase()}` : ""}.</p>
          {p.flood_depth && (
            <p>FEMA's 1% flood: {p.flood_depth.feet > 0 ? <strong>about {p.flood_depth.feet} ft deep here</strong> : "the ground is at or above that level"}.</p>
          )}
        </>
      ) : <p className="fact-big">Not known</p>}
      {l.note && <p className="muted small">{l.note} <a href={l.url}>Open the FEMA map</a></p>}
    </Fact>
  );
}

function NowCard({ p }: { p: Property }) {
  const { alerts, gauges } = p.layers;
  const active = alerts.data?.alerts;
  const g = gauges.data?.gauges[0];
  return (
    <Fact title="Right now" tag={<KindTag kind="observed" />}>
      <p className="fact-big">{!active ? "Alerts not known" : active.length ? [...new Set(active.map((a) => a.event))].join(", ") : "No flood alerts"}</p>
      {!active && <p>Check <a href="https://www.weather.gov">weather.gov</a>.</p>}
      {g?.stage && <p>{g.name}, {g.distance_mi} mi away: <strong>{STAGE_WORDS[g.stage].toLowerCase()}</strong>.</p>}
      {alerts.fetched_at && <p className="muted small">National Weather Service, {when(alerts.fetched_at)}</p>}
    </Fact>
  );
}

function WeekCard({ p, week }: { p: Property; week: AsyncState<ExploreResult> }) {
  const w = week.status === "ready" ? week.data : null;
  const peak = w ? Math.max(...w.days.map((d) => d.p2 ?? 0)) : 0;
  return (
    <Fact title="Next 7 days" tag={<KindTag kind="forecast" />}>
      {week.status === "loading" && <p className="muted">Loading the river forecast…</p>}
      {week.status === "error" && <p>No river forecast here right now.</p>}
      {w && isRiskLevel(w.highest_level) && (
        <>
          <p className="fact-big"><LevelBadge level={w.highest_level} /></p>
          <p>
            Nearest modelled river: at most <strong>{Math.round(peak * 100)}%</strong> of forecasts reach a normal flood
            {w.highest_level !== "Low" && w.highest_level_date ? ` (${dayLabel(w.highest_level_date)})` : ""}.
          </p>
          <p className="muted small">About the river, not this building. <a href={href.explore(p.lat, p.lon)}>See the forecast</a></p>
        </>
      )}
    </Fact>
  );
}

function Plain({ p }: { p: Property }) {
  return (
    <div className="two-col">
      <div>
        <h3>What the data says</h3>
        <ul className="plain-list">{p.summary.map((s) => <li key={s}>{s}</li>)}</ul>
      </div>
      <div>
        <h3>Other kinds of flooding <KindTag kind="estimated" /></h3>
        <dl className="facts-list">
          {p.estimates.map((e) => (
            <div key={e.key}><dt>{e.label}</dt><dd><strong>{e.level ? `${e.level} exposure` : "Not known"}</strong><br /><span className="muted small">{e.basis}</span></dd></div>
          ))}
        </dl>
      </div>
    </div>
  );
}

function Missing({ layer }: { layer: Layer<unknown> }) {
  return <p className="muted">{layer.note} <a href={layer.url}>{layer.source}</a></p>;
}

function Past({ p }: { p: Property }) {
  const { disasters, gauges } = p.layers;
  const events = disasters.data?.events;
  const g = gauges.data?.gauges[0];
  const top = Math.max(1, ...(g?.record_crests ?? []).map((c) => c.height_ft));
  return (
    <div className="two-col">
      <div>
        <h3>Federal flood disasters in the county <KindTag kind="official" /></h3>
        {!events ? <Missing layer={disasters} /> : events.length === 0 ? <p>None on record.</p> : (
          <>
            <p><strong>{events.length}</strong> on record. The latest:</p>
            <ol className="event-list">{events.slice(0, 5).map((e) => <li key={e.number}><time dateTime={e.date}>{day(e.date)}</time> {e.title}</li>)}</ol>
          </>
        )}
        <p className="muted small">Declared for the whole county, so this property may not have been affected.</p>
      </div>
      <div>
        <h3>Highest river levels on record <KindTag kind="observed" /></h3>
        {!g?.record_crests?.length ? <p className="muted">No record levels for the nearest gauge.</p> : (
          <>
            <p>{g.name}, {g.distance_mi} mi away</p>
            <ul className="crests">
              {g.record_crests.map((c) => (
                <li key={c.date}>
                  <span>{day(c.date)}</span>
                  <span className="crest-bar" aria-hidden="true"><i style={{ width: `${Math.max(0, (c.height_ft / top) * 100)}%` }} /></span>
                  <strong>{c.height_ft} ft</strong>
                </li>
              ))}
            </ul>
            {g.flood_stage_ft != null && <p className="muted small">Flooding starts at {g.flood_stage_ft} ft on this gauge.</p>}
          </>
        )}
      </div>
    </div>
  );
}

export function GaugeRow({ g }: { g: Gauge }) {
  return (
    <>
      <strong>{g.stage ? STAGE_WORDS[g.stage] : "No reading"}</strong>
      {g.height_ft != null && ` at ${g.height_ft} ft`}
      {g.flood_stage_ft != null && `, flooding starts at ${g.flood_stage_ft} ft`}
      {g.forecast && <><br /><span className="small">Official forecast: {STAGE_WORDS[g.forecast.stage].toLowerCase()} ({g.forecast.height_ft} ft)</span></>}
      <br /><span className="muted small">Measured {when(g.observed_at)}</span>
    </>
  );
}

function Gauges({ layer }: { layer: Property["layers"]["gauges"] }) {
  if (!layer.data) return <Missing layer={layer} />;
  return (
    <>
      <dl className="facts-list">
        {layer.data.gauges.map((g) => (
          <div key={g.id}><dt><a href={`https://water.noaa.gov/gauges/${g.id.toLowerCase()}`}>{g.name}</a><br /><span className="muted small">{g.distance_mi} mi away</span></dt><dd><GaugeRow g={g} /></dd></div>
        ))}
      </dl>
      <p className="muted small">The nearest gauges. They may be on a different river from the one that would affect this property.</p>
    </>
  );
}

function Ground({ p }: { p: Property }) {
  const { elevation, soil, paved, watershed } = p.layers;
  const above = elevation.data?.above_surroundings_ft;
  const rows: [Layer<unknown>, ReactNode][] = [
    [elevation, elevation.data && <>{elevation.data.ground_ft} ft above sea level{above != null && <>, {Math.abs(above)} ft {above >= 0 ? "higher" : "lower"} than the ground around it</>}</>],
    [soil, soil.data && <>{soil.data.name}{soil.data.drainage && `. ${soil.data.drainage}`}{soil.data.water_table_ft != null && `. Water table as shallow as ${soil.data.water_table_ft} ft`}</>],
    [paved, paved.data && <>{paved.data.percent}% hard surface</>],
    [watershed, watershed.data && <>{watershed.data.name}, {watershed.data.area_sq_mi} square miles</>],
  ];
  return (
    <dl className="facts-list">
      {rows.map(([l, text]) => <div key={l.label}><dt>{l.label} <KindTag kind={l.kind} /></dt><dd>{text ?? <Missing layer={l} />}</dd></div>)}
    </dl>
  );
}

function Sources({ p }: { p: Property }) {
  return (
    <>
      <div className="table-scroll">
        <table className="sources">
          <thead><tr><th scope="col">Data</th><th scope="col">Kind</th><th scope="col">Source</th><th scope="col">Fetched</th></tr></thead>
          <tbody>
            {Object.values(p.layers).map((l) => (
              <tr key={l.label}>
                <th scope="row">{l.label}</th><td><KindTag kind={l.kind} /></td><td><a href={l.url}>{l.source}</a></td>
                <td>{l.status === "unavailable" ? "Did not answer" : l.status === "none" ? "No data here" : when(l.fetched_at)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="muted small">Score weights version {p.exposure.weights_version}. {p.exposure.weights_status}</p>
    </>
  );
}
