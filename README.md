# AeroFlow

**Predictive and prescriptive intelligence for aviation network disruption recovery**

![Disruption Lab: the same disrupted afternoon under two responses](docs/images/lab-queues.jpg)

A single disruption can ripple across an entire aviation network. AeroFlow uses 13.9 million real US flight records to forecast airport congestion, simulate how delay spreads, and compare ways to recover.

- **Website:** <https://arihanth26.github.io/AeroFlow/>
- **System design:** <https://arihanth26.github.io/AeroFlow/#/system-design>
- **Report:** [report/report.pdf](report/report.pdf)

All results below come from finished runs.

## What it found

- **Lateness is inherited.** An aircraft that lands 60 to 120 minutes late leaves 76 minutes late on its next flight, on average.
- **Network information improves forecasts, slightly but consistently.** A graph network beats the same model without its edges at every horizon, by 0.11 to 0.23 minutes of average error.
- **Optimization cuts delay sharply.** Across 24 held-out disruptions it removed 63% of the extra delay, at the price of 120 cancelled flights on average.
- **A simple rule still scored better on total cost.** Landing aircraft before takeoffs, at every airport, cut cost by 12.5% against 7.1% for the optimizer. This depends on the assumed price of circling: below about 1.6 ground minutes per minute, the optimizer wins.
- **Together they do better.** On 100 real capacity losses, an optimizer that keeps the landing rule and uses learned forecasts cost 16% less than the rule alone (95% interval 8% to 24%). It cancelled 156 flights per event, and the rule alone still won in more than a quarter of events.
- **Estimated economic impact.** Compared with arrivals-first recovery, the forecast-informed optimizer produced an estimated \$4.56 million passenger time benefit per disruption, in 2023 dollars, at the [FAA value](https://www.faa.gov/regulations_policies/policy_guidance/benefit_cost/FAA-Airport-Benefit-Cost-Guidance.pdf) of \$60.22 per passenger-hour and an assumed 4 hours lost per cancelled passenger. The result reaches zero at 9.2 hours, and [published estimates](https://nextor.umd.edu/files/2019/03/2009_NAS_Sherry-15dzesu.pdf) for cancelled passengers are longer than that. This is modeled passenger time, not money anyone saved.
- **Better forecasts help decisions, up to a point.** The graph network's error was 18% lower than a typical-recovery forecast, but its plans cost only 4% less.
- **Planning for uncertainty did not help here.** Scenario and risk-averse versions did no better than planning for the average disruption.
- **One example.** In a simulated 60% capacity cut at Atlanta, extra delay fell from 1,473 to 664 hours and the longest runway queue from 179 to 54 aircraft. The price was 157 cancelled flights.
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

| Policy | Cost change, min | 95% interval | Cancelled | Recovery, h | Solve, s |
|:--|--:|--:|--:|--:|--:|
| Arrivals first | -33,594 | [-37,967, -29,241] | 0 | 10.7 | none |
| Perfect information | -29,176 | [-41,167, -18,536] | 101 | 7.6 | 1.62 |
| Greedy by later legs | -20,084 | [-23,240, -17,096] | 0 | 10.6 | none |
| Optimized, mean duration | -19,168 | [-29,018, -10,031] | 120 | 7.1 | 1.71 |
| Optimized, scenarios | -18,785 | [-27,484, -10,620] | 127 | 6.1 | 2.06 |
| Optimized once | -15,736 | [-24,270, -7,567] | 86 | 8.3 | 2.54 |
| Optimized, CVaR | -10,384 | [-22,978, 590] | 243 | 4.7 | 1.77 |
| Optimized, no forecast | -9,914 | [-14,736, -5,841] | 43 | 9.3 | 1.63 |
| Ration by schedule | -5,891 | [-9,861, -2,196] | 0 | 11.4 | none |
| Original schedule | 0 | [0, 0] | 0 | 10.5 | none |
| Optimized, persistence | 534 | [-14,672, 13,306] | 319 | 3.3 | 1.36 |

## Real capacity losses, replayed

Costs are passenger-weighted delay minutes per event. Intervals resample whole days. All plans except the one marked keep the arrivals-first rule.

| Policy | Cost, k min | Change, k min | 95% interval | Cancelled | Passenger delay, k h | Passengers cancelled |
|:--|--:|--:|--:|--:|--:|--:|
| Perfect information | 188.1 | -104.7 | [-135.1, -73.7] | 163 | 287 | 15,077 |
| Graph network, scenarios | 202.2 | -90.6 | [-116.9, -64.1] | 153 | 316 | 14,308 |
| Graph network | 202.3 | -90.5 | [-117.0, -63.9] | 156 | 315 | 14,629 |
| LightGBM, with network | 202.6 | -90.2 | [-117.7, -62.9] | 157 | 314 | 15,017 |
| LightGBM, own airport | 202.8 | -90.0 | [-117.3, -62.8] | 157 | 314 | 14,926 |
| Graph network, no edges | 202.9 | -89.9 | [-116.5, -63.1] | 162 | 313 | 15,404 |
| Graph network, flights equal | 207.0 | -85.8 | [-111.6, -59.6] | 150 | 314 | 17,159 |
| Typical recovery | 210.6 | -82.2 | [-105.6, -58.3] | 109 | 346 | 10,719 |
| Persistence | 213.7 | -79.0 | [-105.7, -51.7] | 216 | 304 | 22,874 |
| No forecast | 218.6 | -74.2 | [-93.5, -54.4] | 68 | 378 | 6,617 |
| Arrivals first | 241.4 | -51.4 | [-59.2, -43.3] | 0 | 449 | 0 |
| Typical recovery, no landing rule | 246.6 | -46.2 | [-65.8, -26.0] | 111 | 336 | 10,790 |
| Original schedule | 292.8 | 0.0 | [0.0, 0.0] | 0 | 438 | 0 |

## Forecasting

Mean absolute error of airport delay on July to December 2024, in minutes.

| Model | 30 min | 1 h | 3 h | 6 h |
|:--|--:|--:|--:|--:|
| Historical average | 10.94 | 10.93 | 10.93 | 10.93 |
| Persistence | 10.42 | 10.68 | 13.30 | 19.15 |
| Linear | 8.49 | 8.66 | 9.04 | 9.54 |
| LightGBM, time | 7.22 | 7.53 | 7.99 | 8.41 |
| LightGBM, time and weather | 7.22 | 7.53 | 7.97 | 8.39 |
| LightGBM, with network | 7.11 | 7.38 | 7.79 | **8.22** |
| Graph network | **7.08** | **7.35** | **7.73** | 8.23 |
| Graph network, no edges | 7.20 | 7.50 | 7.97 | 8.44 |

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
- Passenger and cargo loads are monthly averages for each airline and route, not counts for each flight.
- Cancellations are priced at 240 delay minutes. This is an assumption, and the ranking depends on it.

## Sources

Flights: [Bureau of Transportation Statistics](https://transtats.bts.gov/) (On-Time Performance and T-100). Weather: [NOAA Integrated Surface Database](https://registry.opendata.aws/noaa-isd/). Airport coordinates: [airportsdata](https://pypi.org/project/airportsdata/). Methods and references are in the report.
