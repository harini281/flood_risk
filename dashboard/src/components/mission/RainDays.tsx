import { PanelSource } from "../Panels";
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { shortDay } from "../../format";
import { useChartColours } from "../../theme";
import { useUnits } from "../../units";

/** Rain per day as bars. `kind` says whether these are forecasts or past model estimates. */
export function RainDays({ days, title, kind }: { days: { date: string; mm: number | null }[]; title: string; kind: string }) {
  const c = useChartColours();
  const u = useUnits();
  const rows = days.map((d) => ({ day: shortDay(d.date), mm: d.mm == null ? null : Math.round(u.toRain(d.mm) * 10) / 10 }));
  return (
    <section className="panel" aria-label={title}>
      <h2>{title}</h2>
      <p className="muted small">{kind}</p>
      {rows.length === 0 ? (
        <p>No rain data yet.</p>
      ) : (
        <div style={{ width: "100%", height: 180 }}>
          <ResponsiveContainer>
            <BarChart data={rows} margin={{ top: 8, right: 8, left: 0, bottom: 0 }}>
              <CartesianGrid stroke={c.grid} vertical={false} />
              <XAxis dataKey="day" stroke={c.muted} tick={{ fontSize: 11 }} />
              <YAxis stroke={c.muted} tick={{ fontSize: 11 }} width={40} label={{ value: u.rainLabel, angle: -90, position: "insideLeft", fill: c.muted, fontSize: 11 }} />
              <Tooltip formatter={(v) => [`${v} ${u.rainLabel}`, "Rain"]} contentStyle={{ background: "var(--card)", border: "1px solid var(--line)", color: "var(--text)" }} />
              <Bar dataKey="mm" fill={c.rain} radius={[3, 3, 0, 0]} />
            </BarChart>
          </ResponsiveContainer>
        </div>
      )}
      <PanelSource source="Open-Meteo weather forecast" />
    </section>
  );
}
