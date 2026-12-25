# AeroFlow

**Forecasting, simulating and optimizing recovery when an airport loses capacity**

[![tests](https://github.com/arihanth26/AeroFlow/actions/workflows/ci.yml/badge.svg?branch=develop)](https://github.com/arihanth26/AeroFlow/actions/workflows/ci.yml)

[![AeroFlow home page: simulated flights around Atlanta after a runway capacity cut](docs/images/home.jpg)](https://arihanth26.github.io/AeroFlow/)

One disrupted airport can delay flights across the whole country. AeroFlow uses {{rows_m}} million real US flight records to forecast airport congestion, simulate how delay spreads, and decide which flights should wait, move or be cancelled.

**[Open the website](https://arihanth26.github.io/AeroFlow/)** | [System design](https://arihanth26.github.io/AeroFlow/#/system-design) | [Research report (PDF)](report/report.pdf)

## Main result

We replayed {{rp_n}} real capacity losses from July to December 2024 and compared the forecast-informed optimizer with a simple rule: let aircraft land before others take off.

| Measure, average per event | Result |
|:--|:--|
| Combined disruption cost | **{{rp_pct}}% lower** (95% interval {{rp_lo}}% to {{rp_hi}}%) |
| Passenger delay on flights that operated | **{{rp_pdel}}% lower** |
| Estimated passenger time {{ec_kind}} | **{{ec_net}}**, in {{ec_year}} dollars, if each cancelled passenger loses {{ec_t}} hours |
| Flights cancelled to get there | **{{rp_canc}}**, an estimated {{rp_pcanc}} passengers. The rule cancels none. |
| Events where the optimizer scored better | **{{rp_win}} of every 100** |

The dollar figure depends on how long a cancelled passenger is delayed. It reaches zero at {{ec_even}} hours. See [Estimated economic impact](#estimated-economic-impact).

## What it found

**Forecasting**

- **Lateness is inherited.** An aircraft that lands 60 to 120 minutes late leaves {{prop60}} minutes late on its next flight, on average.
- **Network information helps, slightly but consistently.** A graph neural network beats the same model without its connections at every horizon, by {{edge_lo}} to {{edge_hi}} minutes of average error.
- **Better forecasts help decisions, up to a point.** The graph network's error was {{rp_rmse}}% lower than a typical-recovery forecast, but its plans cost only {{rp_cpct}}% less.

**Optimization**

- **The optimizer and the landing rule work best together.** On real capacity losses the combination had a lower combined cost than the rule alone or the optimizer without it.
- **On its own, the optimizer lost to the rule.** In {{eps}} simulated disruptions it removed {{m_cut}}% of the extra delay by cancelling {{m_canc}} flights on average, and cut combined cost by {{m_pct}}%. The rule cut it by {{a_pct}}%. That ranking depends on the assumed price of circling.

**What did not work**

- **Planning for uncertainty made no clear difference.** Scenario and risk-averse versions did no better than planning for the average disruption.
- **It can backfire.** When a simulated closure at Denver lasted only 90 minutes, the optimizer planned for a longer one, cancelled {{den_c}} flights and cost more than doing nothing.
- **Not tested yet.** Whether splitting the network into smaller problems speeds up the solver.

## Real capacity losses, replayed

Averages per event over {{rp_n}} events at 15 airports, on {{rp_days}} days, with {{rp_reps}} random draws each. Lower is better. The row in bold is the forecaster chosen before the test.

{{rp_usd}}

- **Combined cost** adds lateness, extra weight for circling, and 240 minutes per cancellation, weighted by estimated passengers. It is a score, not money.
- **Passenger time cost** values passenger delay hours, plus {{ec_t}} assumed hours per cancelled passenger, at {{ec_v}} an hour in {{ec_year}} dollars. It includes ordinary delay, so read the change.
- The two can disagree. Arrivals first cuts circling, which lowers the combined cost, but adds {{ec_rule}} of passenger time.
- All optimized plans keep the arrivals-first rule except the one marked "no landing rule". "Perfect information" knows the future and is only a benchmark.

## Estimated economic impact

This is a modeled value of passenger time, calculated after the experiments. It is not money saved by airlines, and it did not influence any plan.

| Step, per event | Calculation | Amount |
|:--|:--|--:|
| Gross passenger time benefit | {{ec_dh}} delay hours avoided at {{ec_v}} | {{ec_gross}} |
| Estimated cancellation burden | {{ec_dn}} more cancelled passengers, {{ec_t}} hours each | {{ec_burden}} |
| **Net passenger time {{ec_kind}}** | gross minus burden | **{{ec_net}}** |

Net benefit in millions of {{ec_year}} dollars, for other assumptions:

{{ec_sens}}

The value of time comes from the [FAA benefit-cost guidance]({{ec_url}}) (2026, Appendix F, Table F-2). The {{ec_t}} hours are our assumption. One published model found longer delays for passengers on cancelled flights: [{{ec_h07}} hours in 2007 and {{ec_h08}} in 2008](https://nextor.umd.edu/files/2019/03/2009_NAS_Sherry-15dzesu.pdf). At those values the result would be a loss, {{ec_n07}} and {{ec_n08}}. So the benefit depends on quick rebooking. The figure leaves out airline costs, compensation, hotels, missed connections and cargo, and it cannot be scaled to a year.

## Simulated disruptions

Real timetables with capacity cuts of assumed size and length. Here the optimizer does not use the landing rule, and every flight counts the same.

<details>
<summary>Four scenarios in detail (14 June 2024, one simulated day each)</summary>

{{scenario_table}}

</details>

<details>
<summary>Eleven policies on {{eps}} held-out disruptions</summary>

{{recovery_table}}

</details>

## Forecast accuracy

Mean absolute error of airport delay from July to December 2024, in minutes. Lower is better.

{{mae_table}}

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

Flights and passengers: [Bureau of Transportation Statistics](https://transtats.bts.gov/) (On-Time Performance and T-100). Weather: [NOAA Integrated Surface Database](https://registry.opendata.aws/noaa-isd/). Value of time: [FAA]({{ec_url}}). Airport coordinates: [airportsdata](https://pypi.org/project/airportsdata/). Methods and references are in the report.
