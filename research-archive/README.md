# AeroFlow research archive

The records behind the published results: every event, policy and replication, the reports, the stored forecasts, configurations and job logs. All results are simulated recoveries built on public flight records.

| Folder | What it holds |
|:--|:--|
| `phase1/` | 24 simulated disruptions, the earlier benchmark of 100 historical events, their validation runs and all reports |
| `phase2/` | The final benchmark of 222 historical events, the validation search, the network splitting test and all reports |
| `models/` | Capacity and duration forecasts as plain NumPy arrays, averaged and by random seed |
| `environment/` | Package versions, job logs and records of the data download |

`MANIFEST.json` lists each archive with its source, size, checksum, research phase, experiment and the command that produces it again. `CHECKSUMS.sha256` covers every file here, and each archive holds `SHA256SUMS` for its own members.

## Check and restore

From the repository root:

```
python scripts/archive.py verify
mkdir -p restored && tar -xJf research-archive/phase2/p2_test.tar.xz -C restored
```

`verify` checks every checksum, loads every forecast, counts events, policies and replications, and recomputes the published 222-event cost reductions and win rates from the restored records.

Each event file is named `<airport><date>__<policy>.json`. It holds the event, the policy settings, one entry per replication and one per solve. Short policy names are defined in `aeroflow/orchestration/phase2.py`. The reports hold averages, paired differences and bootstrap intervals. The dollar estimates and their sensitivity are in `web/public/data/phase2.json` and `web/public/data/economic_impact.json`, computed by `aeroflow/evaluation`.

## Settings, seeds and splits

`configs/full.yaml` holds the main seed, date splits, horizons, prices and limits. Each `reports.tar.xz` holds the exact configuration, code version and stage records of its run, and Phase 2 also holds `frozen.json`, the policies fixed before the final evaluation.

## Reproduce

1. Install `requirements.txt`. The exact versions used are in `environment/packages.txt`.
2. Run `make reproduce`. It downloads BTS on-time records and NOAA weather reports for 2023 and 2024, rebuilds the flight table and airport panel, trains the models and runs the first evaluation.
3. For the historical replays, run `bash slurm/submit_replay.sh` and then `bash slurm/submit_phase2.sh` on a Slurm cluster.

The run resumes where it stopped. Solver time limits and GPU arithmetic mean that a new run can differ slightly.

## What is not here

- **Source data and tables built from it** (`flights.parquet`, `loads.parquet`, `panel.pkl`, `weather.pkl`). They come from public files of the Bureau of Transportation Statistics and NOAA, and `aeroflow/data` downloads and rebuilds them. Data quality counts and source records are in the reports and logs.
- **Trained model weights.** The runs stored each model's forecasts, which is what the optimizers used, and kept no weight files. Retraining needs step 2 or 3.
- **Account names, home folders and machine names**, which were replaced with `USER`, `$HOME` and `NODE`.

## A note on solver gaps

In these records `gap`, `max_gap` and `full_gap_max` are the solver's own relative gap, measured on its internal objective. It is not the gap in plan cost. The research report explains the difference.
