// The About page's wording. Every number here is copied from the project's docs
// (README.md, docs/results.md, docs/layer2_results.md); aboutContent.test.ts checks that
// each one still appears there, so update both together.

export const backtestSummary = [
  "On 28 US rivers with real USGS gauges, test years 2018 to 2022, the rule flagged 56% of the 557 flood days, and 54% of the days it flagged were not flood days. With 3 days of lead it flagged 39%.",
  "We also replayed floods outside the US. It flagged some of them within a day or two, and missed one completely: the global river model smooths out short, intense rain on small, steep rivers. That can happen on small US rivers too.",
  "These tests use the river model's reconstruction of the past, not the forecasts available at the time, so they do not show how many days ahead a warning would have come.",
];

export const layer2Summary = [
  "We also tested whether a machine learning model that learns from real river gauge readings warns better than the current rule. The test used 28 USGS gauges in 22 US states, training on 1997 to 2014 and testing on 2018 to 2022.",
  "On these data it did not do better. Its scores were within 0.02 of the current rule's in every test, for example 0.33 against 0.34 for spotting a flood on the day and 0.29 against 0.27 for 3 days ahead (CSI, where 1 is perfect). Its probabilities do carry information: its Brier score was 23 to 31% lower than always forecasting the usual flood rate. The live alerts therefore still use the simple rule.",
];

export const dataSources: { name: string; url: string; use: string }[] = [
  {
    name: "Open-Meteo Flood API",
    url: "https://open-meteo.com/en/docs/flood-api",
    use: "River flow forecasts (50 ensemble members, 7 days) and past river flow.",
  },
  {
    name: "GloFAS, the Global Flood Awareness System (Copernicus)",
    url: "https://global-flood.emergency.copernicus.eu/",
    use: "The river model behind the Open-Meteo flood data, on a grid of about 5 km.",
  },
  {
    name: "Open-Meteo Historical Weather API",
    url: "https://open-meteo.com/en/docs/historical-weather-api",
    use: "Past rainfall, for the backtests and the research model.",
  },
  {
    name: "USGS Water Data",
    url: "https://waterdata.usgs.gov/",
    use: "Real US river gauge readings, for the research model only.",
  },
  {
    name: "OpenStreetMap",
    url: "https://www.openstreetmap.org/copyright",
    use: "The map tiles.",
  },
];

/** Layer 2 overall results, test years 2018 to 2022, copied from docs/layer2_results.md. */
export const layer2Table: {
  test: string;
  task: string;
  floodDays: number;
  baselineCsi: string;
  modelCsi: string;
  modelBrier: string;
  referenceBrier: string;
}[] = [
  { test: "Standard (time split)", task: "Detection, same day", floodDays: 557, baselineCsi: "0.34", modelCsi: "0.33", modelBrier: "0.008", referenceBrier: "0.011" },
  { test: "Leave gauges out", task: "Detection, same day", floodDays: 186, baselineCsi: "0.47", modelCsi: "0.45", modelBrier: "0.014", referenceBrier: "0.020" },
  { test: "Standard (time split)", task: "3 days ahead", floodDays: 808, baselineCsi: "0.27", modelCsi: "0.29", modelBrier: "0.012", referenceBrier: "0.016" },
  { test: "Leave gauges out", task: "3 days ahead", floodDays: 261, baselineCsi: "0.38", modelCsi: "0.39", modelBrier: "0.021", referenceBrier: "0.028" },
];

/** The current rule on 28 USGS gauges, test years 2018 to 2022, copied from docs/layer2_results.md. */
export const ruleTable: { task: string; floodDays: number; hits: string; falseAlarms: string; csi: string }[] = [
  { task: "Flood on the day", floodDays: 557, hits: "0.56", falseAlarms: "0.54", csi: "0.34" },
  { task: "Flood in the next 3 days", floodDays: 808, hits: "0.39", falseAlarms: "0.53", csi: "0.27" },
];
