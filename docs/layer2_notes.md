# Layer 2 notes: reading the best and worst gauges

These notes interpret the per gauge results in [layer2_results.md](layer2_results.md).
They are hypotheses, not findings. Every number below is copied from that page; a claim
the numbers there do not support has been removed. With 2 to 13 flood days, one hit or
false alarm moves a gauge's CSI a lot, so most per gauge differences are within chance.

This page is written by hand. `ml/layer2/run.py evaluate` regenerates the results page
but not this one, so check these numbers again after any rerun.

## What the numbers do show

- **Sample size dominates the rankings.** Every gauge in either "worst" list had 13 or
  fewer test flood days (Task A: 2 to 5; Task B: 4 to 13). The gauge at the top of both
  "best" lists, Pee Dee, had the most (108 for Task A, 130 for Task B).
- **The rule and the model rank the same gauges well.** Where the model is best, the
  rule is often close or better: Pee Dee (model 0.58, rule 0.63 for Task A; 0.60 and
  0.62 for Task B), Willamette (0.46 and 0.62, Task A) and Gallatin (0.42 and 0.46,
  Task B). The model is not finding floods the rule misses on its best gauges.
- **Where the model is ahead, the sample is small or the gap may be chance.** For Task A:
  Piscataquis (model 0.57, rule 0.27, 10 flood days) and Delaware (0.57 and 0.38, 4 flood
  days). For Task B, with more flood days: Tombigbee (0.42 and 0.26, 61) and Contentnea
  Creek (0.40 and 0.25, 57). These are the gauges to look at first if the model is
  developed further, but no reason for the gap is shown by these results.
- **Close sizes go with the better gauges.** Pee Dee (GloFAS 2 year level 722 against an
  observed 814 m³/s), Delaware (2331 against 2411), Willamette (2882 against 2895), Rio
  Grande at Embudo (56.4 against 58.5) and Gallatin (117 against 138) all have a GloFAS 2 year
  level within about 15% of the gauge's. Matched-cell correlations for these are 0.76 to
  0.95.
- **A wrong-sized cell goes with failure.** Elwha is matched to a cell whose 2 year level
  is 5.8 m³/s against the gauge's 297.6, and it is in the worst list for both tasks
  (Task A: model 0.00, rule 0.20; Task B: both 0.00).
- **Piscataquis improved after re-matching.** Size-aware matching moved it from a side
  stream to a cell with a 406 m³/s 2 year level (gauge 617). On the new cell the model
  scored 0.57 for Task A, from 10 flood days.

## Removed from the earlier notes

The earlier hand-written notes also gave snowmelt timing (Mohawk, Allegheny, Gallatin,
Susquehanna), a "dry, flashier regime" (Guadalupe, Rio Grande), and rainfall or
storm-response features "helping" (Tombigbee, Contentnea Creek) as reasons. None of
these is tested by these results: the evaluation has no snowmelt or climate grouping and
no feature importance. They may be worth testing; they are not findings. A sentence
about Willamette ranking "above only one of the 5-task-A grouping" did not match the
tables and was dropped.
