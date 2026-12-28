// Display units for river flow and rain. All data stays in m³/s and mm; only what is
// shown is converted. The choice is remembered in this browser where storage allows.
import { createContext, useCallback, useContext, useMemo, useState, type ReactNode } from "react";
import type { Formatters } from "./hydro";
import { dayLabel } from "./risk";
import { tidy } from "./format";

export type FlowUnit = "m3s" | "cfs";
export type RainUnit = "mm" | "in";

/** Cubic feet per second in one cubic metre per second. */
export const CFS_PER_M3S = 35.3147;
export const MM_PER_INCH = 25.4;
/** Miles in one kilometre: the same factor the API uses for river gauge distances. */
export const MILES_PER_KM = 0.621371;

const FLOW: Record<FlowUnit, { label: string; convert: (m3s: number) => number }> = {
  m3s: { label: "m³/s", convert: (v) => v },
  cfs: { label: "ft³/s", convert: (v) => v * CFS_PER_M3S },
};
const RAIN: Record<RainUnit, { label: string; convert: (mm: number) => number }> = {
  mm: { label: "mm", convert: (v) => v },
  in: { label: "in", convert: (v) => v / MM_PER_INCH },
};

export interface Units {
  flowUnit: FlowUnit;
  rainUnit: RainUnit;
  flowLabel: string;
  rainLabel: string;
  /** Convert a flow in m³/s, or a rain amount in mm, to the chosen unit (number only). */
  toFlow: (m3s: number) => number;
  toRain: (mm: number) => number;
  /** Convert and format with the unit: "1,234 ft³/s", "0.15 in". */
  fmt: Formatters;
  /** Format a value already in the chosen unit. */
  showFlow: (value: number) => string;
  showRain: (value: number) => string;
}

export function makeUnits(flowUnit: FlowUnit, rainUnit: RainUnit): Units {
  const f = FLOW[flowUnit];
  const r = RAIN[rainUnit];
  const showFlow = (v: number) => `${tidy(v)} ${f.label}`;
  const showRain = (v: number) => `${tidy(v)} ${r.label}`;
  return {
    flowUnit,
    rainUnit,
    flowLabel: f.label,
    rainLabel: r.label,
    toFlow: f.convert,
    toRain: r.convert,
    fmt: { flow: (m3s) => showFlow(f.convert(m3s)), rain: (mm) => showRain(r.convert(mm)), day: dayLabel },
    showFlow,
    showRain,
  };
}

/** A distance the API sends in km, shown in miles: "1.9 mi". Never pass a value already in miles. */
export function milesFromKm(km: number): string {
  return `${(km * MILES_PER_KM).toFixed(1)} mi`;
}

const STORAGE_KEY = "flood-units";

function load(): { flow: FlowUnit; rain: RainUnit } {
  try {
    const saved = JSON.parse(localStorage.getItem(STORAGE_KEY) ?? "{}");
    // US units unless the visitor chose others.
    return { flow: saved.flow === "m3s" ? "m3s" : "cfs", rain: saved.rain === "mm" ? "mm" : "in" };
  } catch {
    return { flow: "cfs", rain: "in" };
  }
}

interface UnitsState {
  units: Units;
  setFlow: (u: FlowUnit) => void;
  setRain: (u: RainUnit) => void;
}

const DEFAULT: UnitsState = { units: makeUnits("m3s", "mm"), setFlow: () => {}, setRain: () => {} };
const UnitsContext = createContext<UnitsState>(DEFAULT);

export function UnitsProvider({ children }: { children: ReactNode }) {
  const [choice, setChoice] = useState(load);
  const save = useCallback((next: { flow: FlowUnit; rain: RainUnit }) => {
    setChoice(next);
    try {
      localStorage.setItem(STORAGE_KEY, JSON.stringify(next));
    } catch {
      // Private windows or blocked storage: the choice lasts until the page is closed.
    }
  }, []);
  const value = useMemo<UnitsState>(
    () => ({
      units: makeUnits(choice.flow, choice.rain),
      setFlow: (flow) => save({ ...choice, flow }),
      setRain: (rain) => save({ ...choice, rain }),
    }),
    [choice, save],
  );
  return <UnitsContext.Provider value={value}>{children}</UnitsContext.Provider>;
}

/** The chosen units. Outside a provider (tests), m³/s and mm. */
export function useUnits(): Units {
  return useContext(UnitsContext).units;
}

/** Two small switches for the header: flow and rain units. */
export function UnitToggle() {
  const { units, setFlow, setRain } = useContext(UnitsContext);
  return (
    <div className="unit-toggle" role="group" aria-label="Units">
      <label className="tool-select">
        <span className="tool-label">Flow</span>
        <select value={units.flowUnit} onChange={(e) => setFlow(e.target.value as FlowUnit)} aria-label="River flow unit">
          <option value="m3s">m³/s</option>
          <option value="cfs">ft³/s (cfs)</option>
        </select>
      </label>
      <label className="tool-select">
        <span className="tool-label">Rain</span>
        <select value={units.rainUnit} onChange={(e) => setRain(e.target.value as RainUnit)} aria-label="Rain unit">
          <option value="mm">mm</option>
          <option value="in">inches</option>
        </select>
      </label>
    </div>
  );
}

/** A flow in m³/s, shown in the chosen unit. */
export function Flow({ m3s }: { m3s: number }) {
  return <>{useUnits().fmt.flow(m3s)}</>;
}

/** A rain amount in mm, shown in the chosen unit. */
export function Rain({ mm }: { mm: number }) {
  return <>{useUnits().fmt.rain(mm)}</>;
}
