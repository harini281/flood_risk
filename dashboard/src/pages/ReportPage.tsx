// The situation report: a print-friendly page for every monitored river, or one river.
// "Download situation report (PDF)" opens it with ?print=1, which opens the browser's print
// dialog, where "Save as PDF" makes the file. Every number is from the public API.
import { useEffect } from "react";
import { fetchLocation, fetchLocations, fetchOverview, type PublicLocation, type PublicLocationDetail } from "../api";
import { useBrand } from "../brand";
import { Hydrograph } from "../components/Hydrograph";
import { LevelBadge } from "../components/LevelBadge";
import { ErrorMessage, Loading } from "../components/States";
import { kpis } from "../mission";
import { dayLabel, isRiskLevel, LEVELS, localTime, OFFICIAL_WARNINGS, percent } from "../risk";
import { href } from "../router";
import { useUnits } from "../units";
import { useAsync } from "../useAsync";

const SOURCES = [
  "River forecasts and reanalysis: GloFAS (Copernicus Emergency Management Service, run by ECMWF), served by the Open-Meteo Flood API.",
  "Rain: Open-Meteo weather forecast and historical weather APIs.",
  "Flood levels: fitted by this service to the GloFAS reanalysis, 1997–2022.",
  "These are model estimates and forecasts, not measured river levels.",
];

/** Rivers at Elevated or above first, then by how close the forecast comes to the 2 year level. */
export function topRisks(places: PublicLocation[], limit = 10): PublicLocation[] {
  return places
    .filter((p) => !p.stale && isRiskLevel(p.highest_level))
    .sort(
      (a, b) =>
        LEVELS.indexOf(b.highest_level as never) - LEVELS.indexOf(a.highest_level as never) ||
        (b.peak_pct_2y ?? 0) - (a.peak_pct_2y ?? 0),
    )
    .slice(0, limit);
}

export function ReportPage({ id, print }: { id?: number; print: boolean }) {
  const [places] = useAsync(fetchLocations, []);
  const [overview] = useAsync(fetchOverview, []);
  const [detail] = useAsync(() => (id === undefined ? Promise.resolve(null) : fetchLocation(id)), [id]);
  const ready = places.status === "ready" && detail.status === "ready";

  useEffect(() => {
    if (!print || !ready) return;
    // Let the chart draw before the print dialog takes its picture.
    const t = window.setTimeout(() => window.print(), 1200);
    return () => window.clearTimeout(t);
  }, [print, ready]);

  if (places.status === "loading" || detail.status === "loading") return <Loading what="the situation report" />;
  if (places.status === "error") return <ErrorMessage message={places.error} />;
  if (detail.status === "error") return <ErrorMessage message={detail.error} />;
  if (!ready) return null;
  const dataTime = overview.status === "ready" ? overview.data.last_updated : null;
  return (
    <Report
      places={places.data}
      place={detail.data}
      dataTime={dataTime}
      generated={new Date().toISOString()}
      backTo={id === undefined ? href.home : href.location(id)}
    />
  );
}

