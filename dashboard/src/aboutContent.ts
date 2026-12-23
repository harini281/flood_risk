// The About page's wording. Every number here is copied from the project's docs
// (README.md, docs/results.md, docs/layer2_results.md); aboutContent.test.ts checks that
// each one still appears there, so update both together.

export const backtestSummary = [
  "In the May 2017 floods in south-west Sri Lanka, the system would not have warned. We replayed 10 May to 10 June 2017 at four river points hit by the floods, and none rose above Low: the river model's flow barely moved on the flood days and peaked on 3 June at only 30 to 47% of the 2 year flood level.",
  "It does see floods when the river model's flow rises. Replaying the Kelani Ganga at Hanwella in May 2016, both river points reached Severe on 15 May, at 216% and 211% of the 2 year level. The Rhine at Cologne was flagged in January 2003 (Watch), January 2011 (Severe) and January 2018 (Warning), and a dry month, November 2011, correctly stayed Low.",
  "So the May 2017 miss comes from the global river model, which smooths out short, intense rain on small, steep rivers, not from the risk rules. These replays use the river model's reconstruction of the past, not the forecasts available at the time, so they do not show how many days ahead a warning would have come.",
];

export const layer2Summary = [
  "We also tested whether a machine learning model that learns from real river gauge readings warns better than the current rule. Sri Lankan daily gauge data is not openly available, so the test used 28 USGS gauges in 22 US states, training on 1997 to 2014 and testing on 2018 to 2022.",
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

/** Backtest events, copied from docs/results.md. */
export const backtestTable: { event: string; peak: string; highest: string; verdict: string }[] = [
  { event: "Kelani Ganga at Hanwella, May 2016 (Cyclone Roanu)", peak: "215.5% and 210.9%", highest: "Severe on 15 May", verdict: "Caught" },
  { event: "Kalu, Gin and Nilwala rivers, May 2017", peak: "30 to 47%", highest: "Low throughout", verdict: "Missed: the river model's flow barely rose" },
  { event: "Rhine at Cologne, January 2003", peak: "121.1%", highest: "Watch", verdict: "Caught" },
  { event: "Rhine at Cologne, January 2011", peak: "172.2%", highest: "Severe", verdict: "Caught" },
  { event: "Rhine at Cologne, January 2018", peak: "136.5%", highest: "Warning", verdict: "Caught" },
  { event: "Rhine at Cologne, November 2011 (dry control)", peak: "15.1%", highest: "Low", verdict: "Correctly stayed Low" },
];
