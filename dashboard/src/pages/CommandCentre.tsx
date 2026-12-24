// The command centre: live counts, the 3D map, high risk places, alert activity, and the
// forecast, rain and 7 day strip of the selected river. Every number is from the API.
import { useMemo, useState } from "react";
import { fetchLocation, fetchLocations, fetchOverview, type PublicLocation } from "../api";
import { Hydrograph } from "../components/Hydrograph";
import { MapView } from "../components/MapView";
import type { MapColumn } from "../components/Map3D";
import { AlertDonut } from "../components/mission/AlertDonut";
import { HighRiskList } from "../components/mission/HighRisk";
import { KpiCards } from "../components/mission/KpiCards";
import { RainDays } from "../components/mission/RainDays";
import { PanelSource, RiskStrip, Skeleton } from "../components/Panels";
import { useI18n } from "../i18n";
import { ErrorMessage } from "../components/States";
import { kpis } from "../mission";
import { latest, LEVELS } from "../risk";
import { href } from "../router";
import { useAsync } from "../useAsync";
import { PlacesMap } from "./MapPage";

export function toColumns(places: PublicLocation[]): MapColumn[] {
  return places.map((p) => ({
    id: p.id,
    name: p.name,
    lat: p.river_latitude,
    lon: p.river_longitude,
    level: p.stale ? null : p.highest_level,
    pct: p.stale ? null : p.peak_pct_2y,
  }));
}

/** The place to show first in the bottom panels: the highest level, then the fullest river. */
export function firstPick(places: PublicLocation[]): PublicLocation | undefined {
  return [...places]
    .filter((p) => !p.stale && p.highest_level)
    .sort(
      (a, b) =>
        LEVELS.indexOf(b.highest_level as never) - LEVELS.indexOf(a.highest_level as never) ||
        (b.peak_pct_2y ?? 0) - (a.peak_pct_2y ?? 0),
    )[0];
}

export function CommandCentre() {
  const [state, reload] = useAsync(fetchLocations, []);
  const [overview] = useAsync(fetchOverview, []);
  const [picked, setPicked] = useState<number | null>(null);
  const places = state.status === "ready" ? state.data : [];
  const columns = useMemo(() => toColumns(places), [places]);
  const selectedId = picked ?? firstPick(places)?.id ?? null;
  const dataTime = overview.status === "ready" ? overview.data.last_updated : latest(places.map((p) => p.computed_at));
  const { t } = useI18n();

  return (
    <div className="page page-wide command">
      <div className="page-head">
        <div className="page-head-row">
          <h1>{t("command.title")}</h1>
          {state.status === "ready" && (
            <a className="button button-secondary" href={href.report()}>
              {t("report.download")}
            </a>
          )}
        </div>
        <p className="muted">{t("command.intro")}</p>
        <p className="glossary">{t("glossary.2y")}</p>
      </div>
      {state.status === "loading" && <Skeleton what="the command centre" blocks={["cards", "map"]} />}
      {state.status === "error" && <ErrorMessage message={state.error} onRetry={reload} />}
      {state.status === "ready" && (
        <>
          <KpiCards kpi={kpis(places)} />
          <PanelSource source="GloFAS river forecasts (Open-Meteo), scored by this service" time={dataTime} />
          <div className="command-grid">
            <div className="command-map">
              <MapView
                columns={columns}
                selected={selectedId}
                onSelect={setPicked}
                label="3D map of monitored rivers, with a column per river"
                fallback={<PlacesMap places={places} selected={selectedId} onSelect={setPicked} />}
              />
            </div>
            <aside className="command-side">
              <HighRiskList places={places} time={dataTime} />
              {overview.status === "ready" && <AlertDonut activity={overview.data.activity} days={overview.data.activity_days} />}
              {overview.status === "error" && <p className="hint">Alert activity could not be loaded.</p>}
            </aside>
          </div>
          {selectedId !== null && <SelectedPanels id={selectedId} />}
          <section className="panel replay-card" aria-labelledby="replay-card-heading">
            <h2 id="replay-card-heading">Replay a past flood: May 2016, Kelani Ganga</h2>
            <p>
              Step through the Cyclone Roanu floods day by day, as the river model reconstructs them, and see when the rules
              would have raised each level. Replay of a past flood, nothing is happening now; nothing is sent.
            </p>
            <a className="button" href={href.replay}>
              Open the replay
            </a>
          </section>
        </>
      )}
    </div>
  );
}

function SelectedPanels({ id }: { id: number }) {
  const [detail] = useAsync(() => fetchLocation(id), [id]);
  if (detail.status === "loading") return <Skeleton what="the river's forecast" blocks={["chart"]} />;
  if (detail.status === "error") return <ErrorMessage message={detail.error} />;
  const d = detail.data;
  return (
    <div className="command-bottom">
      <section className="panel panel-wide" aria-labelledby="fc-heading">
        <h2 id="fc-heading">
          Forecast: <a href={href.location(d.id)}>{d.name}</a>
        </h2>
        {d.flood_levels ? (
          <Hydrograph name={d.name} series={d.series} days={d.days} levels={d.flood_levels} height={300} />
        ) : (
          <p>No flood levels yet for this river.</p>
        )}
        <PanelSource source="GloFAS river model and forecasts, Open-Meteo rain; model estimates, not gauge readings" time={d.computed_at} />
      </section>
      <RainDays
        title="Rainfall forecast"
        kind={`Next 7 days at ${d.name}, Open-Meteo forecast`}
        days={d.series?.forecast_rain ?? []}
      />
      <section className="panel" aria-label="7 day risk">
        <h2>7 day risk</h2>
        <RiskStrip name={d.name} strip={d.strip} />
        <PanelSource source="GloFAS 50-member forecast, scored by this service" time={d.computed_at} />
      </section>
    </div>
  );
}
