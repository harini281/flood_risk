# Layer 2 results: USGS gauges vs GloFAS

## Status

A complete real-data USGS evaluation could not be certified in this workspace:
the repository did not contain the 1997--2022 cached gauge/GloFAS/rainfall data
needed for the 27-gauge experiment. The pipeline is implemented, but publishing
model metrics here would require invented or incomplete data and would not be
scientifically valid.

| Test | Task | Baseline POD | Model POD | Baseline FAR | Model FAR | Baseline CSI | Model CSI | Model Brier |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| Standard test (not evaluated) | A | N/A | N/A | N/A | N/A | N/A | N/A | N/A |
| Standard test (not evaluated) | B | N/A | N/A | N/A | N/A | N/A | N/A | N/A |
| Leave-gauges-out (not evaluated) | A | N/A | N/A | N/A | N/A | N/A | N/A | N/A |
| Leave-gauges-out (not evaluated) | B | N/A | N/A | N/A | N/A | N/A | N/A | N/A |

No "better" claim is supported until the real-data run is completed.

## Method

- USGS daily mean discharge (`00060`, statistic `00003`) is obtained through the
  current USGS Water Data OGC API, converted from ft³/s to m³/s, and cached under
  `ml/data/`.
- GloFAS cells are matched to each gauge in the 1997--2014 training period.
- Observed 2 year thresholds are fitted only from training annual maxima.
- A and B use the observed discharge labels; B at day `t` is true if observed
  discharge is above threshold on any of `t+1` through `t+3`.
- The GloFAS 2 year baseline threshold is fitted on training GloFAS annual maxima.
- Time splits are 1997--2014 training, 2015--2017 validation and 2018--2022 test.
- Validation calibrates LightGBM probabilities with isotonic regression and selects
  the CSI threshold. Test data are not used for fitting or threshold selection.

See [the model card](model_card.md) for limitations and intended use.
