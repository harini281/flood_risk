import { backtestSummary, dataSources, layer2Summary } from "../aboutContent";
import { Legend } from "../Legend";
import { OFFICIAL_WARNINGS } from "../risk";
import { href } from "../router";

const REPO = "https://github.com/harini281/flood_risk/blob/main";

export function AboutPage() {
  return (
    <div className="page page-about prose">
      <h1>How it works</h1>

      <div className="notice notice-important" role="note">
        <strong>This is not an official warning service.</strong> {OFFICIAL_WARNINGS}. In Sri Lanka that is the
        Disaster Management Centre (DMC). This project is a research prototype and can be wrong or late.
      </div>

      <section>
        <h2>What it does</h2>
        <p>
          For each place we watch, the system reads a 7 day river flow forecast several times a day, compares it with
          that river's own flood history, and works out how likely a flood is. The map shows the highest risk in the
          next 7 days. You can get a Telegram message when the risk rises, and an all clear when it is back to Low.
        </p>
      </section>

      <section>
        <h2>How the risk levels work</h2>
        <p>
          For each river point we work out, from 26 years of past river flow, how high the water gets once every 2, 5
          and 20 years on average: floods seen about every 2, 5 and 20 years. We call the 2-year one a normal flood. The forecast is not one guess but 50 slightly
          different ones. Each day, we count how many of them go above each flood level:
        </p>
        <Legend />
        <p>
          The place's risk is the highest level on any of the next 7 days. Every level is shown as a word and a shape as
          well as a colour.
        </p>
      </section>

      <section>
        <h2>Would it have warned of past floods?</h2>
        {backtestSummary.map((p) => (
          <p key={p.slice(0, 20)}>{p}</p>
        ))}
        <p>
          See it day by day: <a href={href.replay}>replay a past flood</a> (nothing is happening now). Details:{" "}
          <a href={`${REPO}/docs/results.md`}>backtest results</a>.
        </p>
      </section>

      <section>
        <h2>Can machine learning do better?</h2>
        {layer2Summary.map((p) => (
          <p key={p.slice(0, 20)}>{p}</p>
        ))}
        <p>
          <a href={href.transparency}>How well it works</a> has the full tables. Details:{" "}
          <a href={`${REPO}/docs/layer2_results.md`}>research model results</a> and its{" "}
          <a href={`${REPO}/docs/model_card.md`}>model card</a>.
        </p>
      </section>

      <section>
        <h2>Data sources</h2>
        <ul>
          {dataSources.map((s) => (
            <li key={s.name}>
              <a href={s.url}>{s.name}</a>: {s.use}
            </li>
          ))}
        </ul>
      </section>

      <section>
        <h2>Limits</h2>
        <ul>
          <li>The river model works on a grid of about 5 km, so small, steep rivers and short, intense storms can be missed.</li>
          <li>A place's forecast is for one river grid point, which may not match the river at your exact location.</li>
          <li>Alert messages are in English for now. Tamil and Sinhala versions are waiting for a native speaker's check.</li>
        </ul>
      </section>

      <p className="official">{OFFICIAL_WARNINGS}. This map does not replace them.</p>
    </div>
  );
}
