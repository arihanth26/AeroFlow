# AeroFlow

**Forecasting, simulating and optimizing recovery when an airport loses capacity**

[![tests](https://github.com/arihanth26/AeroFlow/actions/workflows/ci.yml/badge.svg?branch=develop)](https://github.com/arihanth26/AeroFlow/actions/workflows/ci.yml)

[![AeroFlow home page: simulated flights around Atlanta after a runway capacity cut](docs/images/home.jpg)](https://arihanth26.github.io/AeroFlow/)

One disrupted airport can delay flights across the whole country. AeroFlow uses 13.9 million real US flight records to forecast airport congestion, simulate how delay spreads, and decide which flights should wait, move or be cancelled.

**[Open the website](https://arihanth26.github.io/AeroFlow/)** | [System design](https://arihanth26.github.io/AeroFlow/#/system-design) | [Research report (PDF)](report/report.pdf)

## Main result

We replayed 100 real capacity losses from July to December 2024 and compared the forecast-informed optimizer with a simple rule: let aircraft land before others take off.

| Measure, average per event | Result |
|:--|:--|
| Combined disruption cost | **16% lower** (95% interval 8% to 24%) |
| Passenger delay on flights that operated | **30% lower** |
| Estimated passenger time benefit | **\$4.56 million**, in 2023 dollars, if each cancelled passenger loses 4 hours |
| Flights cancelled to get there | **156**, an estimated 14,629 passengers. The rule cancels none. |
| Events where the optimizer scored better | **73 of every 100** |

The dollar figure depends on how long a cancelled passenger is delayed. It reaches zero at 9.2 hours. See [Estimated economic impact](#estimated-economic-impact).

## What it found

**Forecasting**

- **Lateness is inherited.** An aircraft that lands 60 to 120 minutes late leaves 76 minutes late on its next flight, on average.
- **Network information helps, slightly but consistently.** A graph neural network beats the same model without its connections at every horizon, by 0.11 to 0.23 minutes of average error.
- **Better forecasts help decisions, up to a point.** The graph network's error was 18% lower than a typical-recovery forecast, but its plans cost only 4% less.

**Optimization**

- **The optimizer and the landing rule work best together.** On real capacity losses the combination had a lower combined cost than the rule alone or the optimizer without it.
- **On its own, the optimizer lost to the rule.** In 24 simulated disruptions it removed 63% of the extra delay by cancelling 120 flights on average, and cut combined cost by 7.1%. The rule cut it by 12.5%. That ranking depends on the assumed price of circling.

**What did not work**

- **Planning for uncertainty made no clear difference.** Scenario and risk-averse versions did no better than planning for the average disruption.
- **It can backfire.** When a simulated closure at Denver lasted only 90 minutes, the optimizer planned for a longer one, cancelled 348 flights and cost more than doing nothing.
- **Not tested yet.** Whether splitting the network into smaller problems speeds up the solver.

## Real capacity losses, replayed

Averages per event over 100 events at 15 airports, on 47 days, with 3 random draws each. Lower is better. The row in bold is the forecaster chosen before the test.

| Plan | Combined cost, thousand delay min | Change | Flights cancelled | Passenger delay, thousand h | Passengers cancelled | Passenger time cost, million USD | Change, million USD |
|:--|--:|--:|--:|--:|--:|--:|--:|
| Perfect information | 188.1 | -35.8% | 163 | 287 | 15,077 | 20.91 | -5.49 |
| Graph network, scenarios | 202.2 | -30.9% | 153 | 316 | 14,308 | 22.47 | -3.92 |
| **Graph network** | 202.3 | -30.9% | 156 | 315 | 14,629 | 22.49 | -3.91 |
| LightGBM, with network | 202.6 | -30.8% | 157 | 314 | 15,017 | 22.50 | -3.89 |
| LightGBM, own airport | 202.8 | -30.7% | 157 | 314 | 14,926 | 22.52 | -3.87 |
| Graph network, no edges | 202.9 | -30.7% | 162 | 313 | 15,404 | 22.56 | -3.83 |
| Graph network, flights equal | 207.0 | -29.3% | 150 | 314 | 17,159 | 23.05 | -3.35 |
| Typical recovery | 210.6 | -28.1% | 109 | 346 | 10,719 | 23.42 | -2.97 |
| Persistence | 213.7 | -27.0% | 216 | 304 | 22,874 | 23.84 | -2.55 |
| No forecast | 218.6 | -25.4% | 68 | 378 | 6,617 | 24.33 | -2.06 |
| Arrivals first | 241.4 | -17.5% | 0 | 449 | 0 | 27.04 | +0.65 |
| Typical recovery, no landing rule | 246.6 | -15.8% | 111 | 336 | 10,790 | 22.86 | -3.54 |
| Original schedule | 292.8 | baseline | 0 | 438 | 0 | 26.39 | baseline |

- **Combined cost** adds lateness, extra weight for circling, and 240 minutes per cancellation, weighted by estimated passengers. It is a score, not money.
- **Passenger time cost** values passenger delay hours, plus 4 assumed hours per cancelled passenger, at \$60.22 an hour in 2023 dollars. It includes ordinary delay, so read the change.
- The two can disagree. Arrivals first cuts circling, which lowers the combined cost, but adds \$0.65 million of passenger time.
- All optimized plans keep the arrivals-first rule except the one marked "no landing rule". "Perfect information" knows the future and is only a benchmark.

## Estimated economic impact

This is a modeled value of passenger time, calculated after the experiments. It is not money saved by airlines, and it did not influence any plan.

| Step, per event | Calculation | Amount |
|:--|:--|--:|
| Gross passenger time benefit | 134,206 delay hours avoided at \$60.22 | \$8.08 million |
| Estimated cancellation burden | 14,629 more cancelled passengers, 4 hours each | \$3.52 million |
| **Net passenger time benefit** | gross minus burden | **\$4.56 million** |

Net benefit in millions of 2023 dollars, for other assumptions:

| Assumed hours per cancelled passenger | Lower value, \$49.73 | Central value, \$60.22 | Upper value, \$74.53 |
|:--|--:|--:|--:|
| 2 | 5.22 | 6.32 | 7.82 |
| 4 | 3.76 | 4.56 | 5.64 |
| 6 | 2.31 | 2.80 | 3.46 |
| 8 | 0.85 | 1.03 | 1.28 |
| 10 | -0.60 | -0.73 | -0.90 |
| 12 | -2.06 | -2.49 | -3.08 |

The value of time comes from the [FAA benefit-cost guidance](https://www.faa.gov/regulations_policies/policy_guidance/benefit_cost/FAA-Airport-Benefit-Cost-Guidance.pdf) (2026, Appendix F, Table F-2). The 4 hours are our assumption. One published model found longer delays for passengers on cancelled flights: [13.7 hours in 2007 and 15.0 in 2008](https://nextor.umd.edu/files/2019/03/2009_NAS_Sherry-15dzesu.pdf). At those values the result would be a loss, -\$3.99 million and -\$5.13 million. So the benefit depends on quick rebooking. The figure leaves out airline costs, compensation, hotels, missed connections and cargo, and it cannot be scaled to a year.

## Simulated disruptions

Real timetables with capacity cuts of assumed size and length. Here the optimizer does not use the landing rule, and every flight counts the same.

<details>
<summary>Four scenarios in detail (14 June 2024, one simulated day each)</summary>

| Hub | Response | Extra delay, h | Cancelled, flights | Circling, h | Peak queue, aircraft | Recovery, h | Cost, k min |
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

</details>

<details>
<summary>Eleven policies on 24 held-out disruptions</summary>

| Policy | Cost change, min | 95% interval, min | Cancelled, flights | Recovery, h | Solve, s |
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

</details>

## Forecast accuracy

Mean absolute error of airport delay from July to December 2024, in minutes. Lower is better.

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

![Disruption Lab: the queue at Atlanta under two responses](docs/images/lab-queues.jpg)

| Part | Where |
|:--|:--|
| Data and features | `aeroflow/data`, `aeroflow/features` |
| Network analysis | `aeroflow/graphs` |
| Forecasting | `aeroflow/forecasting` |
| Queueing theory and simulator | `aeroflow/queueing`, `aeroflow/simulation` |
| Optimization and policies | `aeroflow/optimization` |
| Economic value of passenger time | `aeroflow/evaluation` |
| Resumable runs and Slurm jobs | `aeroflow/orchestration`, `slurm` |
| Website (React and TypeScript) | `web` |
| Published results | `report/results`, `web/public/data` |

## Run it

Needs Python 3.13, and Node 22 or newer for the website.

```
make setup        # Python packages
make test         # unit and invariant tests
make fixture      # small synthetic run, for checking the code only
make reproduce    # full run on real data, resumes where it stopped
make site         # refresh website data, report and README from results
make website      # test and build the website
make publish      # build and publish to GitHub Pages
```

On a Slurm cluster, `bash slurm/preflight.sh` shows limits, `bash slurm/submit.sh` submits four jobs (one uses a GPU), and `bash slurm/cleanup.sh` deletes the data afterwards.

This README is generated. Edit `docs/README.template.md` and run `python scripts/build_docs.py`.

## Limits worth knowing

- Records cover domestic flights of reporting airlines, so traffic and capacity are lower bounds.
- Queues are simulated. In the replays, capacity is inferred from recorded movements.
- Passenger and cargo loads are monthly averages for each airline and route, not counts for each flight.
- A cancellation is priced at 240 delay minutes and circling at twice a ground minute. Both are assumptions, and the rankings depend on them.
- Airlines swap aircraft and rebook passengers. The model does neither.

## Sources

Flights and passengers: [Bureau of Transportation Statistics](https://transtats.bts.gov/) (On-Time Performance and T-100). Weather: [NOAA Integrated Surface Database](https://registry.opendata.aws/noaa-isd/). Value of time: [FAA](https://www.faa.gov/regulations_policies/policy_guidance/benefit_cost/FAA-Airport-Benefit-Cost-Guidance.pdf). Airport coordinates: [airportsdata](https://pypi.org/project/airportsdata/). Methods and references are in the report.