export function Report({
  places,
  place,
  dataTime,
  generated,
  backTo,
}: {
  places: PublicLocation[];
  place: PublicLocationDetail | null;
  dataTime: string | null;
  generated: string;
  backTo: string;
}) {
  const brand = useBrand();
  const k = kpis(places);
  const top = topRisks(places);
  return (
    <article className="report" aria-labelledby="report-title">
      <div className="report-actions no-print">
        <a href={backTo}>← Back</a>
        <button type="button" className="button" onClick={() => window.print()}>
          Print or save as PDF
        </button>
      </div>
      <header className="report-head">
        <div className="report-brand">
          {brand.logo_url ? (
            <img src={brand.logo_url} alt="" className="report-logo" />
          ) : (
            <span className="report-mark" aria-hidden="true" />
          )}
          <span>{brand.name}</span>
        </div>
        <h1 id="report-title">Flood situation report{place ? `: ${place.name}` : ""}</h1>
        <dl className="report-meta">
          <div>
            <dt>Generated</dt>
            <dd>{localTime(generated)}</dd>
          </div>
          <div>
            <dt>Data time</dt>
            <dd>{dataTime ? localTime(dataTime) : "Not updated yet"}</dd>
          </div>
          {brand.contact && (
            <div>
              <dt>Contact</dt>
              <dd>{brand.contact}</dd>
            </div>
          )}
        </dl>
        <p className="report-warning">
          <strong>{OFFICIAL_WARNINGS}.</strong>{place?.authority_line && <> {place.authority_line}</>} This report is from a research prototype; it gives model estimates and
          forecasts, not measured river levels, and does not replace official warnings.
        </p>
      </header>

      {place && <PlaceSection place={place} />}

      <section aria-labelledby="report-summary">
        <h2 id="report-summary">All monitored rivers: highest level in the next 7 days</h2>
        <div className="table-scroll" role="region" aria-label="Rivers at each level" tabIndex={0}>
          <table className="report-table">
            <caption className="visually-hidden">Number of monitored rivers at each level</caption>
            <thead>
              <tr>
                <th scope="col">Monitored rivers</th>
                {LEVELS.map((l) => (
                  <th scope="col" key={l}>
                    {l}
                  </th>
                ))}
                <th scope="col">No recent data</th>
              </tr>
            </thead>
            <tbody>
              <tr>
                <td>{k.total}</td>
                {LEVELS.map((l) => (
                  <td key={l}>{k.counts[l]}</td>
                ))}
                <td>{k.counts.unknown}</td>
              </tr>
            </tbody>
          </table>
        </div>
      </section>

      <section aria-labelledby="report-top">
        <h2 id="report-top">Top risks</h2>
        {top.length === 0 ? (
          <p>No river has a recent forecast.</p>
        ) : (
          <div className="table-scroll" role="region" aria-label="Rivers with the highest risk" tabIndex={0}>
            <table className="report-table">
              <thead>
                <tr>
                  <th scope="col">River</th>
                  <th scope="col">Highest level</th>
                  <th scope="col">Day</th>
                  <th scope="col">Forecast flow compared with a normal flood</th>
                </tr>
              </thead>
              <tbody>
                {top.map((p) => (
                  <tr key={p.id}>
                    <th scope="row">{p.name}</th>
                    <td>
                      <LevelBadge level={p.highest_level} />
                    </td>
                    <td>{p.highest_level_date ? dayLabel(p.highest_level_date) : "–"}</td>
                    <td>{p.peak_pct_2y != null ? `${Math.round(p.peak_pct_2y)}%` : "–"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        <p className="glossary">
          A normal flood is one a river reaches about every 2 years; above it, rivers often leave their banks. Elevated,
          High and Severe count how many of the 50 forecasts pass floods seen about every 2, 5 and 20 years.
        </p>
      </section>

      <section aria-labelledby="report-sources">
        <h2 id="report-sources">Data sources</h2>
        <ul>
          {SOURCES.map((s) => (
            <li key={s}>{s}</li>
          ))}
        </ul>
      </section>
      <footer className="report-foot">
        {brand.name}
        {brand.contact ? ` · ${brand.contact}` : ""} · {OFFICIAL_WARNINGS}.
      </footer>
    </article>
  );
}

function PlaceSection({ place }: { place: PublicLocationDetail }) {
  const u = useUnits();
  return (
    <section aria-labelledby="report-place">
      <h2 id="report-place">
        {place.name}: <LevelBadge level={place.highest_level} />
        {place.highest_level_date ? ` on ${dayLabel(place.highest_level_date)}` : ""}
      </h2>
      {place.flood_levels && (
        <>
          <p>
            Flood levels for this river: seen about every 2 years {u.fmt.flow(place.flood_levels.level_2y)}, every 5
            years {u.fmt.flow(place.flood_levels.level_5y)}, every 20 years {u.fmt.flow(place.flood_levels.level_20y)}.
          </p>
          <div className="report-chart">
            <Hydrograph
              name={place.name}
              series={place.series}
              days={place.days}
              levels={place.flood_levels}
              height={280}
            />
          </div>
        </>
      )}
      <div className="table-scroll" role="region" aria-label="Daily forecast for this river" tabIndex={0}>
        <table className="report-table">
          <thead>
            <tr>
              <th scope="col">Day</th>
              <th scope="col">Level</th>
              <th scope="col">Forecasts above a normal flood</th>
              <th scope="col">Forecasts above a 5-year flood</th>
              <th scope="col">Average forecast flow</th>
            </tr>
          </thead>
          <tbody>
            {place.days.map((d) => (
              <tr key={d.date}>
                <th scope="row">{dayLabel(d.date)}</th>
                <td>
                  <LevelBadge level={d.level} />
                </td>
                <td>{percent(d.p2)}</td>
                <td>{percent(d.p5)}</td>
                <td>{d.discharge ? u.fmt.flow(d.discharge.mean) : "–"}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}
