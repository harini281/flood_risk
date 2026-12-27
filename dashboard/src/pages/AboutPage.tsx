import type { ReactNode } from "react";
import { backtestSummary, dataSources, layer2Summary } from "../aboutContent";
import { SceneBand } from "../components/Scene";
import { Tabs } from "../components/Tabs";
import { LevelBadge } from "../components/LevelBadge";
import { Legend } from "../Legend";
import { COLOURS, NOT_NWS, OFFICIAL_WARNINGS, SYMBOLS, TEXT_ON } from "../risk";
import { href } from "../router";

const REPO = "https://github.com/harini281/flood_risk/blob/main";

function Icon({ label, children }: { label: string; children: ReactNode }) {
  return (
    <svg className="step-icon" viewBox="0 0 48 48" role="img" aria-label={label} focusable="false">
      <title>{label}</title>
      {children}
    </svg>
  );
}

const STEPS: { title: string; text: string; icon: ReactNode }[] = [
  {
    title: "Get the forecast",
    text: "Rain and river flow for the next 7 days.",
    icon: (
      <Icon label="A rain cloud">
        <path d="M14 30a8 8 0 0 1 1-16 11 11 0 0 1 21 3 7 7 0 0 1-1 13z" fill="none" stroke="currentColor" strokeWidth="3" strokeLinejoin="round" />
        <path d="M17 36l-2 5M25 36l-2 5M33 36l-2 5" stroke="currentColor" strokeWidth="3" strokeLinecap="round" />
      </Icon>
    ),
  },
  {
    title: "Compare with its past",
    text: "Each river against its own past floods.",
    icon: (
      <Icon label="A chart of past river flow">
        <path d="M6 40h36M8 34l9-10 8 6 9-14 6 6" fill="none" stroke="currentColor" strokeWidth="3" strokeLinecap="round" strokeLinejoin="round" />
        <path d="M6 14h36" stroke="currentColor" strokeWidth="2" strokeDasharray="4 3" />
      </Icon>
    ),
  },
  {
    title: "Decide the risk",
    text: "Low, Elevated, High or Severe.",
    icon: (
      <Icon label="Four risk levels, from low to severe">
        <rect x="6" y="30" width="7" height="10" rx="1" fill="currentColor" />
        <rect x="16" y="23" width="7" height="17" rx="1" fill="currentColor" />
        <rect x="26" y="15" width="7" height="25" rx="1" fill="currentColor" />
        <rect x="36" y="7" width="7" height="33" rx="1" fill="currentColor" />
      </Icon>
    ),
  },
  {
    title: "Alert you",
    text: "On Telegram, only when the risk goes up. No repeats.",
    icon: (
      <Icon label="A phone with a message">
        <rect x="14" y="5" width="20" height="38" rx="3" fill="none" stroke="currentColor" strokeWidth="3" />
        <path d="M19 15h10M19 21h10M19 27h6" stroke="currentColor" strokeWidth="3" strokeLinecap="round" />
      </Icon>
    ),
  },
];

const LEVEL_CARDS: { level: "Low" | "Elevated" | "High" | "Severe"; title: string; text: string }[] = [
  { level: "Low", title: "Normal", text: "Nothing to do." },
  { level: "Elevated", title: "Keep an eye on it", text: "The river may rise above a normal flood." },
  { level: "High", title: "Get ready", text: "A bigger flood is possible. Check your plans." },
  { level: "Severe", title: "Act now", text: "A rare, big flood is possible. Follow official warnings." },
];

const SIZES: { name: string; level: "Low" | "Elevated" | "High" | "Severe"; width: number }[] = [
  { name: "Normal flow", level: "Low", width: 40 },
  { name: "2 year flood", level: "Elevated", width: 18 },
  { name: "5 year flood", level: "High", width: 18 },
  { name: "20 year flood", level: "Severe", width: 24 },
];

/** The order of flood sizes, without numbers: each river has its own. */
function FloodScale() {
  return (
    <figure className="flood-scale">
      <div className="size-scale" role="img" aria-label="Flood sizes from small to large: normal flow, 2 year flood, 5 year flood, 20 year flood">
        {SIZES.map((s) => (
          <span key={s.name} style={{ flexGrow: s.width, background: COLOURS[s.level], color: TEXT_ON[s.level] }}>
            {SYMBOLS[s.level]} {s.name}
          </span>
        ))}
      </div>
      <figcaption>Each river has its own sizes, worked out from 26 years of its past flow. The bar shows the order, not amounts.</figcaption>
    </figure>
  );
}

function Card({ tone, title, children }: { tone?: "ok" | "miss" | "info"; title: string; children: ReactNode }) {
  return (
    <article className={`hiw-card ${tone ? `hiw-card-${tone}` : ""}`}>
      <h3>{title}</h3>
      {children}
    </article>
  );
}

