// One US property's flood picture. The top answers four questions at a glance and keeps them
// apart: long-term exposure, FEMA's zone, what is happening now, and the coming week.
import { type FormEvent, type ReactNode, useState } from "react";
import { saveProperty } from "../account";
import { useAuth } from "../auth";
import { exploreAt, type ExploreResult } from "../api";
import { FloodSim } from "../components/FloodSim";
import { KindTag } from "../components/KindTag";
import { LevelBadge } from "../components/LevelBadge";
import { Skeleton } from "../components/Panels";
import { SceneBand } from "../components/Scene";
import { ErrorMessage } from "../components/States";
import { Tabs } from "../components/Tabs";
import { day, type Factor, fetchProperty, findAddress, type Gauge, type Layer, type Property, STAGE_WORDS, when } from "../property";
import { isRiskLevel } from "../risk";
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
        <SaveProperty lat={lat} lon={lon} address={name ?? `${lat.toFixed(4)}, ${lon.toFixed(4)}`} />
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

/** Anyone can check a property. Keeping it, with its reports, needs an account. */
export function SaveProperty({ lat, lon, address }: { lat: number; lon: number; address: string }) {
  const { user } = useAuth();
  const [state, setState] = useState<{ status: "idle" | "busy" | "saved" } | { status: "error"; text: string }>({ status: "idle" });
  if (user === undefined) return null;
  if (user === null) return <a className="button" href={href.signin}>Sign in to save this property</a>;
  if (state.status === "saved") return <a className="button" href={href.dashboard}>Saved. Open my dashboard</a>;
  const save = async () => {
    setState({ status: "busy" });
    try {
      await saveProperty({ address, lat, lon });
      setState({ status: "saved" });
    } catch (err) {
      setState({ status: "error", text: err instanceof Error ? err.message : "That did not work. Try again." });
    }
  };
  return (
    <>
      <button type="button" className="button" onClick={() => void save()} disabled={state.status === "busy"}>
        {state.status === "busy" ? "Saving…" : "Save this property"}
      </button>
      {state.status === "error" && <p role="alert" className="notice notice-error">{state.text}</p>}
    </>
  );
}

/** `week` is left out for a saved report: a forecast from that day would mislead now. */
export function ProfileBody({ p, week }: { p: Property; week?: AsyncState<ExploreResult> }) {
  const bad = Object.values(p.layers).filter((l) => l.status === "unavailable");
  return (
    <>
      <Verdict p={p} />
      <div className="property-facts">
        <ZoneCard p={p} />
        <NowCard p={p} saved={!week} />
        {week && <WeekCard p={p} week={week} />}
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
          { id: "history", label: "History", content: <Past p={p} /> },
          { id: "details", label: "Details", content: <Details p={p} /> },
        ]}
      />
      <p className="muted small">For information only, not an official flood determination or an insurance quote.</p>
    </>
  );
}

/** What a high factor means in a few words, for the one sentence under the score. */
const REASONS: Record<string, string> = {
  fema_zone: "its FEMA flood zone", low_ground: "low ground", soil: "soil that drains slowly",
  history: "past floods in the county", paved: "hard surfaces that shed rain",
};

/** The one or two factors that add most of what they could; none when nothing stands out. */
export function mainReasons(factors: Factor[]): string {
  const known = factors.filter((f) => f.points !== null);
  const full = known.reduce((n, f) => n + f.weight, 0);
  const top = known
    .filter((f) => f.points! / ((100 * f.weight) / full) >= 0.55)
    .sort((a, b) => b.points! - a.points!)
    .slice(0, 2)
    .map((f) => REASONS[f.key]);
  return top.length ? `Mostly because of ${top.join(" and ")}.` : "Nothing we check stands out here.";
}

