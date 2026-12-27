// A test page showing what warnings look like, with made-up sample data. Never real data.
import type { WarningItem } from "../account";
import { StatusCard } from "../components/StatusCard";
import { WarningBannerView } from "../components/WarningBanner";

const today = new Date();
const day = (n: number) => new Date(today.getFullYear(), today.getMonth(), today.getDate() + n).toISOString().slice(0, 10);

export const SAMPLE_ITEMS: WarningItem[] = [
  { source: "place", id: null, name: "Sample town", level: "High", date: day(2), lat: 6.9, lon: 80.0 },
  { source: "trip", id: null, name: "Sample stop (sample trip)", level: "Elevated", date: day(4), lat: 7.3, lon: 80.6 },
];

export function DemoWarningsPage() {
  return (
    <div className="page">
      <h1>What warnings look like</h1>
      <p className="notice notice-warning">
        <strong>Sample data only.</strong> Everything on this page is made up to show the design. It is not a forecast and not a
        real warning.
      </p>
      <h2>The banner</h2>
      <p>When a saved place, trip stop or your location is at Elevated or above, this appears at the top of every page.</p>
      <WarningBannerView items={SAMPLE_ITEMS} sample />
      <h2>The place page</h2>
      <p>Above the chart, a large card says what the forecast found.</p>
      <StatusCard level="High" day={{ date: day(2), p2: 0.64, p5: 0.3, p20: 0.02 }} sample />
      <StatusCard level="Severe" day={{ date: day(3), p2: 0.9, p5: 0.7, p20: 0.42 }} sample />
      <StatusCard level="Elevated" day={{ date: day(4), p2: 0.36, p5: 0.04, p20: 0 }} sample />
    </div>
  );
}
