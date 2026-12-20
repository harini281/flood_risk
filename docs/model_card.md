# Layer 2 model card

## Intended use

Layer 2 is a research comparison of a gauge-observation-trained flood detector
with a GloFAS-threshold baseline. It is intended for offline evaluation and
method development, not as an operational warning system.

## Data

- USGS gauges in the United States with approximately 500--50,000 km² drainage
  areas. The gauge list is in `ml/usgs/gauges.json`.
- USGS parameter `00060` (discharge), statistic `00003` (daily mean), 1997--2022.
- GloFAS v4 reanalysis discharge for the nine-cell neighbourhood around the gauge.
- Open-Meteo historical precipitation.

USGS records may contain gaps or changes in data quality and instrumentation.
GloFAS and rainfall are gridded estimates, not point observations.

## Splits

- Train: 1997--2014
- Validation/calibration/threshold: 2015--2017
- Test: 2018--2022

The observed 2 year flow threshold and GloFAS matching are fit from training years
only. The leave-gauges-out run holds five gauge IDs out of training and tests only
those IDs.

## Tasks

- Task A: observed flood on day t, from information available through day t.
- Task B: observed flood at any time t+1 through t+3, from information through t.

Features use GloFAS discharge t-7 through t, GloFAS ratios and changes, rainfall
totals through t, month and drainage area. Future GloFAS, rainfall and gauge values
are not used.

## Metrics

POD, FAR and CSI compare predictions with observed gauge flood days; model Brier
score measures probability quality. Final test metrics must be reported overall
and per gauge.

## Limits

The 27 gauges are USGS stations and do not represent every climate or watershed
type. Gauge coverage, gridded rainfall and GloFAS error can make the task
non-transferable. The current repository's real-data run is not certified, so no
performance claim should be made from this card. Repeating the study in another
country requires suitable gauge metadata and discharge records.

## Where not to trust it

Do not use it for real-time alerts, for ungauged basins, outside the listed
drainage-size and climate range, or in a region without comparable GloFAS and
rainfall records. Do not interpret an offline CSI as an evacuation threshold or
official warning.

## Reproducibility and data

Downloads are cached beneath `ml/data/`, which is gitignored. Source code and
configuration are committed, while observations and derived caches are not.
