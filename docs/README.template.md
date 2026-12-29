# AeroFlow

**Forecasting, simulating and optimizing recovery when an airport loses capacity**

[![tests](https://github.com/arihanth26/AeroFlow/actions/workflows/ci.yml/badge.svg?branch=develop)](https://github.com/arihanth26/AeroFlow/actions/workflows/ci.yml)

[![AeroFlow home page: simulated flights around Atlanta after a runway capacity cut](docs/images/home.jpg)](https://arihanth26.github.io/AeroFlow/)

One disrupted airport can delay flights across the whole country. AeroFlow uses {{rows_m}} million real US flight records to forecast airport congestion, simulate how delay spreads, and decide which flights should wait, move or be cancelled.

**[Open the website](https://arihanth26.github.io/AeroFlow/)** | [System design](https://arihanth26.github.io/AeroFlow/#/system-design) | [Research report (PDF)](report/report.pdf)

## Main result

We replayed **{{b_n}} real capacity losses at {{b_air}} US airports between {{b_from}} and {{b_to}}** and compared each plan with a simple rule: let aircraft land before others take off. The models learned from flights up to {{b_train1}}, and settings were chosen on {{b_val0}} to {{b_val1}}.

| Strategy, average per disruption | Disruption cost | Flights cancelled | Events won | Estimated passenger time benefit, {{b_year}} dollars |
|:--|:--|--:|--:|:--|
| Unrestricted optimization | **{{u_pct}}% lower** ({{u_ci}}) | {{u_canc}} | **{{u_win}}%** | {{u_net}} ({{u_netci}}) |
| At most 1% cancelled | {{o_pct}}% lower ({{o_ci}}) | {{o_canc}} | {{o_win}}% | {{o_net}} ({{o_netci}}) |
| Zero cancellations | {{z_pct}}% lower ({{z_ci}}) | 0 | {{z_win}}% | **{{z_net}}** ({{z_netci}}) |

Brackets hold 95% intervals that resample whole days. The first strategy has the lowest cost, and most of its gain comes from cancelling flights early. The last cancels nobody, and its gain is small but clearly above zero. The dollar figures value passengers' time. They are not money saved by airlines.

## What it found

**Forecasting**

- **Lateness is inherited.** An aircraft that lands 60 to 120 minutes late leaves {{prop60}} minutes late on its next flight, on average.
- **Network information helps, slightly but consistently.** A graph neural network beats the same model without its connections at every horizon, by {{edge_lo}} to {{edge_hi}} minutes of average error.
- **Better forecasts help decisions, up to a point.** The graph network's error was {{f_err}}% lower than a typical-recovery forecast, but its plans cost only {{f_cost}}% less.

**Optimization**

- **It works at new airports, with a smaller gain.** Unrestricted optimization cut cost by {{u_new}}% in {{u_newn}} events at {{u_newair}} airports not used before, against {{u_old}}% at the {{b_oldair}} earlier ones.
- **Severe days drive the average.** The {{u_pct}}% compares total costs. The average event improved by {{u_mean}}% and the median by {{u_med}}%.
- **The landing rule still matters.** On its own, in {{eps}} simulated disruptions, the optimizer cut cost by {{m_pct}}% against doing nothing, and the rule by {{a_pct}}%. They work best together.

**What did not work**

- **Predicting how long a disruption lasts.** A {{d_err}}% smaller error made plans only {{d_plan}}% cheaper than historical averages did.
- **Planning for many futures** lowered cost by {{s_pct}}%, and **planning for five airports at once** raised it by {{v_pct}}%.
- **It can backfire.** When a simulated closure at Denver lasted only 90 minutes, the optimizer planned for a longer one, cancelled {{den_c}} flights and cost more than doing nothing.
- **Splitting the network is inconclusive.** It was tried on only {{h5_n}} events. It was faster only on the two largest of ten problem sizes, and plan quality varied.

## Experimental timeline

{{b_time}}

The {{b_n}} events include the {{b_old}} of an earlier benchmark. We give no total across events, because {{b_share}} of them share a day with another and replay the same national flights.

## Estimated economic impact

This is a modeled value of passenger time, calculated after the experiments. It did not influence any plan.

- **Value of time:** {{ec_v}} per passenger-hour in {{ec_year}} dollars, from the [FAA benefit-cost guidance]({{ec_url}}) (2026, Appendix F, Table F-2).
- **Zero cancellations:** {{z_dh}} passenger hours avoided per disruption, or {{z_net}}. No assumption about cancelled passengers is needed.
- **Plans that cancel:** each cancelled passenger is assumed to lose {{b_t}} hours. This is our assumption, not an FAA value. The unrestricted benefit reaches zero at {{u_even}} hours, and [one published model](https://nextor.umd.edu/files/2019/03/2009_NAS_Sherry-15dzesu.pdf) found {{ec_h07}} hours in 2007 and {{ec_h08}} in 2008, which would make it a loss of time overall.

Net benefit of the unrestricted plan, in millions of {{ec_year}} dollars per disruption:

{{b_sens}}

The figures leave out airline costs, compensation, hotels, missed connections and cargo, and they cannot be scaled to a year.

## Earlier benchmark

<details>
<summary>{{rp_n}} events at {{b_oldair}} airports, more forecasting methods</summary>

Averages per event, on {{rp_days}} days, with {{rp_reps}} random draws each. Lower is better. The row in bold is the forecaster chosen before the test. Its estimated passenger time benefit against arrivals first was {{ec_net}} per event, assuming {{ec_t}} hours per cancelled passenger.

{{rp_usd}}

Combined cost adds lateness, extra weight for circling, and 240 minutes per cancellation, weighted by estimated passengers. It is a score, not money. Passenger time cost includes ordinary delay, so read the change. "Perfect information" knows the future and is only a benchmark.

</details>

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

Flights and passengers: [Bureau of Transportation Statistics](https://transtats.bts.gov/) (On-Time Performance and T-100). Weather: [NOAA Integrated Surface Database](https://registry.opendata.aws/noaa-isd/). Value of time: [FAA]({{ec_url}}). Airport coordinates: [airportsdata](https://pypi.org/project/airportsdata/). Methods and references are in the report.