/** The one answer the page opens with. The reasons are one press away. */
function Verdict({ p }: { p: Property }) {
  const e = p.exposure;
  if (e.value === null) {
    return (
      <section className="card verdict" aria-labelledby="verdict-h">
        <h2 id="verdict-h">Long-term exposure not known</h2>
        <p>{e.why_not}</p>
      </section>
    );
  }
  return (
    <section className="card verdict" aria-labelledby="verdict-h">
      <div className="verdict-main">
        <div className="dial" style={{ ["--at" as string]: `${e.value * 1.8}deg` }} role="img" aria-label={`${e.value} out of 100, ${e.band} exposure`}>
          <div className="dial-arc" />
          <div className="dial-text"><strong>{e.value}</strong><span>out of 100</span></div>
        </div>
        <div>
          <h2 id="verdict-h">{e.band} flood exposure</h2>
          <p className="verdict-why">{mainReasons(e.factors)}</p>
          {e.adjusted && <p className="verdict-why">{e.adjusted}</p>}
          <p className="muted small"><KindTag kind="estimated" /> A ranking, not a chance of flooding. Confidence: {e.confidence?.toLowerCase()}.</p>
        </div>
      </div>
      <details className="fold">
        <summary>Why this score?</summary>
        <ul className="factor-list">
          {[...e.factors].sort((x, y) => (y.points ?? -1) - (x.points ?? -1)).map((f) => (
            <li key={f.key}>
              <span>{f.label}</span>
              <span className="factor-points">{f.points === null ? "Not known" : `+${Math.round(f.points)}`}</span>
              <span className="factor-bar" aria-hidden="true"><i style={{ width: `${f.points ?? 0}%` }} /></span>
              <span className="muted small">{f.because}</span>
            </li>
          ))}
        </ul>
      </details>
    </section>
  );
}

function Fold({ title, open, children }: { title: string; open?: boolean; children: ReactNode }) {
  return <details className="fold" open={open}><summary>{title}</summary><div className="fold-body">{children}</div></details>;
}

function Details({ p }: { p: Property }) {
  return (
    <>
      <Fold title="In plain words" open><ul className="plain-list">{p.summary.map((s) => <li key={s}>{s}</li>)}</ul></Fold>
      <Fold title="Other kinds of flooding"><Other p={p} /></Fold>
      <Fold title="Nearby river gauges"><Gauges layer={p.layers.gauges} /></Fold>
      <Fold title="Ground, soil and water"><Ground p={p} /></Fold>
      <Fold title="Sources and how the score is made"><Sources p={p} /></Fold>
    </>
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
    <Fact title="FEMA zone" tag={<KindTag kind="official" />}>
      <p className="fact-big">{z ? `Zone ${z.zone}` : "Not known"}</p>
      {z && <p>{p.zone_meaning}{p.flood_depth && p.flood_depth.feet > 0 && <>, about <strong>{p.flood_depth.feet} ft</strong> deep in FEMA's 1% flood</>}</p>}
      {l.note && <p className="muted small">{z ? "From a 2022 copy." : ""} <a href={l.url}>Check the current FEMA map</a></p>}
    </Fact>
  );
}

function NowCard({ p, saved }: { p: Property; saved: boolean }) {
  const { alerts, gauges } = p.layers;
  const active = alerts.data?.alerts;
  const g = gauges.data?.gauges[0];
  return (
    <Fact title={saved ? "On that day" : "Right now"} tag={<KindTag kind="observed" />}>
      <p className="fact-big">{!active ? "Alerts not known" : active.length ? [...new Set(active.map((a) => a.event))].join(", ") : "No flood alerts"}</p>
      {!active && <p>Check <a href="https://www.weather.gov">weather.gov</a></p>}
      {g?.stage && <p>Nearest river gauge: {STAGE_WORDS[g.stage].toLowerCase()}</p>}
    </Fact>
  );
}

function WeekCard({ p, week }: { p: Property; week: AsyncState<ExploreResult> }) {
  const w = week.status === "ready" ? week.data : null;
  return (
    <Fact title="Next 7 days" tag={<KindTag kind="forecast" />}>
      {week.status === "loading" && <p className="muted">Loading the river forecast…</p>}
      {(week.status === "error" || (w && !isRiskLevel(w.highest_level))) && <p className="fact-big">Not known</p>}
      {w && isRiskLevel(w.highest_level) && (
        <>
          <p className="fact-big"><LevelBadge level={w.highest_level} /></p>
          <p>For the nearest river, not this building. <a href={href.explore(p.lat, p.lon)}>See the forecast</a></p>
        </>
      )}
    </Fact>
  );
}

function Other({ p }: { p: Property }) {
  return (
    <>
      <p className="muted small"><KindTag kind="estimated" /> Rough screens, not measurements.</p>
      <dl className="facts-list">
        {p.estimates.map((e) => (
          <div key={e.key}><dt>{e.label}</dt><dd><strong>{e.level ? `${e.level} exposure` : "Not known"}</strong><br /><span className="muted small">{e.basis}</span></dd></div>
        ))}
      </dl>
    </>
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
            <ol className="event-list">{events.slice(0, 3).map((e) => <li key={e.number}><time dateTime={e.date}>{day(e.date)}</time> {e.title}</li>)}</ol>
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
