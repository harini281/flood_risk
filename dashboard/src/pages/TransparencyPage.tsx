// Model Transparency: what the backtests and the research model found, the data sources
// and the limits. Every number is copied from the docs, and a test checks that.
import { backtestSummary, dataSources, layer2Summary, layer2Table, ruleTable } from "../aboutContent";
import { SceneBand } from "../components/Scene";
import { Tabs } from "../components/Tabs";
import { href } from "../router";

const REPO = "https://github.com/harini281/flood_risk/blob/main";

export function TransparencyPage() {
  return (
    <div className="page">
      <SceneBand level="Elevated" title="Model Transparency" lead="How the levels are made, how they did on real US rivers, and where not to trust them." />

      <Tabs
        label="Model transparency"
        tabs={[
          { id: "how", label: "How it works", content: (
            <section className="panel" aria-labelledby="how">
        <h2 id="how">How a level is made</h2>
        <p>
          For each river cell (about 5 km), GloFAS gives 50 forecasts of river flow for the next 7 days. Each forecast is
          compared with that cell's own 2, 5 and 20 year flood levels, fitted (Gumbel) to 26 years of the same model's
          history. The share of forecasts above each level sets the day's level: Low, Elevated, High or Severe. Alerts go out
          only when the level rises, and an all clear when it is back to Low.
        </p>
            </section>
          ) },
          { id: "bt", label: "US results", content: (
            <section className="panel" aria-labelledby="bt">
        <h2 id="bt">Tests on real US rivers</h2>
        {backtestSummary.map((p) => (
          <p key={p.slice(0, 30)}>{p}</p>
        ))}
        <div className="table-scroll">
          <table>
            <caption>The current rule against 28 USGS gauges, 2018 to 2022</caption>
            <thead>
              <tr>
                <th scope="col">Test</th>
                <th scope="col">Flood days</th>
                <th scope="col">Share caught</th>
                <th scope="col">Share of flags that were false</th>
                <th scope="col">CSI (1 is perfect)</th>
              </tr>
            </thead>
            <tbody>
              {ruleTable.map((r) => (
                <tr key={r.task}>
                  <th scope="row">{r.task}</th>
                  <td>{r.floodDays}</td>
                  <td>{r.hits}</td>
                  <td>{r.falseAlarms}</td>
                  <td>{r.csi}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <p>
          <a href={href.replay}>Replay a past US flood day by day</a> · <a href={`${REPO}/docs/results.md`}>Tests outside the US</a>
        </p>
            </section>
          ) },
          { id: "l2", label: "Machine learning", content: (
            <section className="panel" aria-labelledby="l2">
        <h2 id="l2">Research model (Layer 2): did machine learning beat the rule?</h2>
        {layer2Summary.map((p) => (
          <p key={p.slice(0, 30)}>{p}</p>
        ))}
        <div className="table-scroll">
          <table>
            <caption>28 USGS gauges, test years 2018 to 2022. CSI: 1 is perfect. Brier: lower is better.</caption>
            <thead>
              <tr>
                <th scope="col">Test</th>
                <th scope="col">Task</th>
                <th scope="col">Flood days</th>
                <th scope="col">Rule CSI</th>
                <th scope="col">Model CSI</th>
                <th scope="col">Model Brier</th>
                <th scope="col">Reference Brier</th>
              </tr>
            </thead>
            <tbody>
              {layer2Table.map((r) => (
                <tr key={r.test + r.task}>
                  <th scope="row">{r.test}</th>
                  <td>{r.task}</td>
                  <td>{r.floodDays}</td>
                  <td>{r.baselineCsi}</td>
                  <td>{r.modelCsi}</td>
                  <td>{r.modelBrier}</td>
                  <td>{r.referenceBrier}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <p>
          <strong>Verdict:</strong> the model did not beat the rule, so live alerts use the rule.{" "}
          <a href={`${REPO}/docs/layer2_results.md`}>Full Layer 2 results</a> · <a href={`${REPO}/docs/model_card.md`}>Model card</a>
        </p>
            </section>
          ) },
          { id: "src", label: "Data sources", content: (
            <section className="panel" aria-labelledby="src">
        <h2 id="src">Data sources</h2>
        <ul>
          {dataSources.map((s) => (
            <li key={s.name}>
              <a href={s.url}>{s.name}</a>: {s.use}
            </li>
          ))}
          <li>
            <a href="https://registry.opendata.aws/terrain-tiles/">Terrain Tiles on AWS</a>: relief on the 3D map, for shape
            only. Not used in any flood calculation.
          </li>
        </ul>
            </section>
          ) },
          { id: "limits", label: "Limits", content: (
            <section className="panel" aria-labelledby="limits">
        <h2 id="limits">Limits: where not to trust it</h2>
        <ul>
          <li>Small, steep rivers: a 5 km global model can miss short, intense storms.</li>
          <li>Everything shown is model output (forecasts or reanalysis), not river gauge readings.</li>
          <li>No water depth, flood extent or inundation is estimated or shown.</li>
          <li>The backtests replay the model's reconstruction of the past, so they do not measure warning lead time.</li>
          <li>The "what to do" checklist is a draft until reviewed by experts.</li>
        </ul>
            </section>
          ) },
        ]}
      />
    </div>
  );
}