export function AboutPage() {
  return (
    <div className="page page-about page-hiw">
      <SceneBand level="High" title="From a rain cloud to an alert on your phone" lead="Four simple steps, repeated every 6 hours for every river we watch." />

      <div className="notice notice-important" role="note">
        <strong>This is not an official warning service.</strong> {OFFICIAL_WARNINGS}. {NOT_NWS}
      </div>

      <section aria-labelledby="steps-heading">
        <h2 id="steps-heading" className="visually-hidden">
          The four steps
        </h2>
        <ol className="hiw-steps">
          {STEPS.map((s, i) => (
            <li key={s.title} className="hiw-step">
              <span className="hiw-step-number" aria-hidden="true">
                {i + 1}
              </span>
              {s.icon}
              <h3>
                <span className="visually-hidden">Step {i + 1}: </span>
                {s.title}
              </h3>
              <p>{s.text}</p>
            </li>
          ))}
        </ol>
      </section>

      <section aria-labelledby="levels-heading">
        <h2 id="levels-heading">What the levels mean</h2>
        <ul className="hiw-levels">
          {LEVEL_CARDS.map((c) => (
            <li key={c.level} className="hiw-level" style={{ borderColor: COLOURS[c.level] }}>
              <LevelBadge level={c.level} />
              <h3>
                <span aria-hidden="true">{SYMBOLS[c.level]} </span>
                {c.title}
              </h3>
              <p>{c.text}</p>
            </li>
          ))}
        </ul>
      </section>

      <Tabs
        label="More about how it works"
        tabs={[
          { id: "scale", label: "How big is a flood?", content: (
      <section aria-labelledby="scale-heading">
        <h2 id="scale-heading">How big is a flood?</h2>
        <p>
          Every river is measured against its own past. A "2 year flood" is how high that river gets about once every 2
          years. A "20 year flood" is much rarer and bigger.
        </p>
        <FloodScale />
      </section>
          ) },
          { id: "works", label: "How well does it work?", content: (
      <section aria-labelledby="works-heading">
        <h2 id="works-heading">How well does it work?</h2>
        <div className="hiw-cards">
          <Card tone="ok" title="Tested on 28 US rivers">
            <p>
              Checked against real USGS gauges in 22 states, 2018 to 2022. On the flood days it had, the rule caught 56 in
              every 100.
            </p>
          </Card>
          <Card tone="miss" title="What it got wrong">
            <p>It missed the other 44, and 54 in every 100 of its flood flags were false alarms. So use it to look ahead, never alone.</p>
          </Card>
          <Card tone="info" title="Tested: a machine learning model">
            <p>
              A LightGBM model trained on 28 US rivers was not better than the simple rule, so alerts still use the rule.
            </p>
          </Card>
        </div>
        <p>
          <a href={href.transparency}>See the full results</a> or <a href={href.replay}>replay a past US flood</a> (nothing is
          happening now).
        </p>
      </section>
          ) },
          { id: "limits", label: "What it cannot do", content: (
      <section aria-labelledby="limits-heading">
        <h2 id="limits-heading">What it cannot do</h2>
        <div className="hiw-cards">
          <Card title="Small streams and sudden storms">
            <p>The river model uses squares about 5 km wide, so small, steep streams and short, heavy storms can be missed.</p>
          </Card>
          <Card title="Not your street">
            <p>It shows the risk for a river, not how deep water would be at your house. It has no water depth.</p>
          </Card>
          <Card title="Not an official warning">
            <p>{OFFICIAL_WARNINGS}. {NOT_NWS}</p>
          </Card>
        </div>
      </section>
          ) },
          { id: "data", label: "Data", content: (
      <section aria-labelledby="data-heading">
        <h2 id="data-heading">Data from</h2>
        <ul className="hiw-chips">
          <li>
            <a href="https://global-flood.emergency.copernicus.eu/">GloFAS (Copernicus)</a>
          </li>
          <li>
            <a href="https://open-meteo.com/">Open-Meteo</a>
          </li>
          <li>
            <a href="https://waterdata.usgs.gov/">USGS</a>
          </li>
          <li>
            <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>
          </li>
        </ul>
      </section>
          ) },
          { id: "experts", label: "Details for experts", content: (
      <section className="card hiw-experts" aria-label="Details for experts">
        <div className="prose">
          <h3>How the risk levels are worked out</h3>
          <p>
            For each river point we work out, from 26 years of past river flow, how high the water gets once every 2, 5
            and 20 years on average: floods seen about every 2, 5 and 20 years. We call the 2-year one a normal flood. The
            forecast is not one guess but 50 slightly different ones. Each day, we count how many of them go above each
            flood level:
          </p>
          <Legend />
          <p>
            The place's risk is the highest level on any of the next 7 days. Every level is shown as a word and a shape as
            well as a colour.
          </p>

          <h3>Would it have warned of past floods?</h3>
          {backtestSummary.map((p) => (
            <p key={p.slice(0, 20)}>{p}</p>
          ))}
          <p>
            Details: <a href={`${REPO}/docs/results.md`}>backtest results</a>.
          </p>

          <h3>Can machine learning do better?</h3>
          {layer2Summary.map((p) => (
            <p key={p.slice(0, 20)}>{p}</p>
          ))}
          <p>
            Details: <a href={`${REPO}/docs/layer2_results.md`}>research model results</a> and its{" "}
            <a href={`${REPO}/docs/model_card.md`}>model card</a>.
          </p>

          <h3>Data sources</h3>
          <ul>
            {dataSources.map((s) => (
              <li key={s.name}>
                <a href={s.url}>{s.name}</a>: {s.use}
              </li>
            ))}
          </ul>

          <h3>Limits</h3>
          <ul>
            <li>The river model works on a grid of about 5 km, so small, steep rivers and short, intense storms can be missed.</li>
            <li>A place's forecast is for one river grid point, which may not match the river at your exact location.</li>
          </ul>
        </div>
      </section>
          ) },
        ]}
      />

      <p className="official">{OFFICIAL_WARNINGS}. This map does not replace them.</p>
    </div>
  );
}
