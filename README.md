# AeroFlow

**Predictive and prescriptive intelligence for aviation network disruption recovery**

![Disruption Lab: the same disrupted afternoon under two responses](docs/images/lab-queues.jpg)

A single disruption can ripple across an entire aviation network. AeroFlow uses 13.9 million real US flight records to forecast airport congestion, simulate how delay spreads, and compare ways to recover.

- **Website:** <https://arihanth26.github.io/AeroFlow/>
- **Report:** [report/report.pdf](report/report.pdf)

**This is a working draft.** The held-out evaluation is still running, so forecasting scores and the eleven-policy comparison are marked as pending. The data, network, queueing and single-scenario results are final for this version.

## What it found so far

- **Lateness is inherited.** An aircraft that lands 60 to 120 minutes late leaves 76 minutes late on its next flight, on average.
- **Optimization can help a lot.** In a simulated 60% capacity cut at Atlanta, extra delay fell from 1,473 to 664 hours and the longest runway queue from 179 to 54 aircraft. The price was 157 cancelled flights.
- **It can also backfire.** When Denver closed for only 90 minutes, the optimizer planned for a longer closure, cancelled 348 flights and cost more than doing nothing.

## Four scenarios

Real timetable of 14 June 2024, assumed capacity cuts, one simulated day each.

| Hub | Response | Extra delay, h | Cancelled | Circling, h | Peak queue | Recovery, h | Cost, k min |
|:--|:--|--:|--:|--:|--:|--:|--:|
| ATL | Original | 1,473 | 0 | 1,059 | 179 | 10.6 | 286.5 |
| ATL | Ration | 1,524 | 0 | 794 | 57 | 11.2 | 273.7 |
| ATL | Optimized | 664 | 157 | 709 | 54 | 10.3 | 254.7 |
| ORD | Original | 858 | 0 | 997 | 137 | 10.8 | 259.2 |
| ORD | Ration | 909 | 0 | 821 | 48 | 11.0 | 251.6 |
| ORD | Optimized | 349 | 99 | 747 | 43 | 6.1 | 237.4 |
| DFW | Original | 1,944 | 0 | 1,291 | 152 | 13.8 | 356.5 |
| DFW | Ration | 1,923 | 0 | 977 | 82 | 14.2 | 336.4 |
| DFW | Optimized | 419 | 156 | 792 | 45 | 12.7 | 272.5 |
| DEN | Original | 653 | 0 | 844 | 121 | 5.4 | 216.1 |
| DEN | Ration | 928 | 0 | 775 | 75 | 9.7 | 228.4 |
| DEN | Optimized | 108 | 348 | 693 | 90 | 2.6 | 257.9 |

## Eleven policies on held-out disruptions

*Pending. This result appears when the held-out evaluation finishes.*

## Forecasting

Mean absolute error of airport delay on July to December 2024, in minutes.

*Pending. This result appears when the held-out evaluation finishes.*

## How it works

```
BTS flights + NOAA weather
  -> half-hour airport panel, past information only
  -> forecasts: baselines, LightGBM, graph network
  -> discrete-event simulation of 50 runway-limited airports
  -> rolling integer program: hold, move or cancel
  -> every policy scored on identical flights and random draws
  -> website, report and this README, from one set of result files
```

| Part | Where |
|---|---|
| Data and features | `aeroflow/data`, `aeroflow/features` |
| Network analysis | `aeroflow/graphs` |
| Forecasting | `aeroflow/forecasting` |
| Queueing theory and simulator | `aeroflow/queueing`, `aeroflow/simulation` |
| Optimization and policies | `aeroflow/optimization` |
| Resumable runs and Slurm jobs | `aeroflow/orchestration`, `slurm` |
| Website | `web` |

## Run it

```
make setup        # Python packages
make test         # unit and invariant tests
make fixture      # small synthetic run, for checking the code only
make reproduce    # full run on real data, resumes where it stopped
make site         # refresh website data, report and README from results
make website      # build the website (needs Node 22 or newer)
make publish      # build and publish to GitHub Pages
```

On a Slurm cluster, `bash slurm/preflight.sh` shows limits, `bash slurm/submit.sh` submits four jobs (one uses a GPU), and `bash slurm/cleanup.sh` deletes the data afterwards.

## Limits worth knowing

- Records cover domestic flights of reporting airlines. Traffic and capacity are lower bounds.
- Queues are simulated. Disruption size, length and prices are assumptions.
- Every flight counts equally, because passenger loads are not in the data.
- Forecasts do not yet drive the optimizer. That link is the next step.

## Sources

Flights: [Bureau of Transportation Statistics](https://transtats.bts.gov/). Weather: [NOAA Integrated Surface Database](https://registry.opendata.aws/noaa-isd/). Airport coordinates: [airportsdata](https://pypi.org/project/airportsdata/). Methods and references are in the report.
