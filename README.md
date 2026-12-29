# AeroFlow

**Forecasting, simulating and optimizing recovery when an airport loses capacity**

[![tests](https://github.com/arihanth26/AeroFlow/actions/workflows/ci.yml/badge.svg?branch=develop)](https://github.com/arihanth26/AeroFlow/actions/workflows/ci.yml)

[![AeroFlow home page: simulated flights around Atlanta after a runway capacity cut](docs/images/home.jpg)](https://arihanth26.github.io/AeroFlow/)

One disrupted airport can delay flights across the whole country. AeroFlow uses 13.9 million real US flight records to forecast airport congestion, simulate how delay spreads, and decide which flights should wait, move or be cancelled.

**[Open the website](https://arihanth26.github.io/AeroFlow/)** | [System design](https://arihanth26.github.io/AeroFlow/#/system-design) | [Research report (PDF)](report/report.pdf)

## Main result

We replayed **222 real capacity losses at 41 US airports between July 2024 and December 2024** and compared each plan with a simple rule: let aircraft land before others take off. The models learned from flights up to February 2024, and settings were chosen on March 2024 to June 2024.

| Strategy, average per disruption | Disruption cost | Flights cancelled | Events won | Estimated passenger time benefit, 2023 dollars |
|:--|:--|--:|--:|:--|
| Unrestricted optimization | **13.8% lower** (9.5% to 16.6%) | 90 | **83%** | \$3.52 million (\$1.95 million to \$4.95 million) |
| At most 1% cancelled | 4.2% lower (3.5% to 4.6%) | 3 | 89% | \$1.03 million (\$0.70 million to \$1.36 million) |
| Zero cancellations | 3.0% lower (2.3% to 3.7%) | 0 | 73% | **\$0.68 million** (\$0.44 million to \$0.88 million) |

Brackets hold 95% intervals that resample whole days. The first strategy has the lowest cost, and most of its gain comes from cancelling flights early. The last cancels nobody, and its gain is small but clearly above zero. The dollar figures value passengers' time. They are not money saved by airlines.

## What it found

**Forecasting**

- **Lateness is inherited.** An aircraft that lands 60 to 120 minutes late leaves 76 minutes late on its next flight, on average.
- **Network information helps, slightly but consistently.** A graph neural network beats the same model without its connections at every horizon, by 0.11 to 0.23 minutes of average error.
- **Better forecasts help decisions, up to a point.** The graph network's error was 18% lower than a typical-recovery forecast, but its plans cost only 2% less.

**Optimization**

- **It works at new airports, with a smaller gain.** Unrestricted optimization cut cost by 9.1% in 122 events at 26 airports not used before, against 18.6% at the 15 earlier ones.
- **Severe days drive the average.** The 13.8% compares total costs. The average event improved by 8.7% and the median by 5.2%.
- **The landing rule still matters.** On its own, in 24 simulated disruptions, the optimizer cut cost by 7.1% against doing nothing, and the rule by 12.5%. They work best together.

**What did not work**

- **Predicting how long a disruption lasts.** A 25% smaller error made plans only 1.0% cheaper than historical averages did.
- **Planning for many futures** lowered cost by 0.3%, and **planning for five airports at once** raised it by 2.1%.
- **It can backfire.** When a simulated closure at Denver lasted only 90 minutes, the optimizer planned for a longer one, cancelled 348 flights and cost more than doing nothing.
- **Splitting the network is inconclusive.** It was tried on only 4 events. It was faster only on the two largest of ten problem sizes, and plan quality varied.

## Experimental timeline

| Item | Period or value |
|:--|:--|
| Historical flight data | January 2023 to December 2024 |
| Model training | January 2023 to February 2024 |
| Validation | March 2024 to June 2024, 72 events on 49 days |
| Held-out evaluation | July 2024 to December 2024, 222 events on 65 days |
| Airports evaluated | 41: 15 from the earlier benchmark, 26 new |
| Simulated per event | 19 hours of national flights (about 16,103) |
| Planning horizon | 10 hours |
| Dollar price year | 2023 |

The 222 events include the 100 of an earlier benchmark. We give no total across events, because 196 of them share a day with another and replay the same national flights.

## Estimated economic impact

This is a modeled value of passenger time, calculated after the experiments. It did not influence any plan.

- **Value of time:** \$60.22 per passenger-hour in 2023 dollars, from the [FAA benefit-cost guidance](https://www.faa.gov/regulations_policies/policy_guidance/benefit_cost/FAA-Airport-Benefit-Cost-Guidance.pdf) (2026, Appendix F, Table F-2).
- **Zero cancellations:** 11,358 passenger hours avoided per disruption, or \$0.68 million. No assumption about cancelled passengers is needed.
- **Plans that cancel:** each cancelled passenger is assumed to lose 4 hours. This is our assumption, not an FAA value. The unrestricted benefit reaches zero at 11.0 hours, and [one published model](https://nextor.umd.edu/files/2019/03/2009_NAS_Sherry-15dzesu.pdf) found 13.7 hours in 2007 and 15.0 in 2008, which would make it a loss of time overall.

Net benefit of the unrestricted plan, in millions of 2023 dollars per disruption:

| Assumed hours per cancelled passenger | Lower value, \$49.73 | Central value, \$60.22 | Upper value, \$74.53 |
|:--|--:|--:|--:|
| 2 | 3.74 | 4.53 | 5.61 |
| 4 | 2.91 | 3.52 | 4.36 |
| 6 | 2.08 | 2.51 | 3.11 |
| 8 | 1.24 | 1.51 | 1.86 |
| 10 | 0.41 | 0.50 | 0.62 |
| 12 | -0.42 | -0.51 | -0.63 |

The figures leave out airline costs, compensation, hotels, missed connections and cargo, and they cannot be scaled to a year.

## Earlier benchmark

<details>
<summary>100 events at 15 airports, more forecasting methods</summary>

Averages per event, on 47 days, with 3 random draws each. Lower is better. The row in bold is the forecaster chosen before the test. Its estimated passenger time benefit against arrivals first was \$4.56 million per event, assuming 4 hours per cancelled passenger.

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

Combined cost adds lateness, extra weight for circling, and 240 minutes per cancellation, weighted by estimated passengers. It is a score, not money. Passenger time cost includes ordinary delay, so read the change. "Perfect information" knows the future and is only a benchmark.

</details>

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
| Research archive: every event, policy and replication | [`research-archive`](research-archive) |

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
- The solver's 1% stopping tolerance applies to its internal score, not to the plan cost shown on the site. The Disruption Lab lists the gap in plan cost, and the report explains the difference.
- Queues are simulated. In the replays, capacity is inferred from recorded movements.
- Passenger and cargo loads are monthly averages for each airline and route, not counts for each flight.
- A cancellation is priced at 240 delay minutes and circling at twice a ground minute. Both are assumptions, and the rankings depend on them.
- Airlines swap aircraft and rebook passengers. The model does neither.

## Sources

Flights and passengers: [Bureau of Transportation Statistics](https://transtats.bts.gov/) (On-Time Performance and T-100). Weather: [NOAA Integrated Surface Database](https://registry.opendata.aws/noaa-isd/). Value of time: [FAA](https://www.faa.gov/regulations_policies/policy_guidance/benefit_cost/FAA-Airport-Benefit-Cost-Guidance.pdf). Airport coordinates: [airportsdata](https://pypi.org/project/airportsdata/). Methods and references are in the report.
