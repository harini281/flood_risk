import type { ReactNode } from "react";
import { backtestSummary, dataSources, layer2Summary } from "../aboutContent";
import { LevelBadge } from "../components/LevelBadge";
import { Legend } from "../Legend";
import { COLOURS, OFFICIAL_WARNINGS, SYMBOLS } from "../risk";
import { href } from "../router";

const REPO = "https://github.com/harini281/flood_risk/blob/main";

/** Kelani Ganga near Hanwella, cell 6.925, 80.025, from docs/results.md. */
export const KELANI = { level2: 475, level5: 607, level20: 777, peak: 1024.7, date: "15 May 2016", pct2: "215.5%" };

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
    text: "Low, Watch, Warning or Severe.",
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

const LEVEL_CARDS: { level: "Low" | "Watch" | "Warning" | "Severe"; title: string; text: string }[] = [
  { level: "Low", title: "Normal", text: "Nothing to do." },
  { level: "Watch", title: "Keep an eye on it", text: "The river may rise above a normal flood." },
  { level: "Warning", title: "Get ready", text: "A bigger flood is possible. Check your plans." },
  { level: "Severe", title: "Act now", text: "A rare, big flood is possible. Follow official warnings." },
];

function FloodScale() {
  const top = 1100;
  const at = (v: number) => `${(v / top) * 100}%`;
  const marks = [
    { v: KELANI.level2, label: "2 year flood", level: "Watch" as const },
    { v: KELANI.level5, label: "5 year flood", level: "Warning" as const },
    { v: KELANI.level20, label: "20 year flood", level: "Severe" as const },
  ];
  return (
    <figure className="flood-scale">
      <div
        className="flood-scale-bar"
        role="img"
        aria-label={`Kelani River flood levels: normal below ${KELANI.level2} cubic metres a second, 2 year flood ${KELANI.level2}, 5 year flood ${KELANI.level5}, 20 year flood ${KELANI.level20}. On ${KELANI.date} the river model reached ${KELANI.peak}, which is Severe.`}
      >
        <span className="flood-scale-zone" style={{ left: 0, width: at(KELANI.level2), background: COLOURS.Low }} />
        <span className="flood-scale-zone" style={{ left: at(KELANI.level2), width: at(KELANI.level5 - KELANI.level2), background: COLOURS.Watch }} />
        <span className="flood-scale-zone" style={{ left: at(KELANI.level5), width: at(KELANI.level20 - KELANI.level5), background: COLOURS.Warning }} />
        <span className="flood-scale-zone" style={{ left: at(KELANI.level20), right: 0, background: COLOURS.Severe }} />
        <span className="flood-scale-peak" style={{ left: at(KELANI.peak) }} aria-hidden="true">
          ▼
        </span>
      </div>
      <ol className="flood-scale-labels">
        <li>
          <strong>Normal</strong> <span className="muted">below {KELANI.level2} m³/s</span>
        </li>
        {marks.map((m) => (
          <li key={m.label}>
            <strong>{m.label}</strong> <span className="muted">{m.v} m³/s</span> <LevelBadge level={m.level} size="small" />
          </li>
        ))}
      </ol>
      <figcaption>
        <strong>Real example:</strong> Kelani River near Hanwella, Sri Lanka, {KELANI.date}. The river model's flow reached{" "}
        {KELANI.peak} m³/s, {KELANI.pct2} of its 2 year flood: <LevelBadge level="Severe" size="small" />
      </figcaption>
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
      <header className="hiw-hero">
        <h1>From a rain cloud to a warning on your phone</h1>
        <p className="hiw-subtitle">Four simple steps, repeated every 6 hours for every river we watch.</p>
      </header>

      <div className="notice notice-important" role="note">
        <strong>This is not an official warning service.</strong> {OFFICIAL_WARNINGS}. In Sri Lanka that is the
        Disaster Management Centre (DMC).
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

      <section aria-labelledby="scale-heading">
        <h2 id="scale-heading">How big is a flood?</h2>
        <p>
          Every river is measured against its own past. A "2 year flood" is how high that river gets about once every 2
          years. A "20 year flood" is much rarer and bigger.
        </p>
        <FloodScale />
      </section>

      <section aria-labelledby="works-heading">
        <h2 id="works-heading">How well does it work?</h2>
        <div className="hiw-cards">
          <Card tone="ok" title="Caught: Kelani River, May 2016">
            <p>
              Replaying the past, both river points near Hanwella reached <LevelBadge level="Severe" size="small" /> on 15
              May 2016.
            </p>
          </Card>
          <Card tone="miss" title="Missed: south-west Sri Lanka, May 2017">
            <p>
              It would not have warned. The global river model barely rose on the flood days, so every point stayed Low.
            </p>
          </Card>
          <Card tone="info" title="Tested: a machine learning model">
            <p>
              A LightGBM model trained on 28 US rivers was not better than the simple rule, so alerts still use the rule.
            </p>
          </Card>
        </div>
        <p>
          <a href={href.transparency}>See the full results</a> or <a href={href.replay}>replay a past flood</a> (nothing is
          happening now).
        </p>
      </section>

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
            <p>{OFFICIAL_WARNINGS}. In Sri Lanka, follow the Disaster Management Centre (DMC).</p>
          </Card>
        </div>
      </section>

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

      <details className="card hiw-experts">
        <summary>
          <h2>Details for experts</h2>
        </summary>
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
            <li>Alert messages are in English for now. Tamil and Sinhala versions are waiting for a native speaker's check.</li>
          </ul>
        </div>
      </details>

      <p className="official">{OFFICIAL_WARNINGS}. This map does not replace them.</p>
    </div>
  );
}
