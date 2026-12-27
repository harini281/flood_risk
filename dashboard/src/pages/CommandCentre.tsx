// The command centre: live counts, the 3D map, high risk places, alert activity, and the
// forecast, rain and 7 day strip of the selected river. Every number is from the API.
import { useMemo, useState } from "react";
import { fetchLocation, fetchLocations, fetchOverview, type PublicLocation } from "../api";
import { MapView } from "../components/MapView";
import type { MapColumn } from "../components/Map3D";
import { AlertDonut } from "../components/mission/AlertDonut";
import { HighRiskList } from "../components/mission/HighRisk";
import { KpiCards } from "../components/mission/KpiCards";
import { RainDays } from "../components/mission/RainDays";
import { PanelSource, Skeleton } from "../components/Panels";
import { SceneBand } from "../components/Scene";
import { WeekChart } from "../components/WeekChart";
import { useI18n } from "../i18n";
import { ErrorMessage } from "../components/States";
import { kpis } from "../mission";
import { isRiskLevel, latest, LEVELS, statusSentence } from "../risk";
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
  const top = firstPick(places)?.highest_level;
  const highest = isRiskLevel(top) ? top : null;

  return (
    <div className="page page-wide command">
      <SceneBand level={highest ?? "Low"} title={t("command.title")} lead={state.status === "ready" ? statusSentence(places) : t("command.intro")}>
        {state.status === "ready" && (
          <a className="button button-secondary" href={href.report()}>
            {t("report.download")}
          </a>
        )}
      </SceneBand>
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
      <div>
        <h2>
          Selected river: <a href={href.location(d.id)}>{d.name}</a>
        </h2>
        {d.flood_levels ? <WeekChart days={d.days} levels={d.flood_levels} /> : <p>No flood levels yet for this river.</p>}
      </div>
      <RainDays
        title="Rainfall forecast"
        kind={`Next 7 days at ${d.name}, Open-Meteo forecast`}
        days={d.series?.forecast_rain ?? []}
      />
    </div>
  );
}
