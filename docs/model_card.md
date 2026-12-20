# Model card: Layer 2 flood model (USGS research version)

## What it does

A LightGBM classifier that gives a probability, and a yes/no flag, that a river gauge is
above its 2 year flood flow:

- **Task A, detection:** on day t, using information up to day t.
- **Task B, 3 day lead:** on any of days t+1 to t+3, using information up to day t only.

It is a research model, built to answer one question: does learning from real gauge
observations beat the current rule (GloFAS discharge above its own 2 year level)? It is
**not** used for the live Telegram alerts.

## Data

- **Labels:** USGS daily mean discharge (parameter 00060, statistic 00003), converted from
  ft³/s to m³/s, from the USGS Water Data OGC API. A flood day is a day above the gauge's
  2 year flood flow, fitted (Gumbel) on observed annual maxima of 1997-2014 only.
- **Gauges:** 28 USGS gauges in 22 states, drainage areas 679 to 39,847 km², each with at
  least 99.9% of days observed for 1997-2022. All metadata comes from USGS's own records
  (`ml/usgs/gauges.json`).
- **Features**, all from day t or earlier:
  - GloFAS v4 reanalysis discharge on days t-7 to t, for the cell matched to the gauge.
  - Its ratio to the cell's GloFAS 2, 5 and 20 year levels (fitted on 1997-2014).
  - Its 1, 3 and 7 day change.
  - Open-Meteo historical rainfall at the gauge over the last 1, 3 and 7 days.
  - The month, and the drainage area.
- **Cell matching:** of the nearest GloFAS cell and its 8 neighbours, the one whose flow
  correlates best with the gauge over 2008-2014 is used, unless its GloFAS 2 year level is
  under a tenth of the gauge's observed 2 year flow (a side stream that rises with the same
  storms). Then a cell with at least 95% of the winning correlation and a plausible size
  replaces it, the one closest in size to the gauge. Both 2 year flows use training years
  only. This moved 3 gauges (Piscataquis, Blackstone, NF Stillaguamish) to main river cells.

## Splits

| Part | Years | Used for |
|---|---|---|
| Train | 1997-2014 | Fitting the model, the flood thresholds and the GloFAS levels |
| Validate | 2015-2017 | Isotonic calibration, and the decision threshold with the best CSI |
| Test | 2018-2022 | The reported numbers, used once |

The **leave-gauges-out** test keeps 5 gauges (02131000, 02467000, 03165500, 04198000 and
13266000, chosen with a fixed seed) out of training, calibration and threshold choice, and
scores only those gauges in the test years. Task B labels whose 3 lead days cross into the
next split are dropped.

## Results (test years 2018-2022)

<!-- generated: the same numbers as docs/layer2_results.md -->
| Test | Task | Flood days | Baseline CSI | Model CSI | Baseline POD / FAR | Model POD / FAR | Model Brier | Reference Brier |
|---|---|---:|---:|---:|---|---|---:|---:|
| Standard | A: detection | 557 | 0.34 | 0.33 | 0.56 / 0.54 | 0.60 / 0.57 | 0.008 | 0.011 |
| Standard | B: 3 day lead | 808 | 0.27 | 0.29 | 0.39 / 0.53 | 0.55 / 0.61 | 0.012 | 0.016 |
| Leave gauges out | A: detection | 186 | 0.47 | 0.45 | 0.75 / 0.44 | 0.73 / 0.46 | 0.014 | 0.020 |
| Leave gauges out | B: 3 day lead | 261 | 0.38 | 0.39 | 0.54 / 0.44 | 0.55 / 0.43 | 0.021 | 0.028 |

The reference Brier score always forecasts the training years' flood rate. Per gauge
results, the best and worst gauges, diagnostic explanations and plots are in
[layer2_results.md](layer2_results.md). The explanations are hypotheses rather than
causal findings, especially for gauges with only a few test flood days.

**In plain words:** the model's yes/no flags are no better than the rule. Its CSI is
within 0.02 of the rule's in every row: 0.006 and 0.015 lower for detection, 0.019 and
0.006 higher for the 3 day lead. Its probabilities do carry information: its Brier score
is 23-31% lower than the reference in every row. No robust advantage is shown.

## Limits

- **Cell matching can miss river scale.** For 3 gauges (Sandusky, Elwha and Verde) no
  cell close enough in correlation is a plausible size, so the matched cell is most likely
  still a small side stream (GloFAS 2 year levels of 0.8-5.8 m³/s against observed 2 year
  flows of 49.5-454 m³/s). Both the baseline and the model use that cell, so the comparison
  is still like for like, but the result for those gauges says little about the river.
- **One country, 28 gauges.** These are US rivers of 679-39,847 km², mostly in humid
  climates, with some snowmelt and dry-climate rivers. The result may not carry over to small, steep monsoon catchments like
  those that missed in the Sri Lanka backtests.
- **Rare events.** The 2 year flood is exceeded on about 1% of days, so the test years hold
  557 flood days, and flood days come in runs during each flood. One large event can move a
  gauge's CSI a lot, so per gauge numbers are uncertain.
- **Reanalysis, not forecasts.** The GloFAS input is the reanalysis (the model's best
  estimate of the past), not the forecasts that would have been available at the time.
  Real forecasts are less accurate, so Task B here is optimistic about lead time.
- **Rainfall is a coarse grid value** at the gauge point, not over the whole catchment.

## Where not to trust it

- Not for live warnings or evacuation decisions. Follow official warnings from your
  national disaster authority.
- Not for rivers outside the trained range (smaller than about 700 km², or larger than
  about 40,000 km²), ungauged rivers, or places where the GloFAS cell is not on the river.
- Not for flood levels other than the 2 year flood it was trained on.
- Not as a claim that machine learning beats the current rule: on these data it did not.

## Reproducing it

```bash
docker compose run --rm -v "$PWD/ml:/code/ml" -v "$PWD/docs:/code/docs" api python -m ml.layer2.run verify
docker compose run --rm -v "$PWD/ml:/code/ml" api python -m ml.layer2.run download
docker compose run --rm -v "$PWD/ml:/code/ml" -v "$PWD/docs:/code/docs" api python -m ml.layer2.run evaluate --label "28 USGS gauges" --publish
```

Downloads are cached under `ml/data/` (gitignored, never committed). The download respects
the APIs' rate limits and can take a few hours, because Open-Meteo allows only so many
calls an hour; it resumes from the cache if stopped.
